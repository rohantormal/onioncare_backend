"""RecommendationHistory ORM model tracking user scan recommendations."""

from typing import TYPE_CHECKING, Any
import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.disease import Disease
    from app.models.scan import Scan
    from app.models.user import User


class RecommendationHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Stores deduplicated recommendation audit logs per user and scan."""

    __tablename__ = "recommendation_histories"
    __table_args__ = (
        UniqueConstraint("user_id", "scan_id", name="user_scan_unique"),
        CheckConstraint(
            "recommendation_status IN ('verified', 'partial', 'not_verified', "
            "'uncertain_scan', 'preventive_only')",
            name="recommendation_status_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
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
    recommendation_ids: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict,
    )
    recommendation_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="not_verified",
        server_default=text("'not_verified'"),
        index=True,
    )
    summary_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="recommendation_histories")
    scan: Mapped["Scan"] = relationship("Scan", back_populates="recommendation_histories")
    disease: Mapped["Disease | None"] = relationship(
        "Disease",
        back_populates="recommendation_histories",
    )

    def __repr__(self) -> str:
        return (
            f"<RecommendationHistory id={self.id} scan_id={self.scan_id} "
            f"status={self.recommendation_status!r}>"
        )
