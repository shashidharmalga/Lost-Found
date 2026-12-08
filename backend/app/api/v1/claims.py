import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.deps import assert_same_organization, get_current_user, require_roles, resolve_org_scope
from app.db.session import get_db
from app.models.claim import Claim
from app.models.enums import ClaimStatus, MatchStatus, NotificationType, ReportStatus, UserRole
from app.models.match import Match
from app.models.report import Report
from app.models.user import User
from app.schemas.claim import (
    ClaimEvidenceItem,
    ClaimResponse,
    ClaimReviewRequest,
    PaginatedClaimsResponse,
)
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_notification
from app.services.storage_service import StorageService, get_storage_service

router = APIRouter(tags=["Claims"])


def _serialize_claim(
    claim: Claim,
    storage: StorageService,
    *,
    include_evidence_urls: bool,
) -> ClaimResponse:
    evidence_out: list[ClaimEvidenceItem] = []
    for item in claim.private_evidence_reference or []:
        url = storage.get_signed_url(item["storage_key"]) if include_evidence_urls and item.get("storage_key") else None
        evidence_out.append(
            ClaimEvidenceItem(
                evidence_id=item.get("evidence_id", ""),
                original_filename=item.get("original_filename", "evidence"),
                mime_type=item.get("mime_type", "application/octet-stream"),
                size_bytes=int(item.get("size_bytes", 0)),
                url=url,
            )
        )

    return ClaimResponse(
        id=claim.id,
        organization_id=claim.organization_id,
        match_id=claim.match_id,
        claimant_id=claim.claimant_id,
        claimant_name=claim.claimant.name if claim.claimant else None,
        explanation=claim.explanation,
        additional_info_response=claim.additional_info_response,
        status=claim.status,
        reviewed_by=claim.reviewed_by,
        reviewer_notes=claim.reviewer_notes,
        rejection_reason=claim.rejection_reason,
        reviewed_at=claim.reviewed_at,
        evidence_items=evidence_out,
        created_at=claim.created_at,
        updated_at=claim.updated_at,
    )


async def _store_claim_evidence(
    *,
    organization_id: uuid.UUID,
    claim_id: uuid.UUID,
    files: list[UploadFile] | None,
    storage: StorageService,
) -> list[dict]:
    settings = get_settings()
    if not files:
        return []
    if len(files) > settings.MAX_EVIDENCE_FILES_PER_CLAIM:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"At most {settings.MAX_EVIDENCE_FILES_PER_CLAIM} evidence files allowed per upload",
        )
    stored_items: list[dict] = []
    for up in files:
        if not up.filename:
            continue
        raw = await up.read()
        saved = storage.save_claim_evidence(
            organization_id=organization_id,
            claim_id=claim_id,
            raw_bytes=raw,
            original_filename=up.filename,
        )
        stored_items.append(
            {
                "evidence_id": uuid.uuid4().hex,
                "storage_key": saved.storage_key,
                "original_filename": saved.original_filename,
                "mime_type": saved.mime_type,
                "size_bytes": saved.size_bytes,
                "sha256_hash": saved.sha256_hash,
            }
        )
    return stored_items


@router.post("/claims", response_model=ClaimResponse, status_code=status.HTTP_201_CREATED)
async def submit_claim(
    match_id: uuid.UUID = Form(...),
    explanation: str = Form(..., min_length=10, max_length=4000),
    evidence_files: list[UploadFile] | None = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    match = db.scalar(
        select(Match)
        .options(selectinload(Match.lost_report), selectinload(Match.found_report))
        .where(Match.id == match_id)
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    assert_same_organization(current_user, match.organization_id)

    if match.match_status in (MatchStatus.FALSE_POSITIVE, MatchStatus.RESOLVED):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This match is no longer claimable")

    existing_active = db.scalar(
        select(Claim.id).where(
            Claim.match_id == match.id,
            Claim.claimant_id == current_user.id,
            Claim.status.in_([ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW, ClaimStatus.MORE_INFO_REQUESTED, ClaimStatus.APPROVED]),
        )
    )
    if existing_active is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You already have an active claim for this match")

    claim_id = uuid.uuid4()
    storage = get_storage_service()
    evidence_refs = await _store_claim_evidence(
        organization_id=match.organization_id,
        claim_id=claim_id,
        files=evidence_files,
        storage=storage,
    )

    claim = Claim(
        id=claim_id,
        organization_id=match.organization_id,
        match_id=match.id,
        claimant_id=current_user.id,
        private_evidence_reference=evidence_refs,
        explanation=explanation.strip(),
        status=ClaimStatus.SUBMITTED,
    )
    db.add(claim)
    match.match_status = MatchStatus.CLAIMED
    if match.lost_report:
        match.lost_report.status = ReportStatus.CLAIM_PENDING
    if match.found_report:
        match.found_report.status = ReportStatus.CLAIM_PENDING

    # Notify organization admins / staff about the new claim
    admins = db.scalars(
        select(User).where(
            User.organization_id == match.organization_id,
            User.role.in_([UserRole.ORGANIZATION_ADMIN, UserRole.STAFF]),
            User.deleted_at.is_(None),
        )
    ).all()
    for admin in admins:
        create_notification(
            db,
            user_id=admin.id,
            organization_id=match.organization_id,
            title="New ownership claim submitted",
            message=f"{current_user.name} submitted an ownership claim requiring human verification.",
            notification_type=NotificationType.CLAIM_SUBMITTED,
            related_entity_type="CLAIM",
            related_entity_id=claim.id,
        )

    record_audit_log(
        db,
        action="CLAIM_SUBMITTED",
        entity_type="CLAIM",
        entity_id=claim.id,
        organization_id=match.organization_id,
        actor_user_id=current_user.id,
        details={"match_id": str(match.id), "evidence_count": len(evidence_refs)},
    )
    db.commit()
    loaded = db.scalar(select(Claim).options(selectinload(Claim.claimant)).where(Claim.id == claim.id))
    return _serialize_claim(loaded or claim, storage, include_evidence_urls=True)


@router.get("/claims/my", response_model=PaginatedClaimsResponse)
def list_my_claims(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = [Claim.claimant_id == current_user.id]
    if current_user.organization_id:
        filters.append(Claim.organization_id == current_user.organization_id)
    total = db.scalar(select(func.count(Claim.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Claim)
        .options(selectinload(Claim.claimant))
        .where(*filters)
        .order_by(Claim.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    storage = get_storage_service()
    return PaginatedClaimsResponse(
        items=[_serialize_claim(c, storage, include_evidence_urls=True) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/claims/{claim_id}", response_model=ClaimResponse)
def get_claim(
    claim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.scalar(select(Claim).options(selectinload(Claim.claimant)).where(Claim.id == claim_id))
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_same_organization(current_user, claim.organization_id)

    is_admin = current_user.role in (UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)
    if claim.claimant_id != current_user.id and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this claim or its private evidence")

    if is_admin and claim.claimant_id != current_user.id:
        record_audit_log(
            db,
            action="SENSITIVE_EVIDENCE_ACCESSED",
            entity_type="CLAIM",
            entity_id=claim.id,
            organization_id=claim.organization_id,
            actor_user_id=current_user.id,
        )
        db.commit()

    storage = get_storage_service()
    return _serialize_claim(claim, storage, include_evidence_urls=True)


@router.post("/claims/{claim_id}/evidence", response_model=ClaimResponse)
async def add_claim_evidence(
    claim_id: uuid.UUID,
    additional_info: str | None = Form(default=None, max_length=4000),
    evidence_files: list[UploadFile] | None = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.scalar(select(Claim).options(selectinload(Claim.claimant)).where(Claim.id == claim_id))
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_same_organization(current_user, claim.organization_id)
    if claim.claimant_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the claimant may upload additional evidence")
    if claim.status in (ClaimStatus.APPROVED, ClaimStatus.REJECTED, ClaimStatus.WITHDRAWN):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot update evidence on a closed claim")

    storage = get_storage_service()
    new_refs = await _store_claim_evidence(
        organization_id=claim.organization_id,
        claim_id=claim.id,
        files=evidence_files,
        storage=storage,
    )
    if not new_refs and not additional_info:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide additional explanation or evidence files")

    existing_refs = list(claim.private_evidence_reference or [])
    existing_refs.extend(new_refs)
    claim.private_evidence_reference = existing_refs
    if additional_info:
        claim.additional_info_response = additional_info.strip()
    if claim.status == ClaimStatus.MORE_INFO_REQUESTED:
        claim.status = ClaimStatus.UNDER_REVIEW

    record_audit_log(
        db,
        action="CLAIM_EVIDENCE_ADDED",
        entity_type="CLAIM",
        entity_id=claim.id,
        organization_id=claim.organization_id,
        actor_user_id=current_user.id,
        details={"new_files": len(new_refs)},
    )
    db.commit()
    db.refresh(claim)
    return _serialize_claim(claim, storage, include_evidence_urls=True)


@router.get("/admin/claims", response_model=PaginatedClaimsResponse)
def admin_list_claims(
    status_filter: ClaimStatus | None = Query(default=None, alias="status"),
    organization_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user, organization_id)
    filters = [Claim.organization_id == org_id]
    if status_filter:
        filters.append(Claim.status == status_filter)
    total = db.scalar(select(func.count(Claim.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Claim)
        .options(selectinload(Claim.claimant))
        .where(*filters)
        .order_by(Claim.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    storage = get_storage_service()
    return PaginatedClaimsResponse(
        items=[_serialize_claim(c, storage, include_evidence_urls=True) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put("/admin/claims/{claim_id}/review", response_model=ClaimResponse)
def admin_review_claim(
    claim_id: uuid.UUID,
    payload: ClaimReviewRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    claim = db.scalar(
        select(Claim)
        .options(selectinload(Claim.claimant), selectinload(Claim.match).selectinload(Match.lost_report), selectinload(Claim.match).selectinload(Match.found_report))
        .where(Claim.id == claim_id)
    )
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_same_organization(current_user, claim.organization_id)

    if payload.decision == "REJECT" and not (payload.rejection_reason and payload.rejection_reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A rejection_reason is required when rejecting a claim",
        )

    claim.reviewed_by = current_user.id
    claim.reviewed_at = datetime.now(UTC)
    if payload.reviewer_notes is not None:
        claim.reviewer_notes = payload.reviewer_notes.strip()

    if payload.decision == "APPROVE":
        claim.status = ClaimStatus.APPROVED
        if claim.match:
            claim.match.match_status = MatchStatus.RESOLVED
        notif_type = NotificationType.CLAIM_APPROVED
        notif_title = "Ownership claim approved"
        notif_msg = "An organization administrator approved your ownership claim. Proceed with handover coordination."
    elif payload.decision == "REJECT":
        claim.status = ClaimStatus.REJECTED
        claim.rejection_reason = payload.rejection_reason.strip() if payload.rejection_reason else None
        if claim.match:
            other_active = db.scalar(
                select(Claim.id).where(
                    Claim.match_id == claim.match.id,
                    Claim.id != claim.id,
                    Claim.status.in_(
                        [ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW, ClaimStatus.MORE_INFO_REQUESTED, ClaimStatus.APPROVED]
                    ),
                )
            )
            if other_active is None:
                claim.match.match_status = MatchStatus.PENDING_REVIEW
                if claim.match.lost_report and claim.match.lost_report.status == ReportStatus.CLAIM_PENDING:
                    claim.match.lost_report.status = ReportStatus.MATCHED
                if claim.match.found_report and claim.match.found_report.status == ReportStatus.CLAIM_PENDING:
                    claim.match.found_report.status = ReportStatus.MATCHED
        notif_type = NotificationType.CLAIM_REJECTED
        notif_title = "Ownership claim rejected"
        notif_msg = f"Your ownership claim was rejected. Reason: {claim.rejection_reason}"
    else:
        claim.status = ClaimStatus.MORE_INFO_REQUESTED
        notif_type = NotificationType.MORE_INFO_REQUESTED
        notif_title = "Additional ownership information requested"
        notif_msg = payload.reviewer_notes or "Please provide additional ownership proof or details."

    create_notification(
        db,
        user_id=claim.claimant_id,
        organization_id=claim.organization_id,
        title=notif_title,
        message=notif_msg,
        notification_type=notif_type,
        related_entity_type="CLAIM",
        related_entity_id=claim.id,
    )
    record_audit_log(
        db,
        action=f"CLAIM_{payload.decision}",
        entity_type="CLAIM",
        entity_id=claim.id,
        organization_id=claim.organization_id,
        actor_user_id=current_user.id,
        details={
            "decision": payload.decision,
            "rejection_reason": claim.rejection_reason,
            "reviewer_notes": claim.reviewer_notes,
        },
    )
    db.commit()
    db.refresh(claim)
    storage = get_storage_service()
    return _serialize_claim(claim, storage, include_evidence_urls=True)
