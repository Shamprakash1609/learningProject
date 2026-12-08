from fastapi import HTTPException, status
import jwt
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from database.databasemanager import utc_now
from dtos.auth_dto import (
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RefreshTokenRequest,
    ResetPasswordRequest,
)
from dtos.user_dto import UserResponse
from helpers.config import settings
from helpers.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from models.token_model import Token
from models.user_model import User


def _issue_session_tokens(db: Session, user: User) -> LoginResponse:
    access_token, _ = create_access_token(user.id, user.email, user.role)
    refresh_token, refresh_expires_at = create_refresh_token(user.id)

    token_record = Token(
        user=user,
        access_token=access_token,
        refresh_token=refresh_token,
        is_revoked=False,
        expires_at=refresh_expires_at,
    )
    db.add(token_record)
    db.flush()

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


def login(db: Session, payload: LoginRequest) -> LoginResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated. Please contact an administrator.",
        )

    try:
        response = _issue_session_tokens(db, user)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def refresh_token(db: Session, payload: RefreshTokenRequest) -> LoginResponse:
    try:
        decoded = decode_refresh_token(payload.refresh_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    if decoded.get("type") != "refresh" or not decoded.get("user_id"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token payload.",
        )

    token_record = db.scalar(
        select(Token)
        .options(joinedload(Token.user))
        .where(Token.refresh_token == payload.refresh_token)
    )
    if not token_record or token_record.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked or is invalid.",
        )

    if token_record.expires_at <= utc_now():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )

    user = token_record.user
    if not user or user.id != int(decoded["user_id"]) or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not found.",
        )

    try:
        # Rotate refresh token: revoke the old pair and issue a fresh pair
        token_record.is_revoked = True
        response = _issue_session_tokens(db, user)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def logout(db: Session, access_token: str) -> MessageResponse:
    token_record = db.scalar(select(Token).where(Token.access_token == access_token))
    if token_record and not token_record.is_revoked:
        try:
            token_record.is_revoked = True
            db.commit()
        except Exception:
            db.rollback()
            raise
    return MessageResponse(message="Logged out successfully.")


def get_profile(current_user: User) -> UserResponse:
    return UserResponse.model_validate(current_user)


def reset_password(db: Session, payload: ResetPasswordRequest) -> MessageResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with this email was not found.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated. Please contact an administrator.",
        )

    try:
        user.password_hash = hash_password(payload.new_password)
        db.execute(
            update(Token)
            .where(Token.user_id == user.id, Token.is_revoked.is_(False))
            .values(is_revoked=True)
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return MessageResponse(message="Password has been reset successfully.")
