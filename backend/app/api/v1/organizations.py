import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import assert_same_organization, get_current_user, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.enums import OrganizationStatus, UserRole
from app.models.organization import Organization
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.organization import (
    MemberCreateRequest,
    MemberUpdateRequest,
    OrganizationCreateRequest,
    OrganizationPublicItem,
    OrganizationResponse,
    OrganizationUpdateRequest,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.get("/public", response_model=list[OrganizationPublicItem])
def list_public_organizations(db: Session = Depends(get_db)):
    """Public directory of active organizations for signup selection."""
    orgs = db.scalars(
        select(Organization)
        .where(Organization.status == OrganizationStatus.ACTIVE, Organization.deleted_at.is_(None))
        .order_by(Organization.name.asc())
    ).all()
    return orgs


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Organization.id).where(Organization.slug == payload.slug)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization slug already exists")
    if payload.invite_code and db.scalar(select(Organization.id).where(Organization.invite_code == payload.invite_code)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invite code already in use")

    org = Organization(
        name=payload.name.strip(),
        slug=payload.slug.strip().lower(),
        organization_type=payload.organization_type,
        contact_email=payload.contact_email.strip().lower(),
        invite_code=payload.invite_code,
        predefined_locations=[loc.model_dump() for loc in payload.predefined_locations],
        status=OrganizationStatus.ACTIVE,
    )
    db.add(org)
    db.flush()
    record_audit_log(
        db,
        action="ORGANIZATION_CREATED",
        entity_type="ORGANIZATION",
        entity_id=org.id,
        organization_id=org.id,
        actor_user_id=current_user.id,
        details={"slug": org.slug, "type": org.organization_type.value},
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("", response_model=list[OrganizationResponse])
def list_organizations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Organization).where(Organization.deleted_at.is_(None))
    if current_user.role != UserRole.SUPER_ADMIN:
        stmt = stmt.where(Organization.id == current_user.organization_id)
    return db.scalars(stmt.order_by(Organization.created_at.desc())).all()


@router.get("/{org_id}", response_model=OrganizationResponse)
def get_organization(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_same_organization(current_user, org_id)
    org = db.scalar(select(Organization).where(Organization.id == org_id, Organization.deleted_at.is_(None)))
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return org


@router.put("/{org_id}", response_model=OrganizationResponse)
def update_organization(
    org_id: uuid.UUID,
    payload: OrganizationUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN)),
    db: Session = Depends(get_db),
):
    assert_same_organization(current_user, org_id)
    org = db.scalar(select(Organization).where(Organization.id == org_id, Organization.deleted_at.is_(None)))
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    if current_user.role != UserRole.SUPER_ADMIN and payload.status is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SUPER_ADMIN may change organization status",
        )

    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.organization_type is not None:
        org.organization_type = payload.organization_type
    if payload.contact_email is not None:
        org.contact_email = payload.contact_email.strip().lower()
    if payload.status is not None:
        org.status = payload.status
    if payload.invite_code is not None:
        org.invite_code = payload.invite_code
    if payload.predefined_locations is not None:
        org.predefined_locations = [loc.model_dump() for loc in payload.predefined_locations]

    record_audit_log(
        db,
        action="ORGANIZATION_UPDATED",
        entity_type="ORGANIZATION",
        entity_id=org.id,
        organization_id=org.id,
        actor_user_id=current_user.id,
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("/{org_id}/members", response_model=list[UserResponse])
def list_organization_members(
    org_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN, UserRole.STAFF)),
    db: Session = Depends(get_db),
):
    assert_same_organization(current_user, org_id)
    members = db.scalars(
        select(User)
        .where(User.organization_id == org_id, User.deleted_at.is_(None))
        .order_by(User.created_at.desc())
    ).all()
    org_name = db.scalar(select(Organization.name).where(Organization.id == org_id))
    return [
        UserResponse(
            id=u.id,
            name=u.name,
            email=u.email,
            role=u.role,
            organization_id=u.organization_id,
            organization_name=org_name,
            location=u.location,
            status=u.status,
            notification_preferences=u.notification_preferences or {},
            created_at=u.created_at,
        )
        for u in members
    ]


@router.post("/{org_id}/members", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_organization_member(
    org_id: uuid.UUID,
    payload: MemberCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN)),
    db: Session = Depends(get_db),
):
    assert_same_organization(current_user, org_id)
    if current_user.role != UserRole.SUPER_ADMIN and payload.role == UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization administrators cannot assign SUPER_ADMIN privileges",
        )
    org = db.scalar(select(Organization).where(Organization.id == org_id, Organization.deleted_at.is_(None)))
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    email_norm = payload.email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email_norm)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")

    member = User(
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        role=payload.role,
        organization_id=org_id,
    )
    db.add(member)
    db.flush()
    record_audit_log(
        db,
        action="MEMBER_CREATED",
        entity_type="USER",
        entity_id=member.id,
        organization_id=org_id,
        actor_user_id=current_user.id,
        details={"assigned_role": payload.role.value},
    )
    db.commit()
    db.refresh(member)
    return UserResponse(
        id=member.id,
        name=member.name,
        email=member.email,
        role=member.role,
        organization_id=member.organization_id,
        organization_name=org.name,
        status=member.status,
        notification_preferences=member.notification_preferences or {},
        created_at=member.created_at,
    )


@router.put("/{org_id}/members/{user_id}", response_model=UserResponse)
def update_organization_member(
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MemberUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.ORGANIZATION_ADMIN)),
    db: Session = Depends(get_db),
):
    assert_same_organization(current_user, org_id)
    if current_user.role != UserRole.SUPER_ADMIN and payload.role == UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization administrators cannot assign SUPER_ADMIN privileges",
        )

    member = db.scalar(
        select(User).where(User.id == user_id, User.organization_id == org_id, User.deleted_at.is_(None))
    )
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found in organization")

    if member.role == UserRole.SUPER_ADMIN and current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify a SUPER_ADMIN user")

    if payload.role is not None:
        member.role = payload.role
    if payload.status is not None:
        member.status = payload.status

    record_audit_log(
        db,
        action="MEMBER_UPDATED",
        entity_type="USER",
        entity_id=member.id,
        organization_id=org_id,
        actor_user_id=current_user.id,
        details={"role": member.role.value, "status": member.status.value},
    )
    db.commit()
    db.refresh(member)
    org_name = db.scalar(select(Organization.name).where(Organization.id == org_id))
    return UserResponse(
        id=member.id,
        name=member.name,
        email=member.email,
        role=member.role,
        organization_id=member.organization_id,
        organization_name=org_name,
        status=member.status,
        notification_preferences=member.notification_preferences or {},
        created_at=member.created_at,
    )
