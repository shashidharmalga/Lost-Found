import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import OrganizationStatus, OrganizationType, UserRole, UserStatus


class PredefinedLocation(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    zone: str | None = Field(default=None, max_length=120)


class OrganizationCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    organization_type: OrganizationType = OrganizationType.OTHER
    contact_email: EmailStr
    invite_code: str | None = Field(default=None, min_length=4, max_length=64)
    predefined_locations: list[PredefinedLocation] = Field(default_factory=list)


class OrganizationUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    organization_type: OrganizationType | None = None
    contact_email: EmailStr | None = None
    status: OrganizationStatus | None = None
    invite_code: str | None = Field(default=None, min_length=4, max_length=64)
    predefined_locations: list[PredefinedLocation] | None = None


class OrganizationResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    organization_type: OrganizationType
    contact_email: EmailStr
    invite_code: str | None = None
    predefined_locations: list[dict[str, Any]]
    status: OrganizationStatus
    created_at: datetime

    model_config = {"from_attributes": True}


class OrganizationPublicItem(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    organization_type: OrganizationType
    predefined_locations: list[dict[str, Any]]

    model_config = {"from_attributes": True}


class MemberCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.USER


class MemberUpdateRequest(BaseModel):
    role: UserRole | None = None
    status: UserStatus | None = None
