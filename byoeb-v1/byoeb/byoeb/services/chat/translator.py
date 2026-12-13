import logging
from typing import Any, Optional
from pydantic import TypeAdapter

from byoeb.chat_app.configuration.config import settings as chat_settings, feature_flags
from byoeb.constants.user_enums import LanguageCode
from byoeb.constants.feature_enums import FeatureFlag
from byoeb_core.translators.speech.base import BaseSpeechTranslator
from byoeb.utils.utils import hash_dict
from byoeb_integrations.translators.speech.azure.async_azure_openai_translator import AsyncAzureOpenAISpeechTranslator
from byoeb_integrations.translators.speech.azure.async_azure_speech_translator import AsyncAzureSpeechTranslator
from byoeb_integrations.translators.speech.openai.async_openai_translator import AsyncOpenAISpeechTranslator

logger = logging.getLogger(__name__)


class TranslatorAdapter(BaseSpeechTranslator):

    _speech_stt: dict[LanguageCode, BaseSpeechTranslator] = {}
    _speech_stt_gated: dict[LanguageCode, BaseSpeechTranslator] = {}
    _speech_tts: dict[LanguageCode, BaseSpeechTranslator] = {}
    _speech_tts_gated: dict[LanguageCode, BaseSpeechTranslator] = {}

    def __init__(self, config: dict, azure_cognitive_endpoint: str):
        known_speech_services = {}

        for entry in config:
            languages = TypeAdapter(list[LanguageCode]).validate_python(entry["languages"])
            attributes = TypeAdapter(dict[str, Any]).validate_python(entry["attributes"]) if "attributes" in entry else {}
            gated = entry.get("gated", False) and FeatureFlag.STT_LATENCY_MITIGATION not in feature_flags

            hash_key = hash_dict({k: entry[k] for k in ("service", "attributes") if k in entry})
            if hash_key in known_speech_services:
                service = known_speech_services[hash_key]
            else:
                service = self.__instantiate(entry["motive"], entry["service"], attributes, azure_cognitive_endpoint)
                known_speech_services[hash_key] = service

            speech_group = self.__select_group(entry["motive"], gated)
            speech_group.update((lang, service) for lang in languages)

        known_speech_services.clear()
        if len(self._speech_stt) != len(LanguageCode): raise RuntimeError(f"STT service is missing for some languages: {set(LanguageCode) - self._speech_stt.keys()}")
        if len(self._speech_tts) != len(LanguageCode): raise RuntimeError(f"TTS service is missing for some languages: {set(LanguageCode) - self._speech_tts.keys()}")

    def __select_group(self, motive: str, gated: bool) -> dict[LanguageCode, BaseSpeechTranslator]:
        match motive, gated:
            case "speech_to_text", True:  return self._speech_stt_gated
            case "speech_to_text", False: return self._speech_stt
            case "text_to_speech", True:  return self._speech_tts_gated
            case "text_to_speech", False: return self._speech_tts
            case motive, _: raise RuntimeError(f"Unexpected speech config: motive={motive}")

    def __instantiate(self, motive: str, service: str, attributes: dict[str, Any], azure_cognitive_endpoint: str) -> BaseSpeechTranslator:
        # TODO: factory implementation
        match motive, service:
            case "speech_to_text", "azure_openai" if chat_settings.transcription_provider == "openai":
                model = chat_settings.transcription_model or attributes["openai_model"]
                logger.info(
                    "OpenAI transcription enabled for motive=%s, model=%s, base_url=%s.",
                    motive,
                    model,
                    chat_settings.transcription_base_url,
                )
                return AsyncOpenAISpeechTranslator(
                    model=model,
                    api_key=chat_settings.openai_api_key.get_secret_value() if chat_settings.openai_api_key else None,
                    base_url=chat_settings.transcription_base_url,
                )
            case "speech_to_text", "azure_openai" if not chat_settings.azure_openai_speech_endpoint:
                raise RuntimeError("AZURE_OPENAI_SPEECH_ENDPOINT environment variable must be set to use " + service + " service")
            case "speech_to_text", "azure_openai" if chat_settings.azure_openai_speech_key:
                logger.info(
                    "Azure OpenAI key set. Enabling Azure OpenAI translator for motive=%s, service=%s, model=%s.",
                    motive,
                    service,
                    attributes["model"],
                )
                attributes["api_key"] = chat_settings.azure_openai_speech_key.get_secret_value()
                attributes["endpoint"] = chat_settings.azure_openai_speech_endpoint
                return AsyncAzureOpenAISpeechTranslator(**attributes)
            case "speech_to_text", "azure_openai":
                logger.warning(  # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
                    "Azure OpenAI key not set. Defaulting to DefaultAzureCredential for motive=%s, service=%s, model=%s.",
                    motive,
                    service,
                    attributes["model"],
                )
                from azure.identity import DefaultAzureCredential, get_bearer_token_provider
                attributes["token_provider"] = get_bearer_token_provider(DefaultAzureCredential(), azure_cognitive_endpoint)
                attributes["endpoint"] = chat_settings.azure_openai_speech_endpoint
                return AsyncAzureOpenAISpeechTranslator(**attributes)
            case "text_to_speech", "azure_cognitive" if not chat_settings.azure_cognitive_region:
                raise RuntimeError("AZURE_COGNITIVE_REGION environment variable must be set to use " + service + " service")
            case "text_to_speech", "azure_cognitive" if not chat_settings.azure_cognitive_text_to_speech_resource:
                raise RuntimeError("AZURE_COGNITIVE_TEXT_TO_SPEECH_RESOURCE environment variable must be set to use " + service + " service")
            case "text_to_speech", "azure_cognitive" if chat_settings.azure_speech_key:
                logger.info(
                    "Azure Cognitive Services key set. Enabling Azure speech translator for motive=%s, service=%s.",
                    motive,
                    service,
                )
                return AsyncAzureSpeechTranslator(
                    region=chat_settings.azure_cognitive_region,
                    resource_id=chat_settings.azure_cognitive_text_to_speech_resource,
                    key=chat_settings.azure_speech_key.get_secret_value()
                )
            case "text_to_speech", "azure_cognitive":
                logger.warning(  # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
                    "Azure Cognitive Services key not set. Defaulting to DefaultAzureCredential for motive=%s, service=%s.",
                    motive,
                    service,
                )
                from azure.identity import DefaultAzureCredential, get_bearer_token_provider
                return AsyncAzureSpeechTranslator(
                    region=chat_settings.azure_cognitive_region,
                    resource_id=chat_settings.azure_cognitive_text_to_speech_resource,
                    token_provider=get_bearer_token_provider(DefaultAzureCredential(), azure_cognitive_endpoint)
                )
            case motive, service:
                raise RuntimeError(f"Unexpected speech config: motive={motive}, service={service}")

    def __select(self, lang: str, test_user: bool, default: dict[LanguageCode, BaseSpeechTranslator], gated: dict[LanguageCode, BaseSpeechTranslator]) -> BaseSpeechTranslator:
        lang_ = LanguageCode(lang)
        return gated[lang_] if test_user and lang_ in gated else default[lang_]

    def speech_to_text(self, audio_data: str, source_language: str, test_user: bool = False, **kwargs) -> Any:
        inner = self.__select(source_language, test_user, self._speech_stt, self._speech_stt_gated)
        return inner.speech_to_text(audio_data=audio_data, source_language=source_language, **kwargs)

    async def aspeech_to_text(self, audio_data: bytes, source_language: str, test_user: bool = False, **kwargs) -> str:
        inner = self.__select(source_language, test_user, self._speech_stt, self._speech_stt_gated)
        return await inner.aspeech_to_text(audio_data=audio_data, source_language=source_language, **kwargs)

    def text_to_speech(self, input_text: str, source_language: str, test_user: bool = False, **kwargs) -> bytes:
        inner = self.__select(source_language, test_user, self._speech_tts, self._speech_tts_gated)
        return inner.text_to_speech(input_text=input_text, source_language=source_language, **kwargs)

    async def atext_to_speech(self, input_text: str, source_language: str, test_user: bool = False, **kwargs) -> bytes:
        inner = self.__select(source_language, test_user, self._speech_tts, self._speech_tts_gated)
        return await inner.atext_to_speech(input_text=input_text, source_language=source_language, **kwargs)
