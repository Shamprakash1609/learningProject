from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from database.databasemanager import Base, utc_now
from helpers.constants import TimesheetStatus


class Timesheet(Base):
    """Represents one employee's work entry on one project for a single date."""

    __tablename__ = "timesheets"
    __table_args__ = (
        CheckConstraint("worked_hours > 0 AND worked_hours <= 24", name="ck_worked_hours_range"),
    )

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    work_date = Column(Date, nullable=False, index=True)
    swon_won_number = Column(String(50), nullable=False)
    is_billable = Column(Boolean, nullable=False, default=True)
    task = Column(String(255), nullable=False)
    worked_hours = Column(Float, nullable=False)
    comments = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default=TimesheetStatus.DRAFT.value, index=True)
    submitted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)

    # Relationships
    employee = relationship(
        "User",
        back_populates="timesheets",
        foreign_keys=[employee_id],
    )
    project = relationship(
        "Project",
        back_populates="timesheets",
        foreign_keys=[project_id],
    )
    approval_history = relationship(
        "ApprovalHistory",
        back_populates="timesheet",
        cascade="all, delete-orphan",
        order_by="ApprovalHistory.action_at",
    )

    @property
    def employee_name(self) -> str:
        return self.employee.name

    @property
    def project_name(self) -> str:
        return self.project.project_name

    @property
    def project_type(self) -> str:
        return self.project.project_type

    @property
    def project_manager_id(self) -> int:
        return self.project.project_manager_id

    @property
    def project_manager_name(self) -> str:
        return self.project.project_manager.name
