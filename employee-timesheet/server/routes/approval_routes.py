from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from database.databasemanager import get_db
from dtos.approval_dto import (
    ApprovalActionResponse,
    ApprovalHistoryResponse,
    ApprovalRequest,
    RejectRequest,
    TimesheetApprovalDetailResponse,
)
from dtos.timesheet_dto import TimesheetResponse
from helpers.constants import UserRole
from middleware.auth_middleware import get_current_user, require_roles
from models.user_model import User
from services import approval_service

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("/pending", response_model=list[TimesheetResponse], status_code=status.HTTP_200_OK)
def get_pending_approvals(
    project_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles(UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return approval_service.get_pending_approvals(
        db,
        current_user,
        project_id=project_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{timesheet_id}",
    response_model=TimesheetApprovalDetailResponse,
    status_code=status.HTTP_200_OK,
)
def get_timesheet_approval_detail(
    timesheet_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return approval_service.get_timesheet_approval_detail(db, timesheet_id, current_user)


@router.post(
    "/{timesheet_id}/approve",
    response_model=ApprovalActionResponse,
    status_code=status.HTTP_200_OK,
)
def approve_timesheet(
    timesheet_id: int,
    payload: ApprovalRequest | None = Body(default=None),
    current_user: User = Depends(require_roles(UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return approval_service.approve_timesheet(
        db,
        timesheet_id,
        current_user,
        payload or ApprovalRequest(),
    )


@router.post(
    "/{timesheet_id}/reject",
    response_model=ApprovalActionResponse,
    status_code=status.HTTP_200_OK,
)
def reject_timesheet(
    timesheet_id: int,
    payload: RejectRequest,
    current_user: User = Depends(require_roles(UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return approval_service.reject_timesheet(db, timesheet_id, current_user, payload)


@router.get(
    "/{timesheet_id}/history",
    response_model=list[ApprovalHistoryResponse],
    status_code=status.HTTP_200_OK,
)
def get_approval_history(
    timesheet_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return approval_service.get_approval_history(db, timesheet_id, current_user)
