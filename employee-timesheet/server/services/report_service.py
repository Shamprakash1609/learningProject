from datetime import date
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from dtos.report_dto import (
    AdminOverviewReportResponse,
    EmployeeHoursItem,
    EmployeePeriodReportResponse,
    ManagerProjectReportResponse,
    MissingTimesheetEmployeeItem,
    MissingTimesheetsReportResponse,
    PendingApprovalsReportResponse,
    ProjectSummaryItem,
)
from dtos.timesheet_dto import TimesheetResponse
from helpers.constants import TimesheetStatus
from helpers.date_helper import get_month_bounds, get_week_bounds
from models.project_model import Project
from models.timesheet_model import Timesheet
from models.user_model import User


def _build_employee_period_report(
    db: Session,
    employee_id: int,
    period_start: date,
    period_end: date,
) -> EmployeePeriodReportResponse:
    entries = db.scalars(
        select(Timesheet)
        .where(
            Timesheet.employee_id == employee_id,
            Timesheet.work_date >= period_start,
            Timesheet.work_date <= period_end,
        )
        .order_by(Timesheet.work_date.asc(), Timesheet.id.asc())
    ).all()

    total_hours = round(sum(e.worked_hours for e in entries), 2)
    billable_hours = round(sum(e.worked_hours for e in entries if e.is_billable), 2)
    non_billable_hours = round(sum(e.worked_hours for e in entries if not e.is_billable), 2)
    approved_hours = round(
        sum(e.worked_hours for e in entries if e.status == TimesheetStatus.APPROVED.value), 2
    )
    pending_hours = round(
        sum(e.worked_hours for e in entries if e.status == TimesheetStatus.SUBMITTED.value), 2
    )
    rejected_hours = round(
        sum(e.worked_hours for e in entries if e.status == TimesheetStatus.REJECTED.value), 2
    )
    draft_hours = round(
        sum(e.worked_hours for e in entries if e.status == TimesheetStatus.DRAFT.value), 2
    )

    rejected_entries = [
        TimesheetResponse.model_validate(e)
        for e in entries
        if e.status == TimesheetStatus.REJECTED.value
    ]
    submission_history = [
        TimesheetResponse.model_validate(e)
        for e in entries
        if e.status != TimesheetStatus.DRAFT.value
    ]

    return EmployeePeriodReportResponse(
        period_start=period_start,
        period_end=period_end,
        total_hours=total_hours,
        billable_hours=billable_hours,
        non_billable_hours=non_billable_hours,
        approved_hours=approved_hours,
        pending_hours=pending_hours,
        rejected_hours=rejected_hours,
        draft_hours=draft_hours,
        rejected_entries=rejected_entries,
        submission_history=submission_history,
    )


def get_employee_weekly_report(
    db: Session,
    current_user: User,
    week_start: date | None = None,
) -> EmployeePeriodReportResponse:
    monday, sunday = get_week_bounds(week_start)
    return _build_employee_period_report(db, current_user.id, monday, sunday)


def get_employee_monthly_report(
    db: Session,
    current_user: User,
    year: int | None = None,
    month: int | None = None,
) -> EmployeePeriodReportResponse:
    first_day, last_day = get_month_bounds(year, month)
    return _build_employee_period_report(db, current_user.id, first_day, last_day)


def _fetch_timesheets_for_aggregation(
    db: Session,
    *,
    manager_id: int | None = None,
    project_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Timesheet]:
    stmt = select(Timesheet).options(
        joinedload(Timesheet.project),
        joinedload(Timesheet.employee),
    )
    if manager_id is not None:
        stmt = stmt.where(Timesheet.project.has(Project.project_manager_id == manager_id))
    if project_id is not None:
        stmt = stmt.where(Timesheet.project_id == project_id)
    if start_date is not None:
        stmt = stmt.where(Timesheet.work_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(Timesheet.work_date <= end_date)
    return list(
        db.scalars(stmt.order_by(Timesheet.work_date.desc(), Timesheet.id.desc())).all()
    )


def _aggregate_timesheets(
    timesheets: list[Timesheet],
) -> tuple[
    float,
    float,
    float,
    int,
    int,
    int,
    int,
    list[ProjectSummaryItem],
    list[EmployeeHoursItem],
]:
    total_hours = 0.0
    billable_hours = 0.0
    non_billable_hours = 0.0
    approved_count = 0
    pending_count = 0
    rejected_count = 0
    draft_count = 0

    project_map: dict[int, dict] = {}
    employee_map: dict[int, dict] = {}

    for ts in timesheets:
        proj = ts.project
        emp = ts.employee

        total_hours += ts.worked_hours
        if ts.is_billable:
            billable_hours += ts.worked_hours
        else:
            non_billable_hours += ts.worked_hours

        if ts.status == TimesheetStatus.APPROVED.value:
            approved_count += 1
        elif ts.status == TimesheetStatus.SUBMITTED.value:
            pending_count += 1
        elif ts.status == TimesheetStatus.REJECTED.value:
            rejected_count += 1
        else:
            draft_count += 1

        if proj.id not in project_map:
            project_map[proj.id] = {
                "project_id": proj.id,
                "project_name": proj.project_name,
                "project_code": proj.project_code,
                "total_hours": 0.0,
                "billable_hours": 0.0,
                "non_billable_hours": 0.0,
                "approved_count": 0,
                "pending_count": 0,
                "rejected_count": 0,
                "draft_count": 0,
            }
        p_acc = project_map[proj.id]
        p_acc["total_hours"] += ts.worked_hours
        if ts.is_billable:
            p_acc["billable_hours"] += ts.worked_hours
        else:
            p_acc["non_billable_hours"] += ts.worked_hours
        if ts.status == TimesheetStatus.APPROVED.value:
            p_acc["approved_count"] += 1
        elif ts.status == TimesheetStatus.SUBMITTED.value:
            p_acc["pending_count"] += 1
        elif ts.status == TimesheetStatus.REJECTED.value:
            p_acc["rejected_count"] += 1
        else:
            p_acc["draft_count"] += 1

        if emp.id not in employee_map:
            employee_map[emp.id] = {
                "employee_id": emp.id,
                "employee_name": emp.name,
                "employee_email": emp.email,
                "total_hours": 0.0,
                "billable_hours": 0.0,
                "approved_hours": 0.0,
                "pending_hours": 0.0,
            }
        e_acc = employee_map[emp.id]
        e_acc["total_hours"] += ts.worked_hours
        if ts.is_billable:
            e_acc["billable_hours"] += ts.worked_hours
        if ts.status == TimesheetStatus.APPROVED.value:
            e_acc["approved_hours"] += ts.worked_hours
        elif ts.status == TimesheetStatus.SUBMITTED.value:
            e_acc["pending_hours"] += ts.worked_hours

    project_summaries = [
        ProjectSummaryItem(
            **{
                **item,
                "total_hours": round(item["total_hours"], 2),
                "billable_hours": round(item["billable_hours"], 2),
                "non_billable_hours": round(item["non_billable_hours"], 2),
            }
        )
        for item in project_map.values()
    ]
    employee_hours = [
        EmployeeHoursItem(
            **{
                **item,
                "total_hours": round(item["total_hours"], 2),
                "billable_hours": round(item["billable_hours"], 2),
                "approved_hours": round(item["approved_hours"], 2),
                "pending_hours": round(item["pending_hours"], 2),
            }
        )
        for item in employee_map.values()
    ]

    return (
        round(total_hours, 2),
        round(billable_hours, 2),
        round(non_billable_hours, 2),
        approved_count,
        pending_count,
        rejected_count,
        draft_count,
        project_summaries,
        employee_hours,
    )


def _validate_manager_project(db: Session, project_id: int, manager_id: int) -> None:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if project.project_manager_id != manager_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view reports for projects you manage.",
        )


def _get_pending_timesheets(
    db: Session,
    *,
    manager_id: int | None = None,
    project_id: int | None = None,
    exclude_employee_id: int | None = None,
) -> list[Timesheet]:
    stmt = select(Timesheet).where(Timesheet.status == TimesheetStatus.SUBMITTED.value)
    if manager_id is not None:
        stmt = stmt.where(Timesheet.project.has(Project.project_manager_id == manager_id))
    if project_id is not None:
        stmt = stmt.where(Timesheet.project_id == project_id)
    if exclude_employee_id is not None:
        stmt = stmt.where(Timesheet.employee_id != exclude_employee_id)
    return list(
        db.scalars(stmt.order_by(Timesheet.submitted_at.asc(), Timesheet.work_date.asc())).all()
    )


def get_manager_project_summary(
    db: Session,
    current_user: User,
    project_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> ManagerProjectReportResponse:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date cannot be after end_date.",
        )
    if project_id is not None:
        _validate_manager_project(db, project_id, current_user.id)

    timesheets = _fetch_timesheets_for_aggregation(
        db,
        manager_id=current_user.id,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
    )
    (
        total_hours,
        billable_hours,
        non_billable_hours,
        approved_count,
        pending_count,
        rejected_count,
        _,
        project_summaries,
        employee_hours,
    ) = _aggregate_timesheets(timesheets)

    return ManagerProjectReportResponse(
        total_hours=total_hours,
        billable_hours=billable_hours,
        non_billable_hours=non_billable_hours,
        approved_count=approved_count,
        pending_count=pending_count,
        rejected_count=rejected_count,
        project_summaries=project_summaries,
        employee_hours=employee_hours,
    )


def get_manager_pending_approvals(
    db: Session,
    current_user: User,
    project_id: int | None = None,
) -> PendingApprovalsReportResponse:
    if project_id is not None:
        _validate_manager_project(db, project_id, current_user.id)

    entries = _get_pending_timesheets(
        db,
        manager_id=current_user.id,
        project_id=project_id,
        exclude_employee_id=current_user.id,
    )
    return PendingApprovalsReportResponse(
        pending_count=len(entries),
        entries=[TimesheetResponse.model_validate(e) for e in entries],
    )


def _compute_missing_timesheets(
    db: Session,
    week_start: date | None = None,
    manager_id: int | None = None,
    project_id: int | None = None,
) -> MissingTimesheetsReportResponse:
    monday, sunday = get_week_bounds(week_start)

    assoc_stmt = (
        select(Timesheet)
        .options(joinedload(Timesheet.employee), joinedload(Timesheet.project))
        .where(
            Timesheet.employee.has(User.is_active.is_(True)),
            Timesheet.project.has(Project.is_active.is_(True)),
        )
    )
    if manager_id is not None:
        assoc_stmt = assoc_stmt.where(
            Timesheet.project.has(Project.project_manager_id == manager_id)
        )
    if project_id is not None:
        assoc_stmt = assoc_stmt.where(Timesheet.project_id == project_id)

    associated_entries = db.scalars(
        assoc_stmt.order_by(Timesheet.project_id.asc(), Timesheet.employee_id.asc())
    ).all()

    submitted_stmt = select(Timesheet.employee_id).where(
        Timesheet.work_date >= monday,
        Timesheet.work_date <= sunday,
        Timesheet.status != TimesheetStatus.DRAFT.value,
    )
    if project_id is not None:
        submitted_stmt = submitted_stmt.where(Timesheet.project_id == project_id)
    submitted_employee_ids = set(db.scalars(submitted_stmt.distinct()).all())

    missing_by_emp: dict[int, dict] = {}
    seen_pairs: set[tuple[int, int]] = set()
    for ts in associated_entries:
        emp = ts.employee
        proj = ts.project
        if emp.id in submitted_employee_ids or (emp.id, proj.id) in seen_pairs:
            continue
        seen_pairs.add((emp.id, proj.id))
        if emp.id not in missing_by_emp:
            missing_by_emp[emp.id] = {
                "employee_id": emp.id,
                "employee_name": emp.name,
                "employee_email": emp.email,
                "project_ids": [],
                "project_names": [],
            }
        missing_by_emp[emp.id]["project_ids"].append(proj.id)
        missing_by_emp[emp.id]["project_names"].append(proj.project_name)

    missing_list = [MissingTimesheetEmployeeItem(**item) for item in missing_by_emp.values()]
    return MissingTimesheetsReportResponse(
        week_start=monday,
        week_end=sunday,
        missing_count=len(missing_list),
        missing_employees=missing_list,
    )


def get_manager_missing_timesheets(
    db: Session,
    current_user: User,
    week_start: date | None = None,
    project_id: int | None = None,
) -> MissingTimesheetsReportResponse:
    if project_id is not None:
        _validate_manager_project(db, project_id, current_user.id)
    return _compute_missing_timesheets(
        db,
        week_start=week_start,
        manager_id=current_user.id,
        project_id=project_id,
    )


def get_admin_overview(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    project_id: int | None = None,
) -> AdminOverviewReportResponse:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date cannot be after end_date.",
        )

    timesheets = _fetch_timesheets_for_aggregation(
        db,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
    )
    (
        total_hours,
        billable_hours,
        non_billable_hours,
        approved_count,
        pending_count,
        rejected_count,
        draft_count,
        project_summaries,
        employee_hours,
    ) = _aggregate_timesheets(timesheets)

    return AdminOverviewReportResponse(
        total_hours=total_hours,
        billable_hours=billable_hours,
        non_billable_hours=non_billable_hours,
        approved_count=approved_count,
        pending_count=pending_count,
        rejected_count=rejected_count,
        draft_count=draft_count,
        project_summaries=project_summaries,
        employee_hours=employee_hours,
    )


def get_admin_missing_timesheets(
    db: Session,
    week_start: date | None = None,
    project_id: int | None = None,
) -> MissingTimesheetsReportResponse:
    return _compute_missing_timesheets(db, week_start=week_start, project_id=project_id)


def get_admin_pending_approvals(
    db: Session,
    project_id: int | None = None,
) -> PendingApprovalsReportResponse:
    entries = _get_pending_timesheets(db, project_id=project_id)
    return PendingApprovalsReportResponse(
        pending_count=len(entries),
        entries=[TimesheetResponse.model_validate(e) for e in entries],
    )
