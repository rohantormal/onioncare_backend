"""SprayRecommendation ORM model for disease-specific treatment guidance."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.disease import Disease


class SprayRecommendation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Represents an agricultural spray recommendation linked to a Disease.

    Tracks verification status (`is_verified`) and `source_reference` so
    unverified entries are never presented as approved guidance.
    """

    __tablename__ = "spray_recommendations"

    disease_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diseases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    active_ingredient: Mapped[str] = mapped_column(String(200), nullable=False)
    product_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    dosage: Mapped[str] = mapped_column(String(100), nullable=False)
    dosage_unit: Mapped[str] = mapped_column(String(50), nullable=False)
    application_method: Mapped[str] = mapped_column(Text, nullable=False)
    application_timing: Mapped[str | None] = mapped_column(String(255), nullable=True)
    repeat_interval: Mapped[str | None] = mapped_column(String(150), nullable=True)
    precautions: Mapped[str | None] = mapped_column(Text, nullable=True)
    pre_harvest_interval: Mapped[str | None] = mapped_column(String(100), nullable=True)
    crop_restriction: Mapped[str | None] = mapped_column(String(255), nullable=True)
    region_restriction: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    # Relationships
    disease: Mapped["Disease"] = relationship(
        "Disease",
        back_populates="spray_recommendations",
    )

    def __repr__(self) -> str:
        return (
            f"<SprayRecommendation id={self.id} product={self.product_name!r} "
            f"verified={self.is_verified}>"
        )
