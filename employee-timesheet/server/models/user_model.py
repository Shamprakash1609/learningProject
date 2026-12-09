from database.databasemanager import Base, utc_now
from helpers.constants import UserRole
from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.orm import relationship


class User(Base):
    """Represents employees, project managers, and admins in a single table."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default=UserRole.EMPLOYEE.value)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)

    # Relationships
    timesheets = relationship(
        "Timesheet",
        back_populates="employee",
        foreign_keys="Timesheet.employee_id",
        cascade="all, delete-orphan",
    )
    managed_projects = relationship(
        "Project",
        back_populates="project_manager",
        foreign_keys="Project.project_manager_id",
    )
    tokens = relationship(
        "Token",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    approvals_given = relationship(
        "ApprovalHistory",
        back_populates="approver",
        foreign_keys="ApprovalHistory.approver_id",
    )
    employee_assignment = relationship(
        "EmployeeProjectAssignment",
        back_populates="employee",
        uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def assignment(self) -> dict[str, int | str] | None:
        if self.employee_assignment is None:
            return None

        project = self.employee_assignment.project
        manager = project.project_manager
        return {
            "project_id": project.id,
            "project_name": project.project_name,
            "project_code": project.project_code,
            "project_type": project.project_type,
            "swon_won_number": project.swon_won_number,
            "project_manager_id": manager.id,
            "project_manager_name": manager.name,
        }
