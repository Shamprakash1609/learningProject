from datetime import date
from pydantic import BaseModel

from dtos.timesheet_dto import TimesheetResponse


class EmployeePeriodReportResponse(BaseModel):
    period_start: date
    period_end: date
    total_hours: float
    billable_hours: float
    non_billable_hours: float
    approved_hours: float
    pending_hours: float
    rejected_hours: float
    draft_hours: float
    rejected_entries: list[TimesheetResponse]
    submission_history: list[TimesheetResponse]


class ProjectSummaryItem(BaseModel):
    project_id: int
    project_name: str
    project_code: str
    total_hours: float
    billable_hours: float
    non_billable_hours: float
    approved_count: int
    pending_count: int
    rejected_count: int
    draft_count: int


class EmployeeHoursItem(BaseModel):
    employee_id: int
    employee_name: str
    employee_email: str
    total_hours: float
    billable_hours: float
    approved_hours: float
    pending_hours: float


class ManagerProjectReportResponse(BaseModel):
    total_hours: float
    billable_hours: float
    non_billable_hours: float
    approved_count: int
    pending_count: int
    rejected_count: int
    project_summaries: list[ProjectSummaryItem]
    employee_hours: list[EmployeeHoursItem]


class AdminOverviewReportResponse(BaseModel):
    total_hours: float
    billable_hours: float
    non_billable_hours: float
    approved_count: int
    pending_count: int
    rejected_count: int
    draft_count: int
    project_summaries: list[ProjectSummaryItem]
    employee_hours: list[EmployeeHoursItem]


class PendingApprovalsReportResponse(BaseModel):
    pending_count: int
    entries: list[TimesheetResponse]


class MissingTimesheetEmployeeItem(BaseModel):
    employee_id: int
    employee_name: str
    employee_email: str
    project_ids: list[int]
    project_names: list[str]


class MissingTimesheetsReportResponse(BaseModel):
    week_start: date
    week_end: date
    missing_count: int
    missing_employees: list[MissingTimesheetEmployeeItem]
