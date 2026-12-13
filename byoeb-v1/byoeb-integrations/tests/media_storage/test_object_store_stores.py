import pytest

from byoeb_integrations.media_storage.object_store.stores import get_store, parse_connection_string

KEY = "YWJjPT0="


def test_parse_connection_string_keeps_equals_in_values():
    parts = parse_connection_string(f"AccountName=acct;AccountKey={KEY};")
    assert parts == {"AccountName": "acct", "AccountKey": KEY}


def test_connection_string_without_blob_endpoint_builds_endpoint():
    store = get_store(
        "c1",
        "azure",
        azure_connection_string=f"DefaultEndpointsProtocol=https;AccountName=acct;AccountKey={KEY};EndpointSuffix=core.chinacloudapi.cn",
    )
    assert store.config["endpoint"] == "https://acct.blob.core.chinacloudapi.cn"
    assert store.config["account_name"] == "acct"


def test_connection_string_blob_endpoint_wins():
    store = get_store(
        "c2",
        "azure",
        azure_connection_string=f"AccountName=dev;AccountKey={KEY};BlobEndpoint=http://127.0.0.1:10000/dev;",
    )
    assert store.config["endpoint"] == "http://127.0.0.1:10000/dev"


def test_account_url_gives_account_name_from_host():
    store = get_store("c3", "azure", azure_account_url="https://acct.blob.core.windows.net")
    assert store.config["account_name"] == "acct"
    assert store.config["endpoint"] == "https://acct.blob.core.windows.net"


def test_azure_without_connection_string_or_account_url_fails():
    with pytest.raises(ValueError, match="AZURE_STORAGE_CONNECTION_STRING"):
        get_store("c4", "azure")


def test_s3_store_uses_settings_and_default_region():
    store = get_store(
        "bucket",
        "s3",
        s3_endpoint_url="http://127.0.0.1:9000",
        s3_access_key_id="key",
        s3_secret_access_key="secret",
    )
    assert store.config["bucket"] == "bucket"
    assert store.config["endpoint"] == "http://127.0.0.1:9000"
    assert store.config["region"] == "us-east-1"
