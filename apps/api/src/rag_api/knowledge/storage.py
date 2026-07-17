import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

SUPPORTED_MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".md": "text/markdown",
    ".txt": "text/plain",
}
READ_SIZE = 64 * 1024


class UnsupportedFileError(ValueError):
    pass


class FileTooLargeError(ValueError):
    pass


@dataclass(frozen=True)
class StoredUpload:
    path: Path
    original_name: str
    media_type: str
    size_bytes: int
    content_hash: str


class LocalFileStorage:
    def __init__(self, root: str | Path, max_upload_mb: int) -> None:
        self.root = Path(root)
        self.max_bytes = max_upload_mb * 1024 * 1024

    async def save(
        self, upload: UploadFile, owner_id: UUID, document_id: UUID
    ) -> Path:
        return (await self.save_with_metadata(upload, owner_id, document_id)).path

    async def save_with_metadata(
        self, upload: UploadFile, owner_id: UUID, document_id: UUID
    ) -> StoredUpload:
        original_name = Path(upload.filename or "").name
        extension = Path(original_name).suffix.lower()
        expected_media_type = SUPPORTED_MEDIA_TYPES.get(extension)
        if (
            not original_name
            or expected_media_type is None
            or upload.content_type != expected_media_type
        ):
            raise UnsupportedFileError

        directory = self.root / str(owner_id) / str(document_id)
        directory.mkdir(parents=True, exist_ok=False)
        final_path = directory / f"source{extension}"
        partial_path = directory / f"source{extension}.part"
        digest = hashlib.sha256()
        size = 0
        try:
            with partial_path.open("xb") as destination:
                while chunk := await upload.read(READ_SIZE):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise FileTooLargeError
                    digest.update(chunk)
                    destination.write(chunk)
            os.replace(partial_path, final_path)
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise
        finally:
            await upload.close()

        return StoredUpload(
            path=final_path,
            original_name=original_name,
            media_type=expected_media_type,
            size_bytes=size,
            content_hash=digest.hexdigest(),
        )

    def delete(self, path: str | Path) -> None:
        stored_path = Path(path)
        stored_path.unlink(missing_ok=True)
        shutil.rmtree(stored_path.parent, ignore_errors=True)
