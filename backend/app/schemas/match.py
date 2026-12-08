import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import ConfidenceTier, MatchStatus
from app.schemas.report import ReportPublicResponse


class MatchResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    lost_report_id: uuid.UUID
    found_report_id: uuid.UUID
    image_score: float
    text_score: float
    location_score: float
    category_score: float
    date_score: float
    final_score: float
    confidence_tier: ConfidenceTier
    match_status: MatchStatus
    explanation: dict[str, Any]
    reviewer_notes: str | None = None
    disclaimer: str = "AI similarity score is a ranking signal and does not establish ownership."
    lost_report: ReportPublicResponse | None = None
    found_report: ReportPublicResponse | None = None
    created_at: datetime
    updated_at: datetime


class MatchReviewRequest(BaseModel):
    match_status: MatchStatus
    reviewer_notes: str | None = Field(default=None, max_length=2000)


class PaginatedMatchesResponse(BaseModel):
    items: list[MatchResponse]
    total: int
    page: int
    page_size: int
