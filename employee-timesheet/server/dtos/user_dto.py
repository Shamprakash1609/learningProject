from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from helpers.constants import UserRole


class UserCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = UserRole.EMPLOYEE
    project_id: int | None = Field(default=None, gt=0)


class UserUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: UserRole | None = None
    is_active: bool | None = None
    project_id: int | None = Field(default=None, gt=0)


class ProjectAssignmentResponse(BaseModel):
    project_id: int
    project_name: str
    project_code: str
    project_type: str
    swon_won_number: str
    project_manager_id: int
    project_manager_name: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
    assignment: ProjectAssignmentResponse | None
