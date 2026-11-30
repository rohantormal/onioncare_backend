"""CropTip ORM model for healthy onion cultivation guidance."""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CropTip(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a localized agricultural tip for healthy onion cultivation."""

    __tablename__ = "crop_tips"
    __table_args__ = (
        CheckConstraint(
            "language IN ('English', 'Marathi', 'Hindi')",
            name="language_valid",
        ),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    language: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="English",
        server_default=text("'English'"),
        index=True,
    )
    crop_stage: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"<CropTip id={self.id} category={self.category!r} lang={self.language!r}>"
