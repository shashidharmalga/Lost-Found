import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.agents.graph import run_report_workflow
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.agent_audit import AgentRun
from app.models.enums import ReportStatus, WorkflowStatus
from app.models.report import Report
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@celery_app.task(
    bind=True,
    name="app.workers.tasks.process_report_workflow",
    max_retries=settings.CELERY_TASK_MAX_RETRIES,
    default_retry_delay=settings.CELERY_TASK_RETRY_BACKOFF_SECONDS,
)
def process_report_workflow(self, report_id: str, workflow_id: str) -> dict:
    """Idempotent Celery task executing the LangGraph report matching workflow."""
    report_uuid = uuid.UUID(report_id)
    with SessionLocal() as db:
        existing_run = db.scalar(select(AgentRun).where(AgentRun.workflow_id == workflow_id))
        if existing_run and existing_run.workflow_status == WorkflowStatus.COMPLETED:
            logger.info("Duplicate workflow invocation skipped", extra={"extra_data": {"workflow_id": workflow_id}})
            return {"workflow_id": workflow_id, "status": existing_run.workflow_status.value, "skipped": True}

    try:
        final_state = run_report_workflow(report_id=report_id, workflow_id=workflow_id)
        return {
            "workflow_id": workflow_id,
            "status": final_state.get("workflow_status"),
            "saved_matches": len(final_state.get("saved_match_ids", [])),
        }
    except Exception as exc:
        logger.exception(
            "Report workflow task raised unhandled exception",
            extra={"extra_data": {"report_id": report_id, "workflow_id": workflow_id}},
        )
        with SessionLocal() as db:
            run = db.scalar(select(AgentRun).where(AgentRun.workflow_id == workflow_id))
            if run:
                run.retry_count += 1
                run.workflow_status = WorkflowStatus.FAILED
                run.error_message = str(exc)
                run.completed_at = datetime.now(UTC)
            report = db.scalar(select(Report).where(Report.id == report_uuid))
            if report:
                report.status = ReportStatus.FAILED_AI
                report.processing_error = str(exc)
            db.commit()

        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=settings.CELERY_TASK_RETRY_BACKOFF_SECONDS * (self.request.retries + 1))
        raise
