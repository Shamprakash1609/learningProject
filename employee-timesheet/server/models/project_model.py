from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database.databasemanager import Base, utc_now
from helpers.constants import ProjectType


class Project(Base):
    """Represents a project managed by a Project Manager with an associated SWON/WON."""

    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    project_name = Column(String(150), nullable=False)
    project_code = Column(String(50), unique=True, index=True, nullable=False)
    swon_won_number = Column(String(50), nullable=False)
    project_type = Column(
        String(30),
        nullable=False,
        default=ProjectType.DEVELOPMENT.value,
        server_default=ProjectType.DEVELOPMENT.value,
    )
    description = Column(Text, nullable=True)
    project_manager_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    updated_at = Column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)

    # Relationships
    project_manager = relationship(
        "User",
        back_populates="managed_projects",
        foreign_keys=[project_manager_id],
    )
    timesheets = relationship(
        "Timesheet",
        back_populates="project",
    )
    employee_assignments = relationship(
        "EmployeeProjectAssignment",
        back_populates="project",
    )

    @property
    def project_manager_name(self) -> str:
        return self.project_manager.name
