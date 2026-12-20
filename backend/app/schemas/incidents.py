from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IncidentStatus(str, Enum):
    reported = "reported"
    verification_pending = "verification_pending"
    verified = "verified"
    assessment_completed = "assessment_completed"
    ambulance_assigned = "ambulance_assigned"
    hospital_assigned = "hospital_assigned"
    rescue_in_progress = "rescue_in_progress"
    completed = "completed"
    cancelled = "cancelled"


class VerificationStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"
    cancelled = "cancelled"
    expired = "expired"


class Severity(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class DetectionSource(str, Enum):
    manual_report = "manual_report"
    mobile_sensor = "mobile_sensor"


class IncidentCreate(BaseModel):
    latitude: Decimal = Field(ge=-90, le=90, max_digits=10, decimal_places=7)
    longitude: Decimal = Field(ge=-180, le=180, max_digits=10, decimal_places=7)
    location_description: str | None = Field(default=None, max_length=500)
    accident_type: str | None = Field(default=None, max_length=80)
    client_request_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    victim_count: int = Field(default=0, ge=0, le=10000)
    detection_source: DetectionSource = DetectionSource.manual_report
    severity: Severity = Severity.medium
    notes: str | None = Field(default=None, max_length=10000)


class IncidentUpdate(BaseModel):
    latitude: Decimal | None = Field(default=None, ge=-90, le=90, max_digits=10, decimal_places=7)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180, max_digits=10, decimal_places=7)
    location_description: str | None = Field(default=None, max_length=500)
    accident_type: str | None = Field(default=None, max_length=80)
    victim_count: int | None = Field(default=None, ge=0, le=10000)
    detection_source: DetectionSource | None = None
    severity: Severity | None = None
    notes: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def require_update_fields(self) -> "IncidentUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one incident field must be provided")
        return self


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus


class IncidentReporterInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    phone_number: str | None = None
    email: str
    emergency_contact_name: str | None = None
    emergency_contact_relationship: str | None = None
    emergency_contact_phone: str | None = None


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: IncidentStatus
    latitude: float | None
    longitude: float | None
    location_description: str | None
    accident_type: str | None
    victim_count: int
    reported_at: datetime
    detection_source: DetectionSource
    verification_status: VerificationStatus
    verification_expires_at: datetime | None
    verified_at: datetime | None
    verification_expired_at: datetime | None
    auto_escalated_at: datetime | None = None
    cancelled_at: datetime | None
    severity: Severity
    notes: str | None
    assigned_hospital_id: int | None = None
    assigned_hospital_name: str | None = None
    assigned_at: datetime | None = None
    response_stage: str | None = None
    response_stage_updated_at: datetime | None = None
    reporter: IncidentReporterInfo | None = None
    created_at: datetime
    updated_at: datetime


class IncidentListResponse(BaseModel):
    items: list[IncidentRead]
    total: int
    limit: int
    offset: int

