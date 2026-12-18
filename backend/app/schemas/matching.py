from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ExcludedCandidate(BaseModel):
    id: int
    name: str
    status: str | None
    reasons: list[str]


class AmbulanceRecommendation(BaseModel):
    id: int
    vehicle_number: str
    hospital_id: int | None
    status: str
    score: float
    distance_km: float
    location_updated_at: datetime
    road_distance_km: float | None = None
    estimated_travel_minutes: float | None = None
    estimated_route_data: bool = False
    reasons: list[str]
    warnings: list[str]


class HospitalRecommendation(BaseModel):
    id: int
    name: str
    address: str | None
    status: str
    emergency_department_status: str
    operational_data_updated_at: datetime
    road_distance_km: float | None = None
    estimated_travel_minutes: float | None = None
    estimated_route_data: bool = False
    facilities: list[str] | None
    score: float
    distance_km: float
    reasons: list[str]
    warnings: list[str]


class MatchingResponseBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    incident_id: int
    incident_status: str
    assessment_id: int | None
    excluded_candidates: list[ExcludedCandidate]
    warnings: list[str]
    disclaimer: str
    generated_at: datetime


class AmbulanceMatchingResponse(MatchingResponseBase):
    recommendations: list[AmbulanceRecommendation]


class HospitalMatchingResponse(MatchingResponseBase):
    recommendations: list[HospitalRecommendation]


class RescueMatchingResponse(BaseModel):
    incident_id: int
    incident_status: str
    assessment_id: int | None
    ambulance_recommendations: list[AmbulanceRecommendation]
    hospital_recommendations: list[HospitalRecommendation]
    excluded_ambulances: list[ExcludedCandidate]
    excluded_hospitals: list[ExcludedCandidate]
    warnings: list[str]
    disclaimer: str
    generated_at: datetime
