"""Secure image content, format, dimension, corruption, and blur validation."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_settings
from app.utils.exceptions import AppException, BadRequestError


settings = get_settings()

# Protect against Pillow decompression bombs while allowing valid high-res photos
Image.MAX_IMAGE_PIXELS = 64_000_000

ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}


@dataclass(frozen=True)
class ValidatedImageInfo:
    """Metadata and quality metrics extracted from a validated uploaded image."""

    image_format: str
    extension: str
    width: int
    height: int
    size_bytes: int
    blur_score: float
    is_blurry: bool
    is_blank: bool
    sanitized_jpeg_bytes: bytes


def validate_uploaded_image(
    raw_bytes: bytes,
    filename: str | None,
    content_type: str | None = None,
) -> ValidatedImageInfo:
    """
    Validate an uploaded image's extension, MIME type, size, binary integrity,
    dimensions, and visual sharpness without trusting client-supplied filenames.
    """
    if not raw_bytes:
        raise BadRequestError(
            message="Uploaded image file is empty.",
            error_code="INVALID_IMAGE",
        )

    if len(raw_bytes) > settings.max_upload_size_bytes:
        raise AppException(
            message=f"Image exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            error_code="IMAGE_TOO_LARGE",
            status_code=413,
        )

    ext = Path(filename or "").suffix.lower().lstrip(".")
    if ext not in settings.allowed_image_extensions_set:
        raise AppException(
            message="Unsupported image file extension. Allowed: jpg, jpeg, png, webp.",
            error_code="INVALID_IMAGE",
            status_code=415,
        )

    if content_type and content_type.lower().split(";")[0].strip() not in ALLOWED_MIME_TYPES:
        # Allow application/octet-stream only if binary content verifies below; reject explicit non-image types
        normalized_mime = content_type.lower().split(";")[0].strip()
        if normalized_mime != "application/octet-stream":
            raise AppException(
                message="Unsupported image MIME type.",
                error_code="INVALID_IMAGE",
                status_code=415,
            )

    # Pass 1: Structural verification
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            detected_format = (img.format or "").upper()
            img.verify()
    except Image.DecompressionBombError as exc:
        raise BadRequestError(
            message="Image dimensions exceed safe pixel limits.",
            error_code="INVALID_IMAGE",
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise BadRequestError(
            message="Uploaded file is corrupted or not a valid image.",
            error_code="CORRUPTED_IMAGE",
        ) from exc

    if detected_format not in ALLOWED_PIL_FORMATS:
        raise AppException(
            message="Uploaded image content does not match supported formats (JPEG, PNG, WEBP).",
            error_code="INVALID_IMAGE",
            status_code=415,
        )

    # Pass 2: Full pixel decode, EXIF transpose, and re-encode sanitized JPEG bytes
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)
            width, height = img.size
            if (
                width < settings.MIN_IMAGE_DIMENSION
                or height < settings.MIN_IMAGE_DIMENSION
            ):
                raise BadRequestError(
                    message=(
                        f"Image dimensions ({width}x{height}) are too small; "
                        f"minimum is {settings.MIN_IMAGE_DIMENSION}x{settings.MIN_IMAGE_DIMENSION}."
                    ),
                    error_code="INVALID_IMAGE",
                )
            if (
                width > settings.MAX_IMAGE_DIMENSION
                or height > settings.MAX_IMAGE_DIMENSION
            ):
                raise BadRequestError(
                    message=(
                        f"Image dimensions ({width}x{height}) exceed maximum "
                        f"{settings.MAX_IMAGE_DIMENSION}x{settings.MAX_IMAGE_DIMENSION}."
                    ),
                    error_code="INVALID_IMAGE",
                )

            rgb_img = img.convert("RGB")
            np_rgb = np.array(rgb_img)

            sanitized_buf = BytesIO()
            rgb_img.save(sanitized_buf, format="JPEG", quality=92)
            sanitized_bytes = sanitized_buf.getvalue()
    except AppException:
        raise
    except (OSError, ValueError) as exc:
        raise BadRequestError(
            message="Uploaded image data is truncated or corrupted.",
            error_code="CORRUPTED_IMAGE",
        ) from exc

    # Quality metrics: OpenCV Laplacian variance (blur) and pixel std-dev (blank check)
    gray = cv2.cvtColor(np_rgb, cv2.COLOR_RGB2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    pixel_std = float(np.std(gray))
    is_blurry = blur_score < settings.BLUR_VARIANCE_THRESHOLD
    is_blank = pixel_std < 3.0

    canonical_ext = "jpg" if detected_format == "JPEG" else detected_format.lower()
    return ValidatedImageInfo(
        image_format=detected_format,
        extension=canonical_ext,
        width=width,
        height=height,
        size_bytes=len(sanitized_bytes),
        blur_score=round(blur_score, 2),
        is_blurry=is_blurry,
        is_blank=is_blank,
        sanitized_jpeg_bytes=sanitized_bytes,
    )
