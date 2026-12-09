from collections import defaultdict
from datetime import date
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from database.databasemanager import utc_now
from dtos.auth_dto import MessageResponse
from dtos.timesheet_dto import (
    DailyEffortRequest,
    MonthlyTimesheetResponse,
    SubmitWeekRequest,
    SubmitWeekResponse,
    TimesheetCreateRequest,
    TimesheetResponse,
    TimesheetUpdateRequest,
    WeeklyTimesheetResponse,
)
from helpers.constants import (
    MAX_DAILY_HOURS,
    MAX_WEEKLY_HOURS,
    TimesheetStatus,
    UserRole,
)
from helpers.date_helper import get_month_bounds, get_week_bounds
from models.project_model import Project
from models.timesheet_model import Timesheet
from models.user_model import User


def _validate_project_and_swon(
    db: Session,
    project_id: int,
    swon_won_number: str,
    project: Project | None = None,
) -> Project:
    target_project = project or db.get(Project, project_id)
    if not target_project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )
    if not target_project.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot log timesheet against an inactive project.",
        )
    if swon_won_number.strip() != target_project.swon_won_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SWON/WON number does not match the selected project.",
        )
    return target_project


def _validate_employee_assignment(
    current_user: User,
    project_id: int,
) -> None:
    assignment = current_user.employee_assignment
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No project is assigned to this employee. Ask an Admin to assign one.",
        )
    if assignment.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Employees can only log time against their assigned project.",
        )


def _validate_daily_hours(
    db: Session,
    employee_id: int,
    work_date: date,
    hours: float,
    exclude_timesheet_id: int | None = None,
) -> None:
    stmt = select(func.coalesce(func.sum(Timesheet.worked_hours), 0.0)).where(
        Timesheet.employee_id == employee_id,
        Timesheet.work_date == work_date,
    )
    if exclude_timesheet_id is not None:
        stmt = stmt.where(Timesheet.id != exclude_timesheet_id)

    existing_hours = float(db.scalar(stmt) or 0.0)
    if existing_hours + hours > MAX_DAILY_HOURS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Total worked hours for {work_date.isoformat()} cannot exceed {MAX_DAILY_HOURS} hours.",
        )


def _get_entries_for_range(
    db: Session,
    employee_id: int,
    start_date: date,
    end_date: date,
) -> list[Timesheet]:
    return list(
        db.scalars(
            select(Timesheet)
            .where(
                Timesheet.employee_id == employee_id,
                Timesheet.work_date >= start_date,
                Timesheet.work_date <= end_date,
            )
            .order_by(Timesheet.work_date.asc(), Timesheet.id.asc())
        ).all()
    )


def create_timesheet(
    db: Session,
    current_user: User,
    payload: TimesheetCreateRequest,
) -> TimesheetResponse:
    if current_user.role == UserRole.EMPLOYEE.value:
        _validate_employee_assignment(current_user, payload.project_id)
    project = _validate_project_and_swon(db, payload.project_id, payload.swon_won_number)
    _validate_daily_hours(db, current_user.id, payload.work_date, payload.worked_hours)

    entry = Timesheet(
        employee=current_user,
        project=project,
        work_date=payload.work_date,
        swon_won_number=payload.swon_won_number.strip(),
        is_billable=payload.is_billable,
        task=payload.task.strip(),
        worked_hours=payload.worked_hours,
        comments=payload.comments.strip() if payload.comments else None,
        status=TimesheetStatus.DRAFT.value,
    )
    try:
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return TimesheetResponse.model_validate(entry)
    except Exception:
        db.rollback()
        raise


def create_daily_effort(
    db: Session,
    current_user: User,
    payload: DailyEffortRequest,
    work_date: date | None = None,
) -> TimesheetResponse:
    assignment = current_user.employee_assignment
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No project is assigned to this employee. Ask an Admin to assign one.",
        )

    project = _validate_project_and_swon(
        db,
        assignment.project_id,
        assignment.project.swon_won_number,
        project=assignment.project,
    )
    entry_date = work_date or date.today()
    _validate_daily_hours(db, current_user.id, entry_date, payload.worked_hours)
    entry = Timesheet(
        employee=current_user,
        project=project,
        work_date=entry_date,
        swon_won_number=project.swon_won_number,
        is_billable=True,
        task="Daily effort",
        worked_hours=payload.worked_hours,
        status=TimesheetStatus.DRAFT.value,
    )
    try:
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return TimesheetResponse.model_validate(entry)
    except Exception:
        db.rollback()
        raise


def get_timesheets(
    db: Session,
    current_user: User,
    employee_id: int | None = None,
    project_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    status_filter: TimesheetStatus | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[TimesheetResponse]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date cannot be after end_date.",
        )

    if current_user.role == UserRole.ADMIN.value:
        target_employee_id = employee_id
    else:
        if employee_id is not None and employee_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view your own timesheet entries.",
            )
        target_employee_id = current_user.id

    stmt = select(Timesheet)
    if target_employee_id is not None:
        stmt = stmt.where(Timesheet.employee_id == target_employee_id)
    if project_id is not None:
        stmt = stmt.where(Timesheet.project_id == project_id)
    if start_date is not None:
        stmt = stmt.where(Timesheet.work_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(Timesheet.work_date <= end_date)
    if status_filter is not None:
        stmt = stmt.where(Timesheet.status == status_filter.value)

    entries = db.scalars(
        stmt.order_by(Timesheet.work_date.desc(), Timesheet.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return [TimesheetResponse.model_validate(e) for e in entries]


def get_timesheet_by_id(
    db: Session,
    timesheet_id: int,
    current_user: User,
) -> TimesheetResponse:
    entry = db.scalar(
        select(Timesheet)
        .options(joinedload(Timesheet.project))
        .where(Timesheet.id == timesheet_id)
    )
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Timesheet entry not found.",
        )

    if entry.employee_id == current_user.id or current_user.role == UserRole.ADMIN.value:
        return TimesheetResponse.model_validate(entry)

    if (
        current_user.role == UserRole.PROJECT_MANAGER.value
        and entry.project.project_manager_id == current_user.id
        and entry.status != TimesheetStatus.DRAFT.value
    ):
        return TimesheetResponse.model_validate(entry)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to view this timesheet entry.",
    )


def update_timesheet(
    db: Session,
    timesheet_id: int,
    current_user: User,
    payload: TimesheetUpdateRequest,
) -> TimesheetResponse:
    entry = db.get(Timesheet, timesheet_id)
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Timesheet entry not found.",
        )

    if entry.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own timesheet entries.",
        )

    if entry.status not in {TimesheetStatus.DRAFT.value, TimesheetStatus.REJECTED.value}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only DRAFT or REJECTED timesheet entries can be modified.",
        )

    new_project_id = payload.project_id if payload.project_id is not None else entry.project_id
    new_swon = payload.swon_won_number if payload.swon_won_number is not None else entry.swon_won_number
    new_work_date = payload.work_date if payload.work_date is not None else entry.work_date
    new_hours = payload.worked_hours if payload.worked_hours is not None else entry.worked_hours

    if current_user.role == UserRole.EMPLOYEE.value:
        _validate_employee_assignment(current_user, new_project_id)
    _validate_project_and_swon(db, new_project_id, new_swon)
    _validate_daily_hours(
        db,
        current_user.id,
        new_work_date,
        new_hours,
        exclude_timesheet_id=entry.id,
    )

    entry.project_id = new_project_id
    entry.swon_won_number = new_swon.strip()
    entry.work_date = new_work_date
    entry.worked_hours = new_hours

    if payload.is_billable is not None:
        entry.is_billable = payload.is_billable
    if payload.task is not None:
        entry.task = payload.task.strip()
    if payload.comments is not None:
        entry.comments = payload.comments.strip()

    try:
        db.commit()
        db.refresh(entry)
        return TimesheetResponse.model_validate(entry)
    except Exception:
        db.rollback()
        raise


def delete_timesheet(db: Session, timesheet_id: int, current_user: User) -> MessageResponse:
    entry = db.get(Timesheet, timesheet_id)
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Timesheet entry not found.",
        )

    if entry.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own timesheet entries.",
        )

    if entry.status != TimesheetStatus.DRAFT.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only DRAFT timesheet entries can be deleted.",
        )

    try:
        db.delete(entry)
        db.commit()
        return MessageResponse(message="Timesheet entry deleted successfully.")
    except Exception:
        db.rollback()
        raise


def get_weekly_timesheet(
    db: Session,
    current_user: User,
    week_start: date | None = None,
) -> WeeklyTimesheetResponse:
    monday, sunday = get_week_bounds(week_start)
    entries = _get_entries_for_range(db, current_user.id, monday, sunday)
    total_hours = round(sum(e.worked_hours for e in entries), 2)
    return WeeklyTimesheetResponse(
        week_start=monday,
        week_end=sunday,
        total_hours=total_hours,
        entries=[TimesheetResponse.model_validate(e) for e in entries],
    )


def get_monthly_timesheet(
    db: Session,
    current_user: User,
    year: int | None = None,
    month: int | None = None,
) -> MonthlyTimesheetResponse:
    first_day, last_day = get_month_bounds(year, month)
    entries = _get_entries_for_range(db, current_user.id, first_day, last_day)
    total_hours = round(sum(e.worked_hours for e in entries), 2)
    return MonthlyTimesheetResponse(
        year=first_day.year,
        month=first_day.month,
        total_hours=total_hours,
        entries=[TimesheetResponse.model_validate(e) for e in entries],
    )


def submit_week(
    db: Session,
    current_user: User,
    payload: SubmitWeekRequest,
) -> SubmitWeekResponse:
    monday, sunday = get_week_bounds(payload.week_start)
    week_entries = list(
        db.scalars(
            select(Timesheet)
            .options(joinedload(Timesheet.project))
            .where(
                Timesheet.employee_id == current_user.id,
                Timesheet.work_date >= monday,
                Timesheet.work_date <= sunday,
            )
            .order_by(Timesheet.work_date.asc(), Timesheet.id.asc())
        ).all()
    )

    eligible_entries = [
        e
        for e in week_entries
        if e.status in {TimesheetStatus.DRAFT.value, TimesheetStatus.REJECTED.value}
    ]
    if not eligible_entries:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No eligible DRAFT or REJECTED timesheet entries found for the specified week.",
        )

    # Validate all entries in the week before mutating any state (atomic validation)
    daily_totals: dict[date, float] = defaultdict(float)
    weekly_total = 0.0
    for entry in week_entries:
        daily_totals[entry.work_date] += entry.worked_hours
        weekly_total += entry.worked_hours

    for day, day_hours in daily_totals.items():
        if day_hours > MAX_DAILY_HOURS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Daily hours for {day.isoformat()} exceed {MAX_DAILY_HOURS} hours.",
            )

    if weekly_total <= 0 or weekly_total > MAX_WEEKLY_HOURS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Weekly total hours ({round(weekly_total, 2)}) must be greater than 0 and at most {MAX_WEEKLY_HOURS} hours.",
        )

    for entry in eligible_entries:
        _validate_project_and_swon(
            db,
            entry.project_id,
            entry.swon_won_number,
            project=entry.project,
        )

    submitted_at = utc_now()
    try:
        for entry in eligible_entries:
            entry.status = TimesheetStatus.SUBMITTED.value
            entry.submitted_at = submitted_at
        db.commit()
        for entry in eligible_entries:
            db.refresh(entry)
    except Exception:
        db.rollback()
        raise

    return SubmitWeekResponse(
        message="Weekly timesheet submitted successfully.",
        week_start=monday,
        week_end=sunday,
        submitted_count=len(eligible_entries),
        total_hours=round(sum(e.worked_hours for e in eligible_entries), 2),
        entries=[TimesheetResponse.model_validate(e) for e in eligible_entries],
    )


def get_submission_history(
    db: Session,
    current_user: User,
    skip: int = 0,
    limit: int = 100,
) -> list[TimesheetResponse]:
    entries = db.scalars(
        select(Timesheet)
        .where(
            Timesheet.employee_id == current_user.id,
            Timesheet.status.in_([
                TimesheetStatus.SUBMITTED.value,
                TimesheetStatus.APPROVED.value,
                TimesheetStatus.REJECTED.value,
            ]),
        )
        .order_by(Timesheet.submitted_at.desc(), Timesheet.work_date.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return [TimesheetResponse.model_validate(e) for e in entries]
