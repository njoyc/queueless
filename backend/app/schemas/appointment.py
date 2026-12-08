from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, field_validator
from app.db.models import AppointmentStatus

class AppointmentCreate(BaseModel):
    service_id: int
    start_time: datetime

    @field_validator("start_time")
    @classmethod
    def require_future_timezone_aware_time(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("start_time must include a timezone")
        if value <= datetime.now(timezone.utc):
            raise ValueError("start_time must be in the future")
        return value


class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    service_id: int
    start_time: datetime
    end_time: datetime
    status: str
    created_at: datetime

class StaffAppointmentResponse(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_email: str
    service_id: int
    service_name: str
    start_time: datetime
    end_time: datetime
    status: AppointmentStatus
    created_at: datetime
