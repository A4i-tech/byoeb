import mimetypes
import os
from pathlib import Path
from typing import Any, List, Optional

import obstore
from obstore.exceptions import AlreadyExistsError
from obstore.store import ObjectStore

from byoeb_core.media_storage.base import BaseMediaStorage
from byoeb_core.models.media_storage.file_data import FileData, FileMetadata


class StatusCodes:
    CREATED = 201
    CONFLICT = 409


def _metadata(meta) -> FileMetadata:
    return FileMetadata(
        file_name=meta["path"],
        file_type=os.path.splitext(meta["path"])[1],
        creation_time=meta["last_modified"].strftime("%Y-%m-%d %H:%M:%S"),
    )


class AsyncObjectStorage(BaseMediaStorage):
    def __init__(self, store: ObjectStore):
        self.__store = store

    async def aget_file_properties(self, file_name: str) -> Optional[FileMetadata]:
        try:
            return _metadata(await obstore.head_async(self.__store, file_name))
        except FileNotFoundError:
            return None

    async def aget_all_files_properties(self) -> List[FileMetadata]:
        files = []
        async for batch in obstore.list(self.__store):
            files.extend(_metadata(meta) for meta in batch)
        return files

    async def aupload_file(self, file_name: str, file_path: str) -> Any:
        conflict = StatusCodes.CONFLICT, f"File {file_name} already exists."
        if await self.aget_file_properties(file_name) is not None:
            return conflict
        content_type = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
        try:
            await obstore.put_async(
                self.__store,
                file_name,
                Path(file_path),
                attributes={"Content-Type": content_type},
                mode="create",
            )
        except AlreadyExistsError:
            return conflict
        return StatusCodes.CREATED, None

    async def adownload_file(self, file_name: str) -> Optional[FileData]:
        try:
            result = await obstore.get_async(self.__store, file_name)
        except FileNotFoundError:
            return None
        data = bytes(await result.bytes_async())
        return FileData(data=data, metadata=_metadata(result.meta))

    async def adelete_file(self, file_name: str) -> Any:
        await obstore.delete_async(self.__store, file_name)

    async def _close(self) -> None:
        pass
