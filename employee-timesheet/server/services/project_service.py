from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from dtos.project_dto import ProjectCreateRequest, ProjectResponse, ProjectUpdateRequest
from dtos.user_dto import UserResponse
from helpers.constants import UserRole
from models.employee_project_assignment_model import EmployeeProjectAssignment
from models.project_model import Project
from models.user_model import User


def _validate_project_manager(db: Session, manager_id: int) -> User:
    manager = db.get(User, manager_id)
    if not manager:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned project manager not found.",
        )
    if not manager.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned project manager account is inactive.",
        )
    if manager.role != UserRole.PROJECT_MANAGER.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assigned user must have the PROJECT_MANAGER role.",
        )
    return manager


def create_project(db: Session, payload: ProjectCreateRequest) -> ProjectResponse:
    code = payload.project_code.strip()
    if db.scalar(select(Project).where(Project.project_code == code)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A project with this project code already exists.",
        )

    manager = _validate_project_manager(db, payload.project_manager_id)

    project = Project(
        project_name=payload.project_name.strip(),
        project_code=code,
        swon_won_number=payload.swon_won_number.strip(),
        project_type=payload.project_type.value,
        description=payload.description.strip() if payload.description else None,
        project_manager=manager,
        is_active=True,
    )
    try:
        db.add(project)
        db.commit()
        db.refresh(project)
        return ProjectResponse.model_validate(project)
    except Exception:
        db.rollback()
        raise


def get_projects(
    db: Session,
    current_user: User,
    skip: int = 0,
    limit: int = 100,
    is_active: bool | None = None,
) -> list[ProjectResponse]:
    stmt = select(Project)
    if current_user.role == UserRole.ADMIN.value:
        if is_active is not None:
            stmt = stmt.where(Project.is_active == is_active)
    else:
        stmt = stmt.where(Project.is_active.is_(True))
        if current_user.role == UserRole.PROJECT_MANAGER.value:
            stmt = stmt.where(Project.project_manager_id == current_user.id)
        elif current_user.role == UserRole.EMPLOYEE.value:
            stmt = stmt.where(
                Project.employee_assignments.any(
                    EmployeeProjectAssignment.employee_id == current_user.id
                )
            )
        else:
            stmt = stmt.where(False)

    projects = db.scalars(stmt.order_by(Project.id.asc()).offset(skip).limit(limit)).all()
    return [ProjectResponse.model_validate(p) for p in projects]


def get_project_by_id(db: Session, project_id: int, current_user: User) -> ProjectResponse:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )

    if current_user.role == UserRole.PROJECT_MANAGER.value:
        if project.project_manager_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view projects assigned to you.",
            )
    elif current_user.role == UserRole.EMPLOYEE.value:
        if (
            not project.is_active
            or current_user.employee_assignment is None
            or current_user.employee_assignment.project_id != project.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view your assigned active project.",
            )
    elif current_user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this project.",
        )

    if current_user.role != UserRole.ADMIN.value and not project.is_active:
        if not (
            current_user.role == UserRole.PROJECT_MANAGER.value
            and project.project_manager_id == current_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this inactive project.",
            )

    return ProjectResponse.model_validate(project)


def update_project(db: Session, project_id: int, payload: ProjectUpdateRequest) -> ProjectResponse:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )

    if payload.project_code is not None:
        new_code = payload.project_code.strip()
        existing = db.scalar(select(Project).where(Project.project_code == new_code))
        if existing and existing.id != project.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A project with this project code already exists.",
            )
        project.project_code = new_code

    if payload.project_manager_id is not None:
        _validate_project_manager(db, payload.project_manager_id)
        project.project_manager_id = payload.project_manager_id

    if payload.project_name is not None:
        project.project_name = payload.project_name.strip()

    if payload.swon_won_number is not None:
        project.swon_won_number = payload.swon_won_number.strip()

    if payload.project_type is not None:
        project.project_type = payload.project_type.value

    if payload.description is not None:
        project.description = payload.description.strip()

    if payload.is_active is not None:
        project.is_active = payload.is_active

    try:
        db.commit()
        db.refresh(project)
        return ProjectResponse.model_validate(project)
    except Exception:
        db.rollback()
        raise


def deactivate_project(db: Session, project_id: int) -> ProjectResponse:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )

    try:
        project.is_active = False
        db.commit()
        db.refresh(project)
        return ProjectResponse.model_validate(project)
    except Exception:
        db.rollback()
        raise


def get_project_employees(db: Session, project_id: int, current_user: User) -> list[UserResponse]:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )

    if current_user.role != UserRole.ADMIN.value:
        if not (
            current_user.role == UserRole.PROJECT_MANAGER.value
            and project.project_manager_id == current_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Admin or the assigned Project Manager can view project employees.",
            )

    employees = db.scalars(
        select(User)
        .join(EmployeeProjectAssignment)
        .where(
            EmployeeProjectAssignment.project_id == project_id,
            User.role == UserRole.EMPLOYEE.value,
        )
        .order_by(User.id.asc())
    ).all()
    return [UserResponse.model_validate(emp) for emp in employees]
