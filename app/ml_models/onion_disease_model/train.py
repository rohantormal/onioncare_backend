"""Training CLI script for the local Onion Leaf Disease classifier.

Requires a real, license-verified image dataset arranged under:
    datasets/raw/<Class Name>/*.jpg|png|webp
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np

from app.ml_models.onion_disease_model.dataset_loader import build_dataloaders
from app.ml_models.onion_disease_model.model_architecture import create_onion_disease_model
from app.ml_models.onion_disease_model.preprocessing import load_class_labels


def set_reproducible_seed(seed: int) -> None:
    """Fix Python, NumPy, and PyTorch seeds for reproducible training."""
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def train_model(
    dataset_dir: Path,
    output_path: Path,
    epochs: int = 15,
    batch_size: int = 16,
    learning_rate: float = 1e-4,
    seed: int = 42,
) -> dict[str, object]:
    """Train MobileNetV2 on a verified local onion leaf dataset and save the best checkpoint."""
    import torch
    import torch.nn as nn

    set_reproducible_seed(seed)
    classes = load_class_labels()
    train_loader, val_loader, audit = build_dataloaders(
        raw_dir=dataset_dir,
        batch_size=batch_size,
        seed=seed,
    )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = create_onion_disease_model(num_classes=len(classes), pretrained=True).to(device)

    counts = np.array([max(1, audit.class_counts[c]) for c in classes], dtype=np.float32)
    class_weights = torch.tensor(counts.sum() / (len(classes) * counts), device=device)

    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)

    best_val_acc = 0.0
    history: list[dict[str, float]] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, epochs + 1):
        model.train()
        train_loss = 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            logits = model(images)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            train_loss += float(loss.item()) * images.size(0)

        model.eval()
        val_correct = 0
        val_total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                preds = model(images).argmax(dim=1)
                val_correct += int((preds == labels).sum().item())
                val_total += int(labels.size(0))

        val_acc = val_correct / max(1, val_total)
        avg_loss = train_loss / max(1, len(train_loader.dataset))
        history.append({"epoch": float(epoch), "train_loss": avg_loss, "val_accuracy": val_acc})

        if val_acc >= best_val_acc:
            best_val_acc = val_acc
            torch.save(
                {
                    "state_dict": model.state_dict(),
                    "classes": classes,
                    "val_accuracy": best_val_acc,
                    "seed": seed,
                },
                output_path,
            )

    summary = {
        "best_val_accuracy": best_val_acc,
        "class_counts": audit.class_counts,
        "duplicates_skipped": len(audit.duplicate_files),
        "corrupted_skipped": len(audit.corrupted_files),
        "history": history,
        "checkpoint": str(output_path),
    }
    (output_path.parent / "training_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train OnionCare AI local disease classifier.")
    parser.add_argument("--dataset-dir", type=Path, default=Path("datasets/raw"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("app/ml_models/onion_disease_model/saved_model/onion_disease_model.pt"),
    )
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = train_model(args.dataset_dir, args.output, epochs=args.epochs, batch_size=args.batch_size, seed=args.seed)
    print(json.dumps(result, indent=2))
