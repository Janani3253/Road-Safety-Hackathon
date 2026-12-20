from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class VictimAssessment(Base):
    __tablename__ = "victim_assessments"
    __table_args__ = (
        CheckConstraint(
            "total_victim_count >= 0",
            name="ck_victim_assessments_total_nonnegative",
        ),
        CheckConstraint(
            "conscious_victim_count >= 0",
            name="ck_victim_assessments_conscious_nonnegative",
        ),
        CheckConstraint(
            "unconscious_victim_count >= 0",
            name="ck_victim_assessments_unconscious_nonnegative",
        ),
        CheckConstraint(
            "conscious_victim_count + unconscious_victim_count <= total_victim_count",
            name="ck_victim_assessments_counts_within_total",
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'critical')",
            name="ck_victim_assessments_priority",
        ),
        Index("idx_victim_assessments_incident", "incident_id"),
        Index("idx_victim_assessments_assessed_at", "assessed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("incidents.id", name="fk_victim_assessments_incident"),
        nullable=False,
    )
    assessed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", name="fk_victim_assessments_user")
    )
    total_victim_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    conscious_victim_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    unconscious_victim_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    visible_injuries: Mapped[str | None] = mapped_column(Text)
    observations: Mapped[str | None] = mapped_column(Text)
    required_facilities: Mapped[list[str] | None] = mapped_column(JSON)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium", server_default=text("'medium'")
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending", server_default=text("'pending'")
    )
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    incident: Mapped["Incident"] = relationship(back_populates="assessments")

