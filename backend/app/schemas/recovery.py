import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import HandoverStatus, NotificationType


class RecoveryCreateRequest(BaseModel):
    claim_id: uuid.UUID
    handover_location: str = Field(min_length=2, max_length=255)
    handover_datetime: datetime | None = None
    handover_status: HandoverStatus = HandoverStatus.SCHEDULED
    staff_notes: str | None = Field(default=None, max_length=2000)


class RecoveryUpdateRequest(BaseModel):
    handover_status: HandoverStatus
    handover_location: str | None = Field(default=None, min_length=2, max_length=255)
    handover_datetime: datetime | None = None
    staff_notes: str | None = Field(default=None, max_length=2000)


class RecoveryResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    report_id: uuid.UUID
    claim_id: uuid.UUID
    handover_status: HandoverStatus
    handover_location: str
    handover_datetime: datetime | None = None
    confirmed_by: uuid.UUID | None = None
    staff_notes: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class NotificationResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    organization_id: uuid.UUID
    title: str
    message: str
    notification_type: NotificationType
    related_entity_type: str | None = None
    related_entity_id: uuid.UUID | None = None
    read_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
