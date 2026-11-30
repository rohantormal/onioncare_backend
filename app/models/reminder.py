"""Reminder ORM model for scheduled spray, irrigation, fertilizer, and crop-care reminders."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.disease import Disease
    from app.models.farm import Farm
    from app.models.fertilizer import Fertilizer
    from app.models.notification import Notification
    from app.models.spray_recommendation import SprayRecommendation
    from app.models.user import User


class Reminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a timezone-aware scheduled agricultural reminder."""

    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint(
            "reminder_type IN ('spray_reminder', 'irrigation_reminder', "
            "'fertilizer_reminder', 'crop_inspection', 'field_sanitation', "
            "'weed_management', 'crop_tip', 'harvest_preparation')",
            name="reminder_type_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'scheduled', 'processing', 'sent', "
            "'completed', 'failed', 'cancelled')",
            name="status_valid",
        ),
        CheckConstraint(
            "repeat_rule IS NULL OR repeat_rule IN ('daily', 'weekly', 'monthly')",
            name="repeat_rule_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    disease_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("diseases.id", ondelete="SET NULL"),
        nullable=True,
    )
    spray_recommendation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("spray_recommendations.id", ondelete="SET NULL"),
        nullable=True,
    )
    fertilizer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("fertilizers.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reminder_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Asia/Kolkata",
        server_default=text("'Asia/Kolkata'"),
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="scheduled",
        server_default=text("'scheduled'"),
        index=True,
    )
    repeat_rule: Mapped[str | None] = mapped_column(String(40), nullable=True)
    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_user_configured: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="user_configured",
        server_default=text("'user_configured'"),
    )

    user: Mapped["User"] = relationship("User", back_populates="reminders")
    farm: Mapped["Farm | None"] = relationship("Farm")
    disease: Mapped["Disease | None"] = relationship("Disease")
    spray_recommendation: Mapped["SprayRecommendation | None"] = relationship(
        "SprayRecommendation"
    )
    fertilizer: Mapped["Fertilizer | None"] = relationship("Fertilizer")
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification",
        back_populates="related_reminder",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Reminder id={self.id} type={self.reminder_type!r} status={self.status!r}>"
