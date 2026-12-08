import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import assert_same_organization, get_current_user, require_roles, resolve_org_scope
from app.db.session import get_db
from app.models.enums import ConfidenceTier, MatchStatus, UserRole
from app.models.match import Match
from app.models.report import Report
from app.models.user import User
from app.schemas.match import MatchResponse, MatchReviewRequest, PaginatedMatchesResponse
from app.services.audit_service import record_audit_log
from app.services.report_service import enqueue_report_processing, serialize_report
from app.services.storage_service import StorageService, get_storage_service

router = APIRouter(tags=["Matches"])


def _serialize_match(match: Match, storage: StorageService) -> MatchResponse:
    return MatchResponse(
        id=match.id,
        organization_id=match.organization_id,
        lost_report_id=match.lost_report_id,
        found_report_id=match.found_report_id,
        image_score=match.image_score,
        text_score=match.text_score,
        location_score=match.location_score,
        category_score=match.category_score,
        date_score=match.date_score,
        final_score=match.final_score,
        confidence_tier=match.confidence_tier,
        match_status=match.match_status,
        explanation=match.explanation or {},
        reviewer_notes=match.reviewer_notes,
        lost_report=serialize_report(match.lost_report, storage, include_private=False) if match.lost_report else None,
        found_report=serialize_report(match.found_report, storage, include_private=False) if match.found_report else None,
        created_at=match.created_at,
        updated_at=match.updated_at,
    )


@router.get("/matches", response_model=PaginatedMatchesResponse)
def list_matches(
    confidence_tier: ConfidenceTier | None = None,
    match_status: MatchStatus | None = None,
    organization_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user, organization_id)
    filters = [Match.organization_id == org_id]
    if confidence_tier:
        filters.append(Match.confidence_tier == confidence_tier)
    if match_status:
        filters.append(Match.match_status == match_status)

    # Regular users only see matches involving their own reports
    if current_user.role == UserRole.USER:
        user_report_ids = select(Report.id).where(
            Report.organization_id == org_id, Report.user_id == current_user.id, Report.deleted_at.is_(None)
        )
        filters.append(or_(Match.lost_report_id.in_(user_report_ids), Match.found_report_id.in_(user_report_ids)))

    total = db.scalar(select(func.count(Match.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Match)
        .options(
            selectinload(Match.lost_report).selectinload(Report.images),
            selectinload(Match.found_report).selectinload(Report.images),
        )
        .where(*filters)
        .order_by(Match.final_score.desc(), Match.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    storage = get_storage_service()
    return PaginatedMatchesResponse(
        items=[_serialize_match(m, storage) for m in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/matches/{match_id}", response_model=MatchResponse)
def get_match(
    match_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    match = db.scalar(
        select(Match)
        .options(
            selectinload(Match.lost_report).selectinload(Report.images),
            selectinload(Match.found_report).selectinload(Report.images),
        )
        .where(Match.id == match_id)
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    assert_same_organization(current_user, match.organization_id)

    if current_user.role == UserRole.USER:
        owns_either = (
            (match.lost_report and match.lost_report.user_id == current_user.id)
            or (match.found_report and match.found_report.user_id == current_user.id)
        )
        if not owns_either:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view this match")

    storage = get_storage_service()
    return _serialize_match(match, storage)


@router.get("/reports/{report_id}/matches", response_model=list[MatchResponse])
def get_report_matches(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.scalar(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_same_organization(current_user, report.organization_id)

    is_admin = current_user.role in (UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)
    if not is_admin and report.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view matches for this report")

    rows = db.scalars(
        select(Match)
        .options(
            selectinload(Match.lost_report).selectinload(Report.images),
            selectinload(Match.found_report).selectinload(Report.images),
        )
        .where(
            Match.organization_id == report.organization_id,
            or_(Match.lost_report_id == report.id, Match.found_report_id == report.id),
        )
        .order_by(Match.final_score.desc())
    ).all()
    storage = get_storage_service()
    return [_serialize_match(m, storage) for m in rows]


@router.post("/reports/{report_id}/matches/refresh")
def refresh_report_matches(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.scalar(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_same_organization(current_user, report.organization_id)

    is_admin = current_user.role in (UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)
    if not is_admin and report.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to refresh matches")

    workflow_id = enqueue_report_processing(db, report)
    record_audit_log(
        db,
        action="REPORT_REPROCESSED",
        entity_type="REPORT",
        entity_id=report.id,
        organization_id=report.organization_id,
        actor_user_id=current_user.id,
        details={"workflow_id": workflow_id},
    )
    db.commit()
    return {"report_id": str(report.id), "workflow_id": workflow_id, "status": "PROCESSING"}


@router.put("/matches/{match_id}/review", response_model=MatchResponse)
def review_match(
    match_id: uuid.UUID,
    payload: MatchReviewRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    match = db.scalar(
        select(Match)
        .options(
            selectinload(Match.lost_report).selectinload(Report.images),
            selectinload(Match.found_report).selectinload(Report.images),
        )
        .where(Match.id == match_id)
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    assert_same_organization(current_user, match.organization_id)

    prev_status = match.match_status
    match.match_status = payload.match_status
    match.reviewed_by = current_user.id
    if payload.reviewer_notes is not None:
        match.reviewer_notes = payload.reviewer_notes.strip()

    record_audit_log(
        db,
        action="MATCH_REVIEWED",
        entity_type="MATCH",
        entity_id=match.id,
        organization_id=match.organization_id,
        actor_user_id=current_user.id,
        details={
            "previous_status": prev_status.value,
            "new_status": payload.match_status.value,
            "reviewer_notes": match.reviewer_notes,
        },
    )
    db.commit()
    db.refresh(match)
    storage = get_storage_service()
    return _serialize_match(match, storage)
