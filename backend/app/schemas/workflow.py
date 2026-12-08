import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import WorkflowStatus


class ImageAnalysisResult(BaseModel):
    image_id: str
    success: bool
    detected_objects: list[str] = Field(default_factory=list)
    detection_confidences: list[float] = Field(default_factory=list)
    caption: str | None = None
    error: str | None = None


class TextAnalysisResult(BaseModel):
    success: bool
    normalized_text: str
    model_name: str
    model_version: str
    error: str | None = None


class CandidateScoreBreakdown(BaseModel):
    candidate_report_id: str
    image_score: float
    text_score: float
    location_score: float
    category_score: float
    date_score: float
    final_score: float
    confidence_tier: str
    reasons: list[str]


class AgentEventResponse(BaseModel):
    id: uuid.UUID
    node_name: str
    event_type: str
    execution_status: str
    duration_ms: int
    safe_metadata: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentRunResponse(BaseModel):
    id: uuid.UUID
    workflow_id: str
    organization_id: uuid.UUID
    report_id: uuid.UUID | None = None
    report_number: str | None = None
    workflow_type: str
    workflow_status: WorkflowStatus
    model_versions: dict[str, Any]
    retry_count: int
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime
    events: list[AgentEventResponse] = Field(default_factory=list)
