"""Safe Firebase Cloud Messaging (FCM) client wrapper."""

from dataclasses import dataclass
import logging
from pathlib import Path

from app.config import get_settings


logger = logging.getLogger("onioncare.firebase")


@dataclass(frozen=True)
class FCMDeliveryResult:
    """Structured result returned by FCM push delivery attempts."""

    status: str  # 'sent' | 'not_configured' | 'invalid_token' | 'failed'
    provider_message_id: str | None = None
    error_code: str | None = None


_firebase_app = None


def _get_or_init_firebase_app():
    """Initialize Firebase Admin SDK lazily when enabled and credentials file exists."""
    global _firebase_app
    settings = get_settings()
    if not settings.FCM_ENABLED or not settings.FIREBASE_CREDENTIALS_PATH:
        return None

    cred_path = Path(settings.FIREBASE_CREDENTIALS_PATH)
    if not cred_path.is_file():
        logger.warning("Firebase credentials path is configured but file does not exist.")
        return None

    if _firebase_app is not None:
        return _firebase_app

    try:
        import firebase_admin
        from firebase_admin import credentials

        if firebase_admin._apps:
            _firebase_app = firebase_admin.get_app()
        else:
            cred = credentials.Certificate(str(cred_path))
            _firebase_app = firebase_admin.initialize_app(cred)
        return _firebase_app
    except Exception as exc:
        logger.warning("Failed to initialize Firebase Admin SDK: %s", exc.__class__.__name__)
        return None


def send_fcm_message(
    device_token: str,
    title: str,
    body: str,
    data: dict[str, str] | None = None,
) -> FCMDeliveryResult:
    """
    Send an FCM push notification to a single device token.

    Never exposes credentials or raw device tokens in logs, and returns
    `status='not_configured'` cleanly when Firebase is not configured.
    """
    settings = get_settings()
    if not settings.FCM_ENABLED:
        return FCMDeliveryResult(
            status="not_configured",
            error_code="FCM_DISABLED",
        )

    fb_app = _get_or_init_firebase_app()
    if fb_app is None:
        return FCMDeliveryResult(
            status="not_configured",
            error_code="FCM_NOT_CONFIGURED",
        )

    try:
        from firebase_admin import exceptions as fb_exceptions
        from firebase_admin import messaging

        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data={str(k): str(v) for k, v in (data or {}).items()},
            token=device_token,
        )
        message_id = messaging.send(message, app=fb_app)
        return FCMDeliveryResult(
            status="sent",
            provider_message_id=str(message_id),
        )
    except Exception as exc:
        exc_name = exc.__class__.__name__
        if "Unregistered" in exc_name or "InvalidArgument" in exc_name:
            return FCMDeliveryResult(
                status="invalid_token",
                error_code=exc_name.upper(),
            )
        logger.warning("FCM delivery error: %s", exc_name)
        return FCMDeliveryResult(
            status="failed",
            error_code=exc_name.upper(),
        )
