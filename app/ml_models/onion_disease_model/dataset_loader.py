"""Verified dataset auditing, deduplication, and PyTorch DataLoader builder.

This module never fabricates synthetic datasets or placeholder images. Training
and evaluation require real, license-verified onion leaf images organized in:
    datasets/raw/<class_name>/<image_file>
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.ml_models.onion_disease_model.preprocessing import (
    DEFAULT_INPUT_SIZE,
    IMAGENET_MEAN,
    IMAGENET_STD,
    compute_sha256_bytes,
    load_class_labels,
)

logger = logging.getLogger(__name__)

VALID_DATASET_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass(slots=True)
class DatasetAuditReport:
    """Summary of verified images found in a raw onion leaf dataset."""

    root_dir: Path
    class_counts: dict[str, int]
    missing_classes: list[str]
    corrupted_files: list[Path]
    duplicate_files: list[Path]
    valid_samples: list[tuple[Path, int]]


def audit_and_index_dataset(
    raw_dir: Path,
    class_names: list[str] | None = None,
    min_samples_per_class: int = 20,
) -> DatasetAuditReport:
    """Scan ``raw_dir``, verify readability, remove duplicates, and flag insufficient classes."""
    classes = class_names or load_class_labels()
    if not raw_dir.exists() or not raw_dir.is_dir():
        raise FileNotFoundError(
            f"Dataset directory does not exist: {raw_dir}. "
            "Add verified onion leaf images before running training."
        )

    seen_hashes: set[str] = set()
    corrupted: list[Path] = []
    duplicates: list[Path] = []
    class_counts: dict[str, int] = {name: 0 for name in classes}
    valid_samples: list[tuple[Path, int]] = []

    for class_idx, class_name in enumerate(classes):
        class_dir = raw_dir / class_name
        if not class_dir.exists() or not class_dir.is_dir():
            continue

        for file_path in sorted(class_dir.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in VALID_DATASET_EXTENSIONS:
                continue

            raw_bytes = file_path.read_bytes()
            digest = compute_sha256_bytes(raw_bytes)
            if digest in seen_hashes:
                duplicates.append(file_path)
                continue

            try:
                with Image.open(file_path) as img:
                    img.verify()
                with Image.open(file_path) as img:
                    img.convert("RGB")
            except (UnidentifiedImageError, OSError, ValueError):
                corrupted.append(file_path)
                continue

            seen_hashes.add(digest)
            class_counts[class_name] += 1
            valid_samples.append((file_path, class_idx))

    insufficient = [name for name, count in class_counts.items() if count < min_samples_per_class]
    return DatasetAuditReport(
        root_dir=raw_dir,
        class_counts=class_counts,
        missing_classes=insufficient,
        corrupted_files=corrupted,
        duplicate_files=duplicates,
        valid_samples=valid_samples,
    )


def stratified_split(
    samples: list[tuple[Path, int]],
    val_ratio: float = 0.2,
    seed: int = 42,
) -> tuple[list[tuple[Path, int]], list[tuple[Path, int]]]:
    """Split samples per class with a fixed seed so no image crosses train/val splits."""
    rng = random.Random(seed)
    by_class: dict[int, list[tuple[Path, int]]] = {}
    for sample in samples:
        by_class.setdefault(sample[1], []).append(sample)

    train_items: list[tuple[Path, int]] = []
    val_items: list[tuple[Path, int]] = []
    for class_idx in sorted(by_class):
        group = list(by_class[class_idx])
        rng.shuffle(group)
        val_count = max(1, int(len(group) * val_ratio)) if len(group) > 1 else 0
        val_items.extend(group[:val_count])
        train_items.extend(group[val_count:])

    rng.shuffle(train_items)
    rng.shuffle(val_items)
    return train_items, val_items


def build_dataloaders(
    raw_dir: Path,
    batch_size: int = 16,
    val_ratio: float = 0.2,
    seed: int = 42,
    num_workers: int = 0,
):
    """Build PyTorch train and validation DataLoaders with train-only augmentation."""
    try:
        from torch.utils.data import DataLoader, Dataset
        from torchvision import transforms
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch and torchvision must be installed to build training DataLoaders."
        ) from exc

    class _OnionLeafDataset(Dataset):
        def __init__(self, items: list[tuple[Path, int]], transform) -> None:
            self.items = items
            self.transform = transform

        def __len__(self) -> int:
            return len(self.items)

        def __getitem__(self, index: int):
            path, label = self.items[index]
            with Image.open(path) as img:
                rgb = img.convert("RGB")
                return self.transform(rgb), label

    report = audit_and_index_dataset(raw_dir)
    if report.missing_classes:
        raise ValueError(
            "Cannot start training — classes below minimum verified image count: "
            f"{report.missing_classes}. Counts={report.class_counts}"
        )

    train_samples, val_samples = stratified_split(report.valid_samples, val_ratio=val_ratio, seed=seed)

    train_transform = transforms.Compose(
        [
            transforms.Resize(DEFAULT_INPUT_SIZE),
            transforms.RandomHorizontalFlip(p=0.5),
            transforms.RandomRotation(degrees=15),
            transforms.ColorJitter(brightness=0.15, contrast=0.15),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    val_transform = transforms.Compose(
        [
            transforms.Resize(DEFAULT_INPUT_SIZE),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )

    train_loader = DataLoader(
        _OnionLeafDataset(train_samples, train_transform),
        batch_size=batch_size,
        shuffle=True,
        num_workers=num_workers,
    )
    val_loader = DataLoader(
        _OnionLeafDataset(val_samples, val_transform),
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
    )
    return train_loader, val_loader, report
