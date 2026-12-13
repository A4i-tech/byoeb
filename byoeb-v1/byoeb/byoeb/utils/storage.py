from typing import Optional

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings

from byoeb_integrations.media_storage.object_store.async_object_storage import AsyncObjectStorage
from byoeb_integrations.media_storage.object_store.stores import get_store
from byoeb_core.media_storage.base import BaseMediaStorage

STORAGE_BACKENDS = ("azure", "local", "s3")


class StorageSettings(BaseSettings):
    storage_backend: str = Field(
        default="azure", description="Storage backend: 'azure', 'local' or 's3'"
    )
    s3_endpoint_url: Optional[str] = Field(
        default=None, description="S3-compatible endpoint URL (required when STORAGE_BACKEND=s3)"
    )
    s3_access_key_id: Optional[str] = Field(
        default=None, description="S3 access key ID (required when STORAGE_BACKEND=s3)"
    )
    s3_secret_access_key: Optional[SecretStr] = Field(
        default=None, description="S3 secret access key (required when STORAGE_BACKEND=s3)"
    )
    s3_region: str = Field(default="us-east-1", description="S3 region")
    s3_bucket_name: Optional[str] = Field(
        default=None, description="S3 bucket for media (required when STORAGE_BACKEND=s3)"
    )

    @field_validator("storage_backend")
    @classmethod
    def validate_storage_backend(cls, v: str) -> str:
        if v not in STORAGE_BACKENDS:
            raise ValueError(
                f"STORAGE_BACKEND={v} is not supported. Set STORAGE_BACKEND to one of: {', '.join(STORAGE_BACKENDS)}."
            )
        return v

    @model_validator(mode="after")
    def validate_s3_settings(self) -> "StorageSettings":
        if self.storage_backend == "s3":
            missing = [
                name for name, val in [
                    ("S3_ENDPOINT_URL", self.s3_endpoint_url),
                    ("S3_ACCESS_KEY_ID", self.s3_access_key_id),
                    ("S3_SECRET_ACCESS_KEY", self.s3_secret_access_key),
                    ("S3_BUCKET_NAME", self.s3_bucket_name),
                ]
                if not val
            ]
            if missing:
                raise ValueError(
                    f"These env vars must be set when STORAGE_BACKEND=s3: {', '.join(missing)}"
                )
        return self


def create_media_storage(settings, container: str) -> BaseMediaStorage:
    connection_string = settings.azure_storage_connection_string
    return AsyncObjectStorage(get_store(
        container,
        settings.storage_backend,
        connection_string.get_secret_value() if connection_string else None,
        settings.azure_storage_blob_account_url,
        settings.s3_endpoint_url,
        settings.s3_access_key_id,
        settings.s3_secret_access_key.get_secret_value() if settings.s3_secret_access_key else None,
        settings.s3_region,
    ))
