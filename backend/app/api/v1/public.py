import urllib.parse
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import enforce_auth_rate_limit
from app.db.session import get_db
from app.models.enums import NotificationType, OrganizationStatus, ReportStatus, ReportType
from app.models.organization import Organization
from app.models.report import Report
from app.models.user import User
from app.schemas.report import PaginatedReportsResponse, ReportPublicResponse
from app.services.audit_service import record_audit_log
from app.services.location_service import get_map_geocoding_provider
from app.services.notification_service import create_notification, is_smtp_configured, send_email_if_configured
from app.services.report_service import serialize_report
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/public", tags=["Public Search"])

HIDDEN_PUBLIC_STATUSES = {
    ReportStatus.ARCHIVED,
    ReportStatus.DUPLICATE,
    ReportStatus.INVALID,
    ReportStatus.RECOVERED,
}


class PublicContactRequest(BaseModel):
    sender_name: str = Field(min_length=2, max_length=120)
    sender_email: EmailStr
    message: str = Field(min_length=5, max_length=2000)


def _build_gmail_compose_url(*, to_email: str, report: Report, body: str = "") -> str:
    subject = f"[Lost & Found] Regarding {report.report_type.value} Item: {report.item_name} ({report.report_number})"
    default_body = body or (
        f"Hello,\n\nI saw your {report.report_type.value.lower()} item report "
        f"({report.report_number} - {report.item_name}) at {report.location}.\n\nDetails:\n"
    )
    params = urllib.parse.urlencode(
        {
            "view": "cm",
            "fs": "1",
            "to": to_email,
            "su": subject,
            "body": default_body,
        }
    )
    return f"https://mail.google.com/mail/?{params}"


@router.get("/reports", response_model=PaginatedReportsResponse)
def public_search_reports(
    search: str | None = None,
    report_type: ReportType | None = None,
    category: str | None = None,
    location: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Unauthenticated common search area returning public-safe lost & found reports."""
    org = db.scalar(
        select(Organization)
        .where(Organization.status == OrganizationStatus.ACTIVE, Organization.deleted_at.is_(None))
        .order_by(Organization.created_at.asc())
    )
    if org is None:
        return PaginatedReportsResponse(items=[], total=0, page=page, page_size=page_size)

    filters = [
        Report.organization_id == org.id,
        Report.deleted_at.is_(None),
        Report.status.notin_(HIDDEN_PUBLIC_STATUSES),
    ]
    if report_type:
        filters.append(Report.report_type == report_type)
    if category:
        filters.append(Report.category.ilike(f"%{category.strip()}%"))
    if location:
        filters.append(Report.location.ilike(f"%{location.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Report.item_name.ilike(term),
                Report.description.ilike(term),
                Report.brand.ilike(term),
                Report.color.ilike(term),
                Report.location.ilike(term),
                Report.category.ilike(term),
                Report.report_number.ilike(term),
            )
        )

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


@router.get("/reports/{report_id}", response_model=ReportPublicResponse)
def public_get_report(report_id: uuid.UUID, db: Session = Depends(get_db)):
    report = db.scalar(
        select(Report)
        .options(selectinload(Report.images))
        .where(
            Report.id == report_id,
            Report.deleted_at.is_(None),
            Report.status.notin_(HIDDEN_PUBLIC_STATUSES),
        )
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    storage = get_storage_service()
    return serialize_report(report, storage, include_private=False)


@router.get("/reports/{report_id}/gmail-link")
def get_public_gmail_compose_link(report_id: uuid.UUID, db: Session = Depends(get_db)):
    report = db.scalar(
        select(Report).where(
            Report.id == report_id,
            Report.deleted_at.is_(None),
            Report.status.notin_(HIDDEN_PUBLIC_STATUSES),
        )
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    owner = db.scalar(select(User).where(User.id == report.user_id, User.deleted_at.is_(None)))
    if owner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporter contact unavailable")
    return {
        "gmail_compose_url": _build_gmail_compose_url(to_email=owner.email, report=report),
        "mailto_url": f"mailto:{owner.email}?subject="
        + urllib.parse.quote(f"[Lost & Found] {report.item_name} ({report.report_number})"),
    }


@router.post("/reports/{report_id}/contact")
def contact_report_owner(
    report_id: uuid.UUID,
    payload: PublicContactRequest,
    request: Request,
    _: None = Depends(enforce_auth_rate_limit),
    db: Session = Depends(get_db),
):
    """Allow an unauthenticated public user to message/Gmail the reporter with item details."""
    report = db.scalar(
        select(Report).where(
            Report.id == report_id,
            Report.deleted_at.is_(None),
            Report.status.notin_(HIDDEN_PUBLIC_STATUSES),
        )
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    owner = db.scalar(select(User).where(User.id == report.user_id, User.deleted_at.is_(None)))
    if owner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporter unavailable")

    msg_text = (
        f"Message from {payload.sender_name.strip()} ({payload.sender_email}) regarding "
        f"{report.report_type.value} report {report.report_number} ({report.item_name}):\n\n"
        f"{payload.message.strip()}"
    )

    # Save in-app notification for the report owner
    create_notification(
        db,
        user_id=owner.id,
        organization_id=report.organization_id,
        title=f"New message about {report.item_name} ({report.report_number})",
        message=msg_text,
        notification_type=NotificationType.SYSTEM_ALERT,
        related_entity_type="REPORT",
        related_entity_id=report.id,
    )

    email_dispatched = False
    if is_smtp_configured():
        email_dispatched = send_email_if_configured(
            to_email=owner.email,
            subject=f"[Lost & Found] Message regarding {report.item_name} ({report.report_number})",
            body=msg_text,
            reply_to=str(payload.sender_email),
        )

    record_audit_log(
        db,
        action="PUBLIC_REPORTER_CONTACTED",
        entity_type="REPORT",
        entity_id=report.id,
        organization_id=report.organization_id,
        details={"email_dispatched": email_dispatched},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    gmail_url = _build_gmail_compose_url(
        to_email=owner.email,
        report=report,
        body=(
            f"Hi {owner.name},\n\n"
            f"From: {payload.sender_name.strip()} ({payload.sender_email})\n"
            f"Regarding: {report.report_number} - {report.item_name}\n\n"
            f"{payload.message.strip()}\n"
        ),
    )

    return {
        "message": "Your message has been delivered to the reporter's inbox.",
        "notification_saved": True,
        "email_dispatched": email_dispatched,
        "gmail_compose_url": gmail_url,
    }


@router.get("/location/reverse")
def reverse_geocode_location(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
):
    """Resolve browser geolocation coordinates into a clean human-readable area name via map API."""
    provider = get_map_geocoding_provider()
    try:
        return provider.reverse_geocode(lat, lon)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Map location lookup failed: {exc}",
        ) from exc


@router.get("/location/search")
def search_map_locations(q: str = Query(..., min_length=2, max_length=150)):
    """Search real map places for location autocomplete."""
    provider = get_map_geocoding_provider()
    try:
        return {"results": provider.search_places(q)}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Map search failed: {exc}",
        ) from exc
