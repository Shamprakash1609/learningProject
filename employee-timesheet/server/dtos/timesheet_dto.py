from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field

from helpers.constants import MAX_DAILY_HOURS, TimesheetStatus


class TimesheetCreateRequest(BaseModel):
    project_id: int = Field(..., gt=0)
    work_date: date
    swon_won_number: str = Field(..., min_length=2, max_length=50)
    is_billable: bool = True
    task: str = Field(..., min_length=2, max_length=255)
    worked_hours: float = Field(..., gt=0, le=MAX_DAILY_HOURS)
    comments: str | None = Field(default=None, max_length=1000)


class DailyEffortRequest(BaseModel):
    worked_hours: float = Field(..., gt=0, le=MAX_DAILY_HOURS)


class TimesheetUpdateRequest(BaseModel):
    project_id: int | None = Field(default=None, gt=0)
    work_date: date | None = None
    swon_won_number: str | None = Field(default=None, min_length=2, max_length=50)
    is_billable: bool | None = None
    task: str | None = Field(default=None, min_length=2, max_length=255)
    worked_hours: float | None = Field(default=None, gt=0, le=MAX_DAILY_HOURS)
    comments: str | None = Field(default=None, max_length=1000)


class SubmitWeekRequest(BaseModel):
    week_start: date | None = None


class TimesheetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    project_id: int
    work_date: date
    swon_won_number: str
    is_billable: bool
    task: str
    worked_hours: float
    comments: str | None
    status: TimesheetStatus
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    employee_name: str
    project_name: str
    project_type: str
    project_manager_id: int
    project_manager_name: str


class WeeklyTimesheetResponse(BaseModel):
    week_start: date
    week_end: date
    total_hours: float
    entries: list[TimesheetResponse]


class MonthlyTimesheetResponse(BaseModel):
    year: int
    month: int
    total_hours: float
    entries: list[TimesheetResponse]


class SubmitWeekResponse(BaseModel):
    message: str
    week_start: date
    week_end: date
    submitted_count: int
    total_hours: float
    entries: list[TimesheetResponse]
