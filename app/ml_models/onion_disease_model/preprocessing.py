"""Image preprocessing, hashing, and quality checks for onion leaf ML pipelines."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from typing import Final

import numpy as np
from PIL import Image, ImageOps

IMAGENET_MEAN: Final[tuple[float, float, float]] = (0.485, 0.456, 0.406)
IMAGENET_STD: Final[tuple[float, float, float]] = (0.229, 0.224, 0.225)
DEFAULT_INPUT_SIZE: Final[tuple[int, int]] = (224, 224)


def compute_sha256_bytes(data: bytes) -> str:
    """Return lowercase SHA-256 hex digest for exact duplicate detection."""
    return hashlib.sha256(data).hexdigest()


def preprocess_image_bytes(
    image_bytes: bytes,
    target_size: tuple[int, int] = DEFAULT_INPUT_SIZE,
) -> np.ndarray:
    """Decode bytes, apply EXIF orientation, resize, and normalize to CHW float32 array."""
    with Image.open(BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        resized = oriented.resize(target_size, Image.Resampling.BILINEAR)
        arr = np.asarray(resized, dtype=np.float32) / 255.0

    mean = np.array(IMAGENET_MEAN, dtype=np.float32)
    std = np.array(IMAGENET_STD, dtype=np.float32)
    normalized = (arr - mean) / std
    return np.transpose(normalized, (2, 0, 1))


def load_class_labels(labels_path: Path | None = None) -> list[str]:
    """Load ordered disease class labels from ``class_labels.json``."""
    import json

    path = labels_path or (Path(__file__).resolve().parent / "class_labels.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    classes = payload.get("classes") or []
    if not isinstance(classes, list) or not all(isinstance(c, str) for c in classes):
        raise ValueError("Invalid class_labels.json format: 'classes' must be a list of strings.")
    return classes
