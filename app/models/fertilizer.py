"""Fertilizer ORM model for onion crop nutrient and stage guidance."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.fertilizer_recommendation import FertilizerRecommendation


class Fertilizer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a fertilizer guidance entry for onion growth stages."""

    __tablename__ = "fertilizers"

    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    fertilizer_type: Mapped[str] = mapped_column(String(100), nullable=False)
    nutrient_composition: Mapped[str] = mapped_column(String(255), nullable=False)
    nitrogen_info: Mapped[str | None] = mapped_column(String(150), nullable=True)
    phosphorus_info: Mapped[str | None] = mapped_column(String(150), nullable=True)
    potassium_info: Mapped[str | None] = mapped_column(String(150), nullable=True)
    crop_stage: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    dosage: Mapped[str] = mapped_column(String(100), nullable=False)
    dosage_unit: Mapped[str] = mapped_column(String(50), nullable=False)
    application_method: Mapped[str] = mapped_column(Text, nullable=False)
    soil_considerations: Mapped[str | None] = mapped_column(Text, nullable=True)
    irrigation_considerations: Mapped[str | None] = mapped_column(Text, nullable=True)
    precautions: Mapped[str | None] = mapped_column(Text, nullable=True)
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
        index=True,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    recommendations: Mapped[list["FertilizerRecommendation"]] = relationship(
        "FertilizerRecommendation",
        back_populates="fertilizer",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Fertilizer id={self.id} name={self.name!r} stage={self.crop_stage!r}>"
