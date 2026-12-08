import time
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.agents.state import ReportWorkflowState
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent
from app.models.enums import ImageProcessingStatus, ReportStatus, ReportType
from app.models.report import Report, ReportImage, ReportTextEmbedding


def candidate_retrieval_node(state: ReportWorkflowState) -> ReportWorkflowState:
    if state.get("fatal_error"):
        return state

    t0 = time.perf_counter()
    settings = get_settings()
    report_id = uuid.UUID(state["report_id"])
    agent_run_id = uuid.UUID(state["agent_run_id"])
    candidate_ids: list[str] = []
    seen: set[uuid.UUID] = set()

    with SessionLocal() as db:
        source = db.scalar(select(Report).where(Report.id == report_id))
        if source is None:
            return {**state, "candidate_ids": []}

        target_type = ReportType.FOUND if source.report_type == ReportType.LOST else ReportType.LOST
        eligible_statuses = [ReportStatus.ACTIVE, ReportStatus.MATCHED, ReportStatus.CLAIM_PENDING]
        window_delta = timedelta(days=settings.CANDIDATE_TIME_WINDOW_DAYS)

        if source.report_type == ReportType.LOST:
            # Found items typically occur on/after lost time (with 24h tolerance)
            min_dt = source.event_datetime - timedelta(hours=24)
            max_dt = source.event_datetime + window_delta
        else:
            min_dt = source.event_datetime - window_delta
            max_dt = source.event_datetime + timedelta(hours=24)

        base_filter = (
            Report.organization_id == source.organization_id,
            Report.report_type == target_type,
            Report.status.in_(eligible_statuses),
            Report.deleted_at.is_(None),
            Report.event_datetime >= min_dt,
            Report.event_datetime <= max_dt,
        )

        # 1. Visual ANN retrieval via pgvector cosine distance
        source_images = db.scalars(
            select(ReportImage).where(
                ReportImage.report_id == source.id,
                ReportImage.processing_status == ImageProcessingStatus.COMPLETED,
                ReportImage.image_embedding.is_not(None),
            )
        ).all()

        for img in source_images:
            if img.image_embedding is None:
                continue
            img_candidates = db.scalars(
                select(Report.id)
                .join(ReportImage, ReportImage.report_id == Report.id)
                .where(
                    *base_filter,
                    ReportImage.processing_status == ImageProcessingStatus.COMPLETED,
                    ReportImage.image_embedding.is_not(None),
                )
                .order_by(ReportImage.image_embedding.cosine_distance(img.image_embedding))
                .limit(settings.CANDIDATE_VECTOR_TOP_K)
            ).all()
            for cid in img_candidates:
                if cid not in seen:
                    seen.add(cid)
                    candidate_ids.append(str(cid))

        # 2. Semantic text ANN retrieval via pgvector cosine distance
        source_text = db.scalar(select(ReportTextEmbedding).where(ReportTextEmbedding.report_id == source.id))
        if source_text is not None:
            txt_candidates = db.scalars(
                select(Report.id)
                .join(ReportTextEmbedding, ReportTextEmbedding.report_id == Report.id)
                .where(*base_filter)
                .order_by(ReportTextEmbedding.embedding.cosine_distance(source_text.embedding))
                .limit(settings.CANDIDATE_VECTOR_TOP_K)
            ).all()
            for cid in txt_candidates:
                if cid not in seen:
                    seen.add(cid)
                    candidate_ids.append(str(cid))

        duration_ms = int((time.perf_counter() - t0) * 1000)
        db.add(
            AgentEvent(
                agent_run_id=agent_run_id,
                node_name="candidate_retrieval",
                event_type="NODE_COMPLETED",
                execution_status="SUCCESS",
                duration_ms=duration_ms,
                safe_metadata={
                    "target_type": target_type.value,
                    "candidate_count": len(candidate_ids),
                },
            )
        )
        db.commit()

    return {**state, "candidate_ids": candidate_ids}
