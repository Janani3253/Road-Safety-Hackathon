import re
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.incidents import IncidentReporterInfo


class HospitalApplicationCreate(BaseModel):
    hospital_name: str = Field(min_length=2, max_length=180)
    registration_license_id: str | None = Field(default=None, max_length=100)
    address: str = Field(min_length=3, max_length=500)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(min_length=2, max_length=20)
    phone: str = Field(min_length=8, max_length=30)
    emergency_department_phone: str = Field(min_length=8, max_length=30)
    administrator_name: str = Field(min_length=2, max_length=150)
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=12, max_length=128)
    latitude: Decimal | None = Field(
        default=None, ge=-90, le=90, max_digits=10, decimal_places=7
    )
    longitude: Decimal | None = Field(
        default=None, ge=-180, le=180, max_digits=10, decimal_places=7
    )
    facilities: list[str] = Field(default_factory=list, max_length=50)
    reported_ambulance_count: int = Field(default=0, ge=0, le=10000)
    emergency_department_status: Literal["ready", "limited", "unavailable"] | None = None

    @field_validator("phone", "emergency_department_phone")
    @classmethod
    def validate_international_phone(cls, value: str) -> str:
        normalized = value.strip().replace(" ", "").replace("-", "")
        if not re.fullmatch(r"\+[1-9]\d{7,14}", normalized):
            raise ValueError("Phone number must use international format")
        return normalized

    @field_validator(
        "hospital_name",
        "registration_license_id",
        "address",
        "city",
        "state",
        "postal_code",
        "administrator_name",
    )
    @classmethod
    def normalize_application_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Field must not be blank")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_application_password(cls, value: str) -> str:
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

    @field_validator("facilities")
    @classmethod
    def validate_application_facilities(cls, value: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(item.strip() for item in value))
        if any(not item or len(item) > 80 for item in normalized):
            raise ValueError("Each facility must contain 1 to 80 characters")
        return normalized

    @model_validator(mode="after")
    def validate_application_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together")
        return self


class HospitalApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hospital_name: str
    registration_license_id: str | None
    address: str
    city: str
    state: str
    postal_code: str
    phone: str
    emergency_department_phone: str
    administrator_name: str
    email: EmailStr
    latitude: float | None
    longitude: float | None
    facilities: list[str] | None
    reported_ambulance_count: int
    emergency_department_status: str | None
    status: Literal["pending_verification", "approved", "rejected"]
    reviewed_by_user_id: int | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


class HospitalApplicationReceipt(BaseModel):
    application_id: int
    status: Literal["pending_verification"]


class HospitalApplicationRejection(BaseModel):
    review_note: str = Field(min_length=3, max_length=2000)

    @field_validator("review_note")
    @classmethod
    def normalize_review_note(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 3:
            raise ValueError("A rejection reason is required")
        return normalized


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


class HospitalVerificationUpdate(BaseModel):
    is_verified: bool


class HospitalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    registration_license_id: str | None = None
    address: str | None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    facilities: list[str] | None
    phone: str | None = None
    emergency_department_phone: str | None = None
    reported_ambulance_count: int | None = None
    is_verified: bool = False
    latitude: float | None = None
    longitude: float | None = None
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
    reporter: IncidentReporterInfo | None = None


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
    assigned_ambulance: str | None = None
    assignment_status: str | None = None
    assignment_created_at: datetime | None = None
    ambulance_location_updated_at: datetime | None = None
    assigned_ambulance_latitude: float | None = None
    assigned_ambulance_longitude: float | None = None
    demo_tracking: bool = False
    distance_to_incident_km: float | None = None
    incident: HospitalIncidentSummary


class HospitalAmbulanceRead(BaseModel):
    id: int
    vehicle_number: str
    status: str
    latitude: float | None = None
    longitude: float | None = None
    demo_tracking: bool = False
    location_updated_at: datetime | None = None


class DemoAmbulanceCreate(BaseModel):
    vehicle_number: str = Field(min_length=8, max_length=30)
    latitude: Decimal = Field(ge=-90, le=90, max_digits=10, decimal_places=7)
    longitude: Decimal = Field(ge=-180, le=180, max_digits=10, decimal_places=7)

    @field_validator("vehicle_number")
    @classmethod
    def require_demo_vehicle_number(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not re.fullmatch(r"DEMO-[A-Z0-9-]{1,25}", normalized):
            raise ValueError("Demo vehicle numbers must start with DEMO-")
        return normalized


class HospitalAmbulanceAssignmentCreate(BaseModel):
    ambulance_id: int = Field(gt=0)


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
    available_ambulances: list[HospitalAmbulanceRead] = Field(default_factory=list)


HospitalResponseStage = Literal[
    "accepted",
    "ambulance_dispatched",
    "reached_scene",
    "patient_picked_up",
    "reached_hospital",
    "treatment_in_progress",
    "resolved",
]


class HospitalMonitoringSummary(BaseModel):
    total_incidents: int
    unassigned_incidents: int
    assigned_to_me: int
    assigned_to_others: int
    ambulances_dispatched: int
    resolved_incidents: int


class SharedHospitalIncidentRead(BaseModel):
    id: int
    status: str
    verification_status: str
    severity: str
    location_description: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    accident_type: str | None = None
    victim_count: int
    detection_source: str
    reported_at: datetime
    distance_km: float | None = None
    assignment_status: Literal["unassigned", "assigned_to_me", "assigned_to_other"]
    assigned_hospital_id: int | None = None
    assigned_hospital_name: str | None = None
    assigned_at: datetime | None = None
    response_stage: HospitalResponseStage | None = None
    response_stage_updated_at: datetime | None = None
    reporter: IncidentReporterInfo | None = None


class HospitalMonitoringOverview(BaseModel):
    hospital_id: int
    hospital_name: str
    summary: HospitalMonitoringSummary
    incidents: list[SharedHospitalIncidentRead]


class HospitalResponseStageUpdate(BaseModel):
    stage: HospitalResponseStage
    notes: str | None = Field(default=None, max_length=1000)


class HospitalReleaseIncidentRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 3:
            raise ValueError("A reason is required")
        return normalized
