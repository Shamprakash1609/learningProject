from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ProjectCreateRequest(BaseModel):
    project_name: str = Field(..., min_length=2, max_length=150)
    project_code: str = Field(..., min_length=2, max_length=50)
    swon_won_number: str = Field(..., min_length=2, max_length=50)
    description: str | None = Field(default=None, max_length=1000)
    project_manager_id: int = Field(..., gt=0)


class ProjectUpdateRequest(BaseModel):
    project_name: str | None = Field(default=None, min_length=2, max_length=150)
    project_code: str | None = Field(default=None, min_length=2, max_length=50)
    swon_won_number: str | None = Field(default=None, min_length=2, max_length=50)
    description: str | None = Field(default=None, max_length=1000)
    project_manager_id: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_name: str
    project_code: str
    swon_won_number: str
    description: str | None
    project_manager_id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
