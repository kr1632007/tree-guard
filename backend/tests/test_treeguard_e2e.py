import io
import os
from pathlib import Path
import sys
import uuid
import numpy as np
from PIL import Image
import pytest
import rasterio
from rasterio.transform import from_origin
from fastapi.testclient import TestClient

# Ensure backend and repo root are on PYTHONPATH
BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.main import app  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.database.seed import seed_database  # noqa: E402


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


def _make_test_jpeg() -> bytes:
    arr = np.zeros((160, 160, 3), dtype=np.uint8)
    arr[:, :, 1] = 180  # green foliage channel
    arr[:, :, 0] = 60
    arr[:, :, 2] = 50
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    return buf.getvalue()


def _make_geotiff(data: np.ndarray) -> bytes:
    buf = io.BytesIO()
    transform = from_origin(77.30, 8.45, 0.0001, 0.0001)
    with rasterio.open(
        buf,
        "w",
        driver="GTiff",
        height=data.shape[0],
        width=data.shape[1],
        count=1,
        dtype=data.dtype,
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(data, 1)
    return buf.getvalue()


def test_health_endpoint(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_full_e2e_lifecycle_and_rbac(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    unique_suffix = uuid.uuid4().hex[:6]

    # 1. Citizen registers
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Test Citizen {unique_suffix}",
            "email": f"citizen_{unique_suffix}@example.com",
            "mobile": f"9840{int(unique_suffix, 16) % 1000000:06d}",
            "password": "CitizenPass@2026",
            "address": "Padmanabhapuram, Kanniyakumari",
        },
    )
    assert reg.status_code == 201, reg.text
    citizen_token = reg.json()["access_token"]
    assert reg.json()["user"]["roles"] == ["CITIZEN"]

    # 2. Citizen cannot access admin endpoints
    admin_check = client.get(
        "/api/admin/users", headers={"Authorization": f"Bearer {citizen_token}"}
    )
    assert admin_check.status_code == 403

    # 3. Citizen submits LIVE application (Scheduled Teak -> full 4-stage rule)
    app_res = client.post(
        "/api/applications",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={
            "mode": "LIVE",
            "applicant_name": f"Test Citizen {unique_suffix}",
            "applicant_type": "Individual Landowner",
            "mobile": "9840123456",
            "email": f"citizen_{unique_suffix}@example.com",
            "address": "Padmanabhapuram, Kalkulam",
            "district": "Kanniyakumari",
            "taluk": "Kalkulam",
            "village": "Padmanabhapuram",
            "survey_number": "312/4B",
            "subdivision_number": "1",
            "land_classification": "Patta Land",
            "ownership_details": "Registered Patta No 881",
            "latitude": 8.2531,
            "longitude": 77.3282,
            "declaration_accepted": True,
            "trees": [
                {
                    "species": "Tectona grandis (Teak)",
                    "local_name": "Thekku",
                    "count": 2,
                    "approximate_age_years": 18,
                    "condition": "Leaning near boundary wall",
                    "reason_for_removal": "Structural safety hazard",
                }
            ],
        },
    )
    assert app_res.status_code == 201, app_res.text
    app_data = app_res.json()
    app_id = app_data["id"]
    app_code = app_data["application_code"]
    assert app_data["current_stage"] == "VAO_VERIFICATION"

    # 4. Upload tree photo -> real OpenCV assessment & honest UNKNOWN species (no model weights)
    photo_res = client.post(
        f"/api/applications/{app_id}/photos",
        headers={"Authorization": f"Bearer {citizen_token}"},
        files={"file": ("tree.jpg", _make_test_jpeg(), "image/jpeg")},
    )
    assert photo_res.status_code == 200, photo_res.text
    ai_out = photo_res.json()["ai_assessment"]
    assert ai_out["predicted_species"] == "UNKNOWN"
    assert ai_out["prediction_confidence"] is None
    assert "visual_indicators" in ai_out

    # 5. Citizen cannot approve own application
    bad_approve = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"action": "APPROVE", "remarks": "Self approval attempt"},
    )
    assert bad_approve.status_code == 403

    # 6. VAO verifies & forwards
    vao_token = _login(client, "vao@treeguard.gov.in", staff_pw)
    # VAO cannot approve a Sub-Collector rule
    vao_bad_approve = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {vao_token}"},
        json={"action": "APPROVE", "remarks": "Unauthorized VAO approve"},
    )
    assert vao_bad_approve.status_code == 403

    vao_fwd = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {vao_token}"},
        json={"action": "FORWARD", "remarks": "Survey 312/4B verified."},
    )
    assert vao_fwd.status_code == 200
    assert vao_fwd.json()["current_stage"] == "TAHSILDAR_REVIEW"

    # 7. Tahsildar forwards
    tah_token = _login(client, "tahsildar@treeguard.gov.in", staff_pw)
    tah_fwd = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {tah_token}"},
        json={"action": "FORWARD", "remarks": "Patta verified; forwarded for Forest inspection."},
    )
    assert tah_fwd.status_code == 200
    assert tah_fwd.json()["current_stage"] == "FOREST_REVIEW"

    # 8. Forest Officer submits GPS inspection (idempotent offline UUID) & forwards
    forest_token = _login(client, "forest@treeguard.gov.in", staff_pw)
    client_uuid = str(uuid.uuid4())
    ins_payload = {
        "application_id": app_id,
        "client_submission_uuid": client_uuid,
        "gps_latitude": 8.2531,
        "gps_longitude": 77.3282,
        "gps_accuracy_meters": 5.0,
        "species_verified": "Tectona grandis (Teak)",
        "health_observations": "Moderate root exposure",
        "land_observations": "Private patta boundary",
        "remarks": "Recommended approval with 1:10 replantation",
        "recommendation": "APPROVE_WITH_CONDITIONS",
    }
    ins1 = client.post(
        "/api/inspections",
        headers={"Authorization": f"Bearer {forest_token}"},
        json=ins_payload,
    )
    assert ins1.status_code == 201, ins1.text
    # Duplicate offline sync must return existing record without creating duplicate
    ins2 = client.post(
        "/api/inspections",
        headers={"Authorization": f"Bearer {forest_token}"},
        json=ins_payload,
    )
    assert ins2.status_code == 201
    assert ins2.json()["id"] == ins1.json()["id"]

    forest_fwd = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {forest_token}"},
        json={"action": "FORWARD", "remarks": "Field inspection report uploaded."},
    )
    assert forest_fwd.status_code == 200
    assert forest_fwd.json()["current_stage"] == "SUB_COLLECTOR_DECISION"

    # 9. Sub-Collector approves
    sc_token = _login(client, "subcollector@treeguard.gov.in", staff_pw)
    sc_approve = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {sc_token}"},
        json={
            "action": "APPROVE",
            "remarks": "Approved 2 Teak trees with mandatory 20 saplings.",
            "permitted_tree_count": 2,
            "required_saplings": 20,
            "conditions": "Daytime removal only; plant 20 native saplings.",
        },
    )
    assert sc_approve.status_code == 200, sc_approve.text
    assert sc_approve.json()["status"] == "APPROVED"

    # 10. Public tracking works without revealing private applicant contact info
    track = client.get(f"/api/applications/track/{app_code}")
    assert track.status_code == 200
    assert track.json()["status"] == "APPROVED"
    assert "applicant_detail" not in track.json()

    # 11. Removal recording & mismatch detection
    ev_res = client.post(
        f"/api/removals/{app_id}/evidence",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={"phase": "BEFORE"},
        files={"file": ("before.jpg", _make_test_jpeg(), "image/jpeg")},
    )
    assert ev_res.status_code == 200

    rem_res = client.post(
        f"/api/removals/{app_id}/record",
        headers={"Authorization": f"Bearer {forest_token}"},
        json={
            "actual_removed_count": 2,
            "gps_latitude": 8.2531,
            "gps_longitude": 77.3282,
            "remarks": "Verified 2 trees felled.",
        },
    )
    assert rem_res.status_code == 200
    assert rem_res.json()["mismatch_flagged"] is False

    # 12. Compensatory plantation + individual sapling tracking
    plant_res = client.post(
        "/api/plantations/register",
        headers={"Authorization": f"Bearer {forest_token}"},
        json={
            "application_id": app_id,
            "planted_count": 20,
            "species_planted": "Azadirachta indica (Neem)",
            "gps_latitude": 8.2535,
            "gps_longitude": 77.3285,
        },
    )
    assert plant_res.status_code == 201
    plants = client.get("/api/plantations?mode=LIVE", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    target_plant = next(p for p in plants if p["application_id"] == app_id)
    assert len(target_plant["saplings"]) == 20
    assert target_plant["verified_survival_rate_pct"] == 100.0

    # 13. GIS & Analytics & Exports
    gis_res = client.get("/api/gis/features?mode=LIVE")
    assert gis_res.status_code == 200
    assert any(f["properties"].get("application_code") == app_code for f in gis_res.json()["features"])

    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)
    csv_export = client.get(
        "/api/reports/export?report_type=applications&format=csv&mode=LIVE",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert csv_export.status_code == 200
    assert app_code in csv_export.text

    pdf_export = client.get(
        "/api/reports/export?report_type=applications&format=pdf&mode=LIVE",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert pdf_export.status_code == 200
    assert pdf_export.content[:4] == b"%PDF"


def test_satellite_raster_ndvi_change_detection(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)

    # Create monitoring area
    area_res = client.post(
        "/api/satellite/areas",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": "Test LIVE Raster Zone",
            "taluk": "Kalkulam",
            "mode": "LIVE",
            "coordinates": [[77.30, 8.44], [77.31, 8.44], [77.31, 8.45], [77.30, 8.45], [77.30, 8.44]],
        },
    )
    assert area_res.status_code == 201
    area_id = area_res.json()["id"]

    # Create synthetic 10x10 Sentinel-2 GeoTIFF bands showing vegetation drop in 4x4 patch
    before_red = np.full((10, 10), 600, dtype=np.uint16)
    before_nir = np.full((10, 10), 3200, dtype=np.uint16)  # NDVI ~ 0.68
    after_red = np.full((10, 10), 600, dtype=np.uint16)
    after_nir = np.full((10, 10), 3200, dtype=np.uint16)
    # Drop vegetation in 4x4 subpatch -> NDVI drops to ~0.11
    after_red[2:6, 2:6] = 1600
    after_nir[2:6, 2:6] = 2000

    res = client.post(
        "/api/satellite/analyze-rasters",
        headers={"Authorization": f"Bearer {admin_token}"},
        data={
            "area_id": str(area_id),
            "before_date": "2026-10-01T00:00:00",
            "after_date": "2026-12-01T00:00:00",
            "drop_threshold": "-0.20",
        },
        files={
            "before_red": ("b_red.tif", _make_geotiff(before_red), "image/tiff"),
            "before_nir": ("b_nir.tif", _make_geotiff(before_nir), "image/tiff"),
            "after_red": ("a_red.tif", _make_geotiff(after_red), "image/tiff"),
            "after_nir": ("a_nir.tif", _make_geotiff(after_nir), "image/tiff"),
        },
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["classification_label"] == "POTENTIAL VEGETATION CHANGE"
    assert out["ndvi_delta_mean"] < 0
    assert out["alert_created"] is not None


def test_clarification_loop_and_private_file_rbac(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    suffix = uuid.uuid4().hex[:6]

    reg1 = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Clarify Citizen {suffix}",
            "email": f"clarify_{suffix}@example.com",
            "mobile": f"9841{int(suffix, 16) % 1000000:06d}",
            "password": "CitizenPass@2026",
            "address": "Thuckalay, Kanniyakumari",
        },
    )
    assert reg1.status_code == 201
    c1_token = reg1.json()["access_token"]

    reg2 = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Other Citizen {suffix}",
            "email": f"other_{suffix}@example.com",
            "mobile": f"9842{int(suffix, 16) % 1000000:06d}",
            "password": "CitizenPass@2026",
            "address": "Marthandam, Kanniyakumari",
        },
    )
    assert reg2.status_code == 201
    c2_token = reg2.json()["access_token"]

    app_res = client.post(
        "/api/applications",
        headers={"Authorization": f"Bearer {c1_token}"},
        json={
            "mode": "LIVE",
            "applicant_name": f"Clarify Citizen {suffix}",
            "applicant_type": "Individual Landowner",
            "mobile": "9841001122",
            "email": f"clarify_{suffix}@example.com",
            "address": "Thuckalay, Kalkulam",
            "district": "Kanniyakumari",
            "taluk": "Kalkulam",
            "village": "Padmanabhapuram",
            "survey_number": "109/2A",
            "land_classification": "Patta Land",
            "ownership_details": "Patta 442",
            "latitude": 8.2512,
            "longitude": 77.3264,
            "declaration_accepted": True,
            "trees": [
                {
                    "species": "Cocos nucifera (Coconut)",
                    "count": 1,
                    "condition": "Leaning",
                    "reason_for_removal": "Roof overhang risk",
                }
            ],
        },
    )
    assert app_res.status_code == 201
    app_id = app_res.json()["id"]

    # Upload private tree photo and verify RBAC download
    photo_res = client.post(
        f"/api/applications/{app_id}/photos",
        headers={"Authorization": f"Bearer {c1_token}"},
        files={"file": ("evidence.jpg", _make_test_jpeg(), "image/jpeg")},
    )
    assert photo_res.status_code == 200
    photo_url = photo_res.json()["url"]

    assert client.get(photo_url, headers={"Authorization": f"Bearer {c1_token}"}).status_code == 200
    assert client.get(photo_url, headers={"Authorization": f"Bearer {c2_token}"}).status_code == 403

    # VAO returns for clarification
    vao_token = _login(client, "vao@treeguard.gov.in", staff_pw)
    ret_res = client.post(
        f"/api/applications/{app_id}/workflow",
        headers={"Authorization": f"Bearer {vao_token}"},
        json={"action": "RETURN_CLARIFICATION", "remarks": "Please confirm boundary survey sketch."},
    )
    assert ret_res.status_code == 200
    assert ret_res.json()["status"] == "CLARIFICATION_REQUIRED"

    # Unrelated citizen cannot clarify
    bad_clarify = client.post(
        f"/api/applications/{app_id}/clarify",
        headers={"Authorization": f"Bearer {c2_token}"},
        json={"remarks": "Unauthorized spoof"},
    )
    assert bad_clarify.status_code == 403

    # Owning citizen clarifies and resumes review
    ok_clarify = client.post(
        f"/api/applications/{app_id}/clarify",
        headers={"Authorization": f"Bearer {c1_token}"},
        json={"remarks": "Confirmed Patta 442 eastern boundary alignment."},
    )
    assert ok_clarify.status_code == 200
    assert ok_clarify.json()["status"] == "UNDER_REVIEW"
    assert any(h["action"] == "CLARIFICATION_SUBMITTED" for h in ok_clarify.json()["workflow_history"])

