"""Cached loader for the local PyTorch onion leaf disease checkpoint."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.ml_models.onion_disease_model.model_architecture import create_onion_disease_model
from app.ml_models.onion_disease_model.preprocessing import load_class_labels
from app.utils.exceptions import AppException


@dataclass(slots=True)
class LoadedLocalModel:
    """In-memory handle holding the loaded PyTorch model and ordered class names."""

    model: Any
    classes: list[str]
    checkpoint_path: Path


@lru_cache(maxsize=2)
def load_local_model(checkpoint_path: Path | str) -> LoadedLocalModel:
    """Load a trained local PyTorch checkpoint or raise an explicit AppException."""
    path = Path(checkpoint_path)
    if not path.exists() or not path.is_file():
        raise AppException(
            message=(
                f"Local onion leaf disease model weights were not found at '{path}'. "
                "Either configure AI_PROVIDER=gemini with GEMINI_API_KEY or train a verified local model first."
            ),
            error_code="MODEL_NOT_AVAILABLE",
            status_code=503,
        )

    try:
        import torch
    except ImportError as exc:
        raise AppException(
            message="PyTorch is not installed in this environment for AI_PROVIDER=local_model.",
            error_code="MODEL_NOT_AVAILABLE",
            status_code=503,
        ) from exc

    try:
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        classes = checkpoint.get("classes") or load_class_labels()
        model = create_onion_disease_model(num_classes=len(classes), pretrained=False)
        model.load_state_dict(checkpoint["state_dict"])
        model.eval()
        return LoadedLocalModel(model=model, classes=list(classes), checkpoint_path=path)
    except AppException:
        raise
    except Exception as exc:
        raise AppException(
            message=f"Failed to load local disease model checkpoint: {exc}",
            error_code="MODEL_LOADING_FAILED",
            status_code=503,
        ) from exc
