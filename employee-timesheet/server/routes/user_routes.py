from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.databasemanager import get_db
from dtos.user_dto import UserCreateRequest, UserResponse, UserUpdateRequest
from helpers.constants import UserRole
from middleware.auth_middleware import get_current_user, require_roles
from models.user_model import User
from services import user_service

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return user_service.create_user(db, payload)


@router.get("/", response_model=list[UserResponse], status_code=status.HTTP_200_OK)
def get_all_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    is_active: bool | None = Query(default=None),
    role: UserRole | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return user_service.get_all_users(db, skip=skip, limit=limit, is_active=is_active, role=role)


@router.get("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_user_by_id(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return user_service.get_user_by_id(db, user_id, current_user)


@router.put("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return user_service.update_user(db, user_id, payload, current_user)


@router.patch("/{user_id}/deactivate", response_model=UserResponse, status_code=status.HTTP_200_OK)
def deactivate_user(
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return user_service.deactivate_user(db, user_id, current_user)


@router.patch("/{user_id}/activate", response_model=UserResponse, status_code=status.HTTP_200_OK)
def activate_user(
    user_id: int,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return user_service.activate_user(db, user_id)
