from sqlalchemy import Column, DateTime, ForeignKey, Integer
from sqlalchemy.orm import relationship

from database.databasemanager import Base, utc_now


class EmployeeProjectAssignment(Base):
    """The employee's current project assignment; project details remain normalized."""

    __tablename__ = "employee_project_assignments"

    employee_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_at = Column(DateTime, nullable=False, default=utc_now)

    employee = relationship("User", back_populates="employee_assignment")
    project = relationship("Project", back_populates="employee_assignments")
