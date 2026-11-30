"""Local PyTorch inference runner for preprocessed onion leaf images."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.ml_models.onion_disease_model.model_loader import load_local_model
from app.ml_models.onion_disease_model.preprocessing import preprocess_image_bytes
from app.utils.exceptions import AppException


@dataclass(slots=True)
class LocalPredictionOutput:
    """Structured inference output from the local CNN classifier."""

    predicted_class: str
    confidence_score: float
    probabilities: dict[str, float]


def predict_with_local_model(
    image_bytes: bytes,
    checkpoint_path: Path | str,
) -> LocalPredictionOutput:
    """Run local CNN forward pass and return normalized softmax probabilities."""
    loaded = load_local_model(checkpoint_path)

    try:
        import torch

        tensor_input = torch.from_numpy(preprocess_image_bytes(image_bytes)).unsqueeze(0)
        with torch.no_grad():
            logits = loaded.model(tensor_input)
            probs = torch.softmax(logits, dim=1).squeeze(0).tolist()
    except Exception as exc:
        raise AppException(
            message=f"Local model inference failed: {exc}",
            error_code="MODEL_INFERENCE_FAILED",
            status_code=500,
        ) from exc

    if len(probs) != len(loaded.classes):
        raise AppException(
            message="Local model output dimensionality does not match configured class labels.",
            error_code="INVALID_MODEL_OUTPUT",
            status_code=502,
        )

    prob_map = {cls_name: round(float(prob), 4) for cls_name, prob in zip(loaded.classes, probs)}
    top_class = max(prob_map, key=lambda key: prob_map[key])
    return LocalPredictionOutput(
        predicted_class=top_class,
        confidence_score=prob_map[top_class],
        probabilities=prob_map,
    )
