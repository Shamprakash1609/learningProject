from datetime import date
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from database.databasemanager import get_db
from dtos.report_dto import (
    AdminOverviewReportResponse,
    EmployeePeriodReportResponse,
    ManagerProjectReportResponse,
    MissingTimesheetsReportResponse,
    PendingApprovalsReportResponse,
)
from helpers.constants import UserRole
from middleware.auth_middleware import get_current_user, require_roles
from models.user_model import User
from services import report_service

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get(
    "/employee/weekly",
    response_model=EmployeePeriodReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_employee_weekly_report(
    week_start: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return report_service.get_employee_weekly_report(db, current_user, week_start=week_start)


@router.get(
    "/employee/monthly",
    response_model=EmployeePeriodReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_employee_monthly_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return report_service.get_employee_monthly_report(db, current_user, year=year, month=month)


@router.get(
    "/manager/project-summary",
    response_model=ManagerProjectReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_manager_project_summary(
    project_id: int | None = Query(default=None, gt=0),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return report_service.get_manager_project_summary(
        db,
        current_user,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/manager/pending-approvals",
    response_model=PendingApprovalsReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_manager_pending_approvals(
    project_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(require_roles(UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return report_service.get_manager_pending_approvals(db, current_user, project_id=project_id)


@router.get(
    "/manager/missing-timesheets",
    response_model=MissingTimesheetsReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_manager_missing_timesheets(
    week_start: date | None = Query(default=None),
    project_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(require_roles(UserRole.PROJECT_MANAGER)),
    db: Session = Depends(get_db),
):
    return report_service.get_manager_missing_timesheets(
        db,
        current_user,
        week_start=week_start,
        project_id=project_id,
    )


@router.get(
    "/admin/overview",
    response_model=AdminOverviewReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_admin_overview(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    project_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return report_service.get_admin_overview(
        db,
        start_date=start_date,
        end_date=end_date,
        project_id=project_id,
    )


@router.get(
    "/admin/missing-timesheets",
    response_model=MissingTimesheetsReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_admin_missing_timesheets(
    week_start: date | None = Query(default=None),
    project_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return report_service.get_admin_missing_timesheets(
        db,
        week_start=week_start,
        project_id=project_id,
    )


@router.get(
    "/admin/pending-approvals",
    response_model=PendingApprovalsReportResponse,
    status_code=status.HTTP_200_OK,
)
def get_admin_pending_approvals(
    project_id: int | None = Query(default=None, gt=0),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return report_service.get_admin_pending_approvals(db, project_id=project_id)
