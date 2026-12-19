from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    database_url: SecretStr | None = None
    backend_port: int = 8000
    incident_verification_timeout_seconds: int = Field(default=60, ge=60, le=60)
    background_worker_poll_seconds: int = Field(default=2, ge=1, le=30)
    demo_mode_enabled: bool = False
    ambulance_max_location_age_minutes: int = Field(default=15, ge=1, le=1440)
    ambulance_max_distance_km: float = Field(default=100, gt=0, le=1000)
    hospital_max_distance_km: float = Field(default=150, gt=0, le=2000)
    hospital_data_max_age_minutes: int = Field(default=60, ge=1, le=10080)
    ambulance_availability_weight: int = Field(default=25, ge=0, le=100)
    ambulance_distance_weight: int = Field(default=65, ge=0, le=100)
    ambulance_freshness_weight: int = Field(default=10, ge=0, le=100)
    hospital_distance_weight: int = Field(default=50, ge=0, le=100)
    hospital_readiness_weight: int = Field(default=30, ge=0, le=100)
    hospital_facility_weight: int = Field(default=20, ge=0, le=100)
    cors_origins: str = (
        "http://localhost:54092,http://localhost:5173,http://127.0.0.1:5173"
    )
    jwt_secret: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = Field(default=60, ge=5, le=1440)
    admin_bootstrap_key: SecretStr | None = None
    google_maps_api_key: SecretStr | None = None
    google_places_api_key: SecretStr | None = None
    google_routes_api_key: SecretStr | None = None
    telephony_provider: str = "mock"
    telephony_api_key: SecretStr | None = None
    telephony_account_sid: SecretStr | None = None
    telephony_from_number: SecretStr | None = None
    telephony_webhook_secret: SecretStr | None = None
    sms_provider: str = "mock"
    sms_webhook_base_url: str | None = None

    model_config = SettingsConfigDict(
        env_file=BACKEND_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        if not origins:
            raise ValueError("At least one CORS origin must be configured")
        return ",".join(origins)

    @field_validator("sms_provider")
    @classmethod
    def validate_sms_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"mock", "twilio"}:
            raise ValueError("SMS_PROVIDER must be either 'mock' or 'twilio'")
        return normalized

    @field_validator("admin_bootstrap_key")
    @classmethod
    def validate_admin_bootstrap_key(
        cls, value: SecretStr | None
    ) -> SecretStr | None:
        if value is None or not value.get_secret_value().strip():
            return None
        if len(value.get_secret_value()) < 32:
            raise ValueError("ADMIN_BOOTSTRAP_KEY must be at least 32 characters")
        return value

    @model_validator(mode="after")
    def validate_matching_weights(self) -> "Settings":
        if (
            self.ambulance_availability_weight
            + self.ambulance_distance_weight
            + self.ambulance_freshness_weight
            != 100
        ):
            raise ValueError("Ambulance matching weights must total 100")
        if (
            self.hospital_distance_weight
            + self.hospital_readiness_weight
            + self.hospital_facility_weight
            != 100
        ):
            raise ValueError("Hospital matching weights must total 100")
        return self

    @property
    def allowed_cors_origins(self) -> list[str]:
        return self.cors_origins.split(",")

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url is None:
            raise RuntimeError("DATABASE_URL is not configured in backend/.env")
        return self.database_url.get_secret_value()

    @property
    def jwt_secret_value(self) -> str:
        if self.jwt_secret is None:
            raise RuntimeError("JWT_SECRET is not configured")
        return self.jwt_secret.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()

