import os
import pytest
from pydantic import ValidationError

S3_ENV = {
    "S3_ENDPOINT_URL": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY_ID": "key",
    "S3_SECRET_ACCESS_KEY": "secret",
    "S3_BUCKET_NAME": "bucket",
}


@pytest.fixture(params=["chat", "kb"])
def settings_class(request, monkeypatch):
    for name in list(os.environ):
        if name.startswith("S3_") or name == "STORAGE_BACKEND":
            monkeypatch.delenv(name)
    if request.param == "chat":
        from byoeb.chat_app.configuration.config import ChatAppSettings
        return ChatAppSettings
    from byoeb.kb_app.configuration.config import KbAppSettings
    return KbAppSettings


class TestStorageBackendValidation:

    def test_unset_gives_azure(self, settings_class):
        assert settings_class().storage_backend == "azure"

    @pytest.mark.parametrize("value", ["azure", "local"])
    def test_azure_and_local_are_accepted(self, settings_class, monkeypatch, value):
        monkeypatch.setenv("STORAGE_BACKEND", value)
        assert settings_class().storage_backend == value

    @pytest.mark.parametrize("value", ["gcs", "S3", "Azure", ""])
    def test_unknown_value_fails_and_names_value_and_choices(self, settings_class, monkeypatch, value):
        monkeypatch.setenv("STORAGE_BACKEND", value)
        with pytest.raises(ValidationError, match=rf"STORAGE_BACKEND={value} is not supported.*azure, local, s3"):
            settings_class()

    def test_s3_with_missing_settings_names_every_missing_one(self, settings_class, monkeypatch):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        with pytest.raises(ValidationError) as error:
            settings_class()
        for name in S3_ENV:
            assert name in str(error.value)

    def test_s3_empty_value_counts_as_unset(self, settings_class, monkeypatch):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        for name, value in S3_ENV.items():
            monkeypatch.setenv(name, value)
        monkeypatch.setenv("S3_ACCESS_KEY_ID", "")
        with pytest.raises(ValidationError, match="S3_ACCESS_KEY_ID"):
            settings_class()

    def test_s3_backend_needs_no_azure_settings(self, settings_class, monkeypatch):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        for name, value in S3_ENV.items():
            monkeypatch.setenv(name, value)
        for name in list(os.environ):
            if name.startswith("AZURE_STORAGE_"):
                monkeypatch.delenv(name)
        s = settings_class()
        assert s.s3_region == "us-east-1"
        assert s.s3_secret_access_key.get_secret_value() == "secret"


class TestChatAppSettingsValidation:

    def test_fails_without_mongo_connection_string(self, monkeypatch):
        monkeypatch.delenv("MONGO_DB_CONNECTION_STRING", raising=False)
        from byoeb.chat_app.configuration.config import ChatAppSettings
        with pytest.raises(ValidationError, match="mongo_db_connection_string"):
            ChatAppSettings()

    def test_ashabot_message_cache_capacity_is_int(self, monkeypatch):
        monkeypatch.setenv("ASHABOT_MESSAGE_CACHE_CAPACITY", "128")
        monkeypatch.setenv("MONGO_DB_CONNECTION_STRING", "mongodb://localhost:27017/test")
        from byoeb.chat_app.configuration.config import ChatAppSettings
        s = ChatAppSettings()
        assert s.ashabot_message_cache_capacity == 128
        assert isinstance(s.ashabot_message_cache_capacity, int)

    def test_openai_api_key_is_secretstr(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret")
        monkeypatch.setenv("MONGO_DB_CONNECTION_STRING", "mongodb://localhost:27017/test")
        from byoeb.chat_app.configuration.config import ChatAppSettings
        from pydantic import SecretStr
        s = ChatAppSettings()
        assert isinstance(s.openai_api_key, SecretStr)
        assert "sk-test-secret" not in repr(s)
        assert s.openai_api_key.get_secret_value() == "sk-test-secret"

    def test_azure_queue_names_required_when_azure_provider(self, monkeypatch):
        monkeypatch.setenv("QUEUE_PROVIDER", "azure_storage_queue")
        monkeypatch.setenv("MONGO_DB_CONNECTION_STRING", "mongodb://localhost:27017/test")
        monkeypatch.delenv("AZURE_QUEUE_STATUS", raising=False)
        from byoeb.chat_app.configuration.config import ChatAppSettings
        with pytest.raises(ValidationError, match="AZURE_QUEUE_STATUS"):
            ChatAppSettings()

    def test_invalid_feature_flag_raises_error(self):
        from byoeb.chat_app.configuration.config import _parse_feature_flags
        with pytest.raises(RuntimeError, match="Unexpected feature flag"):
            _parse_feature_flags("NOT_A_VALID_FLAG")


class TestKbAppSettingsValidation:

    def test_qdrant_port_is_int(self, monkeypatch):
        monkeypatch.setenv("QDRANT_PORT", "6334")
        from byoeb.kb_app.configuration.config import KbAppSettings
        s = KbAppSettings()
        assert s.qdrant_port == 6334
        assert isinstance(s.qdrant_port, int)

    def test_kb_defaults_are_correct(self):
        from byoeb.kb_app.configuration.config import KbAppSettings
        s = KbAppSettings()
        assert s.qdrant_location == ":memory:"
        assert s.qdrant_port == 6333
        assert s.qdrant_collection_name == "byoeb-kb"
        assert s.storage_backend == "azure"
