import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.agent_audit import AgentRun
from app.models.enums import ReportStatus, ReportType, WorkflowStatus
from app.models.report import Report, ReportImage
from app.schemas.report import (
    ReportAdminResponse,
    ReportImagePublicResponse,
    ReportPublicResponse,
)
from app.services.storage_service import StorageService


def generate_report_number(report_type: ReportType) -> str:
    prefix = "LST" if report_type == ReportType.LOST else "FND"
    date_part = datetime.now(UTC).strftime("%Y%m%d")
    rand_part = secrets.token_hex(3).upper()
    return f"{prefix}-{date_part}-{rand_part}"


def serialize_report(
    report: Report,
    storage: StorageService,
    *,
    include_private: bool = False,
) -> ReportPublicResponse | ReportAdminResponse:
    images_out: list[ReportImagePublicResponse] = []
    for img in report.images:
        meta = img.object_metadata or {}
        yolo_meta = meta.get("yolo") or {}
        images_out.append(
            ReportImagePublicResponse(
                id=img.id,
                mime_type=img.mime_type,
                size_bytes=img.size_bytes,
                processing_status=img.processing_status,
                detected_objects=list(yolo_meta.get("detected_classes", [])),
                caption=meta.get("caption"),
                url=storage.get_signed_url(img.storage_key),
                created_at=img.created_at,
            )
        )

    base_kwargs = dict(
        id=report.id,
        report_number=report.report_number,
        organization_id=report.organization_id,
        user_id=report.user_id,
        report_type=report.report_type,
        item_name=report.item_name,
        category=report.category,
        description=report.description,
        handover_notes=report.handover_notes,
        brand=report.brand,
        color=report.color,
        location=report.location,
        event_datetime=report.event_datetime,
        status=report.status,
        processing_error=report.processing_error,
        images=images_out,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )
    if include_private:
        return ReportAdminResponse(
            **base_kwargs,
            private_verification_description=report.private_verification_description,
        )
    return ReportPublicResponse(**base_kwargs)


def enqueue_report_processing(db: Session, report: Report) -> str:
    workflow_id = f"wf-{report.id.hex[:12]}-{uuid.uuid4().hex[:8]}"
    agent_run = AgentRun(
        workflow_id=workflow_id,
        organization_id=report.organization_id,
        report_id=report.id,
        workflow_type="REPORT_MATCHING",
        workflow_status=WorkflowStatus.QUEUED,
    )
    db.add(agent_run)
    report.status = ReportStatus.PROCESSING
    report.processing_error = None
    db.commit()

    from app.workers.tasks import process_report_workflow

    try:
        process_report_workflow.delay(str(report.id), workflow_id)
    except Exception as exc:
        # Never discard report if Redis broker is momentarily unavailable; mark accurate status for retry
        agent_run.workflow_status = WorkflowStatus.FAILED
        agent_run.error_message = f"Failed to enqueue background task: {exc}"
        report.status = ReportStatus.FAILED_AI
        report.processing_error = f"Queue unavailable: {exc}"
        db.commit()
    return workflow_id


def attach_uploaded_images(
    db: Session,
    *,
    report: Report,
    files: list[tuple[str, bytes]],
    storage: StorageService,
) -> list[ReportImage]:
    created_images: list[ReportImage] = []
    for filename, raw_bytes in files:
        stored = storage.save_report_image(
            organization_id=report.organization_id,
            report_id=report.id,
            raw_bytes=raw_bytes,
            original_filename=filename,
        )
        img = ReportImage(
            report_id=report.id,
            organization_id=report.organization_id,
            storage_key=stored.storage_key,
            original_filename=stored.original_filename,
            mime_type=stored.mime_type,
            size_bytes=stored.size_bytes,
            sha256_hash=stored.sha256_hash,
        )
        db.add(img)
        created_images.append(img)
    return created_images
