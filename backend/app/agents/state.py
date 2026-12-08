from typing import Any, TypedDict


class ReportWorkflowState(TypedDict, total=False):
    workflow_id: str
    report_id: str
    organization_id: str
    report_type: str
    agent_run_id: str
    has_images: bool
    image_results: list[dict[str, Any]]
    text_success: bool
    text_error: str | None
    candidate_ids: list[str]
    saved_match_ids: list[str]
    notified_match_ids: list[str]
    errors: list[str]
    partial_failure: bool
    fatal_error: str | None
    workflow_status: str
