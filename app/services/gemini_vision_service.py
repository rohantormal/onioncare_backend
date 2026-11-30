"""Google Gemini Vision service for onion leaf disease classification."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Literal

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from app.config import get_settings
from app.utils.exceptions import AppException

logger = logging.getLogger(__name__)

ONION_DISEASE_CLASSES = (
    "Healthy",
    "Purple Blotch",
    "Downy Mildew",
    "Stemphylium Blight",
    "Botrytis Blight",
)

ONION_LEAF_SYSTEM_PROMPT = (
    "You are an expert agricultural plant pathologist specializing strictly in Allium cepa (onion) "
    "foliar diseases.\n"
    "Analyze the provided image carefully:\n"
    "1. First decide whether the image clearly shows an onion leaf/plant leaf suitable for inspection. "
    "If the image is NOT a plant/onion leaf (for example: random object, person, blank wall, blurry unrecognizable smear), "
    "set is_onion_leaf=false and predicted_class='Unknown' with confidence_score <= 0.3.\n"
    "2. If it IS an onion leaf, classify it into EXACTLY ONE of:\n"
    "   - Healthy: vibrant green tubular leaves without necrotic spots, mildew growth, or lesions.\n"
    "   - Purple Blotch (Alternaria porri): sunken elliptical lesions with whitish/pale margins and purplish-brown centers or concentric zones.\n"
    "   - Downy Mildew (Peronospora destructor): pale-green/yellowish elongated patches that may develop grayish-violet downy fungal growth.\n"
    "   - Stemphylium Blight (Stemphylium vesicarium): small yellow-to-orange flecks expanding into elongated spindle-shaped dark brown/black blight lesions, often starting at leaf tips.\n"
    "   - Botrytis Blight (Botrytis squamosa): small circular whitish/silvery leaf flecks surrounded by greenish-white halos leading to leaf tip dieback.\n"
    "3. Be conservative with confidence_score (0.0 to 1.0). If symptoms are ambiguous or lighting/focus is poor, "
    "lower confidence_score below 0.60 and explain uncertainty in reasoning.\n"
    "Do not invent chemical dosages or treatments."
)


class GeminiLeafDiagnosisSchema(BaseModel):
    """Strict structured JSON schema enforced on Gemini Vision output."""

    is_onion_leaf: bool
    predicted_class: Literal[
        "Healthy",
        "Purple Blotch",
        "Downy Mildew",
        "Stemphylium Blight",
        "Botrytis Blight",
        "Unknown",
    ]
    confidence_score: float = Field(ge=0.0, le=1.0)
    observed_symptoms: str
    reasoning: str


@dataclass(frozen=True, slots=True)
class GeminiVisionResult:
    """Validated prediction returned by Gemini Vision."""

    is_onion_leaf: bool
    predicted_class: str
    confidence_score: float
    observed_symptoms: str
    reasoning: str
    model_used: str


def _deduplicate_models(primary: str, fallbacks: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for name in [primary, *fallbacks]:
        cleaned = (name or "").strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return ordered


def analyze_onion_leaf_with_gemini(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
) -> GeminiVisionResult:
    """
    Send validated onion leaf image bytes to Gemini Vision and parse strict JSON output.

    Falls back across configured Gemini flash models only on transient capacity/rate errors (503/429).
    Never logs or returns API credentials.
    """
    settings = get_settings()
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise AppException(
            message="Gemini API key is not configured for AI leaf analysis.",
            error_code="MODEL_NOT_AVAILABLE",
            status_code=503,
        )

    client = genai.Client(api_key=api_key)
    candidate_models = _deduplicate_models(
        settings.GEMINI_MODEL,
        settings.GEMINI_FALLBACK_MODELS,
    )
    if not candidate_models:
        raise AppException(
            message="No Gemini model is configured.",
            error_code="MODEL_NOT_AVAILABLE",
            status_code=503,
        )

    image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
    last_error_code = 503

    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=[ONION_LEAF_SYSTEM_PROMPT, image_part],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=GeminiLeafDiagnosisSchema,
                    temperature=0.1,
                ),
            )
        except genai_errors.APIError as exc:
            status_code = getattr(exc, "code", None) or 503
            last_error_code = status_code
            logger.warning("Gemini API error on model %s (status=%s)", model_name, status_code)
            if status_code in {404, 429, 500, 502, 503, 504}:
                continue
            raise AppException(
                message="AI vision provider rejected the analysis request.",
                error_code="MODEL_INFERENCE_FAILED",
                status_code=502,
            ) from exc
        except Exception as exc:
            logger.warning("Unexpected Gemini client failure on model %s: %s", model_name, type(exc).__name__)
            continue

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise AppException(
                message="AI model returned an empty response.",
                error_code="INVALID_MODEL_OUTPUT",
                status_code=502,
            )

        try:
            parsed = GeminiLeafDiagnosisSchema.model_validate_json(raw_text)
        except Exception as exc:
            raise AppException(
                message="AI model returned an invalid output format.",
                error_code="INVALID_MODEL_OUTPUT",
                status_code=502,
            ) from exc

        return GeminiVisionResult(
            is_onion_leaf=parsed.is_onion_leaf,
            predicted_class=parsed.predicted_class,
            confidence_score=round(max(0.0, min(1.0, float(parsed.confidence_score))), 4),
            observed_symptoms=parsed.observed_symptoms.strip(),
            reasoning=parsed.reasoning.strip(),
            model_used=model_name,
        )

    raise AppException(
        message="AI vision service is temporarily unavailable due to high demand. Please retry shortly.",
        error_code="MODEL_INFERENCE_FAILED",
        status_code=503 if last_error_code in {429, 503, 504, 404} else 502,
    )
