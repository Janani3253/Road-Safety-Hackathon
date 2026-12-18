import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class HospitalAccountCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Name is required")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must not exceed 72 UTF-8 bytes")
        if not re.search(r"[A-Z]", value):
            raise ValueError("Password must contain an uppercase letter")
        if not re.search(r"[a-z]", value):
            raise ValueError("Password must contain a lowercase letter")
        if not re.search(r"[0-9]", value):
            raise ValueError("Password must contain a number")
        if not re.search(r"[^A-Za-z0-9]", value):
            raise ValueError("Password must contain a symbol")
        return value


class HospitalOperationalUpdate(BaseModel):
    emergency_department_status: Literal["ready", "limited", "unavailable"] | None
    facilities: list[str] = Field(max_length=50)

    @field_validator("facilities")
    @classmethod
    def validate_facilities(cls, value: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(item.strip() for item in value))
        if any(not item or len(item) > 80 for item in normalized):
            raise ValueError("Each facility must contain 1 to 80 characters")
        return normalized


class HospitalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str | None
    facilities: list[str] | None
    emergency_department_status: str | None
    operational_data_updated_at: datetime | None
    status: str


class HospitalAssessmentSummary(BaseModel):
    assessed_at: datetime
    total_victim_count: int
    conscious_victim_count: int
    unconscious_victim_count: int
    visible_injuries: str | None
    observations: str | None
    required_facilities: list[str] | None
    priority: str


class HospitalIncidentSummary(BaseModel):
    id: int
    status: str
    verification_status: str
    severity: str
    location_description: str | None
    latitude: float | None
    longitude: float | None
    accident_type: str | None
    victim_count: int
    created_at: datetime
    assessment: HospitalAssessmentSummary | None = None


class HospitalRequestCreate(BaseModel):
    hospital_id: int = Field(gt=0)
    request_notes: str | None = Field(default=None, max_length=2000)
    expires_at: datetime | None = None


class HospitalRequestResponse(BaseModel):
    decision: Literal["accepted", "rejected", "information_requested"]
    response_reason: str | None = Field(default=None, max_length=2000)
    information_request: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_decision_details(self):
        if self.decision == "rejected" and not (self.response_reason or "").strip():
            raise ValueError("A reason is required when rejecting a request")
        if self.decision == "information_requested" and not (
            self.information_request or ""
        ).strip():
            raise ValueError("A question is required when requesting information")
        return self


class HospitalRequestRead(BaseModel):
    id: int
    incident_id: int
    hospital_id: int
    hospital_name: str
    status: str
    request_notes: str | None
    response_reason: str | None
    information_request: str | None
    delivered_at: datetime | None
    responded_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    incident: HospitalIncidentSummary


class HospitalRequestOverview(BaseModel):
    incident_id: int
    hospital_requests: list[HospitalRequestRead]


class HospitalOperationsOverview(BaseModel):
    hospital: HospitalRead
    requests: list[HospitalRequestRead]
    pending_count: int
    accepted_count: int
    rejected_count: int
    information_requested_count: int
    cancelled_count: int
    expired_count: int
    currently_accepted_count: int
