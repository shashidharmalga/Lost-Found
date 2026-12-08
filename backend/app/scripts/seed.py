"""Initializes the single organization, predefined venue locations, and baseline accounts."""

import os

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.enums import OrganizationStatus, OrganizationType, UserRole, UserStatus
from app.models.organization import Organization
from app.models.user import User


def seed_initial_data() -> None:
    super_email = os.getenv("BOOTSTRAP_SUPER_ADMIN_EMAIL", "superadmin@lostfound.org")
    super_password = os.getenv("BOOTSTRAP_SUPER_ADMIN_PASSWORD", "SuperAdmin#2026!")

    with SessionLocal() as db:
        # Migrate legacy .local seed emails if present
        for old_email, new_email in (
            ("superadmin@lostfound.local", "superadmin@lostfound.org"),
            ("admin@centralhub.local", "admin@centralhub.org"),
            ("user@centralhub.local", "user@centralhub.org"),
        ):
            old_user = db.scalar(select(User).where(User.email == old_email))
            if old_user is not None and not db.scalar(select(User.id).where(User.email == new_email)):
                old_user.email = new_email
        db.flush()

        if not db.scalar(select(User.id).where(User.email == super_email)):
            db.add(
                User(
                    name="Platform Super Admin",
                    email=super_email,
                    password_hash=hash_password(super_password),
                    role=UserRole.SUPER_ADMIN,
                    organization_id=None,
                    status=UserStatus.ACTIVE,
                )
            )

        # Single active organization
        single_org_spec = {
            "name": "Central Campus & Venue Hub",
            "slug": "central-hub",
            "organization_type": OrganizationType.UNIVERSITY,
            "contact_email": "lostfound@centralhub.org",
            "invite_code": "HUB-2026",
            "predefined_locations": [
                {"name": "Main Library - Ground Floor", "zone": "Library"},
                {"name": "Main Library - 2nd Floor Study Area", "zone": "Library"},
                {"name": "Student Union Cafeteria", "zone": "Student Union"},
                {"name": "Student Union Bookshop", "zone": "Student Union"},
                {"name": "Engineering Lecture Hall B", "zone": "Engineering"},
                {"name": "Science Lab Atrium", "zone": "Engineering"},
                {"name": "Sports & Recreation Center", "zone": "Athletics"},
            ],
        }

        org = db.scalar(select(Organization).where(Organization.slug == single_org_spec["slug"]))
        if org is None:
            org = Organization(
                name=single_org_spec["name"],
                slug=single_org_spec["slug"],
                organization_type=single_org_spec["organization_type"],
                contact_email=single_org_spec["contact_email"],
                invite_code=single_org_spec["invite_code"],
                predefined_locations=single_org_spec["predefined_locations"],
                status=OrganizationStatus.ACTIVE,
            )
            db.add(org)
            db.flush()
        else:
            org.name = single_org_spec["name"]
            org.contact_email = single_org_spec["contact_email"]
            org.predefined_locations = single_org_spec["predefined_locations"]
            org.status = OrganizationStatus.ACTIVE

        # Archive any old multi-org seed entries so only the single organization remains active
        for legacy_slug in ("northbridge-university", "metro-central-rail", "skyline-airport"):
            legacy = db.scalar(select(Organization).where(Organization.slug == legacy_slug))
            if legacy is not None:
                legacy.status = OrganizationStatus.ARCHIVED

        admin_email = "admin@centralhub.org"
        if not db.scalar(select(User.id).where(User.email == admin_email)):
            db.add(
                User(
                    name="Central Hub Admin",
                    email=admin_email,
                    password_hash=hash_password("OrgAdmin#2026!"),
                    role=UserRole.ORGANIZATION_ADMIN,
                    organization_id=org.id,
                    location="Main Library - Ground Floor",
                    status=UserStatus.ACTIVE,
                )
            )

        demo_user_email = "user@centralhub.org"
        if not db.scalar(select(User.id).where(User.email == demo_user_email)):
            db.add(
                User(
                    name="Regular Member",
                    email=demo_user_email,
                    password_hash=hash_password("UserPass#2026!"),
                    role=UserRole.USER,
                    organization_id=org.id,
                    location="Main Library - Ground Floor",
                    status=UserStatus.ACTIVE,
                )
            )

        db.commit()
    print("Single-organization seed completed successfully.")


if __name__ == "__main__":
    seed_initial_data()
