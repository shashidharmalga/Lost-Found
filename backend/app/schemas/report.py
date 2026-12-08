import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import ImageProcessingStatus, ReportStatus, ReportType


class ReportCreateLostRequest(BaseModel):
    item_name: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    description: str = Field(min_length=5, max_length=4000)
    brand: str | None = Field(default=None, max_length=120)
    color: str | None = Field(default=None, max_length=80)
    location: str = Field(min_length=2, max_length=255)
    event_datetime: datetime


class ReportCreateFoundRequest(ReportCreateLostRequest):
    private_verification_description: str | None = Field(default=None, max_length=4000)
    handover_notes: str | None = Field(default=None, max_length=255)


class ReportUpdateRequest(BaseModel):
    item_name: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, min_length=5, max_length=4000)
    private_verification_description: str | None = Field(default=None, max_length=4000)
    handover_notes: str | None = Field(default=None, max_length=255)
    brand: str | None = Field(default=None, max_length=120)
    color: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, min_length=2, max_length=255)
    event_datetime: datetime | None = None
    status: ReportStatus | None = None


class ReportImagePublicResponse(BaseModel):
    id: uuid.UUID
    mime_type: str
    size_bytes: int
    processing_status: ImageProcessingStatus
    detected_objects: list[str] = Field(default_factory=list)
    caption: str | None = None
    url: str
    created_at: datetime


class ReportPublicResponse(BaseModel):
    id: uuid.UUID
    report_number: str
    organization_id: uuid.UUID
    user_id: uuid.UUID
    report_type: ReportType
    item_name: str
    category: str
    description: str
    # Private fields omitted in public representation
    handover_notes: str | None = None
    brand: str | None = None
    color: str | None = None
    location: str
    event_datetime: datetime
    status: ReportStatus
    processing_error: str | None = None
    images: list[ReportImagePublicResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ReportAdminResponse(ReportPublicResponse):
    private_verification_description: str | None = None


class ReportCreatedResponse(BaseModel):
    report: ReportPublicResponse
    workflow_id: str
    processing_status: str


class ReportProcessingStatusResponse(BaseModel):
    report_id: uuid.UUID
    report_number: str
    report_status: ReportStatus
    processing_error: str | None
    workflow_id: str | None
    workflow_status: str | None
    started_at: datetime | None
    completed_at: datetime | None
    events: list[dict[str, Any]] = Field(default_factory=list)


class PaginatedReportsResponse(BaseModel):
    items: list[ReportPublicResponse]
    total: int
    page: int
    page_size: int
