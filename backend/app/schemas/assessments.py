from datetime import datetime
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.incidents import Severity


class VictimAssessmentCreate(BaseModel):
    total_victim_count: int = Field(ge=0, le=10000)
    conscious_victim_count: int = Field(default=0, ge=0, le=10000)
    unconscious_victim_count: int = Field(default=0, ge=0, le=10000)
    accident_type: str | None = Field(default=None, max_length=80)
    visible_injuries: str | None = Field(default=None, max_length=10000)
    observations: str | None = Field(default=None, max_length=10000)
    required_facilities: list[str] | None = Field(default=None, max_length=30)
    priority: Severity = Severity.medium

    @field_validator("accident_type")
    @classmethod
    def normalize_accident_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_victim_counts(self) -> "VictimAssessmentCreate":
        if self.conscious_victim_count + self.unconscious_victim_count > self.total_victim_count:
            raise ValueError(
                "Conscious and unconscious counts cannot exceed total victim count"
            )
        return self

    @model_validator(mode="after")
    def validate_required_facilities(self) -> "VictimAssessmentCreate":
        facilities = self.required_facilities
        if facilities is not None:
            normalized = [value.strip().lower() for value in facilities]
            if any(
                not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value)
                for value in normalized
            ):
                raise ValueError(
                    "Required facilities must be lowercase facility identifiers"
                )
            if len(set(normalized)) != len(normalized):
                raise ValueError("Required facilities must be unique")
            self.required_facilities = normalized
        return self


class VictimAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    assessed_by_user_id: int | None
    total_victim_count: int
    conscious_victim_count: int
    unconscious_victim_count: int
    visible_injuries: str | None
    observations: str | None
    required_facilities: list[str] | None
    assessed_at: datetime
    priority: Severity
    status: str
    summary: str | None
    created_at: datetime
    updated_at: datetime
