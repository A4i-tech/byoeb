import os

import pytest
import pytest_asyncio

from byoeb_integrations.media_storage.object_store.async_object_storage import AsyncObjectStorage
from byoeb_integrations.media_storage.object_store.stores import get_store

CONTAINER = "storage-test"

BACKENDS = {
    "azure": lambda env: get_store(
        CONTAINER, "azure", azure_connection_string=env["STORAGE_TEST_AZURE_CONNECTION_STRING"]
    ),
    "s3": lambda env: get_store(
        CONTAINER,
        "s3",
        s3_endpoint_url=env["STORAGE_TEST_S3_ENDPOINT_URL"],
        s3_access_key_id=env["STORAGE_TEST_S3_ACCESS_KEY_ID"],
        s3_secret_access_key=env["STORAGE_TEST_S3_SECRET_ACCESS_KEY"],
    ),
}
ENV_NAMES = {
    "azure": ["STORAGE_TEST_AZURE_CONNECTION_STRING"],
    "s3": [
        "STORAGE_TEST_S3_ENDPOINT_URL",
        "STORAGE_TEST_S3_ACCESS_KEY_ID",
        "STORAGE_TEST_S3_SECRET_ACCESS_KEY",
    ],
}


@pytest.fixture(params=list(BACKENDS))
def storage(request):
    missing = [name for name in ENV_NAMES[request.param] if not os.environ.get(name)]
    if missing and os.environ.get("CI"):
        pytest.fail(f"CI is set and {', '.join(missing)} is not set")
    if missing:
        pytest.skip(f"{', '.join(missing)} not set")
    return AsyncObjectStorage(BACKENDS[request.param](os.environ))


@pytest.fixture
def source_file(tmp_path):
    path = tmp_path / "source.txt"
    path.write_bytes(b"hello world")
    return str(path)


@pytest_asyncio.fixture
async def name(storage):
    name = f"contract/{os.urandom(6).hex()}.txt"
    yield name
    if await storage.aget_file_properties(name) is not None:
        await storage.adelete_file(name)


@pytest.mark.asyncio
async def test_upload_then_properties_list_download_delete(storage, name, source_file):
    assert await storage.aupload_file(name, source_file) == (201, None)

    properties = await storage.aget_file_properties(name)
    assert properties.file_name == name
    assert properties.file_type == ".txt"
    assert len(properties.creation_time) == len("2026-01-01 00:00:00")

    assert name in [file.file_name for file in await storage.aget_all_files_properties()]

    downloaded = await storage.adownload_file(name)
    assert downloaded.data == b"hello world"
    assert downloaded.metadata.file_name == name

    await storage.adelete_file(name)
    assert await storage.aget_file_properties(name) is None


@pytest.mark.asyncio
async def test_upload_existing_name_returns_conflict_and_keeps_original(storage, name, source_file, tmp_path):
    await storage.aupload_file(name, source_file)
    other = tmp_path / "other.txt"
    other.write_bytes(b"replacement")

    status, message = await storage.aupload_file(name, str(other))

    assert status == 409
    assert name in message
    assert (await storage.adownload_file(name)).data == b"hello world"


@pytest.mark.asyncio
async def test_missing_file_returns_none(storage, name):
    assert await storage.aget_file_properties(name) is None
    assert await storage.adownload_file(name) is None
