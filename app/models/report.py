"""Report ORM model for generated PDF diagnostic reports."""

from typing import TYPE_CHECKING
import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.scan import Scan
    from app.models.user import User


class Report(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Represents a downloadable diagnostic report generated for a user or scan."""

    __tablename__ = "reports"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="reports")
    scan: Mapped["Scan | None"] = relationship("Scan", back_populates="reports")

    def __repr__(self) -> str:
        return f"<Report id={self.id} title={self.title!r}>"
