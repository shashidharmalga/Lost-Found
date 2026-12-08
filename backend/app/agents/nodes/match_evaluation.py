import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.state import ReportWorkflowState
from app.ai.matching.scoring import compute_weighted_match_score
from app.ai.matching.similarity import (
    cosine_similarity,
    max_pairwise_image_similarity_score,
    similarity_to_percent,
)
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent
from app.models.enums import ConfidenceTier, ImageProcessingStatus, MatchStatus, ReportStatus, ReportType
from app.models.match import Match
from app.models.report import Report
from app.services.location_service import get_location_provider


def match_evaluation_node(state: ReportWorkflowState) -> ReportWorkflowState:
    if state.get("fatal_error"):
        return state

    t0 = time.perf_counter()
    settings = get_settings()
    report_id = uuid.UUID(state["report_id"])
    agent_run_id = uuid.UUID(state["agent_run_id"])
    candidate_uuids = [uuid.UUID(cid) for cid in state.get("candidate_ids", [])]
    location_provider = get_location_provider()

    saved_match_ids: list[str] = []
    notified_match_ids: list[str] = []

    with SessionLocal() as db:
        source = db.scalar(
            select(Report)
            .options(selectinload(Report.images), selectinload(Report.text_embedding), selectinload(Report.organization))
            .where(Report.id == report_id)
        )
        if source is None:
            return {**state, "saved_match_ids": [], "notified_match_ids": []}

        src_img_vecs = [
            list(img.image_embedding)
            for img in source.images
            if img.processing_status == ImageProcessingStatus.COMPLETED and img.image_embedding is not None
        ]
        src_txt_vec = list(source.text_embedding.embedding) if source.text_embedding else None

        scored_candidates: list[tuple[Report, object]] = []
        if candidate_uuids and src_txt_vec is not None:
            candidates = db.scalars(
                select(Report)
                .options(selectinload(Report.images), selectinload(Report.text_embedding))
                .where(
                    Report.id.in_(candidate_uuids),
                    Report.organization_id == source.organization_id,
                    Report.deleted_at.is_(None),
                )
            ).all()

            for cand in candidates:
                # Guard: never compare same report type
                if cand.report_type == source.report_type:
                    continue
                if cand.text_embedding is None:
                    continue

                cand_img_vecs = [
                    list(img.image_embedding)
                    for img in cand.images
                    if img.processing_status == ImageProcessingStatus.COMPLETED and img.image_embedding is not None
                ]
                img_score = max_pairwise_image_similarity_score(src_img_vecs, cand_img_vecs)
                txt_score = similarity_to_percent(cosine_similarity(src_txt_vec, list(cand.text_embedding.embedding)))

                lost_rep = source if source.report_type == ReportType.LOST else cand
                found_rep = cand if source.report_type == ReportType.LOST else source

                loc_score, loc_reason = location_provider.score_compatibility(
                    loc_a=lost_rep.location,
                    loc_b=found_rep.location,
                    predefined_locations=lost_rep.organization.predefined_locations if lost_rep.organization else None,
                )

                score_res = compute_weighted_match_score(
                    image_score=img_score,
                    text_score=txt_score,
                    location_score=loc_score,
                    location_reason=loc_reason,
                    lost_category=lost_rep.category,
                    found_category=found_rep.category,
                    lost_dt=lost_rep.event_datetime,
                    found_dt=found_rep.event_datetime,
                )
                if score_res.final_score >= settings.THRESHOLD_WEAK_MATCH:
                    scored_candidates.append((cand, score_res))

        scored_candidates.sort(key=lambda pair: pair[1].final_score, reverse=True)
        top_candidates = scored_candidates[: settings.MAX_SAVED_MATCHES_PER_REPORT]

        for cand, score_res in top_candidates:
            lost_rep = source if source.report_type == ReportType.LOST else cand
            found_rep = cand if source.report_type == ReportType.LOST else source

            existing = db.scalar(
                select(Match).where(
                    Match.lost_report_id == lost_rep.id,
                    Match.found_report_id == found_rep.id,
                )
            )
            explanation_payload = {
                "reasons": score_res.reasons,
                "has_image_comparison": score_res.has_image_comparison,
                "weights": {
                    "image": settings.WEIGHT_IMAGE_SIMILARITY,
                    "text": settings.WEIGHT_TEXT_SIMILARITY,
                    "location": settings.WEIGHT_LOCATION_COMPATIBILITY,
                    "category": settings.WEIGHT_CATEGORY_COMPATIBILITY,
                    "date": settings.WEIGHT_DATE_COMPATIBILITY,
                },
            }

            if existing is not None:
                if existing.match_status in (MatchStatus.FALSE_POSITIVE, MatchStatus.RESOLVED, MatchStatus.DISMISSED):
                    continue
                existing.image_score = score_res.image_score
                existing.text_score = score_res.text_score
                existing.location_score = score_res.location_score
                existing.category_score = score_res.category_score
                existing.date_score = score_res.date_score
                existing.final_score = score_res.final_score
                existing.confidence_tier = score_res.confidence_tier
                existing.explanation = explanation_payload
                match_obj = existing
            else:
                match_obj = Match(
                    organization_id=source.organization_id,
                    lost_report_id=lost_rep.id,
                    found_report_id=found_rep.id,
                    image_score=score_res.image_score,
                    text_score=score_res.text_score,
                    location_score=score_res.location_score,
                    category_score=score_res.category_score,
                    date_score=score_res.date_score,
                    final_score=score_res.final_score,
                    confidence_tier=score_res.confidence_tier,
                    match_status=MatchStatus.PENDING_REVIEW,
                    explanation=explanation_payload,
                )
                db.add(match_obj)
                db.flush()

            saved_match_ids.append(str(match_obj.id))
            if score_res.confidence_tier in (ConfidenceTier.STRONG, ConfidenceTier.POSSIBLE):
                notified_match_ids.append(str(match_obj.id))

        if source.status not in (ReportStatus.RECOVERED, ReportStatus.CLAIM_PENDING, ReportStatus.ARCHIVED):
            source.status = ReportStatus.MATCHED if saved_match_ids else ReportStatus.ACTIVE

        duration_ms = int((time.perf_counter() - t0) * 1000)
        db.add(
            AgentEvent(
                agent_run_id=agent_run_id,
                node_name="match_evaluation",
                event_type="NODE_COMPLETED",
                execution_status="SUCCESS",
                duration_ms=duration_ms,
                safe_metadata={
                    "evaluated_candidates": len(candidate_uuids),
                    "saved_matches": len(saved_match_ids),
                    "promising_matches": len(notified_match_ids),
                },
            )
        )
        db.commit()

    return {
        **state,
        "saved_match_ids": saved_match_ids,
        "notified_match_ids": notified_match_ids,
    }
