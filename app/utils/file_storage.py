"""Secure file storage abstraction supporting local disk, S3, and Cloudinary."""

from dataclasses import dataclass
from pathlib import Path
import uuid

from app.config import get_settings
from app.utils.exceptions import BadRequestError, NotFoundError


settings = get_settings()


@dataclass(frozen=True)
class StoredFileResult:
    """Returned storage coordinates without exposing raw filesystem root."""

    relative_path: str
    public_url: str


def save_scan_image(
    user_id: uuid.UUID,
    scan_id: uuid.UUID,
    file_bytes: bytes,
    extension: str,
) -> StoredFileResult:
    """
    Save validated scan image bytes using a server-generated UUID path.

    Never uses client-supplied filenames and prevents directory traversal.
    """
    safe_ext = extension.lower().lstrip(".")
    if safe_ext not in settings.allowed_image_extensions_set:
        safe_ext = "jpg"

    relative_key = f"scans/{user_id}/{scan_id}.{safe_ext}"

    if settings.STORAGE_BACKEND == "local":
        upload_root = settings.upload_dir_path.resolve()
        target_path = (upload_root / relative_key).resolve()
        if not target_path.is_relative_to(upload_root):
            raise BadRequestError(
                message="Invalid storage destination.",
                error_code="INVALID_STORAGE_PATH",
            )
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(file_bytes)
        return StoredFileResult(
            relative_path=f"{settings.UPLOAD_DIR}/{relative_key}",
            public_url=f"{settings.API_V1_PREFIX}/scans/{scan_id}/image",
        )

    if settings.STORAGE_BACKEND == "s3":
        import boto3

        s3 = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )
        s3.put_object(
            Bucket=settings.AWS_S3_BUCKET_NAME,
            Key=relative_key,
            Body=file_bytes,
            ContentType=f"image/{'jpeg' if safe_ext == 'jpg' else safe_ext}",
        )
        return StoredFileResult(
            relative_path=relative_key,
            public_url=f"{settings.API_V1_PREFIX}/scans/{scan_id}/image",
        )

    import cloudinary
    import cloudinary.uploader

    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
        secure=True,
    )
    upload_res = cloudinary.uploader.upload(
        file_bytes,
        public_id=f"onioncare/{relative_key}",
        resource_type="image",
    )
    return StoredFileResult(
        relative_path=upload_res["public_id"],
        public_url=upload_res["secure_url"],
    )


def resolve_local_scan_image_path(stored_path: str) -> Path:
    """Resolve and verify a stored scan image path strictly inside `upload_dir_path`."""
    upload_root = settings.upload_dir_path.resolve()
    candidate = Path(stored_path)
    if not candidate.is_absolute():
        # Handle both 'uploads/scans/...' and 'scans/...'
        if stored_path.startswith(f"{settings.UPLOAD_DIR}/") or stored_path.startswith(
            f"{settings.UPLOAD_DIR}\\"
        ):
            candidate = (upload_root.parent / candidate).resolve()
        else:
            candidate = (upload_root / candidate).resolve()
    else:
        candidate = candidate.resolve()

    if not candidate.is_relative_to(upload_root) or not candidate.is_file():
        raise NotFoundError(
            message="Scan image file not found",
            error_code="RESOURCE_NOT_FOUND",
        )
    return candidate


def delete_local_scan_image_if_exists(stored_path: str) -> None:
    """Safely remove a local scan image inside `upload_dir_path` if it exists."""
    try:
        path = resolve_local_scan_image_path(stored_path)
        path.unlink(missing_ok=True)
    except NotFoundError:
        return
