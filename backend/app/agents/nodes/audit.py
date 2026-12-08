import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.agents.state import ReportWorkflowState
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent, AgentRun
from app.models.enums import WorkflowStatus


def audit_node(state: ReportWorkflowState) -> ReportWorkflowState:
    t0 = time.perf_counter()
    agent_run_id_str = state.get("agent_run_id")
    if not agent_run_id_str:
        return {**state, "workflow_status": WorkflowStatus.FAILED.value}

    agent_run_id = uuid.UUID(agent_run_id_str)
    errors = state.get("errors", [])
    fatal = state.get("fatal_error")
    partial = bool(state.get("partial_failure", False))

    if fatal:
        final_status = WorkflowStatus.FAILED
    elif partial:
        final_status = WorkflowStatus.PARTIAL_FAILURE
    else:
        final_status = WorkflowStatus.COMPLETED

    with SessionLocal() as db:
        agent_run = db.scalar(select(AgentRun).where(AgentRun.id == agent_run_id))
        if agent_run is not None:
            agent_run.workflow_status = final_status
            agent_run.completed_at = datetime.now(UTC)
            agent_run.error_message = fatal or ("; ".join(errors[:5]) if errors else None)

            db.add(
                AgentEvent(
                    agent_run_id=agent_run.id,
                    node_name="audit",
                    event_type="WORKFLOW_FINALIZED",
                    execution_status=final_status.value,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    safe_metadata={
                        "saved_matches": len(state.get("saved_match_ids", [])),
                        "error_count": len(errors),
                    },
                )
            )
            db.commit()

    return {**state, "workflow_status": final_status.value}
