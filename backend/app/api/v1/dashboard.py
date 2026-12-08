import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles, resolve_org_scope
from app.db.session import get_db
from app.models.agent_audit import AgentRun
from app.models.claim import Claim
from app.models.enums import (
    ClaimStatus,
    HandoverStatus,
    OrganizationStatus,
    ReportStatus,
    ReportType,
    UserRole,
    WorkflowStatus,
)
from app.models.match import Match
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.recovery import Recovery
from app.models.report import Report
from app.models.user import AuditLog, User
from app.services.location_service import get_location_provider

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/user")
def user_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_filter = [Report.user_id == current_user.id, Report.deleted_at.is_(None)]
    if current_user.organization_id:
        org_filter.append(Report.organization_id == current_user.organization_id)

    total_lost = db.scalar(select(func.count(Report.id)).where(*org_filter, Report.report_type == ReportType.LOST)) or 0
    total_found = db.scalar(select(func.count(Report.id)).where(*org_filter, Report.report_type == ReportType.FOUND)) or 0
    recovered_items = (
        db.scalar(select(func.count(Report.id)).where(*org_filter, Report.status == ReportStatus.RECOVERED)) or 0
    )

    my_report_ids = select(Report.id).where(*org_filter)
    potential_matches = (
        db.scalar(
            select(func.count(Match.id)).where(
                or_(Match.lost_report_id.in_(my_report_ids), Match.found_report_id.in_(my_report_ids))
            )
        )
        or 0
    )
    pending_claims = (
        db.scalar(
            select(func.count(Claim.id)).where(
                Claim.claimant_id == current_user.id,
                Claim.status.in_([ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW, ClaimStatus.MORE_INFO_REQUESTED]),
            )
        )
        or 0
    )

    recent_reports = db.scalars(
        select(Report).where(*org_filter).order_by(Report.updated_at.desc()).limit(5)
    ).all()
    recent_notifications = db.scalars(
        select(Notification).where(Notification.user_id == current_user.id).order_by(Notification.created_at.desc()).limit(5)
    ).all()

    nearest_lost_items: list[dict] = []
    if current_user.organization_id and current_user.location:
        org = db.scalar(select(Organization).where(Organization.id == current_user.organization_id))
        predefined = org.predefined_locations if org else []
        loc_provider = get_location_provider()
        lost_pool = db.scalars(
            select(Report)
            .where(
                Report.organization_id == current_user.organization_id,
                Report.report_type == ReportType.LOST,
                Report.deleted_at.is_(None),
                Report.status.in_([
                    ReportStatus.SUBMITTED,
                    ReportStatus.ACTIVE,
                    ReportStatus.MATCHED,
                    ReportStatus.CLAIM_PENDING,
                    ReportStatus.PROCESSING,
                ]),
            )
            .order_by(Report.created_at.desc())
            .limit(100)
        ).all()
        scored_near = []
        for rep in lost_pool:
            is_near, score = loc_provider.is_nearest_location(
                user_location=current_user.location,
                report_location=rep.location,
                predefined_locations=predefined,
            )
            if is_near:
                scored_near.append((score, rep))
        scored_near.sort(key=lambda pair: pair[0], reverse=True)
        nearest_lost_items = [
            {
                "id": str(rep.id),
                "report_number": rep.report_number,
                "item_name": rep.item_name,
                "category": rep.category,
                "location": rep.location,
                "status": rep.status.value,
                "proximity_score": score,
                "event_datetime": rep.event_datetime.isoformat(),
            }
            for score, rep in scored_near[:8]
        ]

    return {
        "user_location": current_user.location,
        "nearest_lost_items": nearest_lost_items,
        "metrics": {
            "total_lost_reports": total_lost,
            "total_found_reports": total_found,
            "potential_matches": potential_matches,
            "pending_claims": pending_claims,
            "recovered_items": recovered_items,
        },
        "recent_activity": [
            {
                "id": str(r.id),
                "report_number": r.report_number,
                "item_name": r.item_name,
                "report_type": r.report_type.value,
                "status": r.status.value,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in recent_reports
        ],
        "recent_notifications": [
            {
                "id": str(n.id),
                "title": n.title,
                "message": n.message,
                "notification_type": n.notification_type.value,
                "read_at": n.read_at.isoformat() if n.read_at else None,
                "created_at": n.created_at.isoformat(),
            }
            for n in recent_notifications
        ],
    }


@router.get("/organization")
def organization_dashboard(
    organization_id: uuid.UUID | None = None,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user, organization_id)
    base_reports = [Report.organization_id == org_id, Report.deleted_at.is_(None)]

    total_reports = db.scalar(select(func.count(Report.id)).where(*base_reports)) or 0
    lost_reports = db.scalar(select(func.count(Report.id)).where(*base_reports, Report.report_type == ReportType.LOST)) or 0
    found_reports = db.scalar(select(func.count(Report.id)).where(*base_reports, Report.report_type == ReportType.FOUND)) or 0
    ai_failures = db.scalar(select(func.count(Report.id)).where(*base_reports, Report.status == ReportStatus.FAILED_AI)) or 0

    pending_claims = (
        db.scalar(
            select(func.count(Claim.id)).where(
                Claim.organization_id == org_id,
                Claim.status.in_([ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW, ClaimStatus.MORE_INFO_REQUESTED]),
            )
        )
        or 0
    )
    approved_claims = (
        db.scalar(
            select(func.count(Claim.id)).where(Claim.organization_id == org_id, Claim.status == ClaimStatus.APPROVED)
        )
        or 0
    )
    recovered_items = (
        db.scalar(
            select(func.count(Recovery.id)).where(
                Recovery.organization_id == org_id, Recovery.handover_status == HandoverStatus.HANDED_OVER
            )
        )
        or 0
    )

    recent_audit = db.scalars(
        select(AuditLog).where(AuditLog.organization_id == org_id).order_by(AuditLog.created_at.desc()).limit(10)
    ).all()

    return {
        "organization_id": str(org_id),
        "metrics": {
            "total_reports": total_reports,
            "lost_reports": lost_reports,
            "found_reports": found_reports,
            "pending_claims": pending_claims,
            "approved_claims": approved_claims,
            "recovered_items": recovered_items,
            "ai_processing_failures": ai_failures,
        },
        "recent_activity": [
            {
                "id": str(a.id),
                "action": a.action,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_audit
        ],
    }


@router.get("/super-admin")
def super_admin_dashboard(
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    total_orgs = db.scalar(select(func.count(Organization.id)).where(Organization.deleted_at.is_(None))) or 0
    active_orgs = (
        db.scalar(
            select(func.count(Organization.id)).where(
                Organization.deleted_at.is_(None), Organization.status == OrganizationStatus.ACTIVE
            )
        )
        or 0
    )
    total_users = db.scalar(select(func.count(User.id)).where(User.deleted_at.is_(None))) or 0
    total_reports = db.scalar(select(func.count(Report.id)).where(Report.deleted_at.is_(None))) or 0
    total_matches = db.scalar(select(func.count(Match.id))) or 0
    total_recoveries = (
        db.scalar(select(func.count(Recovery.id)).where(Recovery.handover_status == HandoverStatus.HANDED_OVER)) or 0
    )

    workflows_completed = (
        db.scalar(select(func.count(AgentRun.id)).where(AgentRun.workflow_status == WorkflowStatus.COMPLETED)) or 0
    )
    workflows_failed = (
        db.scalar(select(func.count(AgentRun.id)).where(AgentRun.workflow_status == WorkflowStatus.FAILED)) or 0
    )

    orgs = db.scalars(select(Organization).where(Organization.deleted_at.is_(None)).order_by(Organization.name.asc())).all()
    org_stats = []
    for org in orgs:
        rep_count = db.scalar(select(func.count(Report.id)).where(Report.organization_id == org.id, Report.deleted_at.is_(None))) or 0
        usr_count = db.scalar(select(func.count(User.id)).where(User.organization_id == org.id, User.deleted_at.is_(None))) or 0
        org_stats.append(
            {
                "id": str(org.id),
                "name": org.name,
                "slug": org.slug,
                "organization_type": org.organization_type.value,
                "status": org.status.value,
                "reports_count": rep_count,
                "users_count": usr_count,
            }
        )

    security_events = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(20)).all()

    return {
        "metrics": {
            "total_organizations": total_orgs,
            "active_organizations": active_orgs,
            "total_users": total_users,
            "total_reports": total_reports,
            "total_matches": total_matches,
            "total_recoveries": total_recoveries,
            "workflows_completed": workflows_completed,
            "workflows_failed": workflows_failed,
        },
        "organization_stats": org_stats,
        "security_events": [
            {
                "id": str(ev.id),
                "organization_id": str(ev.organization_id) if ev.organization_id else None,
                "action": ev.action,
                "entity_type": ev.entity_type,
                "entity_id": ev.entity_id,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in security_events
        ],
    }
