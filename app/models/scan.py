"""Scan ORM model for uploaded onion leaf images and analysis lifecycle."""

from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.farm import Farm
    from app.models.recommendation_history import RecommendationHistory
    from app.models.report import Report
    from app.models.scan_result import ScanResult
    from app.models.user import User


class Scan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents an uploaded onion leaf image submitted for AI disease detection."""

    __tablename__ = "scans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'completed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint(
            "image_size IS NULL OR image_size > 0",
            name="image_size_positive",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    image_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_format: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="uploaded",
        server_default=text("'uploaded'"),
        index=True,
    )
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="scans")
    farm: Mapped["Farm | None"] = relationship("Farm", back_populates="scans")
    scan_results: Mapped[list["ScanResult"]] = relationship(
        "ScanResult",
        back_populates="scan",
        cascade="all, delete-orphan",
    )
    reports: Mapped[list["Report"]] = relationship(
        "Report",
        back_populates="scan",
        passive_deletes=True,
    )
    recommendation_histories: Mapped[list["RecommendationHistory"]] = relationship(
        "RecommendationHistory",
        back_populates="scan",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Scan id={self.id} status={self.status!r}>"
