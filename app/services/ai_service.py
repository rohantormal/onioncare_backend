"""Unified AI inference coordinator across Gemini Vision and local CNN models."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Any

import cv2
import numpy as np
from PIL import Image

from app.config import get_settings
from app.ml_models.onion_disease_model.predictor import predict_with_local_model
from app.services.gemini_vision_service import analyze_onion_leaf_with_gemini

UNCERTAIN_DISCLAIMER = (
    "This AI result has low confidence or unclear leaf visibility. "
    "Retake a clear, well-lit close-up photo of the onion leaf or consult an agricultural expert before spraying."
)
ADVISORY_DISCLAIMER = (
    "AI prediction is for decision support only. Always inspect the crop in the field "
    "and follow verified agricultural label guidelines before applying sprays."
)


@dataclass(frozen=True, slots=True)
class AIInferenceResult:
    """Normalized AI analysis result persisted into ScanResult and returned to clients."""

    predicted_class: str | None
    confidence_score: float
    prediction_status: str
    is_model_prediction: bool
    model_version: str
    is_uncertain: bool
    raw_prediction: dict[str, Any]
    details: dict[str, Any]
    disclaimer: str


def _inspect_quality(image_bytes: bytes) -> tuple[bool, bool, float]:
    """Return `(is_blank, is_blurry, blur_score)` for RGB image bytes."""
    settings = get_settings()
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        arr = np.asarray(rgb)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    pixel_std = float(gray.std())
    is_blank = pixel_std < 3.0
    is_blurry = blur_score < settings.BLUR_VARIANCE_THRESHOLD
    return is_blank, is_blurry, round(blur_score, 2)


def analyze_leaf_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> AIInferenceResult:
    """
    Validate image visual quality, run configured AI provider, and apply confidence thresholding.

    Never fabricates random or mock predictions.
    """
    settings = get_settings()
    is_blank, is_blurry, blur_score = _inspect_quality(image_bytes)

    if is_blank:
        return AIInferenceResult(
            predicted_class=None,
            confidence_score=0.0,
            prediction_status="invalid_image",
            is_model_prediction=False,
            model_version="quality-gate",
            is_uncertain=True,
            raw_prediction={
                "reason": "Blank or completely uniform image detected",
                "blur_score": blur_score,
            },
            details={
                "quality_warning": "Image appears blank or uniform. Upload a clear onion leaf photo.",
                "blur_score": blur_score,
                "is_blurry": is_blurry,
            },
            disclaimer=UNCERTAIN_DISCLAIMER,
        )

    if settings.AI_PROVIDER == "local_model":
        local_out = predict_with_local_model(image_bytes=image_bytes, checkpoint_path=settings.MODEL_PATH)
        is_uncertain = local_out.confidence_score < settings.AI_CONFIDENCE_THRESHOLD
        status = "low_confidence" if is_uncertain else "completed"
        details: dict[str, Any] = {
            "provider": "local_model",
            "probabilities": local_out.probabilities,
            "blur_score": blur_score,
            "is_blurry": is_blurry,
        }
        return AIInferenceResult(
            predicted_class=local_out.predicted_class,
            confidence_score=local_out.confidence_score,
            prediction_status=status,
            is_model_prediction=True,
            model_version=f"local-mobilenetv2-{settings.MODEL_VERSION}",
            is_uncertain=is_uncertain,
            raw_prediction={
                "provider": "local_model",
                "predicted_class": local_out.predicted_class,
                "confidence_score": local_out.confidence_score,
                "probabilities": local_out.probabilities,
            },
            details=details,
            disclaimer=UNCERTAIN_DISCLAIMER if is_uncertain else ADVISORY_DISCLAIMER,
        )

    gemini_out = analyze_onion_leaf_with_gemini(image_bytes=image_bytes, mime_type=mime_type)
    model_version = f"gemini:{gemini_out.model_used}"

    if not gemini_out.is_onion_leaf or gemini_out.predicted_class == "Unknown":
        return AIInferenceResult(
            predicted_class=None,
            confidence_score=min(gemini_out.confidence_score, 0.49),
            prediction_status="no_leaf_detected",
            is_model_prediction=True,
            model_version=model_version,
            is_uncertain=True,
            raw_prediction={
                "provider": "gemini",
                "model_used": gemini_out.model_used,
                "is_onion_leaf": gemini_out.is_onion_leaf,
                "predicted_class": gemini_out.predicted_class,
                "confidence_score": gemini_out.confidence_score,
                "observed_symptoms": gemini_out.observed_symptoms,
                "reasoning": gemini_out.reasoning,
            },
            details={
                "provider": "gemini",
                "model_used": gemini_out.model_used,
                "observed_symptoms": gemini_out.observed_symptoms,
                "reasoning": gemini_out.reasoning,
                "blur_score": blur_score,
                "is_blurry": is_blurry,
            },
            disclaimer=UNCERTAIN_DISCLAIMER,
        )

    is_uncertain = gemini_out.confidence_score < settings.AI_CONFIDENCE_THRESHOLD
    prediction_status = "low_confidence" if is_uncertain else "completed"
    return AIInferenceResult(
        predicted_class=gemini_out.predicted_class,
        confidence_score=gemini_out.confidence_score,
        prediction_status=prediction_status,
        is_model_prediction=True,
        model_version=model_version,
        is_uncertain=is_uncertain,
        raw_prediction={
            "provider": "gemini",
            "model_used": gemini_out.model_used,
            "is_onion_leaf": True,
            "predicted_class": gemini_out.predicted_class,
            "confidence_score": gemini_out.confidence_score,
            "observed_symptoms": gemini_out.observed_symptoms,
            "reasoning": gemini_out.reasoning,
        },
        details={
            "provider": "gemini",
            "model_used": gemini_out.model_used,
            "observed_symptoms": gemini_out.observed_symptoms,
            "reasoning": gemini_out.reasoning,
            "blur_score": blur_score,
            "is_blurry": is_blurry,
        },
        disclaimer=UNCERTAIN_DISCLAIMER if is_uncertain else ADVISORY_DISCLAIMER,
    )
