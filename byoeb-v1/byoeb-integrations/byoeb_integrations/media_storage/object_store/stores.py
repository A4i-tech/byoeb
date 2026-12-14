from functools import cache
from urllib.parse import urlparse

from obstore.auth.azure import AzureCredentialProvider
from obstore.store import AzureStore, ObjectStore, S3Store

HTTP_OPTIONS = {"allow_http": True}


def parse_connection_string(connection_string: str) -> dict[str, str]:
    return dict(part.split("=", 1) for part in connection_string.split(";") if part)


@cache
def get_store(
    container,
    backend,
    azure_connection_string=None,
    azure_account_url=None,
    s3_endpoint_url=None,
    s3_access_key_id=None,
    s3_secret_access_key=None,
    s3_region="us-east-1",
) -> ObjectStore:
    if backend == "s3":
        return S3Store(
            container,
            endpoint=s3_endpoint_url,
            access_key_id=s3_access_key_id,
            secret_access_key=s3_secret_access_key,
            region=s3_region,
            client_options=HTTP_OPTIONS,
        )
    if azure_connection_string:
        parts = parse_connection_string(azure_connection_string)
        account = parts["AccountName"]
        protocol = parts.get("DefaultEndpointsProtocol", "https")
        suffix = parts.get("EndpointSuffix", "core.windows.net")
        return AzureStore(
            container,
            account_name=account,
            account_key=parts["AccountKey"],
            endpoint=parts.get("BlobEndpoint", f"{protocol}://{account}.blob.{suffix}"),
            client_options=HTTP_OPTIONS,
        )
    if not azure_account_url:
        raise ValueError(
            "Azure storage is not configured. Set AZURE_STORAGE_CONNECTION_STRING "
            "or AZURE_STORAGE_BLOB_ACCOUNT_URL."
        )
    return AzureStore(
        container,
        account_name=urlparse(azure_account_url).hostname.split(".")[0],
        endpoint=azure_account_url,
        credential_provider=AzureCredentialProvider(),
        client_options=HTTP_OPTIONS,
    )
