import io
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import text

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import app
from app.models.enums import OrganizationStatus, OrganizationType, UserRole, UserStatus
from app.models.organization import Organization
from app.models.user import User


def _create_wallet_jpeg(color=(28, 28, 32), badge=(200, 205, 212)) -> bytes:
    img = Image.new("RGB", (256, 256), (235, 235, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([48, 70, 208, 186], fill=color, outline=(15, 15, 15), width=4)
    draw.ellipse([112, 112, 144, 144], fill=badge)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Use isolated test PostgreSQL database and temp storage; run Celery eagerly
    import os
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import app.db.session as db_session_mod
    import app.agents.nodes.intake as n_intake
    import app.agents.nodes.image_analysis as n_img
    import app.agents.nodes.text_analysis as n_txt
    import app.agents.nodes.candidate_retrieval as n_cand
    import app.agents.nodes.match_evaluation as n_match
    import app.agents.nodes.notification as n_notif
    import app.agents.nodes.audit as n_audit
    import app.workers.tasks as w_tasks

    test_db_url = os.getenv(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://lostfound:lostfound_dev_password@127.0.0.1:5433/lostfound_test",
    )
    test_engine = create_engine(test_db_url, pool_pre_ping=True, future=True)
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    for mod in (db_session_mod, n_intake, n_img, n_txt, n_cand, n_match, n_notif, n_audit, w_tasks):
        monkeypatch.setattr(mod, "SessionLocal", TestSessionLocal)
    monkeypatch.setattr(db_session_mod, "engine", test_engine)
    app.dependency_overrides[db_session_mod.get_db] = override_get_db

    settings = get_settings()
    monkeypatch.setattr(settings, "LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "CELERY_TASK_ALWAYS_EAGER", True)
    from app.workers.celery_app import celery_app

    celery_app.conf.task_always_eager = True

    with test_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    with TestClient(app) as tc:
        yield tc

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def _seed_two_orgs():
    import app.db.session as db_session_mod

    with db_session_mod.SessionLocal() as db:
        org_a = Organization(
            name="Org Alpha University",
            slug="org-alpha",
            organization_type=OrganizationType.UNIVERSITY,
            contact_email="alpha@test.edu",
            invite_code="ALPHA-1",
            predefined_locations=[
                {"name": "Central Library Atrium", "zone": "Library"},
                {"name": "Central Library 2nd Floor", "zone": "Library"},
                {"name": "Sports Complex", "zone": "Athletics"},
            ],
            status=OrganizationStatus.ACTIVE,
        )
        org_b = Organization(
            name="Org Beta Airport",
            slug="org-beta",
            organization_type=OrganizationType.AIRPORT,
            contact_email="beta@test.org",
            invite_code="BETA-1",
            status=OrganizationStatus.ACTIVE,
        )
        db.add_all([org_a, org_b])
        db.flush()

        admin_a = User(
            name="Admin Alpha",
            email="admin_a@alpha.edu",
            password_hash=hash_password("AdminPass123!"),
            role=UserRole.ORGANIZATION_ADMIN,
            organization_id=org_a.id,
            status=UserStatus.ACTIVE,
        )
        admin_b = User(
            name="Admin Beta",
            email="admin_b@beta.org",
            password_hash=hash_password("AdminPass123!"),
            role=UserRole.ORGANIZATION_ADMIN,
            organization_id=org_b.id,
            status=UserStatus.ACTIVE,
        )
        db.add_all([admin_a, admin_b])
        db.commit()
        return str(org_a.id), str(org_b.id)


@pytest.mark.ai_integration
def test_end_to_end_acceptance_workflows(client: TestClient, monkeypatch):
    org_a_id, org_b_id = _seed_two_orgs()

    # Register User A (with location) & User B in Org A, and User C in Org B
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "name": "User A",
            "email": "user_a@alpha.edu",
            "password": "Password123!",
            "location": "Central Library Atrium",
            "organization_id": org_a_id,
        },
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "name": "User B",
            "email": "user_b@alpha.edu",
            "password": "Password123!",
            "invite_code": "ALPHA-1",
        },
    )
    assert reg_b.status_code == 201
    headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    reg_c = client.post(
        "/api/v1/auth/register",
        json={
            "name": "User C",
            "email": "user_c@beta.org",
            "password": "Password123!",
            "organization_id": org_b_id,
        },
    )
    assert reg_c.status_code == 201
    headers_c = {"Authorization": f"Bearer {reg_c.json()['access_token']}"}

    # Login Admin A & Admin B
    login_admin_a = client.post(
        "/api/v1/auth/login",
        json={"email": "admin_a@alpha.edu", "password": "AdminPass123!"},
    )
    assert login_admin_a.status_code == 200
    headers_admin_a = {"Authorization": f"Bearer {login_admin_a.json()['access_token']}"}

    login_admin_b = client.post(
        "/api/v1/auth/login",
        json={"email": "admin_b@beta.org", "password": "AdminPass123!"},
    )
    assert login_admin_b.status_code == 200
    headers_admin_b = {"Authorization": f"Bearer {login_admin_b.json()['access_token']}"}

    # TEST 1: Lost-item workflow (User A in Org A)
    now_iso = datetime.now(UTC).isoformat()
    wallet_bytes = _create_wallet_jpeg()
    lost_resp = client.post(
        "/api/v1/reports/lost",
        headers=headers_a,
        data={
            "item_name": "Black leather wallet",
            "category": "Wallet",
            "description": "Black leather wallet with a small silver logo.",
            "brand": "Bellroy",
            "color": "Black",
            "location": "Central Library Atrium",
            "event_datetime": now_iso,
        },
        files=[("images", ("wallet.jpg", wallet_bytes, "image/jpeg"))],
    )
    assert lost_resp.status_code == 201
    lost_id = lost_resp.json()["report"]["id"]
    assert lost_resp.json()["report"]["images"][0]["processing_status"] == "COMPLETED"

    proc_lost = client.get(f"/api/v1/reports/{lost_id}/processing-status", headers=headers_a)
    assert proc_lost.status_code == 200
    assert proc_lost.json()["workflow_status"] == "COMPLETED"

    # TEST 2: Found-item workflow (User B in Org A) -> real CLIP + MiniLM similarity match
    found_resp = client.post(
        "/api/v1/reports/found",
        headers=headers_b,
        data={
            "item_name": "Dark black leather purse",
            "category": "Purse",
            "description": "Dark black leather purse containing cards and a metallic logo.",
            "private_verification_description": "Contains student ID ending in 4829 and silver guitar pick.",
            "handover_notes": "Library Security Desk",
            "color": "Black",
            "location": "Central Library Atrium",
            "event_datetime": now_iso,
        },
        files=[("images", ("found_purse.jpg", _create_wallet_jpeg((32, 32, 36), (205, 208, 215)), "image/jpeg"))],
    )
    assert found_resp.status_code == 201
    found_id = found_resp.json()["report"]["id"]

    # Ensure private_verification_description is NOT exposed on public report listing to User A
    public_found = client.get(f"/api/v1/reports/{found_id}", headers=headers_a)
    assert public_found.status_code == 200
    assert "private_verification_description" not in public_found.json()

    # Verify User A sees nearest-location lost items (Library), excluding far Sports Complex items
    far_lost = client.post(
        "/api/v1/reports/lost",
        headers=headers_b,
        data={
            "item_name": "Tennis Racket",
            "category": "Other",
            "description": "Carbon fiber tennis racket in black sleeve",
            "location": "Sports Complex",
            "event_datetime": now_iso,
        },
    )
    assert far_lost.status_code == 201
    near_dash = client.get("/api/v1/dashboard/user", headers=headers_a).json()
    near_names = [i["item_name"] for i in near_dash["nearest_lost_items"]]
    assert "Black leather wallet" in near_names
    assert "Tennis Racket" not in near_names
    near_explore = client.get("/api/v1/reports?report_type=LOST&nearest_only=true", headers=headers_a).json()
    assert all(r["location"] != "Sports Complex" for r in near_explore["items"])

    # Public unauthenticated search area & Gmail/message contact workflow
    pub_search = client.get("/api/v1/public/reports?search=wallet")
    assert pub_search.status_code == 200
    pub_items = pub_search.json()["items"]
    assert any(item["id"] == lost_id for item in pub_items)
    assert all("private_verification_description" not in item for item in pub_items)

    gmail_res = client.get(f"/api/v1/public/reports/{lost_id}/gmail-link")
    assert gmail_res.status_code == 200
    assert gmail_res.json()["gmail_compose_url"].startswith("https://mail.google.com/mail/?")

    contact_res = client.post(
        f"/api/v1/public/reports/{lost_id}/contact",
        json={
            "sender_name": "Public Finder",
            "sender_email": "finder@gmail.com",
            "message": "I saw your black leather wallet near the library entrance.",
        },
    )
    assert contact_res.status_code == 200
    assert contact_res.json()["notification_saved"] is True
    assert "gmail_compose_url" in contact_res.json()
    owner_notifs = client.get("/api/v1/notifications", headers=headers_a).json()
    assert any("finder@gmail.com" in n["message"] for n in owner_notifs)

    # Verify User A sees the genuine match
    matches_resp = client.get(f"/api/v1/reports/{lost_id}/matches", headers=headers_a)
    assert matches_resp.status_code == 200
    matches = matches_resp.json()
    assert len(matches) >= 1
    match_id = matches[0]["id"]
    assert matches[0]["final_score"] >= 70.0
    assert matches[0]["image_score"] > 70.0
    assert matches[0]["text_score"] > 50.0

    # TEST 3: Claim workflow (User A claims -> Admin A requests more info -> User A adds evidence -> Admin A approves)
    claim_resp = client.post(
        "/api/v1/claims",
        headers=headers_a,
        data={
            "match_id": match_id,
            "explanation": "It has my student ID ending in 4829 and a silver guitar pick inside the coin pocket.",
        },
        files=[("evidence_files", ("receipt.jpg", _create_wallet_jpeg((80, 90, 100), (240, 240, 240)), "image/jpeg"))],
    )
    assert claim_resp.status_code == 201
    claim_id = claim_resp.json()["id"]

    more_info_resp = client.put(
        f"/api/v1/admin/claims/{claim_id}/review",
        headers=headers_admin_a,
        json={"decision": "REQUEST_MORE_INFO", "reviewer_notes": "Please state the issuing university name on the card."},
    )
    assert more_info_resp.status_code == 200
    assert more_info_resp.json()["status"] == "MORE_INFO_REQUESTED"

    notifs_a = client.get("/api/v1/notifications", headers=headers_a).json()
    assert any(n["notification_type"] == "MORE_INFO_REQUESTED" for n in notifs_a)

    add_ev = client.post(
        f"/api/v1/claims/{claim_id}/evidence",
        headers=headers_a,
        data={"additional_info": "The card is issued by Org Alpha University."},
    )
    assert add_ev.status_code == 200
    assert add_ev.json()["status"] == "UNDER_REVIEW"

    approve_resp = client.put(
        f"/api/v1/admin/claims/{claim_id}/review",
        headers=headers_admin_a,
        json={"decision": "APPROVE", "reviewer_notes": "Private attributes verified."},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "APPROVED"

    # TEST 4: Recovery workflow
    rec_resp = client.post(
        "/api/v1/recoveries",
        headers=headers_admin_a,
        json={
            "claim_id": claim_id,
            "handover_location": "Library Security Desk",
            "handover_status": "HANDED_OVER",
            "staff_notes": "Photo ID verified at desk.",
        },
    )
    assert rec_resp.status_code == 201
    assert rec_resp.json()["handover_status"] == "HANDED_OVER"

    lost_after = client.get(f"/api/v1/reports/{lost_id}", headers=headers_a).json()
    assert lost_after["status"] == "RECOVERED"

    # TEST 5: Multi-organization isolation (Org B user & admin cannot access Org A reports/claims)
    cross_report = client.get(f"/api/v1/reports/{lost_id}", headers=headers_c)
    assert cross_report.status_code == 403
    cross_claim = client.get(f"/api/v1/claims/{claim_id}", headers=headers_admin_b)
    assert cross_claim.status_code == 403
    org_b_reports = client.get("/api/v1/reports", headers=headers_c).json()
    assert org_b_reports["total"] == 0

    # Audit logs check
    audits = client.get("/api/v1/admin/audit-logs", headers=headers_admin_a).json()
    actions = {a["action"] for a in audits}
    assert {"CLAIM_SUBMITTED", "CLAIM_REQUEST_MORE_INFO", "CLAIM_APPROVE", "RECOVERY_CREATED"}.issubset(actions)

    # TEST 6: Failure handling — invalid upload rejected, simulated AI failure preserves report and allows retry
    bad_upload = client.post(
        "/api/v1/reports/lost",
        headers=headers_a,
        data={
            "item_name": "Invalid file test",
            "category": "Other",
            "description": "Testing invalid file upload guard",
            "location": "Campus",
            "event_datetime": now_iso,
        },
        files=[("images", ("bad.jpg", b"not-a-real-image", "image/jpeg"))],
    )
    assert bad_upload.status_code == 400

    # Simulate model unavailability during text analysis -> report preserved with FAILED_AI, no fabricated matches
    from app.ai.runtime import model_registry

    orig_text_svc = model_registry.text_service
    monkeypatch.setattr(model_registry, "text_service", None)
    monkeypatch.setitem(model_registry.load_errors, "text", "Simulated model unavailable")

    fail_report = client.post(
        "/api/v1/reports/lost",
        headers=headers_a,
        data={
            "item_name": "Blue umbrella",
            "category": "Other",
            "description": "Navy blue folding umbrella left in lecture hall",
            "location": "Lecture Hall B",
            "event_datetime": now_iso,
        },
    )
    assert fail_report.status_code == 201
    fail_id = fail_report.json()["report"]["id"]
    fail_status = client.get(f"/api/v1/reports/{fail_id}/processing-status", headers=headers_a).json()
    assert fail_status["report_status"] == "FAILED_AI"
    assert fail_status["workflow_status"] == "FAILED"
    assert client.get(f"/api/v1/reports/{fail_id}/matches", headers=headers_a).json() == []

    # Restore model & verify admin retry succeeds
    monkeypatch.setattr(model_registry, "text_service", orig_text_svc)
    model_registry.load_errors.pop("text", None)
    retry_resp = client.post(f"/api/v1/reports/{fail_id}/matches/refresh", headers=headers_admin_a)
    assert retry_resp.status_code == 200
    recovered_status = client.get(f"/api/v1/reports/{fail_id}/processing-status", headers=headers_a).json()
    assert recovered_status["workflow_status"] == "COMPLETED"
    assert recovered_status["report_status"] in ("ACTIVE", "MATCHED")
