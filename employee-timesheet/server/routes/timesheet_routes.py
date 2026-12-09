from datetime import date
from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from database.databasemanager import get_db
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
from helpers.constants import TimesheetStatus, UserRole
from middleware.auth_middleware import get_current_user, require_roles
from models.user_model import User
from services import timesheet_service

router = APIRouter(prefix="/timesheets", tags=["Timesheets"])


@router.post(
    "/daily",
    response_model=TimesheetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_daily_effort(
    payload: DailyEffortRequest,
    work_date: date | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.EMPLOYEE)),
    db: Session = Depends(get_db),
):
    return timesheet_service.create_daily_effort(
        db,
        current_user,
        payload,
        work_date=work_date,
    )


@router.post("/", response_model=TimesheetResponse, status_code=status.HTTP_201_CREATED)
def create_timesheet(
    payload: TimesheetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.create_timesheet(db, current_user, payload)


@router.get("/", response_model=list[TimesheetResponse], status_code=status.HTTP_200_OK)
def get_timesheets(
    employee_id: int | None = Query(default=None, gt=0),
    project_id: int | None = Query(default=None, gt=0),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    status_filter: TimesheetStatus | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.get_timesheets(
        db,
        current_user,
        employee_id=employee_id,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        status_filter=status_filter,
        skip=skip,
        limit=limit,
    )


@router.get("/weekly", response_model=WeeklyTimesheetResponse, status_code=status.HTTP_200_OK)
def get_weekly_timesheet(
    week_start: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.get_weekly_timesheet(db, current_user, week_start=week_start)


@router.get("/monthly", response_model=MonthlyTimesheetResponse, status_code=status.HTTP_200_OK)
def get_monthly_timesheet(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.get_monthly_timesheet(db, current_user, year=year, month=month)


@router.post("/submit-week", response_model=SubmitWeekResponse, status_code=status.HTTP_200_OK)
def submit_week(
    payload: SubmitWeekRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.submit_week(db, current_user, payload or SubmitWeekRequest())


@router.get("/history", response_model=list[TimesheetResponse], status_code=status.HTTP_200_OK)
def get_submission_history(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.get_submission_history(db, current_user, skip=skip, limit=limit)


@router.get("/{timesheet_id}", response_model=TimesheetResponse, status_code=status.HTTP_200_OK)
def get_timesheet_by_id(
    timesheet_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.get_timesheet_by_id(db, timesheet_id, current_user)


@router.put("/{timesheet_id}", response_model=TimesheetResponse, status_code=status.HTTP_200_OK)
def update_timesheet(
    timesheet_id: int,
    payload: TimesheetUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.update_timesheet(db, timesheet_id, current_user, payload)


@router.delete("/{timesheet_id}", response_model=MessageResponse, status_code=status.HTTP_200_OK)
def delete_timesheet(
    timesheet_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return timesheet_service.delete_timesheet(db, timesheet_id, current_user)
