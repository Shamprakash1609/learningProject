from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from dtos.user_dto import UserCreateRequest, UserResponse, UserUpdateRequest
from helpers.constants import UserRole
from helpers.security import hash_password
from models.project_model import Project
from models.timesheet_model import Timesheet
from models.token_model import Token
from models.user_model import User


def create_user(db: Session, payload: UserCreateRequest) -> UserResponse:
    normalized_email = payload.email.lower()
    if db.scalar(select(User).where(User.email == normalized_email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        is_active=True,
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return UserResponse.model_validate(user)
    except Exception:
        db.rollback()
        raise


def get_all_users(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    is_active: bool | None = None,
    role: UserRole | None = None,
) -> list[UserResponse]:
    stmt = select(User)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if role is not None:
        stmt = stmt.where(User.role == role.value)
    users = db.scalars(stmt.order_by(User.id.asc()).offset(skip).limit(limit)).all()
    return [UserResponse.model_validate(u) for u in users]


def get_user_by_id(db: Session, user_id: int, current_user: User) -> UserResponse:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if current_user.role == UserRole.ADMIN.value or current_user.id == target.id:
        return UserResponse.model_validate(target)

    if current_user.role == UserRole.PROJECT_MANAGER.value:
        is_associated = (
            db.scalar(
                select(Timesheet.id)
                .where(
                    Timesheet.employee_id == target.id,
                    Timesheet.project.has(Project.project_manager_id == current_user.id),
                )
                .limit(1)
            )
            is not None
        )
        if is_associated:
            return UserResponse.model_validate(target)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to view this user profile.",
    )


def update_user(
    db: Session,
    user_id: int,
    payload: UserUpdateRequest,
    current_user: User,
) -> UserResponse:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    if payload.email is not None:
        normalized_email = payload.email.lower()
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing and existing.id != target.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists.",
            )
        target.email = normalized_email

    if payload.name is not None:
        target.name = payload.name.strip()

    if payload.role is not None:
        target.role = payload.role.value

    if payload.password is not None:
        target.password_hash = hash_password(payload.password)

    if payload.is_active is not None:
        if not payload.is_active and target.id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot deactivate their own account.",
            )
        target.is_active = payload.is_active

    try:
        if not target.is_active:
            db.execute(
                update(Token)
                .where(Token.user_id == target.id, Token.is_revoked.is_(False))
                .values(is_revoked=True)
            )
        db.commit()
        db.refresh(target)
        return UserResponse.model_validate(target)
    except Exception:
        db.rollback()
        raise


def deactivate_user(db: Session, user_id: int, current_user: User) -> UserResponse:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    if target.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own account.",
        )

    try:
        target.is_active = False
        db.execute(
            update(Token)
            .where(Token.user_id == target.id, Token.is_revoked.is_(False))
            .values(is_revoked=True)
        )
        db.commit()
        db.refresh(target)
        return UserResponse.model_validate(target)
    except Exception:
        db.rollback()
        raise


def activate_user(db: Session, user_id: int) -> UserResponse:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    try:
        target.is_active = True
        db.commit()
        db.refresh(target)
        return UserResponse.model_validate(target)
    except Exception:
        db.rollback()
        raise
