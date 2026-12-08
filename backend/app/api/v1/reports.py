import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.deps import assert_same_organization, get_current_user, resolve_org_scope
from app.db.session import get_db
from app.models.agent_audit import AgentRun
from app.models.enums import ReportStatus, ReportType, UserRole
from app.models.organization import Organization
from app.models.report import Report
from app.models.user import User
from app.schemas.report import (
    PaginatedReportsResponse,
    ReportAdminResponse,
    ReportCreatedResponse,
    ReportProcessingStatusResponse,
    ReportPublicResponse,
    ReportUpdateRequest,
)
from app.services.audit_service import record_audit_log
from app.services.location_service import get_location_provider
from app.services.report_service import (
    attach_uploaded_images,
    enqueue_report_processing,
    generate_report_number,
    serialize_report,
)
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/reports", tags=["Reports"])


async def _read_upload_files(images: list[UploadFile] | None) -> list[tuple[str, bytes]]:
    settings = get_settings()
    if not images:
        return []
    if len(images) > settings.MAX_IMAGES_PER_REPORT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"At most {settings.MAX_IMAGES_PER_REPORT} images allowed per report",
        )
    out: list[tuple[str, bytes]] = []
    for up in images:
        if not up.filename:
            continue
        data = await up.read()
        out.append((up.filename, data))
    return out


def _can_view_private(user: User, report: Report) -> bool:
    if user.role in (UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF):
        return user.role == UserRole.SUPER_ADMIN or user.organization_id == report.organization_id
    return user.id == report.user_id


@router.post("/lost", response_model=ReportCreatedResponse, status_code=status.HTTP_201_CREATED)
async def submit_lost_report(
    item_name: str = Form(..., min_length=2, max_length=200),
    category: str = Form(..., min_length=2, max_length=100),
    description: str = Form(..., min_length=5, max_length=4000),
    location: str = Form(..., min_length=2, max_length=255),
    event_datetime: datetime = Form(...),
    brand: str | None = Form(default=None, max_length=120),
    color: str | None = Form(default=None, max_length=80),
    images: list[UploadFile] | None = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user)
    file_tuples = await _read_upload_files(images)
    storage = get_storage_service()

    report = Report(
        report_number=generate_report_number(ReportType.LOST),
        organization_id=org_id,
        user_id=current_user.id,
        report_type=ReportType.LOST,
        item_name=item_name.strip(),
        category=category.strip(),
        description=description.strip(),
        brand=brand.strip() if brand else None,
        color=color.strip() if color else None,
        location=location.strip(),
        event_datetime=event_datetime,
        status=ReportStatus.SUBMITTED,
    )
    db.add(report)
    db.flush()

    if file_tuples:
        attach_uploaded_images(db, report=report, files=file_tuples, storage=storage)

    record_audit_log(
        db,
        action="REPORT_CREATED",
        entity_type="REPORT",
        entity_id=report.id,
        organization_id=org_id,
        actor_user_id=current_user.id,
        details={"report_type": "LOST", "report_number": report.report_number},
    )
    db.commit()
    workflow_id = enqueue_report_processing(db, report)

    loaded = db.scalar(select(Report).options(selectinload(Report.images)).where(Report.id == report.id))
    return ReportCreatedResponse(
        report=serialize_report(loaded or report, storage, include_private=True),
        workflow_id=workflow_id,
        processing_status=(loaded or report).status.value,
    )


@router.post("/found", response_model=ReportCreatedResponse, status_code=status.HTTP_201_CREATED)
async def submit_found_report(
    item_name: str = Form(..., min_length=2, max_length=200),
    category: str = Form(..., min_length=2, max_length=100),
    description: str = Form(..., min_length=5, max_length=4000),
    location: str = Form(..., min_length=2, max_length=255),
    event_datetime: datetime = Form(...),
    private_verification_description: str | None = Form(default=None, max_length=4000),
    handover_notes: str | None = Form(default=None, max_length=255),
    brand: str | None = Form(default=None, max_length=120),
    color: str | None = Form(default=None, max_length=80),
    images: list[UploadFile] | None = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user)
    file_tuples = await _read_upload_files(images)
    storage = get_storage_service()

    report = Report(
        report_number=generate_report_number(ReportType.FOUND),
        organization_id=org_id,
        user_id=current_user.id,
        report_type=ReportType.FOUND,
        item_name=item_name.strip(),
        category=category.strip(),
        description=description.strip(),
        private_verification_description=(
            private_verification_description.strip() if private_verification_description else None
        ),
        handover_notes=handover_notes.strip() if handover_notes else None,
        brand=brand.strip() if brand else None,
        color=color.strip() if color else None,
        location=location.strip(),
        event_datetime=event_datetime,
        status=ReportStatus.SUBMITTED,
    )
    db.add(report)
    db.flush()

    if file_tuples:
        attach_uploaded_images(db, report=report, files=file_tuples, storage=storage)

    record_audit_log(
        db,
        action="REPORT_CREATED",
        entity_type="REPORT",
        entity_id=report.id,
        organization_id=org_id,
        actor_user_id=current_user.id,
        details={"report_type": "FOUND", "report_number": report.report_number},
    )
    db.commit()
    workflow_id = enqueue_report_processing(db, report)

    loaded = db.scalar(select(Report).options(selectinload(Report.images)).where(Report.id == report.id))
    return ReportCreatedResponse(
        report=serialize_report(loaded or report, storage, include_private=True),
        workflow_id=workflow_id,
        processing_status=(loaded or report).status.value,
    )


@router.get("", response_model=PaginatedReportsResponse)
def list_reports(
    report_type: ReportType | None = None,
    category: str | None = None,
    location: str | None = None,
    search: str | None = None,
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort_by: str = Query(default="newest", pattern="^(newest|oldest|event_desc|event_asc)$"),
    nearest_only: bool = False,
    near_location: str | None = None,
    organization_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = resolve_org_scope(current_user, organization_id)
    filters = [Report.organization_id == org_id, Report.deleted_at.is_(None)]
    if report_type:
        filters.append(Report.report_type == report_type)
    if category:
        filters.append(Report.category.ilike(f"%{category.strip()}%"))
    if location:
        filters.append(Report.location.ilike(f"%{location.strip()}%"))
    if status_filter:
        filters.append(Report.status == status_filter)
    if date_from:
        filters.append(Report.event_datetime >= date_from)
    if date_to:
        filters.append(Report.event_datetime <= date_to)
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Report.item_name.ilike(term),
                Report.description.ilike(term),
                Report.brand.ilike(term),
                Report.color.ilike(term),
                Report.report_number.ilike(term),
            )
        )

    order_clause = {
        "newest": Report.created_at.desc(),
        "oldest": Report.created_at.asc(),
        "event_desc": Report.event_datetime.desc(),
        "event_asc": Report.event_datetime.asc(),
    }[sort_by]

    storage = get_storage_service()
    if nearest_only:
        target_location = (near_location or current_user.location or "").strip()
        if not target_location:
            return PaginatedReportsResponse(items=[], total=0, page=page, page_size=page_size)
        org = db.scalar(select(Organization).where(Organization.id == org_id))
        predefined = org.predefined_locations if org else []
        loc_provider = get_location_provider()
        candidates = db.scalars(
            select(Report).options(selectinload(Report.images)).where(*filters).order_by(order_clause)
        ).all()
        ranked = []
        for rep in candidates:
            is_near, score = loc_provider.is_nearest_location(
                user_location=target_location,
                report_location=rep.location,
                predefined_locations=predefined,
            )
            if is_near:
                ranked.append((score, rep))
        ranked.sort(key=lambda item: item[0], reverse=True)
        total = len(ranked)
        sliced = [rep for _, rep in ranked[(page - 1) * page_size : page * page_size]]
        return PaginatedReportsResponse(
            items=[serialize_report(r, storage, include_private=False) for r in sliced],
            total=total,
            page=page,
            page_size=page_size,
        )

    total = db.scalar(select(func.count(Report.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Report)
        .options(selectinload(Report.images))
        .where(*filters)
        .order_by(order_clause)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    # Public listing never exposes private_verification_description
    return PaginatedReportsResponse(
        items=[serialize_report(r, storage, include_private=False) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/my", response_model=PaginatedReportsResponse)
def list_my_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = [Report.user_id == current_user.id, Report.deleted_at.is_(None)]
    if current_user.organization_id:
        filters.append(Report.organization_id == current_user.organization_id)
    total = db.scalar(select(func.count(Report.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Report)
        .options(selectinload(Report.images))
        .where(*filters)
        .order_by(Report.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    storage = get_storage_service()
    return PaginatedReportsResponse(
        items=[serialize_report(r, storage, include_private=False) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{report_id}", response_model=ReportAdminResponse | ReportPublicResponse)
def get_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.scalar(
        select(Report)
        .options(selectinload(Report.images))
        .where(Report.id == report_id, Report.deleted_at.is_(None))
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_same_organization(current_user, report.organization_id)

    storage = get_storage_service()
    return serialize_report(report, storage, include_private=_can_view_private(current_user, report))


@router.put("/{report_id}", response_model=ReportAdminResponse | ReportPublicResponse)
def update_report(
    report_id: uuid.UUID,
    payload: ReportUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.scalar(
        select(Report)
        .options(selectinload(Report.images))
        .where(Report.id == report_id, Report.deleted_at.is_(None))
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_same_organization(current_user, report.organization_id)

    is_admin = current_user.role in (UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)
    if report.user_id != current_user.id and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this report")

    if payload.status is not None and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins or staff may override status")

    reprocess_needed = False
    for field in ("item_name", "category", "description", "brand", "color", "location", "event_datetime"):
        val = getattr(payload, field)
        if val is not None:
            setattr(report, field, val.strip() if isinstance(val, str) else val)
            reprocess_needed = True

    if payload.private_verification_description is not None:
        report.private_verification_description = payload.private_verification_description.strip()
    if payload.handover_notes is not None:
        report.handover_notes = payload.handover_notes.strip()
    if payload.status is not None:
        report.status = payload.status

    record_audit_log(
        db,
        action="REPORT_UPDATED",
        entity_type="REPORT",
        entity_id=report.id,
        organization_id=report.organization_id,
        actor_user_id=current_user.id,
        details={"reprocess_triggered": reprocess_needed},
    )
    db.commit()

    if reprocess_needed and payload.status is None:
        enqueue_report_processing(db, report)

    db.refresh(report)
    storage = get_storage_service()
    return serialize_report(report, storage, include_private=_can_view_private(current_user, report))


@router.delete("/{report_id}")
def delete_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.scalar(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_same_organization(current_user, report.organization_id)

    is_admin = current_user.role in (UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN)
    if report.user_id != current_user.id and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this report")

    report.deleted_at = datetime.now(UTC)
    report.status = ReportStatus.ARCHIVED
    record_audit_log(
        db,
        action="REPORT_DELETED",
        entity_type="REPORT",
        entity_id=report.id,
        organization_id=report.organization_id,
        actor_user_id=current_user.id,
    )
    db.commit()
    return {"message": "Report archived successfully"}


@router.get("/{report_id}/processing-status", response_model=ReportProcessingStatusResponse)
def get_report_processing_status(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.scalar(select(Report).where(Report.id == report_id, Report.deleted_at.is_(None)))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_same_organization(current_user, report.organization_id)

    latest_run = db.scalar(
        select(AgentRun)
        .options(selectinload(AgentRun.events))
        .where(AgentRun.report_id == report.id)
        .order_by(AgentRun.created_at.desc())
    )
    events_out = []
    if latest_run:
        events_out = [
            {
                "node_name": ev.node_name,
                "event_type": ev.event_type,
                "execution_status": ev.execution_status,
                "duration_ms": ev.duration_ms,
                "safe_metadata": ev.safe_metadata,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in latest_run.events
        ]

    return ReportProcessingStatusResponse(
        report_id=report.id,
        report_number=report.report_number,
        report_status=report.status,
        processing_error=report.processing_error,
        workflow_id=latest_run.workflow_id if latest_run else None,
        workflow_status=latest_run.workflow_status.value if latest_run else None,
        started_at=latest_run.started_at if latest_run else None,
        completed_at=latest_run.completed_at if latest_run else None,
        events=events_out,
    )
