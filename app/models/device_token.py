"""DeviceToken ORM model for Firebase Cloud Messaging device registrations."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.notification_delivery_log import NotificationDeliveryLog
    from app.models.user import User


class DeviceToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stores active FCM device registration tokens belonging to users."""

    __tablename__ = "device_tokens"
    __table_args__ = (
        CheckConstraint(
            "platform IN ('android', 'ios', 'web')",
            name="platform_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_token: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
        unique=True,
        index=True,
    )
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User", back_populates="device_tokens")
    delivery_logs: Mapped[list["NotificationDeliveryLog"]] = relationship(
        "NotificationDeliveryLog",
        back_populates="device_token",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<DeviceToken id={self.id} platform={self.platform!r} active={self.is_active}>"
