from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    duration_minutes: int = Field(gt=0, le=1440)
    price: float = Field(ge=0)


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    name: str
    description: str | None
    duration_minutes: int
    price: float
    active: bool
    created_at: datetime
