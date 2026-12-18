from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.hospitals import HospitalRequestRead


class AmbulanceAssignmentCreate(BaseModel):
    ambulance_id: int = Field(gt=0)
    approved_by_user_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class HospitalSelectionCreate(BaseModel):
    hospital_id: int = Field(gt=0)
    approved_by_user_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class HospitalCallCreate(BaseModel):
    hospital_id: int = Field(gt=0)
    approved_by_user_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class HospitalCallStatusUpdate(BaseModel):
    status: Literal["initiated", "answered", "failed", "unavailable"]
    response_notes: str | None = Field(default=None, max_length=5000)


class RescueProgressUpdate(BaseModel):
    status: Literal[
        "assigned",
        "en_route",
        "arrived",
        "transporting",
        "completed",
        "cancelled",
    ]
    approved_by_user_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class RescueAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    ambulance_id: int
    hospital_id: int | None
    assigned_by_user_id: int | None
    status: str
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class HospitalCallRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    hospital_id: int
    status: str
    notes: str | None
    response_notes: str | None
    approved_by_user_id: int | None
    approved_at: datetime | None
    initiated_at: datetime | None
    answered_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CoordinationEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    event_type: str
    status: str | None
    actor_user_id: int | None
    details: dict | None
    created_at: datetime


class CoordinationOverview(BaseModel):
    incident_id: int
    assignments: list[RescueAssignmentRead]
    hospital_calls: list[HospitalCallRead]
    timeline: list[CoordinationEventRead]
    hospital_requests: list[HospitalRequestRead] = Field(default_factory=list)
