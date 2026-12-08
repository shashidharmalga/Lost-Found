import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.state import ReportWorkflowState
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent
from app.models.enums import MatchStatus, NotificationType
from app.models.match import Match
from app.models.notification import Notification
from app.services.notification_service import create_notification


def notification_node(state: ReportWorkflowState) -> ReportWorkflowState:
    if state.get("fatal_error"):
        return state

    t0 = time.perf_counter()
    agent_run_id = uuid.UUID(state["agent_run_id"])
    match_uuids = [uuid.UUID(mid) for mid in state.get("notified_match_ids", [])]
    sent_count = 0

    with SessionLocal() as db:
        if match_uuids:
            matches = db.scalars(
                select(Match)
                .options(selectinload(Match.lost_report), selectinload(Match.found_report))
                .where(Match.id.in_(match_uuids))
            ).all()
            for match in matches:
                if match.lost_report is None or match.found_report is None:
                    continue
                already = db.scalar(
                    select(Notification.id).where(
                        Notification.related_entity_type == "MATCH",
                        Notification.related_entity_id == match.id,
                        Notification.user_id == match.lost_report.user_id,
                    )
                )
                if already is None:
                    create_notification(
                        db,
                        user_id=match.lost_report.user_id,
                        organization_id=match.organization_id,
                        title="Potential AI match found",
                        message=(
                            f"Report {match.lost_report.report_number} ({match.lost_report.item_name}) has a "
                            f"{match.confidence_tier.value.lower()} similarity candidate ({match.final_score:.1f}%). "
                            "Review match details and submit a claim if it belongs to you."
                        ),
                        notification_type=NotificationType.MATCH_FOUND,
                        related_entity_type="MATCH",
                        related_entity_id=match.id,
                    )
                    sent_count += 1
                if match.match_status == MatchStatus.PENDING_REVIEW:
                    match.match_status = MatchStatus.NOTIFIED

        duration_ms = int((time.perf_counter() - t0) * 1000)
        db.add(
            AgentEvent(
                agent_run_id=agent_run_id,
                node_name="notification",
                event_type="NODE_COMPLETED",
                execution_status="SUCCESS",
                duration_ms=duration_ms,
                safe_metadata={"notifications_created": sent_count},
            )
        )
        db.commit()

    return state
