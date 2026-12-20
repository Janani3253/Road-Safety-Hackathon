from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SmsDeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    provider: str
    status: str
    attempt_count: int
    last_error_code: str | None
    submitted_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime
