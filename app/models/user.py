"""User ORM model for farmers and authenticated accounts."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.device_token import DeviceToken
    from app.models.farm import Farm
    from app.models.notification import Notification
    from app.models.notification_preference import NotificationPreference
    from app.models.password_reset_token import PasswordResetToken
    from app.models.recommendation_history import RecommendationHistory
    from app.models.refresh_token import RefreshToken
    from app.models.reminder import Reminder
    from app.models.report import Report
    from app.models.scan import Scan


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a registered farmer or user in the OnionCare AI system."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email IS NOT NULL OR mobile_number IS NOT NULL",
            name="email_or_mobile_required",
        ),
        CheckConstraint(
            "preferred_language IN ('English', 'Marathi', 'Hindi')",
            name="preferred_language_valid",
        ),
        CheckConstraint(
            "role IN ('farmer', 'admin')",
            name="role_valid",
        ),
    )

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(
        String(255),
        unique=True,
        nullable=True,
        index=True,
    )
    mobile_number: Mapped[str | None] = mapped_column(
        String(20),
        unique=True,
        nullable=True,
        index=True,
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    profile_image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    preferred_language: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="English",
        server_default=text("'English'"),
    )
    role: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="farmer",
        server_default=text("'farmer'"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    # Relationships
    farms: Mapped[list["Farm"]] = relationship(
        "Farm",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    scans: Mapped[list["Scan"]] = relationship(
        "Scan",
        back_populates="user",
        passive_deletes=True,
    )
    reports: Mapped[list["Report"]] = relationship(
        "Report",
        back_populates="user",
        passive_deletes=True,
    )
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        "RefreshToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    password_reset_tokens: Mapped[list["PasswordResetToken"]] = relationship(
        "PasswordResetToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    recommendation_histories: Mapped[list["RecommendationHistory"]] = relationship(
        "RecommendationHistory",
        back_populates="user",
        passive_deletes=True,
    )
    notification_preference: Mapped["NotificationPreference | None"] = relationship(
        "NotificationPreference",
        back_populates="user",
        cascade="all, delete-orphan",
        uselist=False,
    )
    device_tokens: Mapped[list["DeviceToken"]] = relationship(
        "DeviceToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    reminders: Mapped[list["Reminder"]] = relationship(
        "Reminder",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        identifier = self.email or self.mobile_number
        return f"<User id={self.id} identifier={identifier!r}>"
