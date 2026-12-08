import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import assert_same_organization, get_current_user, require_roles, resolve_org_scope
from app.db.session import get_db
from app.models.claim import Claim
from app.models.enums import ClaimStatus, HandoverStatus, NotificationType, ReportStatus, UserRole
from app.models.match import Match
from app.models.recovery import Recovery
from app.models.user import User
from app.schemas.recovery import RecoveryCreateRequest, RecoveryResponse, RecoveryUpdateRequest
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_notification

router = APIRouter(prefix="/recoveries", tags=["Recoveries"])


@router.get("", response_model=list[RecoveryResponse])
def list_recoveries(
    organization_id: uuid.UUID | None = None,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user, organization_id)
    return db.scalars(
        select(Recovery).where(Recovery.organization_id == org_id).order_by(Recovery.created_at.desc())
    ).all()


@router.get("/my", response_model=list[RecoveryResponse])
def list_my_recoveries(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Recovery)
        .join(Claim, Recovery.claim_id == Claim.id)
        .where(Claim.claimant_id == current_user.id)
        .order_by(Recovery.created_at.desc())
    ).all()


@router.post("", response_model=RecoveryResponse, status_code=status.HTTP_201_CREATED)
def create_recovery(
    payload: RecoveryCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    claim = db.scalar(
        select(Claim)
        .options(
            selectinload(Claim.match).selectinload(Match.lost_report),
            selectinload(Claim.match).selectinload(Match.found_report),
        )
        .where(Claim.id == payload.claim_id)
    )
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_same_organization(current_user, claim.organization_id)

    if claim.status != ClaimStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recovery can only be created for an APPROVED claim",
        )
    if db.scalar(select(Recovery.id).where(Recovery.claim_id == claim.id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Recovery already exists for this claim")

    target_report = claim.match.lost_report if claim.match and claim.match.lost_report else None
    found_report = claim.match.found_report if claim.match and claim.match.found_report else None
    report_id = (target_report or found_report).id  # type: ignore[union-attr]

    recovery = Recovery(
        organization_id=claim.organization_id,
        report_id=report_id,
        claim_id=claim.id,
        handover_status=payload.handover_status,
        handover_location=payload.handover_location.strip(),
        handover_datetime=payload.handover_datetime or (datetime.now(UTC) if payload.handover_status == HandoverStatus.HANDED_OVER else None),
        confirmed_by=current_user.id if payload.handover_status == HandoverStatus.HANDED_OVER else None,
        staff_notes=payload.staff_notes.strip() if payload.staff_notes else None,
    )
    db.add(recovery)

    if payload.handover_status == HandoverStatus.HANDED_OVER:
        if target_report:
            target_report.status = ReportStatus.RECOVERED
        if found_report:
            found_report.status = ReportStatus.RECOVERED
        for recipient_id in {uid for uid in [claim.claimant_id, found_report.user_id if found_report else None] if uid}:
            create_notification(
                db,
                user_id=recipient_id,
                organization_id=claim.organization_id,
                title="Item recovery confirmed",
                message=f"Handover confirmed at {recovery.handover_location}.",
                notification_type=NotificationType.RECOVERY_CONFIRMED,
                related_entity_type="RECOVERY",
                related_entity_id=recovery.id,
            )

    record_audit_log(
        db,
        action="RECOVERY_CREATED",
        entity_type="RECOVERY",
        entity_id=recovery.id,
        organization_id=claim.organization_id,
        actor_user_id=current_user.id,
        details={"handover_status": payload.handover_status.value},
    )
    db.commit()
    db.refresh(recovery)
    return recovery


@router.put("/{recovery_id}", response_model=RecoveryResponse)
def update_recovery(
    recovery_id: uuid.UUID,
    payload: RecoveryUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    recovery = db.scalar(
        select(Recovery)
        .options(
            selectinload(Recovery.claim)
            .selectinload(Claim.match)
            .selectinload(Match.lost_report),
            selectinload(Recovery.claim)
            .selectinload(Claim.match)
            .selectinload(Match.found_report),
        )
        .where(Recovery.id == recovery_id)
    )
    if recovery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery record not found")
    assert_same_organization(current_user, recovery.organization_id)

    recovery.handover_status = payload.handover_status
    if payload.handover_location is not None:
        recovery.handover_location = payload.handover_location.strip()
    if payload.handover_datetime is not None:
        recovery.handover_datetime = payload.handover_datetime
    if payload.staff_notes is not None:
        recovery.staff_notes = payload.staff_notes.strip()

    if payload.handover_status == HandoverStatus.HANDED_OVER:
        recovery.confirmed_by = current_user.id
        recovery.handover_datetime = recovery.handover_datetime or datetime.now(UTC)
        match = recovery.claim.match if recovery.claim else None
        if match and match.lost_report:
            match.lost_report.status = ReportStatus.RECOVERED
        if match and match.found_report:
            match.found_report.status = ReportStatus.RECOVERED
        recipients = set()
        if recovery.claim:
            recipients.add(recovery.claim.claimant_id)
        if match and match.found_report:
            recipients.add(match.found_report.user_id)
        for uid in recipients:
            create_notification(
                db,
                user_id=uid,
                organization_id=recovery.organization_id,
                title="Item recovery confirmed",
                message=f"Item handover has been confirmed at {recovery.handover_location}.",
                notification_type=NotificationType.RECOVERY_CONFIRMED,
                related_entity_type="RECOVERY",
                related_entity_id=recovery.id,
            )

    record_audit_log(
        db,
        action="RECOVERY_UPDATED",
        entity_type="RECOVERY",
        entity_id=recovery.id,
        organization_id=recovery.organization_id,
        actor_user_id=current_user.id,
        details={"handover_status": recovery.handover_status.value},
    )
    db.commit()
    db.refresh(recovery)
    return recovery
