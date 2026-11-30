"""FertilizerRecommendation ORM model for context-aware verified nutrient advice."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.fertilizer import Fertilizer


class FertilizerRecommendation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Represents stage-, soil-, and region-specific fertilizer recommendations
    linked to a Fertilizer entry and verified agricultural source.
    """

    __tablename__ = "fertilizer_recommendations"

    fertilizer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fertilizers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    crop_stage: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    soil_type: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    irrigation_method: Mapped[str | None] = mapped_column(String(100), nullable=True)
    soil_test_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    guidance_notes: Mapped[str] = mapped_column(Text, nullable=False)
    dosage_guidance: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    fertilizer: Mapped["Fertilizer"] = relationship(
        "Fertilizer",
        back_populates="recommendations",
    )

    def __repr__(self) -> str:
        return (
            f"<FertilizerRecommendation id={self.id} stage={self.crop_stage!r} "
            f"verified={self.is_verified}>"
        )
