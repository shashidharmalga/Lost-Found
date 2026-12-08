from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import enforce_auth_rate_limit, get_current_user
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.enums import OrganizationStatus, UserRole, UserStatus
from app.models.organization import Organization
from app.models.user import PasswordResetToken, RefreshToken, User
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.services.audit_service import record_audit_log
from app.services.notification_service import is_smtp_configured, send_email_if_configured

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _to_user_response(db: Session, user: User) -> UserResponse:
    org_name = None
    if user.organization_id:
        org_name = db.scalar(select(Organization.name).where(Organization.id == user.organization_id))
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        organization_id=user.organization_id,
        organization_name=org_name,
        location=user.location,
        status=user.status,
        notification_preferences=user.notification_preferences or {},
        created_at=user.created_at,
    )


def _issue_tokens(db: Session, user: User) -> AuthTokenResponse:
    settings = get_settings()
    org_str = str(user.organization_id) if user.organization_id else None
    access = create_access_token(subject=str(user.id), role=user.role.value, organization_id=org_str)
    refresh, jti, expires_at = create_refresh_token(subject=str(user.id))
    db.add(RefreshToken(user_id=user.id, token_jti=jti, expires_at=expires_at))
    db.commit()
    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_to_user_response(db, user),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    _: None = Depends(enforce_auth_rate_limit),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email_norm)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    org: Organization | None = None
    if payload.invite_code:
        org = db.scalar(
            select(Organization).where(
                Organization.invite_code == payload.invite_code.strip(),
                Organization.deleted_at.is_(None),
            )
        )
    elif payload.organization_id:
        org = db.scalar(
            select(Organization).where(
                Organization.id == payload.organization_id,
                Organization.deleted_at.is_(None),
            )
        )
    elif payload.organization_slug:
        org = db.scalar(
            select(Organization).where(
                Organization.slug == payload.organization_slug.strip().lower(),
                Organization.deleted_at.is_(None),
            )
        )
    else:
        # Single-organization mode: automatically bind to the active default organization
        org = db.scalar(
            select(Organization)
            .where(Organization.status == OrganizationStatus.ACTIVE, Organization.deleted_at.is_(None))
            .order_by(Organization.created_at.asc())
        )

    if org is None or org.status != OrganizationStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organization is available for registration",
        )

    user = User(
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        role=UserRole.USER,
        organization_id=org.id,
        location=payload.location.strip() if payload.location else None,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        action="USER_REGISTERED",
        entity_type="USER",
        entity_id=user.id,
        organization_id=org.id,
        actor_user_id=user.id,
        details={"role": UserRole.USER.value},
        ip_address=request.client.host if request.client else None,
    )
    return _issue_tokens(db, user)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    _: None = Depends(enforce_auth_rate_limit),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm, User.deleted_at.is_(None)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended or inactive")

    if user.organization_id:
        org = db.scalar(select(Organization).where(Organization.id == user.organization_id, Organization.deleted_at.is_(None)))
        if org is None or org.status != OrganizationStatus.ACTIVE:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization is suspended")

    record_audit_log(
        db,
        action="USER_LOGIN",
        entity_type="USER",
        entity_id=user.id,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return _issue_tokens(db, user)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token") from None

    if decoded.get("type") != "refresh" or not decoded.get("jti"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_jti == decoded["jti"]))
    if stored is None or stored.revoked or stored.expires_at < datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked")

    user = db.scalar(select(User).where(User.id == stored.user_id, User.deleted_at.is_(None)))
    if user is None or user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")

    # Rotate refresh token
    stored.revoked = True
    return _issue_tokens(db, user)


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.refresh_token:
        try:
            decoded = decode_token(payload.refresh_token)
            jti = decoded.get("jti")
            if jti:
                stored = db.scalar(
                    select(RefreshToken).where(RefreshToken.token_jti == jti, RefreshToken.user_id == current_user.id)
                )
                if stored:
                    stored.revoked = True
        except jwt.PyJWTError:
            pass

    record_audit_log(
        db,
        action="USER_LOGOUT",
        entity_type="USER",
        entity_id=current_user.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Logged out successfully"}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    _: None = Depends(enforce_auth_rate_limit),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm, User.deleted_at.is_(None)))
    email_sent = False
    if user is not None:
        raw_token, digest = generate_opaque_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=digest,
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        db.commit()
        if is_smtp_configured():
            email_sent = send_email_if_configured(
                to_email=user.email,
                subject="[Lost & Found] Password Reset",
                body=f"Use this password reset token within 30 minutes: {raw_token}",
            )

    return {
        "message": "If an account exists for that email, reset instructions have been processed.",
        "email_dispatched": email_sent,
        "note": None if is_smtp_configured() else "SMTP is not configured; contact your organization administrator or configure SMTP.",
    }


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    digest = hash_opaque_token(payload.token)
    reset_row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == digest))
    if reset_row is None or reset_row.used or reset_row.expires_at < datetime.now(UTC):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user = db.scalar(select(User).where(User.id == reset_row.user_id, User.deleted_at.is_(None)))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.password_hash = hash_password(payload.new_password)
    reset_row.used = True
    record_audit_log(
        db,
        action="PASSWORD_RESET",
        entity_type="USER",
        entity_id=user.id,
        organization_id=user.organization_id,
        actor_user_id=user.id,
    )
    db.commit()
    return {"message": "Password reset successfully"}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _to_user_response(db, current_user)


@router.put("/me", response_model=UserResponse)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.location is not None:
        current_user.location = payload.location.strip() or None
    if payload.notification_preferences is not None:
        prefs = dict(current_user.notification_preferences or {})
        prefs.update(payload.notification_preferences)
        current_user.notification_preferences = prefs
    db.commit()
    db.refresh(current_user)
    return _to_user_response(db, current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    current_user.password_hash = hash_password(payload.new_password)
    record_audit_log(
        db,
        action="PASSWORD_CHANGED",
        entity_type="USER",
        entity_id=current_user.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
    )
    db.commit()
    return {"message": "Password updated successfully"}
