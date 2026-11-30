"""Validation evaluation utilities for trained local checkpoints."""

from __future__ import annotations

from pathlib import Path

from app.ml_models.onion_disease_model.dataset_loader import build_dataloaders
from app.ml_models.onion_disease_model.model_loader import load_local_model


def evaluate_checkpoint(checkpoint_path: Path, dataset_dir: Path, batch_size: int = 16) -> dict[str, object]:
    """Evaluate a saved PyTorch checkpoint on the stratified validation split."""
    import torch

    loaded = load_local_model(checkpoint_path)
    _, val_loader, audit = build_dataloaders(raw_dir=dataset_dir, batch_size=batch_size)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = loaded.model.to(device)
    model.eval()

    num_classes = len(loaded.classes)
    confusion = [[0 for _ in range(num_classes)] for _ in range(num_classes)]
    correct = 0
    total = 0

    with torch.no_grad():
        for images, labels in val_loader:
            images, labels = images.to(device), labels.to(device)
            preds = model(images).argmax(dim=1)
            for actual, pred in zip(labels.tolist(), preds.tolist()):
                confusion[actual][pred] += 1
                if actual == pred:
                    correct += 1
                total += 1

    return {
        "validation_accuracy": round(correct / max(1, total), 4),
        "total_val_samples": total,
        "classes": loaded.classes,
        "class_counts": audit.class_counts,
        "confusion_matrix": confusion,
    }
