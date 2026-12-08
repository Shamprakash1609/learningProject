from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from dtos.approval_dto import (
    ApprovalActionResponse,
    ApprovalHistoryResponse,
    ApprovalRequest,
    RejectRequest,
    TimesheetApprovalDetailResponse,
)
from dtos.timesheet_dto import TimesheetResponse
from helpers.constants import ApprovalAction, TimesheetStatus, UserRole
from models.approval_model import ApprovalHistory
from models.project_model import Project
from models.timesheet_model import Timesheet
from models.user_model import User


def get_pending_approvals(
    db: Session,
    current_user: User,
    project_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[TimesheetResponse]:
    if project_id is not None:
        project = db.get(Project, project_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found.",
            )
        if project.project_manager_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view pending approvals for projects you manage.",
            )

    stmt = select(Timesheet).where(
        Timesheet.project.has(Project.project_manager_id == current_user.id),
        Timesheet.employee_id != current_user.id,
        Timesheet.status == TimesheetStatus.SUBMITTED.value,
    )
    if project_id is not None:
        stmt = stmt.where(Timesheet.project_id == project_id)

    entries = db.scalars(
        stmt.order_by(Timesheet.submitted_at.asc(), Timesheet.work_date.asc())
        .offset(skip)
        .limit(limit)
    ).all()
    return [TimesheetResponse.model_validate(e) for e in entries]


def _authorize_timesheet_approval_view(
    timesheet: Timesheet,
    current_user: User,
) -> None:
    if current_user.role == UserRole.ADMIN.value:
        return
    if timesheet.employee_id == current_user.id:
        return
    if (
        current_user.role == UserRole.PROJECT_MANAGER.value
        and timesheet.project.project_manager_id == current_user.id
        and timesheet.status != TimesheetStatus.DRAFT.value
    ):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to view this approval record.",
    )


def _get_timesheet_with_history(db: Session, timesheet_id: int) -> Timesheet:
    timesheet = db.scalar(
        select(Timesheet)
        .options(
            joinedload(Timesheet.project),
            selectinload(Timesheet.approval_history),
        )
        .where(Timesheet.id == timesheet_id)
    )
    if not timesheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Timesheet entry not found.",
        )
    return timesheet


def get_timesheet_approval_detail(
    db: Session,
    timesheet_id: int,
    current_user: User,
) -> TimesheetApprovalDetailResponse:
    timesheet = _get_timesheet_with_history(db, timesheet_id)
    _authorize_timesheet_approval_view(timesheet, current_user)
    return TimesheetApprovalDetailResponse(
        timesheet=TimesheetResponse.model_validate(timesheet),
        approval_history=[
            ApprovalHistoryResponse.model_validate(h) for h in timesheet.approval_history
        ],
    )


def get_approval_history(
    db: Session,
    timesheet_id: int,
    current_user: User,
) -> list[ApprovalHistoryResponse]:
    timesheet = _get_timesheet_with_history(db, timesheet_id)
    _authorize_timesheet_approval_view(timesheet, current_user)
    return [ApprovalHistoryResponse.model_validate(h) for h in timesheet.approval_history]


def _process_decision(
    db: Session,
    timesheet_id: int,
    current_user: User,
    action: ApprovalAction,
    comments: str | None,
) -> ApprovalActionResponse:
    timesheet = db.scalar(
        select(Timesheet)
        .options(joinedload(Timesheet.project))
        .where(Timesheet.id == timesheet_id)
    )
    if not timesheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Timesheet entry not found.",
        )

    if timesheet.project.project_manager_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned Project Manager can approve or reject this timesheet.",
        )

    if timesheet.employee_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Managers cannot approve or reject their own timesheets.",
        )

    if timesheet.status != TimesheetStatus.SUBMITTED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only SUBMITTED timesheets can be approved or rejected.",
        )

    new_status = (
        TimesheetStatus.APPROVED.value
        if action == ApprovalAction.APPROVED
        else TimesheetStatus.REJECTED.value
    )
    cleaned_comments = comments.strip() if comments else None

    try:
        timesheet.status = new_status
        history_record = ApprovalHistory(
            timesheet=timesheet,
            approver=current_user,
            action=action.value,
            comments=cleaned_comments,
        )
        timesheet.approval_history.append(history_record)
        db.commit()
        db.refresh(timesheet)
        db.refresh(history_record)
    except Exception:
        db.rollback()
        raise

    verb = "approved" if action == ApprovalAction.APPROVED else "rejected"
    return ApprovalActionResponse(
        message=f"Timesheet {verb} successfully.",
        timesheet=TimesheetResponse.model_validate(timesheet),
        approval_record=ApprovalHistoryResponse.model_validate(history_record),
    )


def approve_timesheet(
    db: Session,
    timesheet_id: int,
    current_user: User,
    payload: ApprovalRequest,
) -> ApprovalActionResponse:
    return _process_decision(
        db,
        timesheet_id=timesheet_id,
        current_user=current_user,
        action=ApprovalAction.APPROVED,
        comments=payload.comments,
    )


def reject_timesheet(
    db: Session,
    timesheet_id: int,
    current_user: User,
    payload: RejectRequest,
) -> ApprovalActionResponse:
    return _process_decision(
        db,
        timesheet_id=timesheet_id,
        current_user=current_user,
        action=ApprovalAction.REJECTED,
        comments=payload.comments,
    )
