"""Notification ORM model for farmer alerts, reminders, and push delivery tracking."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.farm import Farm
    from app.models.notification_delivery_log import NotificationDeliveryLog
    from app.models.reminder import Reminder
    from app.models.scan import Scan
    from app.models.user import User


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a user-specific notification with lifecycle and delivery tracking."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "notification_type IN ('disease_alert', 'scan_completed', "
            "'spray_reminder', 'irrigation_reminder', 'fertilizer_reminder', "
            "'crop_tip', 'report_ready', 'general', 'admin_announcement', "
            "'info', 'scan')",
            name="notification_type_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'scheduled', 'processing', 'sent', 'failed', 'cancelled')",
            name="status_valid",
        ),
        CheckConstraint(
            "language IN ('English', 'Marathi', 'Hindi')",
            name="language_valid",
        ),
        UniqueConstraint(
            "related_reminder_id",
            "scheduled_at",
            name="reminder_occurrence_unique",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    notification_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="general",
        server_default=text("'general'"),
        index=True,
    )
    related_scan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    related_farm_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    related_reminder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reminders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_read: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        index=True,
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )
    language: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="English",
        server_default=text("'English'"),
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="notifications")
    related_scan: Mapped["Scan | None"] = relationship("Scan")
    related_farm: Mapped["Farm | None"] = relationship("Farm")
    related_reminder: Mapped["Reminder | None"] = relationship(
        "Reminder", back_populates="notifications"
    )
    delivery_logs: Mapped[list["NotificationDeliveryLog"]] = relationship(
        "NotificationDeliveryLog",
        back_populates="notification",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<Notification id={self.id} type={self.notification_type!r} "
            f"status={self.status!r} read={self.is_read}>"
        )
