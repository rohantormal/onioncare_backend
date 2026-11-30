"""DiseaseTreatment ORM model for structured onion disease management guidance."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.disease import Disease


class DiseaseTreatment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Stores cultural, sanitation, preventive, organic, and verified chemical
    treatment information for a specific onion disease.
    """

    __tablename__ = "disease_treatments"

    disease_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("diseases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    treatment_overview: Mapped[str] = mapped_column(Text, nullable=False)
    cultural_management: Mapped[str | None] = mapped_column(Text, nullable=True)
    sanitation_practices: Mapped[str | None] = mapped_column(Text, nullable=True)
    preventive_measures: Mapped[str | None] = mapped_column(Text, nullable=True)
    organic_management_options: Mapped[str | None] = mapped_column(Text, nullable=True)
    chemical_treatment_info: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    disease: Mapped["Disease"] = relationship("Disease", back_populates="treatments")

    def __repr__(self) -> str:
        return (
            f"<DiseaseTreatment id={self.id} disease_id={self.disease_id} "
            f"verified={self.is_verified}>"
        )
