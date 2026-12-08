import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.runtime import model_registry
from app.core.deps import assert_same_organization, require_roles, resolve_org_scope
from app.db.session import get_db
from app.models.agent_audit import AgentEvent, AgentRun
from app.models.enums import UserRole
from app.models.report import Report
from app.models.user import AuditLog, User
from app.schemas.workflow import AgentEventResponse, AgentRunResponse

router = APIRouter(prefix="/admin", tags=["Admin AI & Audit"])


@router.get("/ai/workflows", response_model=list[AgentRunResponse])
def list_ai_workflows(
    organization_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    stmt = select(AgentRun).options(selectinload(AgentRun.events), selectinload(AgentRun.report))
    if current_user.role != UserRole.SUPER_ADMIN or organization_id is not None:
        org_id = resolve_org_scope(current_user, organization_id)
        stmt = stmt.where(AgentRun.organization_id == org_id)

    runs = db.scalars(stmt.order_by(AgentRun.created_at.desc()).limit(limit)).all()
    return [
        AgentRunResponse(
            id=r.id,
            workflow_id=r.workflow_id,
            organization_id=r.organization_id,
            report_id=r.report_id,
            report_number=r.report.report_number if r.report else None,
            workflow_type=r.workflow_type,
            workflow_status=r.workflow_status,
            model_versions=r.model_versions or {},
            retry_count=r.retry_count,
            started_at=r.started_at,
            completed_at=r.completed_at,
            error_message=r.error_message,
            created_at=r.created_at,
            events=[AgentEventResponse.model_validate(e) for e in r.events],
        )
        for r in runs
    ]


@router.get("/ai/workflows/{workflow_run_id}", response_model=AgentRunResponse)
def get_ai_workflow(
    workflow_run_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    run = db.scalar(
        select(AgentRun).options(selectinload(AgentRun.events), selectinload(AgentRun.report)).where(AgentRun.id == workflow_run_id)
    )
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow run not found")
    assert_same_organization(current_user, run.organization_id)
    return AgentRunResponse(
        id=run.id,
        workflow_id=run.workflow_id,
        organization_id=run.organization_id,
        report_id=run.report_id,
        report_number=run.report.report_number if run.report else None,
        workflow_type=run.workflow_type,
        workflow_status=run.workflow_status,
        model_versions=run.model_versions or {},
        retry_count=run.retry_count,
        started_at=run.started_at,
        completed_at=run.completed_at,
        error_message=run.error_message,
        created_at=run.created_at,
        events=[AgentEventResponse.model_validate(e) for e in run.events],
    )


@router.get("/ai/workflows/{workflow_run_id}/events", response_model=list[AgentEventResponse])
def get_ai_workflow_events(
    workflow_run_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    run = db.scalar(select(AgentRun).where(AgentRun.id == workflow_run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow run not found")
    assert_same_organization(current_user, run.organization_id)
    return db.scalars(
        select(AgentEvent).where(AgentEvent.agent_run_id == run.id).order_by(AgentEvent.created_at.asc())
    ).all()


@router.get("/ai/models/status")
def get_ai_models_status(
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
):
    return model_registry.get_status()


@router.get("/audit-logs")
def list_audit_logs(
    organization_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if current_user.role != UserRole.SUPER_ADMIN or organization_id is not None:
        org_id = resolve_org_scope(current_user, organization_id)
        stmt = stmt.where(AuditLog.organization_id == org_id)
    logs = db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [
        {
            "id": str(l.id),
            "organization_id": str(l.organization_id) if l.organization_id else None,
            "actor_user_id": str(l.actor_user_id) if l.actor_user_id else None,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
