"""NotificationDeliveryLog ORM model for tracking push delivery attempts and errors."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import DateTime, ForeignKey, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.device_token import DeviceToken
    from app.models.notification import Notification


class NotificationDeliveryLog(UUIDPrimaryKeyMixin, Base):
    """Records push notification delivery attempts, provider message IDs, and errors."""

    __tablename__ = "notification_delivery_logs"

    notification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_token_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("device_tokens.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    provider: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="fcm",
        server_default=text("'fcm'"),
    )
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    notification: Mapped["Notification"] = relationship(
        "Notification", back_populates="delivery_logs"
    )
    device_token: Mapped["DeviceToken | None"] = relationship(
        "DeviceToken", back_populates="delivery_logs"
    )

    def __repr__(self) -> str:
        return (
            f"<NotificationDeliveryLog id={self.id} provider={self.provider!r} "
            f"status={self.delivery_status!r}>"
        )
