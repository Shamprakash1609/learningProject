from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.databasemanager import get_db
from dtos.project_dto import ProjectCreateRequest, ProjectResponse, ProjectUpdateRequest
from dtos.user_dto import UserResponse
from helpers.constants import UserRole
from middleware.auth_middleware import get_current_user, require_roles
from models.user_model import User
from services import project_service

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return project_service.create_project(db, payload)


@router.get("/", response_model=list[ProjectResponse], status_code=status.HTTP_200_OK)
def get_projects(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    is_active: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return project_service.get_projects(db, current_user, skip=skip, limit=limit, is_active=is_active)


@router.get("/{project_id}", response_model=ProjectResponse, status_code=status.HTTP_200_OK)
def get_project_by_id(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return project_service.get_project_by_id(db, project_id, current_user)


@router.put("/{project_id}", response_model=ProjectResponse, status_code=status.HTTP_200_OK)
def update_project(
    project_id: int,
    payload: ProjectUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return project_service.update_project(db, project_id, payload)


@router.patch("/{project_id}/deactivate", response_model=ProjectResponse, status_code=status.HTTP_200_OK)
def deactivate_project(
    project_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return project_service.deactivate_project(db, project_id)


@router.get("/{project_id}/employees", response_model=list[UserResponse], status_code=status.HTTP_200_OK)
def get_project_employees(
    project_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return project_service.get_project_employees(db, project_id, current_user)
