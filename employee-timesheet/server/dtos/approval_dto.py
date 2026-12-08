from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dtos.timesheet_dto import TimesheetResponse
from helpers.constants import ApprovalAction


class ApprovalRequest(BaseModel):
    comments: str | None = Field(default=None, max_length=1000)


class RejectRequest(BaseModel):
    comments: str = Field(..., min_length=1, max_length=1000)

    @field_validator("comments")
    @classmethod
    def comments_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Rejection comments cannot be blank.")
        return stripped


class ApprovalHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timesheet_id: int
    approver_id: int
    action: ApprovalAction
    comments: str | None
    action_at: datetime


class TimesheetApprovalDetailResponse(BaseModel):
    timesheet: TimesheetResponse
    approval_history: list[ApprovalHistoryResponse]


class ApprovalActionResponse(BaseModel):
    message: str
    timesheet: TimesheetResponse
    approval_record: ApprovalHistoryResponse
