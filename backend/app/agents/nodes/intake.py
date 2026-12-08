import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.agents.state import ReportWorkflowState
from app.ai.runtime import model_registry
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent, AgentRun
from app.models.enums import ReportStatus, WorkflowStatus
from app.models.report import Report, ReportImage


def intake_node(state: ReportWorkflowState) -> ReportWorkflowState:
    t0 = time.perf_counter()
    report_id = uuid.UUID(state["report_id"])
    workflow_id = state["workflow_id"]

    with SessionLocal() as db:
        report = db.scalar(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))
        if report is None:
            return {
                **state,
                "fatal_error": f"Report {report_id} not found or deleted",
                "workflow_status": WorkflowStatus.FAILED.value,
            }

        agent_run = db.scalar(select(AgentRun).where(AgentRun.workflow_id == workflow_id))
        if agent_run is None:
            agent_run = AgentRun(
                workflow_id=workflow_id,
                organization_id=report.organization_id,
                report_id=report.id,
                workflow_type="REPORT_MATCHING",
                workflow_status=WorkflowStatus.RUNNING,
                started_at=datetime.now(UTC),
            )
            db.add(agent_run)
            db.flush()
        else:
            agent_run.workflow_status = WorkflowStatus.RUNNING
            agent_run.started_at = agent_run.started_at or datetime.now(UTC)

        if report.status not in (ReportStatus.RECOVERED, ReportStatus.ARCHIVED):
            report.status = ReportStatus.PROCESSING
            report.processing_error = None

        model_registry.initialize()
        status_snapshot = model_registry.get_status()
        agent_run.model_versions = {
            "device": status_snapshot["device"],
            "clip": status_snapshot["models"]["clip"]["model_name"],
            "clip_version": status_snapshot["models"]["clip"]["version"],
            "text": status_snapshot["models"]["text_embedding"]["model_name"],
            "text_version": status_snapshot["models"]["text_embedding"]["version"],
            "yolo": status_snapshot["models"]["yolo"]["model_name"],
        }

        image_count = len(db.scalars(select(ReportImage.id).where(ReportImage.report_id == report.id)).all())
        duration_ms = int((time.perf_counter() - t0) * 1000)

        db.add(
            AgentEvent(
                agent_run_id=agent_run.id,
                node_name="intake",
                event_type="NODE_COMPLETED",
                execution_status="SUCCESS",
                duration_ms=duration_ms,
                safe_metadata={
                    "report_number": report.report_number,
                    "report_type": report.report_type.value,
                    "image_count": image_count,
                },
            )
        )
        db.commit()

        return {
            **state,
            "organization_id": str(report.organization_id),
            "report_type": report.report_type.value,
            "agent_run_id": str(agent_run.id),
            "has_images": image_count > 0,
            "errors": list(state.get("errors", [])),
            "partial_failure": False,
        }
