import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import ClaimStatus


class ClaimEvidenceItem(BaseModel):
    evidence_id: str
    original_filename: str
    mime_type: str
    size_bytes: int
    url: str | None = None


class ClaimCreateRequest(BaseModel):
    match_id: uuid.UUID
    explanation: str = Field(min_length=10, max_length=4000)


class ClaimReviewRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT", "REQUEST_MORE_INFO"]
    reviewer_notes: str | None = Field(default=None, max_length=2000)
    rejection_reason: str | None = Field(default=None, max_length=2000)


class ClaimResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    match_id: uuid.UUID
    claimant_id: uuid.UUID
    claimant_name: str | None = None
    explanation: str
    additional_info_response: str | None = None
    status: ClaimStatus
    reviewed_by: uuid.UUID | None = None
    reviewer_notes: str | None = None
    rejection_reason: str | None = None
    reviewed_at: datetime | None = None
    evidence_items: list[ClaimEvidenceItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PaginatedClaimsResponse(BaseModel):
    items: list[ClaimResponse]
    total: int
    page: int
    page_size: int
