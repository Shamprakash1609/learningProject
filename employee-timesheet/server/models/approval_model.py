from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database.databasemanager import Base, utc_now


class ApprovalHistory(Base):
    """Append-only audit trail of timesheet approvals and rejections."""

    __tablename__ = "approval_history"

    id = Column(Integer, primary_key=True, index=True)
    timesheet_id = Column(
        Integer,
        ForeignKey("timesheets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    approver_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    action = Column(String(20), nullable=False)
    comments = Column(Text, nullable=True)
    action_at = Column(DateTime, nullable=False, default=utc_now)

    # Relationships
    timesheet = relationship(
        "Timesheet",
        back_populates="approval_history",
        foreign_keys=[timesheet_id],
    )
    approver = relationship(
        "User",
        back_populates="approvals_given",
        foreign_keys=[approver_id],
    )
