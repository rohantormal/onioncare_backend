"""Farm ORM model for tracking farmer land parcels and soil details."""

from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.scan import Scan
    from app.models.user import User


class Farm(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a farm belonging to a registered farmer."""

    __tablename__ = "farms"
    __table_args__ = (
        CheckConstraint("area IS NULL OR area > 0", name="area_positive"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    farm_name: Mapped[str] = mapped_column(String(150), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    village: Mapped[str | None] = mapped_column(String(120), nullable=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    area: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_unit: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="acre",
        server_default=text("'acre'"),
    )
    soil_type: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="farms")
    scans: Mapped[list["Scan"]] = relationship(
        "Scan",
        back_populates="farm",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Farm id={self.id} name={self.farm_name!r}>"
