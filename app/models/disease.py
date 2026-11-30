"""Disease ORM model for the onion disease knowledge library."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.disease_treatment import DiseaseTreatment
    from app.models.organic_treatment import OrganicTreatment
    from app.models.recommendation_history import RecommendationHistory
    from app.models.scan_result import ScanResult
    from app.models.spray_recommendation import SprayRecommendation


class Disease(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents an onion leaf disease or healthy crop classification."""

    __tablename__ = "diseases"

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        unique=True,
        index=True,
    )
    slug: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        unique=True,
        index=True,
    )
    scientific_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    symptoms: Mapped[str] = mapped_column(Text, nullable=False)
    causes: Mapped[str | None] = mapped_column(Text, nullable=True)
    prevention: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    # Relationships
    scan_results: Mapped[list["ScanResult"]] = relationship(
        "ScanResult",
        back_populates="disease",
        passive_deletes=True,
    )
    spray_recommendations: Mapped[list["SprayRecommendation"]] = relationship(
        "SprayRecommendation",
        back_populates="disease",
        cascade="all, delete-orphan",
    )
    treatments: Mapped[list["DiseaseTreatment"]] = relationship(
        "DiseaseTreatment",
        back_populates="disease",
        cascade="all, delete-orphan",
    )
    organic_treatments: Mapped[list["OrganicTreatment"]] = relationship(
        "OrganicTreatment",
        back_populates="disease",
        passive_deletes=True,
    )
    recommendation_histories: Mapped[list["RecommendationHistory"]] = relationship(
        "RecommendationHistory",
        back_populates="disease",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Disease id={self.id} slug={self.slug!r}>"
