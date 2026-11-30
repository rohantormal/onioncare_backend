"""ScanResult ORM model for storing AI disease prediction outputs."""

from typing import TYPE_CHECKING, Any
import uuid

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, JSON, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.disease import Disease
    from app.models.scan import Scan


class ScanResult(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """
    Stores a prediction result for a Scan.

    Supports one primary result or multiple top-k class predictions per scan,
    with `is_model_prediction` clearly separating real AI predictions from
    development mock outputs.
    """

    __tablename__ = "scan_results"
    __table_args__ = (
        CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="confidence_score_range",
        ),
        CheckConstraint(
            "prediction_status IN ('completed', 'low_confidence', 'invalid_image', "
            "'no_leaf_detected', 'mock_prediction', 'failed')",
            name="prediction_status_valid",
        ),
    )

    scan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    disease_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("diseases.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_model_prediction: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    prediction_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="completed",
        server_default=text("'completed'"),
    )
    raw_prediction: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    # Relationships
    scan: Mapped["Scan"] = relationship("Scan", back_populates="scan_results")
    disease: Mapped["Disease | None"] = relationship(
        "Disease",
        back_populates="scan_results",
    )

    def __repr__(self) -> str:
        return (
            f"<ScanResult id={self.id} scan_id={self.scan_id} "
            f"confidence={self.confidence_score:.2f}>"
        )
