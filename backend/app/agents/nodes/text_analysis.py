import time
import uuid

from sqlalchemy import select

from app.agents.state import ReportWorkflowState
from app.ai.runtime import model_registry
from app.ai.text.embedding_service import TextEmbeddingService
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent
from app.models.enums import ReportStatus, WorkflowStatus
from app.models.report import Report, ReportTextEmbedding


def text_analysis_node(state: ReportWorkflowState) -> ReportWorkflowState:
    if state.get("fatal_error"):
        return state

    t0 = time.perf_counter()
    report_id = uuid.UUID(state["report_id"])
    agent_run_id = uuid.UUID(state["agent_run_id"])
    errors = list(state.get("errors", []))

    model_registry.initialize()
    text_svc = model_registry.text_service

    with SessionLocal() as db:
        report = db.scalar(select(Report).where(Report.id == report_id))
        if report is None:
            return {**state, "fatal_error": "Report missing during text analysis", "workflow_status": WorkflowStatus.FAILED.value}

        if text_svc is None:
            err = model_registry.load_errors.get("text") or "Text embedding model unavailable"
            report.status = ReportStatus.FAILED_AI
            report.processing_error = err
            db.add(
                AgentEvent(
                    agent_run_id=agent_run_id,
                    node_name="text_analysis",
                    event_type="NODE_FAILED",
                    execution_status="FAILED",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    safe_metadata={"error": err},
                )
            )
            db.commit()
            return {
                **state,
                "text_success": False,
                "text_error": err,
                "fatal_error": err,
                "errors": errors + [err],
                "workflow_status": WorkflowStatus.FAILED.value,
            }

        try:
            public_text = TextEmbeddingService.build_public_text(
                item_name=report.item_name,
                category=report.category,
                description=report.description,
                brand=report.brand,
                color=report.color,
            )
            vector = text_svc.embed_text(public_text)
            existing = db.scalar(select(ReportTextEmbedding).where(ReportTextEmbedding.report_id == report.id))
            if existing is None:
                db.add(
                    ReportTextEmbedding(
                        report_id=report.id,
                        embedding=vector,
                        model_name=text_svc.model_name,
                        model_version=text_svc.model_version,
                    )
                )
            else:
                existing.embedding = vector
                existing.model_name = text_svc.model_name
                existing.model_version = text_svc.model_version

            duration_ms = int((time.perf_counter() - t0) * 1000)
            db.add(
                AgentEvent(
                    agent_run_id=agent_run_id,
                    node_name="text_analysis",
                    event_type="NODE_COMPLETED",
                    execution_status="SUCCESS",
                    duration_ms=duration_ms,
                    safe_metadata={
                        "model": text_svc.model_name,
                        "text_length": len(public_text),
                    },
                )
            )
            db.commit()
            return {**state, "text_success": True, "text_error": None}
        except Exception as exc:
            err = f"Text embedding generation failed: {exc}"
            report.status = ReportStatus.FAILED_AI
            report.processing_error = err
            db.add(
                AgentEvent(
                    agent_run_id=agent_run_id,
                    node_name="text_analysis",
                    event_type="NODE_FAILED",
                    execution_status="FAILED",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    safe_metadata={"error": err},
                )
            )
            db.commit()
            return {
                **state,
                "text_success": False,
                "text_error": err,
                "fatal_error": err,
                "errors": errors + [err],
                "workflow_status": WorkflowStatus.FAILED.value,
            }
