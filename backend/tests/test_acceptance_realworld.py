import io
import os
from pathlib import Path
import sys
import uuid
import numpy as np
from PIL import Image
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.database.seed import seed_database  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import (  # noqa: E402
    Application,
    GisLayer,
    Jurisdiction,
    PlantationRecord,
    RefreshSession,
    SatelliteAlert,
    SatelliteMonitoringArea,
    WorkflowRule,
)


@pytest.fixture(scope="module")
def client():
    db = SessionLocal()
    try:
        seed_database(db, include_demo=True)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, identifier: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _make_jpeg_bytes() -> bytes:
    arr = np.zeros((140, 140, 3), dtype=np.uint8)
    arr[:, :, 0] = 55
    arr[:, :, 1] = 155
    arr[:, :, 2] = 45
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n"
        b"trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n"
    )


def test_clean_no_demo_seed_isolates_live_mode():
    db = SessionLocal()
    try:
        db.query(SatelliteAlert).filter(SatelliteAlert.mode == "DEMO").delete(synchronize_session=False)
        db.query(SatelliteMonitoringArea).filter(SatelliteMonitoringArea.mode == "DEMO").delete(
            synchronize_session=False
        )
        db.query(PlantationRecord).filter(PlantationRecord.mode == "DEMO").delete(synchronize_session=False)
        db.query(Application).filter(Application.mode == "DEMO").delete(synchronize_session=False)
        db.query(GisLayer).filter(GisLayer.is_sample.is_(True)).delete(synchronize_session=False)
        db.commit()

        seed_database(db, include_demo=False)

        assert db.query(Application).filter(Application.mode == "DEMO").count() == 0
        assert db.query(SatelliteMonitoringArea).filter(SatelliteMonitoringArea.mode == "DEMO").count() == 0
        assert db.query(SatelliteAlert).filter(SatelliteAlert.mode == "DEMO").count() == 0
        assert db.query(GisLayer).filter(GisLayer.is_sample.is_(True)).count() == 0
        assert db.query(WorkflowRule).count() >= 4
        assert db.query(Jurisdiction).count() >= 8
    finally:
        # Restore DEMO dataset in test DB for standalone E2E/integration test modules
        seed_database(db, include_demo=True)
        db.close()


def test_refresh_rotation_logout_profile_and_password_change(client: TestClient):
    suffix = uuid.uuid4().hex[:6]
    email = f"acct_{suffix}@example.com"
    mobile = f"9845{int(suffix, 16) % 1000000:06d}"

    with TestClient(app) as c1:
        reg = c1.post(
            "/api/auth/register",
            json={
                "full_name": f"Profile User {suffix}",
                "email": email,
                "mobile": mobile,
                "password": "OldPassword@2026",
                "address": "Initial Address, Padmanabhapuram",
            },
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        old_refresh = c1.cookies.get("tg_refresh_token")
        assert old_refresh

        # Refresh succeeds and rotates cookie
        ref1 = c1.post("/api/auth/refresh")
        assert ref1.status_code == 200, ref1.text
        rotated_refresh = c1.cookies.get("tg_refresh_token")
        assert rotated_refresh and rotated_refresh != old_refresh

        # Old refresh token must now be rejected (revoked in DB)
        with TestClient(app) as stale:
            stale.cookies.set("tg_refresh_token", old_refresh)
            stale_res = stale.post("/api/auth/refresh")
            assert stale_res.status_code == 401

        # Update profile
        upd = c1.patch(
            "/api/auth/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "full_name": f"Updated User {suffix}",
                "mobile": mobile,
                "address": "New House 42, Kalkulam",
            },
        )
        assert upd.status_code == 200, upd.text
        assert upd.json()["full_name"] == f"Updated User {suffix}"
        assert upd.json()["address"] == "New House 42, Kalkulam"

        # Duplicate mobile against seeded user returns 409
        dup = c1.patch(
            "/api/auth/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "full_name": f"Updated User {suffix}",
                "mobile": "9443001001",
                "address": "New House 42, Kalkulam",
            },
        )
        assert dup.status_code == 409

        # Change password -> old password fails, new password works, old refresh revoked
        chg = c1.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "current_password": "OldPassword@2026",
                "new_password": "NewPassword@2026",
            },
        )
        assert chg.status_code == 200, chg.text

        with TestClient(app) as prev_cookie_client:
            prev_cookie_client.cookies.set("tg_refresh_token", rotated_refresh)
            assert prev_cookie_client.post("/api/auth/refresh").status_code == 401

        bad_login = c1.post("/api/auth/login", json={"identifier": email, "password": "OldPassword@2026"})
        assert bad_login.status_code == 401
        ok_login = c1.post("/api/auth/login", json={"identifier": email, "password": "NewPassword@2026"})
        assert ok_login.status_code == 200

        # Logout revokes DB refresh session
        active_cookie = c1.cookies.get("tg_refresh_token")
        out = c1.post("/api/auth/logout")
        assert out.status_code == 200
        with TestClient(app) as after_logout:
            after_logout.cookies.set("tg_refresh_token", active_cookie)
            assert after_logout.post("/api/auth/refresh").status_code == 401


def test_draft_idempotency_magic_bytes_and_public_track_isolation(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)
    vao_token = _login(client, "vao@treeguard.gov.in", staff_pw)

    sub_uuid = str(uuid.uuid4())
    draft_payload = {
        "mode": "LIVE",
        "save_as_draft": True,
        "client_submission_uuid": sub_uuid,
        "applicant_name": "Arunachalam Nair",
        "applicant_type": "Individual Landowner",
        "mobile": "9443001001",
        "email": "citizen@treeguard.gov.in",
        "address": "Padmanabhapuram, Kalkulam",
        "district": "Kanniyakumari",
        "taluk": "Kalkulam",
        "village": "Padmanabhapuram",
        "survey_number": "214/9",
        "subdivision_number": "2",
        "land_classification": "Patta Land",
        "ownership_details": "Registered Patta 900",
        "latitude": 8.2512,
        "longitude": 77.3264,
        "declaration_accepted": False,
        "trees": [
            {
                "species": "Cocos nucifera (Coconut)",
                "local_name": "Thennai",
                "count": 2,
                "approximate_age_years": 25,
                "condition": "Mature leaning",
                "reason_for_removal": "Roof safety hazard",
            }
        ],
    }

    d1 = client.post("/api/applications", headers={"Authorization": f"Bearer {citizen_token}"}, json=draft_payload)
    assert d1.status_code == 201, d1.text
    draft_id = d1.json()["id"]
    draft_code = d1.json()["application_code"]
    assert d1.json()["status"] == "DRAFT"
    assert draft_code.startswith("TG-DRAFT-")

    # Idempotency check using same client_submission_uuid
    d2 = client.post("/api/applications", headers={"Authorization": f"Bearer {citizen_token}"}, json=draft_payload)
    assert d2.status_code == 201
    assert d2.json()["id"] == draft_id

    # Drafts must never appear in public tracking, GIS, or official views
    assert client.get(f"/api/applications/track/{draft_code}").status_code == 404
    assert client.get(f"/api/applications/{draft_id}", headers={"Authorization": f"Bearer {vao_token}"}).status_code == 403
    vao_list = client.get("/api/applications?mode=LIVE", headers={"Authorization": f"Bearer {vao_token}"}).json()
    assert all(item["id"] != draft_id for item in vao_list)
    gis_features = client.get("/api/gis/features?mode=LIVE").json()["features"]
    assert all(f["properties"].get("application_code") != draft_code for f in gis_features)

    # Magic-byte verification blocks spoofed PNG / PDF content
    bad_img = client.post(
        f"/api/applications/{draft_id}/photos",
        headers={"Authorization": f"Bearer {citizen_token}"},
        files={"file": ("spoof.png", b"NOT_A_REAL_PNG_FILE", "image/png")},
    )
    assert bad_img.status_code == 400

    bad_pdf = client.post(
        f"/api/applications/{draft_id}/documents",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={"doc_type": "PATTA_OR_OWNERSHIP"},
        files={"file": ("spoof.pdf", b"<html>not pdf</html>", "application/pdf")},
    )
    assert bad_pdf.status_code == 400

    # Real image + real PDF succeed
    ok_img = client.post(
        f"/api/applications/{draft_id}/photos",
        headers={"Authorization": f"Bearer {citizen_token}"},
        files={"file": ("tree.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert ok_img.status_code == 200
    ok_pdf = client.post(
        f"/api/applications/{draft_id}/documents",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={"doc_type": "PATTA_OR_OWNERSHIP"},
        files={"file": ("patta.pdf", _make_pdf_bytes(), "application/pdf")},
    )
    assert ok_pdf.status_code == 200

    # Edit draft & submit
    draft_payload["trees"][0]["count"] = 3
    edited = client.put(
        f"/api/applications/{draft_id}",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json=draft_payload,
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "DRAFT"
    assert edited.json()["total_trees"] == 3

    submitted = client.post(
        f"/api/applications/{draft_id}/submit",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"declaration_accepted": True},
    )
    assert submitted.status_code == 200, submitted.text
    sub_code = submitted.json()["application_code"]
    assert sub_code.startswith("TG-KKM-")
    assert submitted.json()["status"] == "UNDER_REVIEW"
    assert submitted.json()["current_stage"] == "VAO_VERIFICATION"

    # Public tracking now works for submitted LIVE application
    track = client.get(f"/api/applications/track/{sub_code}")
    assert track.status_code == 200
    assert track.json()["status"] == "UNDER_REVIEW"


def test_jurisdiction_rbac_and_websocket_push(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)
    vao_pad_token = _login(client, "vao@treeguard.gov.in", staff_pw)

    # Resolve jurisdictions for out-of-scope officials
    jurs = client.get("/api/gis/jurisdictions").json()
    jur_by_village = {j["village"]: j["id"] for j in jurs}

    suffix = uuid.uuid4().hex[:5]
    # VAO in Thuckalay (same taluk, different village than Padmanabhapuram)
    res_v = client.post(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "full_name": f"Other VAO {suffix}",
            "email": f"vao_thuck_{suffix}@treeguard.gov.in",
            "mobile": f"9851{int(suffix, 16) % 1000000:06d}",
            "password": staff_pw,
            "role_code": "VAO",
            "jurisdiction_id": jur_by_village["Thuckalay"],
        },
    )
    assert res_v.status_code == 200, res_v.text
    vao_other_token = _login(client, f"vao_thuck_{suffix}@treeguard.gov.in", staff_pw)

    # Tahsildar in Kulasekharam (Thiruvattar taluk, outside Kalkulam)
    res_t = client.post(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "full_name": f"Other Tahsildar {suffix}",
            "email": f"tah_thir_{suffix}@treeguard.gov.in",
            "mobile": f"9852{int(suffix, 16) % 1000000:06d}",
            "password": staff_pw,
            "role_code": "TAHSILDAR",
            "jurisdiction_id": jur_by_village["Kulasekharam"],
        },
    )
    assert res_t.status_code == 200, res_t.text
    tah_other_token = _login(client, f"tah_thir_{suffix}@treeguard.gov.in", staff_pw)

    # Forest Officer in Nagercoil subdivision (outside Padmanabhapuram subdivision)
    res_f = client.post(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "full_name": f"Other Forest {suffix}",
            "email": f"for_ngl_{suffix}@treeguard.gov.in",
            "mobile": f"9853{int(suffix, 16) % 1000000:06d}",
            "password": staff_pw,
            "role_code": "FOREST_OFFICER",
            "jurisdiction_id": jur_by_village["Nagercoil"],
        },
    )
    assert res_f.status_code == 200, res_f.text
    forest_other_token = _login(client, f"for_ngl_{suffix}@treeguard.gov.in", staff_pw)

    # Listen on VAO Padmanabhapuram WebSocket while Citizen submits Padmanabhapuram app
    with client.websocket_connect(f"/ws/notifications?token={vao_pad_token}") as ws:
        app_res = client.post(
            "/api/applications",
            headers={"Authorization": f"Bearer {citizen_token}"},
            json={
                "mode": "LIVE",
                "applicant_name": "WS RBAC Citizen",
                "applicant_type": "Individual Landowner",
                "mobile": "9443001001",
                "email": "citizen@treeguard.gov.in",
                "address": "Padmanabhapuram",
                "district": "Kanniyakumari",
                "taluk": "Kalkulam",
                "village": "Padmanabhapuram",
                "survey_number": "77/1B",
                "land_classification": "Patta Land",
                "ownership_details": "Registered Patta 77",
                "latitude": 8.2518,
                "longitude": 77.3270,
                "declaration_accepted": True,
                "trees": [
                    {
                        "species": "Cocos nucifera (Coconut)",
                        "count": 2,
                        "condition": "Leaning",
                        "reason_for_removal": "Hazard",
                    }
                ],
            },
        )
        assert app_res.status_code == 201, app_res.text
        app_id = app_res.json()["id"]
        app_code = app_res.json()["application_code"]

        ws_msg = ws.receive_json()
        assert ws_msg["event"] == "notification"
        assert app_code in ws_msg["title"]

    # Out-of-jurisdiction officials must receive 403
    assert client.get(f"/api/applications/{app_id}", headers={"Authorization": f"Bearer {vao_other_token}"}).status_code == 403
    assert client.get(f"/api/applications/{app_id}", headers={"Authorization": f"Bearer {tah_other_token}"}).status_code == 403
    assert client.get(f"/api/applications/{app_id}", headers={"Authorization": f"Bearer {forest_other_token}"}).status_code == 403

    # In-jurisdiction VAO accesses cleanly
    assert client.get(f"/api/applications/{app_id}", headers={"Authorization": f"Bearer {vao_pad_token}"}).status_code == 200


def test_delegated_rule_clarification_mismatch_and_verified_survival(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)
    vao_token = _login(client, "vao@treeguard.gov.in", staff_pw)
    tah_token = _login(client, "tahsildar@treeguard.gov.in", staff_pw)
    forest_token = _login(client, "forest@treeguard.gov.in", staff_pw)

    # 2 Coconut trees on Patta Land -> Delegated Tahsildar rule (ratio 3, no Forest review stage)
    app_res = client.post(
        "/api/applications",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={
            "mode": "LIVE",
            "applicant_name": "Delegated Rule Citizen",
            "applicant_type": "Individual Landowner",
            "mobile": "9443001001",
            "email": "citizen@treeguard.gov.in",
            "address": "Padmanabhapuram",
            "district": "Kanniyakumari",
            "taluk": "Kalkulam",
            "village": "Padmanabhapuram",
            "survey_number": "512/1",
            "land_classification": "Patta Land",
            "ownership_details": "Registered Patta 512",
            "latitude": 8.2522,
            "longitude": 77.3269,
            "declaration_accepted": True,
            "trees": [
                {
                    "species": "Cocos nucifera (Coconut)",
                    "count": 2,
                    "condition": "Aged trunk",
                    "reason_for_removal": "Structural safety",
                }
            ],
        },
    )
    assert app_res.status_code == 201, app_res.text
    app_data = app_res.json()
    app_id = app_data["id"]
    assert app_data["competent_authority_role"] == "TAHSILDAR"
    assert app_data["stage_sequence"] == ["VAO_VERIFICATION", "TAHSILDAR_REVIEW"]
    assert app_data["plantation_ratio"] == 3

    # VAO returns for clarification
    ret = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {vao_token}"},
        json={"action": "RETURN_CLARIFICATION", "remarks": "Attach current tax receipt."},
    )
    assert ret.status_code == 200
    assert ret.json()["status"] == "CLARIFICATION_REQUIRED"

    # Citizen uploads CLARIFICATION_EVIDENCE & clarifies
    ev_doc = client.post(
        f"/api/applications/{app_id}/documents",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={"doc_type": "CLARIFICATION_EVIDENCE"},
        files={"file": ("tax_receipt.pdf", _make_pdf_bytes(), "application/pdf")},
    )
    assert ev_doc.status_code == 200
    clar = client.post(
        f"/api/applications/{app_id}/clarify",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"remarks": "Uploaded 2026 tax receipt."},
    )
    assert clar.status_code == 200
    assert clar.json()["status"] == "UNDER_REVIEW"

    # VAO forwards -> TAHSILDAR_REVIEW
    fwd = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {vao_token}"},
        json={"action": "FORWARD", "remarks": "Receipt verified."},
    )
    assert fwd.status_code == 200
    assert fwd.json()["current_stage"] == "TAHSILDAR_REVIEW"

    # Tahsildar approves directly; required_saplings must derive from rule ratio (2 * 3 = 6)
    appr = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {tah_token}"},
        json={"action": "APPROVE", "remarks": "Delegated Tahsildar approval granted."},
    )
    assert appr.status_code == 200, appr.text
    assert appr.json()["status"] == "APPROVED"
    assert appr.json()["approval"]["required_saplings"] == 6

    # Citizen records mismatched removal (3 > approved 2)
    rem = client.post(
        f"/api/removals/{app_id}/record",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={
            "actual_removed_count": 3,
            "gps_latitude": 8.2522,
            "gps_longitude": 77.3269,
            "remarks": "One adjacent tree fell during clearing.",
        },
    )
    assert rem.status_code == 200
    assert rem.json()["mismatch_flagged"] is True

    # Officer uploads AFTER evidence and verifies non-compliance
    ev_after = client.post(
        f"/api/removals/{app_id}/evidence",
        headers={"Authorization": f"Bearer {forest_token}"},
        data={"phase": "AFTER"},
        files={"file": ("after.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert ev_after.status_code == 200
    ver = client.post(
        f"/api/removals/{app_id}/verify",
        headers={"Authorization": f"Bearer {forest_token}"},
        data={"compliant": "false", "remarks": "Confirmed 1 excess tree felled."},
    )
    assert ver.status_code == 200
    assert ver.json()["compliance_status"] == "NON_COMPLIANT_FLAGGED"

    # Citizen registers 6 saplings -> unverified -> verified_survival_rate_pct must be None
    plant = client.post(
        "/api/plantations/register",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={
            "application_id": app_id,
            "planted_count": 6,
            "species_planted": "Azadirachta indica (Neem)",
            "gps_latitude": 8.2525,
            "gps_longitude": 77.3271,
        },
    )
    assert plant.status_code == 201
    p_rows = client.get("/api/plantations?mode=LIVE", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    p_rec = next(r for r in p_rows if r["application_id"] == app_id)
    assert p_rec["verified_sapling_count"] == 0
    assert p_rec["verified_survival_rate_pct"] is None

    # Citizen sapling update does not mark officer-verified
    sap1_id = p_rec["saplings"][0]["id"]
    sap2_id = p_rec["saplings"][1]["id"]
    cit_upd = client.post(
        f"/api/plantations/saplings/{sap1_id}/update",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"status": "ALIVE", "height_cm": 45.0, "notes": "Watered"},
    )
    assert cit_upd.status_code == 200
    assert cit_upd.json()["verified_by_officer"] is False

    # Officer updates 2 saplings (1 ALIVE, 1 DEAD) -> verified_survival_rate_pct == 50.0
    assert (
        client.post(
            f"/api/plantations/saplings/{sap1_id}/update",
            headers={"Authorization": f"Bearer {forest_token}"},
            json={"status": "ALIVE", "height_cm": 50.0, "notes": "Healthy"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/plantations/saplings/{sap2_id}/update",
            headers={"Authorization": f"Bearer {forest_token}"},
            json={"status": "DEAD", "height_cm": 0.0, "notes": "Dry"},
        ).status_code
        == 200
    )
    p_rows_after = client.get("/api/plantations?mode=LIVE", headers={"Authorization": f"Bearer {forest_token}"}).json()
    p_after = next(r for r in p_rows_after if r["application_id"] == app_id)
    assert p_after["verified_sapling_count"] == 2
    assert p_after["verified_survival_rate_pct"] == 50.0


def test_admin_rules_settings_and_gis_layer_management(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)

    # Duplicate active priority 10 rejected with 409
    dup_rule = client.post(
        "/api/admin/workflow-rules",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "rule_name": "Duplicate Priority Rule",
            "stage_sequence": ["VAO_VERIFICATION", "TAHSILDAR_REVIEW"],
            "competent_authority_role": "TAHSILDAR",
            "plantation_ratio": 5,
            "priority": 10,
        },
    )
    assert dup_rule.status_code == 409

    # Create & toggle custom workflow rule
    dyn_priority = 200 + (int(uuid.uuid4().hex[:4], 16) % 5000)
    new_rule = client.post(
        "/api/admin/workflow-rules",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "rule_name": f"Test Rule {uuid.uuid4().hex[:5]}",
            "land_classification": "Institutional Land",
            "min_trees": 1,
            "stage_sequence": ["VAO_VERIFICATION", "TAHSILDAR_REVIEW", "SUB_COLLECTOR_DECISION"],
            "competent_authority_role": "SUB_COLLECTOR",
            "plantation_ratio": 7,
            "priority": dyn_priority,
        },
    )
    assert new_rule.status_code == 200
    rule_id = new_rule.json()["id"]
    tog_rule = client.patch(
        f"/api/admin/workflow-rules/{rule_id}/toggle",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert tog_rule.status_code == 200
    assert tog_rule.json()["is_active"] is False

    # Settings GET & PATCH
    settings_list = client.get("/api/admin/settings", headers={"Authorization": f"Bearer {admin_token}"})
    assert settings_list.status_code == 200
    assert any(s["key"] == "inspection_sla_days" for s in settings_list.json())

    upd_set = client.patch(
        "/api/admin/settings/inspection_sla_days",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"value": "10"},
    )
    assert upd_set.status_code == 200
    assert upd_set.json()["value"] == "10"
    # Restore default
    client.patch(
        "/api/admin/settings/inspection_sla_days",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"value": "7"},
    )

    # GIS Layer upload (is_sample=False) updates official_cadastral_configured
    up_layer = client.post(
        "/api/gis/layers",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "layer_name": "Official Kalkulam FMB Test Layer",
            "layer_type": "SURVEY_BOUNDARY",
            "source_label": "TN Revenue FMB GeoJSON",
            "is_sample": False,
            "geojson_data": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"name": "Survey 214"},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[77.32, 8.25], [77.33, 8.25], [77.33, 8.26], [77.32, 8.26], [77.32, 8.25]]],
                        },
                    }
                ],
            },
        },
    )
    assert up_layer.status_code == 200
    layer_id = up_layer.json()["id"]

    feat_on = client.get("/api/gis/features?mode=LIVE").json()
    assert feat_on["official_cadastral_configured"] is True

    tog_layer = client.patch(
        f"/api/gis/layers/{layer_id}/toggle",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert tog_layer.status_code == 200
    assert tog_layer.json()["is_active"] is False

    feat_off = client.get("/api/gis/features?mode=LIVE").json()
    assert feat_off["official_cadastral_configured"] is False

    del_layer = client.delete(
        f"/api/gis/layers/{layer_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert del_layer.status_code == 200
    assert del_layer.json()["deleted"] is True
