import hashlib
import io
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import boto3
import filetype
from botocore.config import Config as BotoConfig
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import sign_storage_key


@dataclass(frozen=True)
class StoredFile:
    storage_key: str
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256_hash: str


def validate_and_sanitize_image(raw_bytes: bytes, original_filename: str, max_bytes: int) -> tuple[bytes, str, str]:
    """Validate magic bytes, MIME type, size, decode via Pillow, fix orientation, and strip EXIF."""
    settings = get_settings()
    if not raw_bytes:
        raise AppError("Uploaded file is empty", status_code=400, code="empty_file")
    if len(raw_bytes) > max_bytes:
        raise AppError(
            f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB",
            status_code=413,
            code="file_too_large",
        )

    kind = filetype.guess(raw_bytes)
    if kind is None or kind.mime.lower() not in settings.allowed_mime_types_set:
        raise AppError(
            "Unsupported or invalid image format. Allowed formats: JPEG, PNG, WebP.",
            status_code=400,
            code="invalid_image_type",
        )

    mime_type = kind.mime.lower()
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[mime_type]

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            # Re-encode cleanly to strip EXIF (including GPS coordinates) and neutralize polyglots
            out = io.BytesIO()
            if mime_type == "image/jpeg":
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                img.save(out, format="JPEG", quality=92, optimize=True)
            elif mime_type == "image/png":
                if img.mode not in ("RGB", "RGBA", "L"):
                    img = img.convert("RGBA")
                img.save(out, format="PNG", optimize=True)
            else:
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGBA")
                img.save(out, format="WEBP", quality=90)
            sanitized = out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError(f"Corrupted or unreadable image file: {original_filename}", status_code=400) from exc

    return sanitized, mime_type, ext


class StorageAdapter(ABC):
    @abstractmethod
    def put_bytes(self, storage_key: str, data: bytes, mime_type: str) -> None:
        ...

    @abstractmethod
    def get_bytes(self, storage_key: str) -> bytes:
        ...

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        ...

    @abstractmethod
    def generate_url(self, storage_key: str, expires_in_seconds: int | None = None) -> str:
        ...


class LocalStorageAdapter(StorageAdapter):
    """Filesystem storage adapter for local development with path traversal protection."""

    def __init__(self, root_path: str, api_prefix: str) -> None:
        self.root = Path(root_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.api_prefix = api_prefix.rstrip("/")

    def _safe_path(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/").replace("\\", "/")
        if ".." in Path(clean_key).parts:
            raise AppError("Invalid storage key path", status_code=400, code="invalid_storage_key")
        target = (self.root / clean_key).resolve()
        if self.root not in target.parents and target != self.root:
            raise AppError("Path traversal attempt detected", status_code=400, code="path_traversal")
        return target

    def put_bytes(self, storage_key: str, data: bytes, mime_type: str) -> None:
        path = self._safe_path(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get_bytes(self, storage_key: str) -> bytes:
        path = self._safe_path(storage_key)
        if not path.is_file():
            raise AppError("Stored media file not found", status_code=404, code="file_not_found")
        return path.read_bytes()

    def delete(self, storage_key: str) -> None:
        path = self._safe_path(storage_key)
        if path.is_file():
            path.unlink()

    def generate_url(self, storage_key: str, expires_in_seconds: int | None = None) -> str:
        settings = get_settings()
        ttl = expires_in_seconds or settings.STORAGE_SIGNED_URL_EXPIRE_SECONDS
        exp, sig = sign_storage_key(storage_key, ttl)
        return f"{self.api_prefix}/media/signed?key={storage_key}&exp={exp}&sig={sig}"


class S3StorageAdapter(StorageAdapter):
    """S3-compatible object storage adapter (AWS S3, MinIO, R2)."""

    def __init__(self) -> None:
        settings = get_settings()
        self.bucket = settings.STORAGE_BUCKET
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.STORAGE_ENDPOINT or None,
            region_name=settings.STORAGE_REGION,
            aws_access_key_id=settings.STORAGE_ACCESS_KEY,
            aws_secret_access_key=settings.STORAGE_SECRET_KEY,
            config=BotoConfig(signature_version="s3v4"),
        )

    def put_bytes(self, storage_key: str, data: bytes, mime_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=storage_key,
            Body=data,
            ContentType=mime_type,
        )

    def get_bytes(self, storage_key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket, Key=storage_key)
        return resp["Body"].read()

    def delete(self, storage_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=storage_key)

    def generate_url(self, storage_key: str, expires_in_seconds: int | None = None) -> str:
        settings = get_settings()
        ttl = expires_in_seconds or settings.STORAGE_SIGNED_URL_EXPIRE_SECONDS
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": storage_key},
            ExpiresIn=ttl,
        )


class StorageService:
    def __init__(self, adapter: StorageAdapter) -> None:
        self.adapter = adapter

    def save_report_image(
        self,
        *,
        organization_id: uuid.UUID,
        report_id: uuid.UUID,
        raw_bytes: bytes,
        original_filename: str,
    ) -> StoredFile:
        settings = get_settings()
        sanitized, mime_type, ext = validate_and_sanitize_image(
            raw_bytes, original_filename, settings.MAX_IMAGE_SIZE_BYTES
        )
        safe_filename = Path(original_filename).name[:180] or f"upload.{ext}"
        storage_key = f"org/{organization_id}/reports/{report_id}/{uuid.uuid4().hex}.{ext}"
        sha256_hash = hashlib.sha256(sanitized).hexdigest()
        self.adapter.put_bytes(storage_key, sanitized, mime_type)
        return StoredFile(
            storage_key=storage_key,
            original_filename=safe_filename,
            mime_type=mime_type,
            size_bytes=len(sanitized),
            sha256_hash=sha256_hash,
        )

    def save_claim_evidence(
        self,
        *,
        organization_id: uuid.UUID,
        claim_id: uuid.UUID,
        raw_bytes: bytes,
        original_filename: str,
    ) -> StoredFile:
        settings = get_settings()
        sanitized, mime_type, ext = validate_and_sanitize_image(
            raw_bytes, original_filename, settings.MAX_IMAGE_SIZE_BYTES
        )
        safe_filename = Path(original_filename).name[:180] or f"evidence.{ext}"
        storage_key = f"org/{organization_id}/claims/{claim_id}/private/{uuid.uuid4().hex}.{ext}"
        sha256_hash = hashlib.sha256(sanitized).hexdigest()
        self.adapter.put_bytes(storage_key, sanitized, mime_type)
        return StoredFile(
            storage_key=storage_key,
            original_filename=safe_filename,
            mime_type=mime_type,
            size_bytes=len(sanitized),
            sha256_hash=sha256_hash,
        )

    def read_bytes(self, storage_key: str) -> bytes:
        return self.adapter.get_bytes(storage_key)

    def get_signed_url(self, storage_key: str, expires_in_seconds: int | None = None) -> str:
        return self.adapter.generate_url(storage_key, expires_in_seconds)


def get_storage_service() -> StorageService:
    settings = get_settings()
    if settings.STORAGE_PROVIDER == "s3":
        return StorageService(S3StorageAdapter())
    return StorageService(LocalStorageAdapter(settings.LOCAL_STORAGE_PATH, settings.API_V1_PREFIX))
