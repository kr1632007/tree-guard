import io
import json
import os
from pathlib import Path
import socket
import sys
import threading
import uuid
import numpy as np
import onnx
from onnx import TensorProto, helper
from PIL import Image
import pytest
import rasterio
from rasterio.transform import from_origin
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from ai.inference.classifier import (  # noqa: E402
    _validate_input_dims,
    get_model_health,
    load_species_model,
    preprocess_image_for_onnx,
    run_tree_assessment,
)
from app.core.config import get_settings  # noqa: E402
from app.database.seed import seed_database  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import EmailDeliveryLog, Notification, PushDeliveryLog  # noqa: E402
from app.services.notification_service import (  # noqa: E402
    initialize_firebase_admin,
    send_email_if_configured,
    test_smtp_connection as probe_smtp_connection,
)
from app.services.storage_service import (  # noqa: E402
    delete_stored_file,
    read_private_file_bytes,
    save_upload_file,
    test_supabase_storage as probe_supabase_storage,
)
from satellite.ndvi.calculator import compute_ndvi_from_bands  # noqa: E402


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


def _make_jpeg_bytes(rgb=(45, 165, 55)) -> bytes:
    arr = np.zeros((160, 160, 3), dtype=np.uint8)
    arr[:, :, 0] = rgb[0]
    arr[:, :, 1] = rgb[1]
    arr[:, :, 2] = rgb[2]
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    return buf.getvalue()


def _make_geotiff_bytes(data: np.ndarray) -> bytes:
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


def _build_temp_onnx_classifier(model_path: Path, labels_path: Path, logits_bias: list[float]) -> None:
    """
    Creates a real deterministic ONNX computation graph (1, 3, 224, 224) -> (1, 3)
    in pytest's temporary directory solely to exercise ONNX Runtime preprocessing,
    dimension validation, softmax scoring, and threshold gating.
    Never stored in ai/models/.
    """
    x_info = helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, 224, 224])
    y_info = helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, 3])

    zero_w = helper.make_tensor("zero_w", TensorProto.FLOAT, [3, 3], [0.0] * 9)
    bias = helper.make_tensor("bias", TensorProto.FLOAT, [1, 3], logits_bias)

    n1 = helper.make_node("ReduceMean", inputs=["input"], outputs=["pooled"], axes=[2, 3], keepdims=0)
    n2 = helper.make_node("MatMul", inputs=["pooled", "zero_w"], outputs=["mm"])
    n3 = helper.make_node("Add", inputs=["mm", "bias"], outputs=["logits"])

    graph = helper.make_graph(
        [n1, n2, n3],
        "treeguard_pytest_classifier",
        [x_info],
        [y_info],
        initializer=[zero_w, bias],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)], ir_version=8)
    onnx.checker.check_model(model)
    onnx.save(model, str(model_path))
    labels_path.write_text(
        json.dumps(
            [
                "Tectona grandis (Teak)",
                "Cocos nucifera (Coconut)",
                "Azadirachta indica (Neem)",
            ]
        ),
        encoding="utf-8",
    )


def test_ai_onnx_pipeline_honest_fallback_and_inference(client: TestClient, tmp_path: Path):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)

    # 1. Unconfigured model health check & status
    health = client.get("/api/ai/health", headers={"Authorization": f"Bearer {citizen_token}"})
    assert health.status_code == 200
    assert health.json()["model_loaded"] is False
    assert health.json()["opencv_preprocessing_active"] is True

    status_res = client.get("/api/ai/status", headers={"Authorization": f"Bearer {citizen_token}"})
    assert status_res.status_code == 200
    assert status_res.json()["trained_species_model_loaded"] is False

    # 2. Invalid/corrupt JPEG upload returns HTTP 400
    bad_upload = client.post(
        "/api/ai/assess-photo",
        headers={"Authorization": f"Bearer {citizen_token}"},
        files={"file": ("corrupt.jpg", b"not-a-valid-jpeg", "image/jpeg")},
    )
    assert bad_upload.status_code == 400

    # 3. Missing model file reports MODEL_MISSING and predicts UNKNOWN
    img_path = tmp_path / "sample.jpg"
    img_path.write_bytes(_make_jpeg_bytes())
    try:
        missing_state = load_species_model(str(tmp_path / "does_not_exist.onnx"), "")
        assert missing_state["status"] == "MODEL_MISSING"
        missing_report = run_tree_assessment(img_path)
        assert missing_report["predicted_species"] == "UNKNOWN"
        assert missing_report["prediction_confidence"] is None

        # 4. Input dimension validator rejects invalid tensor shapes
        ok_dims, _ = _validate_input_dims([1, 3, 224, 224])
        assert ok_dims is True
        bad_dims, msg = _validate_input_dims([1, 1, 224, 224])
        assert bad_dims is False
        assert "3 RGB" in msg

        tensor = preprocess_image_for_onnx(img_path)
        assert tensor.shape == (1, 3, 224, 224)

        # 5. Real ONNX Runtime graph inference (confident Teak prediction >= 0.55)
        model_path = tmp_path / "test_species.onnx"
        labels_path = tmp_path / "labels.json"
        _build_temp_onnx_classifier(model_path, labels_path, [4.5, 0.2, 0.1])
        loaded = load_species_model(str(model_path), str(labels_path))
        assert loaded["status"] == "CONNECTED"
        assert loaded["model_loaded"] is True
        assert loaded["labels_count"] == 3

        confident = run_tree_assessment(img_path, str(model_path), str(labels_path))
        assert confident["predicted_species"] == "Tectona grandis (Teak)"
        assert confident["prediction_confidence"] > 0.90
        assert confident["model_status"] == "ONNX_RUNTIME_INFERENCE_ACTIVE"
        assert len(confident["top_predictions"]) == 3

        # 6. Low-confidence logits strictly return INCONCLUSIVE
        low_model_path = tmp_path / "low_conf.onnx"
        _build_temp_onnx_classifier(low_model_path, labels_path, [0.2, 0.1, 0.05])
        load_species_model(str(low_model_path), str(labels_path))
        inconclusive = run_tree_assessment(img_path, str(low_model_path), str(labels_path))
        assert inconclusive["predicted_species"] == "INCONCLUSIVE"
        assert inconclusive["model_status"] == "ONNX_MODEL_LOW_CONFIDENCE"
    finally:
        # Reset module-level model cache back to unconfigured state
        load_species_model("", "")
        assert get_model_health()["model_loaded"] is False


def test_satellite_gee_honest_status_scl_masking_and_verification(client: TestClient, tmp_path: Path):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    forest_token = _login(client, "forest@treeguard.gov.in", staff_pw)
    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)

    # 1. Provider status accurately reports NOT CONFIGURED / CREDENTIALS_REQUIRED_FOR_CLOUD_FETCH
    sat_status = client.get("/api/satellite/status", headers={"Authorization": f"Bearer {forest_token}"})
    assert sat_status.status_code == 200
    body = sat_status.json()
    assert body["google_earth_engine_configured"] is False
    assert body["copernicus_cdse_configured"] is False
    assert body["google_earth_engine_status"] == "NOT CONFIGURED"
    assert body["status"] == "CREDENTIALS_REQUIRED_FOR_CLOUD_FETCH"

    # 2. Live GEE fetch returns 424 cleanly when unconfigured
    area_res = client.post(
        "/api/satellite/areas",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": f"Pytest GEE Zone {uuid.uuid4().hex[:5]}",
            "taluk": "Kalkulam",
            "mode": "LIVE",
            "coordinates": [[77.31, 8.24], [77.32, 8.24], [77.32, 8.25], [77.31, 8.25], [77.31, 8.24]],
        },
    )
    assert area_res.status_code == 201
    area_id = area_res.json()["id"]

    gee_res = client.post(
        "/api/satellite/fetch-gee",
        headers={"Authorization": f"Bearer {forest_token}"},
        json={
            "area_id": area_id,
            "before_start": "2026-09-01",
            "before_end": "2026-09-30",
            "after_start": "2026-11-01",
            "after_end": "2026-11-30",
        },
    )
    assert gee_res.status_code == 424

    # 3. SCL cloud masking excludes cloud/shadow classes [3, 8, 9, 10] from NDVI
    red = np.full((6, 6), 500, dtype=np.uint16)
    nir = np.full((6, 6), 3000, dtype=np.uint16)
    scl = np.full((6, 6), 4, dtype=np.uint8)  # 4 = vegetation
    scl[0:2, 0:2] = 9  # 9 = high cloud probability
    red[0:2, 0:2] = 4000
    nir[0:2, 0:2] = 4000

    red_p = tmp_path / "red.tif"
    nir_p = tmp_path / "nir.tif"
    scl_p = tmp_path / "scl.tif"
    red_p.write_bytes(_make_geotiff_bytes(red))
    nir_p.write_bytes(_make_geotiff_bytes(nir))
    scl_p.write_bytes(_make_geotiff_bytes(scl))
    masked_ndvi = compute_ndvi_from_bands(red_p, nir_p, scl_p)
    assert masked_ndvi["ndvi_mean"] > 0.65

    # 4. Upload GeoTIFF pair -> alert notifies Forest Officer -> officer verifies ground truth
    b_red = np.full((8, 8), 550, dtype=np.uint16)
    b_nir = np.full((8, 8), 3300, dtype=np.uint16)
    a_red = np.full((8, 8), 550, dtype=np.uint16)
    a_nir = np.full((8, 8), 3300, dtype=np.uint16)
    a_red[1:5, 1:5] = 1700
    a_nir[1:5, 1:5] = 2000

    analyze = client.post(
        "/api/satellite/analyze-rasters",
        headers={"Authorization": f"Bearer {forest_token}"},
        data={
            "area_id": str(area_id),
            "before_date": "2026-09-15T00:00:00",
            "after_date": "2026-11-15T00:00:00",
            "drop_threshold": "-0.20",
        },
        files={
            "before_red": ("b_red.tif", _make_geotiff_bytes(b_red), "image/tiff"),
            "before_nir": ("b_nir.tif", _make_geotiff_bytes(b_nir), "image/tiff"),
            "after_red": ("a_red.tif", _make_geotiff_bytes(a_red), "image/tiff"),
            "after_nir": ("a_nir.tif", _make_geotiff_bytes(a_nir), "image/tiff"),
        },
    )
    assert analyze.status_code == 200
    alert_id = analyze.json()["alert_created"]
    assert alert_id is not None

    db = SessionLocal()
    try:
        officer_notif = (
            db.query(Notification)
            .filter(Notification.notification_type == "SATELLITE_CHANGE_ALERT")
            .order_by(Notification.id.desc())
            .first()
        )
        assert officer_notif is not None
    finally:
        db.close()

    verify = client.post(
        f"/api/satellite/alerts/{alert_id}/verify",
        headers={"Authorization": f"Bearer {forest_token}"},
        json={
            "alert_status": "VERIFIED_BENIGN",
            "verification_notes": "Field team verified seasonal pruning.",
        },
    )
    assert verify.status_code == 200
    assert verify.json()["alert_status"] == "VERIFIED_BENIGN"


def test_smtp_validation_retry_and_loopback_delivery(monkeypatch: pytest.MonkeyPatch):
    # 1. Unconfigured probe returns NOT CONFIGURED
    unconf = probe_smtp_connection()
    assert unconf["status"] == "NOT CONFIGURED"

    # 2. Invalid recipient address fails validation and logs FAILED
    db = SessionLocal()
    try:
        bad = send_email_if_configured(
            to_email="invalid-email-address",
            subject="Validation Test",
            body="Should fail validation.",
            db=db,
            notification_type="PYTEST_INVALID",
        )
        db.commit()
        assert bad["sent"] is False
        assert bad["status"] == "FAILED"
        log_row = (
            db.query(EmailDeliveryLog)
            .filter(EmailDeliveryLog.notification_type == "PYTEST_INVALID")
            .order_by(EmailDeliveryLog.id.desc())
            .first()
        )
        assert log_row is not None
        assert log_row.status == "FAILED"
    finally:
        db.close()

    # 3. Real ephemeral TCP loopback SMTP responder:
    #    1st connection returns 421 (forces retry), 2nd+ accepts MAIL/RCPT/DATA cleanly.
    received_messages: list[str] = []
    connection_count = {"n": 0}
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    port = srv.getsockname()[1]
    stop_flag = threading.Event()

    def _serve_smtp():
        srv.settimeout(0.2)
        while not stop_flag.is_set():
            try:
                conn, _ = srv.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            connection_count["n"] += 1
            conn_idx = connection_count["n"]
            with conn:
                if conn_idx == 1:
                    conn.sendall(b"421 Temporary simulated outage\r\n")
                    continue
                conn.sendall(b"220 treeguard.local ESMTP\r\n")
                in_data = False
                buf = ""
                while True:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf += chunk.decode("utf-8", errors="ignore")
                    if in_data:
                        if "\r\n.\r\n" in buf:
                            received_messages.append(buf.split("\r\n.\r\n", 1)[0])
                            conn.sendall(b"250 2.0.0 OK queued\r\n")
                            in_data = False
                            buf = ""
                        continue
                    while "\r\n" in buf:
                        line, buf = buf.split("\r\n", 1)
                        up = line.upper()
                        if up.startswith("EHLO") or up.startswith("HELO"):
                            conn.sendall(b"250-treeguard.local\r\n250 OK\r\n")
                        elif up.startswith("MAIL FROM") or up.startswith("RCPT TO") or up.startswith("NOOP"):
                            conn.sendall(b"250 OK\r\n")
                        elif up == "DATA":
                            conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                            in_data = True
                            break
                        elif up == "QUIT":
                            conn.sendall(b"221 Bye\r\n")
                            break
                        else:
                            conn.sendall(b"250 OK\r\n")

    t = threading.Thread(target=_serve_smtp, daemon=True)
    t.start()

    db = SessionLocal()
    try:
        monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
        monkeypatch.setenv("SMTP_PORT", str(port))
        monkeypatch.setenv("SMTP_FROM_EMAIL", "alerts@treeguard.gov.in")
        monkeypatch.setenv("SMTP_USERNAME", "")
        monkeypatch.setenv("SMTP_PASSWORD", "")
        get_settings.cache_clear()

        sent = send_email_if_configured(
            to_email="officer@treeguard.gov.in",
            subject="[TREE GUARD] Retry Success Test",
            body="Loopback SMTP delivery payload.",
            db=db,
            notification_type="PYTEST_LOOPBACK_SMTP",
            max_retries=2,
        )
        db.commit()
        assert sent["sent"] is True
        assert sent["status"] == "SENT"
        assert sent["attempts"] == 2
        assert len(received_messages) == 1
        assert "Loopback SMTP delivery payload." in received_messages[0]

        probe = probe_smtp_connection()
        assert probe["status"] == "CONNECTED"
    finally:
        stop_flag.set()
        srv.close()
        t.join(timeout=2)
        get_settings.cache_clear()
        db.close()


def test_fcm_push_device_registration_and_status(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)
    forest_token = _login(client, "forest@treeguard.gov.in", staff_pw)

    # 1. Honest unconfigured status
    st = client.get("/api/push/status", headers={"Authorization": f"Bearer {citizen_token}"})
    assert st.status_code == 200
    assert st.json()["status"] == "NOT CONFIGURED"
    assert initialize_firebase_admin()["status"] == "NOT CONFIGURED"

    # 2. Register + list + test push + RBAC protect + unregister device token
    tok_str = f"fcm_pytest_device_token_{uuid.uuid4().hex}"
    reg = client.post(
        "/api/push/register-token",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"token": tok_str, "platform": "WEB", "device_label": "Pytest Browser"},
    )
    assert reg.status_code == 200
    tok_id = reg.json()["id"]

    devices = client.get("/api/push/devices", headers={"Authorization": f"Bearer {citizen_token}"}).json()
    assert any(d["id"] == tok_id for d in devices)

    push_test = client.post(
        "/api/push/test",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"title": "Pytest Push", "message": "Testing FCM fallback log."},
    )
    assert push_test.status_code == 200
    assert push_test.json()["status"] == "NOT_CONFIGURED"

    # Another user cannot unregister citizen's device token
    bad_del = client.delete(
        f"/api/push/unregister-token/{tok_id}",
        headers={"Authorization": f"Bearer {forest_token}"},
    )
    assert bad_del.status_code == 404

    ok_del = client.delete(
        f"/api/push/unregister-token/{tok_id}",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert ok_del.status_code == 200

    db = SessionLocal()
    try:
        log = (
            db.query(PushDeliveryLog)
            .filter(PushDeliveryLog.notification_type == "TEST_PUSH")
            .order_by(PushDeliveryLog.id.desc())
            .first()
        )
        assert log is not None
    finally:
        db.close()


def test_fcm_service_account_file_loading_and_key_protection(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    import firebase_admin
    import app.services.notification_service as notif_mod

    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)

    try:
        # 1. Missing file path -> NOT CONFIGURED
        monkeypatch.setenv("FCM_SERVICE_ACCOUNT_FILE", str(tmp_path / "missing-sa.json"))
        get_settings.cache_clear()
        missing_res = initialize_firebase_admin()
        assert missing_res["status"] == "NOT CONFIGURED"

        # 2. Invalid JSON missing project_id -> CONNECTION FAILED, no private key exposure
        bad_file = tmp_path / "bad-sa.json"
        bad_file.write_text(
            json.dumps(
                {
                    "type": "service_account",
                    "project_id": "",
                    "client_email": "fcm@treeguard.iam.gserviceaccount.com",
                    "private_key": "-----BEGIN PRIVATE KEY-----\nINVALID\n-----END PRIVATE KEY-----\n",
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("FCM_SERVICE_ACCOUNT_FILE", str(bad_file))
        get_settings.cache_clear()
        bad_res = initialize_firebase_admin()
        assert bad_res["status"] == "CONNECTION FAILED"
        assert "BEGIN PRIVATE KEY" not in json.dumps(bad_res)

        # 3. Valid RSA service-account JSON generated in tmp_path -> CONNECTED, validated project_id, single init
        rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem_str = rsa_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")

        sa_file = tmp_path / "firebase-adminsdk-pytest.json"
        sa_file.write_text(
            json.dumps(
                {
                    "type": "service_account",
                    "project_id": "treeguard-fcm-pytest",
                    "private_key_id": "pytest-key-1",
                    "private_key": pem_str,
                    "client_email": "firebase-adminsdk@treeguard-fcm-pytest.iam.gserviceaccount.com",
                    "client_id": "1234567890",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            ),
            encoding="utf-8",
        )

        monkeypatch.setenv("FCM_SERVICE_ACCOUNT_FILE", str(sa_file))
        get_settings.cache_clear()

        init1 = initialize_firebase_admin()
        assert init1["status"] == "CONNECTED"
        assert init1["project_id"] == "treeguard-fcm-pytest"
        app1 = notif_mod._FB_APP

        # Calling again must reuse single initialized Firebase App without re-initializing
        init2 = initialize_firebase_admin()
        assert init2["status"] == "CONNECTED"
        assert notif_mod._FB_APP is app1

        # Push status & Admin Integration Health probe show CONNECTED + project_id and zero secret leaks
        push_status = client.get("/api/push/status", headers={"Authorization": f"Bearer {citizen_token}"})
        assert push_status.status_code == 200
        assert push_status.json()["status"] == "CONNECTED"
        assert push_status.json()["project_id"] == "treeguard-fcm-pytest"
        assert "PRIVATE KEY" not in push_status.text
        assert "private_key" not in push_status.text

        health_probe = client.post(
            "/api/admin/integrations/firebase_push/test",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert health_probe.status_code == 200
        probe_data = health_probe.json()
        assert probe_data["status"] == "CONNECTED"
        assert "treeguard-fcm-pytest" in probe_data["details_message"]
        assert "PRIVATE KEY" not in health_probe.text
        assert "private_key" not in health_probe.text
    finally:
        monkeypatch.delenv("FCM_SERVICE_ACCOUNT_FILE", raising=False)
        get_settings.cache_clear()
        try:
            existing = firebase_admin.get_app("treeguard-fcm")
            firebase_admin.delete_app(existing)
        except ValueError:
            pass
        notif_mod._FB_APP = None
        notif_mod._FB_SIG = ""
        db_clean = SessionLocal()
        try:
            from app.models.entities import IntegrationHealthCheck
            db_clean.query(IntegrationHealthCheck).filter(
                IntegrationHealthCheck.integration_key == "firebase_push",
                IntegrationHealthCheck.details_message.contains("treeguard-fcm-pytest"),
            ).delete(synchronize_session=False)
            db_clean.commit()
        finally:
            db_clean.close()


def test_supabase_storage_unit_and_private_file_rbac(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # 1. Unconfigured Supabase returns NOT CONFIGURED
    assert probe_supabase_storage()["status"] == "NOT CONFIGURED"

    # 2. Mocked Supabase private bucket check, upload, read, and delete
    stored_objects: dict[tuple[str, str], bytes] = {}

    class _MockBucketApi:
        def __init__(self, bucket: str):
            self.bucket = bucket

        def upload(self, path: str, file: bytes, file_options: dict):
            stored_objects[(self.bucket, path)] = file
            return {"Key": f"{self.bucket}/{path}"}

        def download(self, path: str) -> bytes:
            return stored_objects[(self.bucket, path)]

        def remove(self, paths: list[str]):
            for p in paths:
                stored_objects.pop((self.bucket, p), None)

    class _MockStorage:
        def list_buckets(self):
            return [{"name": "treeguard-evidence"}]

        def from_(self, bucket: str):
            return _MockBucketApi(bucket)

    class _MockSupabaseClient:
        storage = _MockStorage()

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setenv("SUPABASE_BUCKET", "treeguard-evidence")
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.storage_service.create_client", lambda url, key: _MockSupabaseClient())

    try:
        sb_probe = probe_supabase_storage()
        assert sb_probe["status"] == "CONNECTED"
        assert sb_probe["bucket"] == "treeguard-evidence"

        from fastapi import UploadFile
        import asyncio

        up = UploadFile(
            file=io.BytesIO(_make_jpeg_bytes()),
            filename="sb_tree.jpg",
            headers={"content-type": "image/jpeg"},
        )
        saved = asyncio.run(save_upload_file(up, "pytest_sb"))
        assert saved["storage_provider"] == "SUPABASE"
        assert saved["storage_bucket"] == "treeguard-evidence"

        # Verify read comes from SUPABASE even after deleting local fallback copy
        saved["absolute_path"].unlink(missing_ok=True)
        raw_bytes, provider = read_private_file_bytes(
            saved["relative_path"],
            storage_provider="SUPABASE",
            storage_bucket="treeguard-evidence",
        )
        assert provider == "SUPABASE"
        assert len(raw_bytes) > 100

        del_res = delete_stored_file(
            saved["relative_path"],
            storage_provider="SUPABASE",
            storage_bucket="treeguard-evidence",
        )
        assert del_res["deleted_supabase"] is True
        assert ("treeguard-evidence", saved["relative_path"]) not in stored_objects
    finally:
        monkeypatch.delenv("SUPABASE_URL", raising=False)
        monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
        monkeypatch.delenv("SUPABASE_BUCKET", raising=False)
        get_settings.cache_clear()

    # 3. End-to-end RBAC protection on /api/files/tree_photo/{id}
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    citizen1_token = _login(client, "citizen@treeguard.gov.in", staff_pw)
    forest_token = _login(client, "forest@treeguard.gov.in", staff_pw)

    # Second distinct citizen must get 403
    suffix = uuid.uuid4().hex[:6]
    reg2 = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Other Citizen {suffix}",
            "email": f"other_{suffix}@example.com",
            "mobile": f"9841{int(suffix, 16) % 1000000:06d}",
            "password": "CitizenPass@2026",
            "address": "Nagercoil",
        },
    )
    assert reg2.status_code == 201
    citizen2_token = reg2.json()["access_token"]

    app_res = client.post(
        "/api/applications",
        headers={"Authorization": f"Bearer {citizen1_token}"},
        json={
            "mode": "LIVE",
            "applicant_name": "File RBAC Owner",
            "applicant_type": "Individual Landowner",
            "mobile": "9840123456",
            "email": "citizen@treeguard.gov.in",
            "address": "Padmanabhapuram",
            "district": "Kanniyakumari",
            "taluk": "Kalkulam",
            "village": "Padmanabhapuram",
            "survey_number": "101/2",
            "land_classification": "Patta Land",
            "ownership_details": "Registered Patta No 101",
            "latitude": 8.2531,
            "longitude": 77.3282,
            "declaration_accepted": True,
            "trees": [
                {
                    "species": "Cocos nucifera (Coconut)",
                    "count": 1,
                    "condition": "Mature dry crown",
                    "reason_for_removal": "Dried trunk safety risk",
                }
            ],
        },
    )
    assert app_res.status_code == 201, app_res.text
    app_id = app_res.json()["id"]

    photo_res = client.post(
        f"/api/applications/{app_id}/photos",
        headers={"Authorization": f"Bearer {citizen1_token}"},
        files={"file": ("rbac_tree.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert photo_res.status_code == 200
    file_url = photo_res.json()["url"]

    assert client.get(file_url, headers={"Authorization": f"Bearer {citizen1_token}"}).status_code == 200
    assert client.get(file_url, headers={"Authorization": f"Bearer {forest_token}"}).status_code == 200
    assert client.get(file_url, headers={"Authorization": f"Bearer {citizen2_token}"}).status_code == 403
    assert client.delete(file_url, headers={"Authorization": f"Bearer {citizen2_token}"}).status_code == 403
    assert client.delete(file_url, headers={"Authorization": f"Bearer {citizen1_token}"}).status_code == 200


def test_admin_integration_health_dashboard_and_reminders(client: TestClient):
    staff_pw = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")
    citizen_token = _login(client, "citizen@treeguard.gov.in", staff_pw)
    forest_token = _login(client, "forest@treeguard.gov.in", staff_pw)
    admin_token = _login(client, "admin@treeguard.gov.in", staff_pw)

    # 1. RBAC: Citizen & Forest Officer blocked from /api/admin/integrations
    assert client.get("/api/admin/integrations", headers={"Authorization": f"Bearer {citizen_token}"}).status_code == 403
    assert client.get("/api/admin/integrations", headers={"Authorization": f"Bearer {forest_token}"}).status_code == 403
    assert client.get("/api/admin/delivery-logs", headers={"Authorization": f"Bearer {citizen_token}"}).status_code == 403

    # 2. Admin lists & actively probes all 9 integrations
    ov = client.get("/api/admin/integrations?run_checks=true", headers={"Authorization": f"Bearer {admin_token}"})
    assert ov.status_code == 200
    items = ov.json()["integrations"]
    assert len(items) == 9
    by_key = {item["key"]: item for item in items}
    expected_keys = {
        "onnx_ai_model",
        "google_earth_engine",
        "copernicus_cdse",
        "smtp_email",
        "firebase_push",
        "supabase_storage",
        "postgresql_postgis",
        "websocket_notifications",
        "local_file_storage",
    }
    assert set(by_key.keys()) == expected_keys
    assert by_key["postgresql_postgis"]["status"] == "CONNECTED"
    assert by_key["websocket_notifications"]["status"] == "CONNECTED"
    assert by_key["local_file_storage"]["status"] == "CONNECTED"
    assert by_key["onnx_ai_model"]["status"] == "NOT CONFIGURED"
    assert by_key["google_earth_engine"]["status"] == "NOT CONFIGURED"

    # 3. Individual probe + test-all + SMTP test email + history + delivery logs
    single = client.post(
        "/api/admin/integrations/postgresql_postgis/test",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert single.status_code == 200
    assert single.json()["status"] == "CONNECTED"

    test_all = client.post(
        "/api/admin/integrations/test-all",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert test_all.status_code == 200
    assert len(test_all.json()["integrations"]) == 9

    smtp_test = client.post(
        "/api/admin/integrations/smtp_email/send-test",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"recipient_email": "admin@treeguard.gov.in"},
    )
    assert smtp_test.status_code == 200
    assert smtp_test.json()["status"] == "NOT_CONFIGURED"

    hist = client.get("/api/admin/integrations/history", headers={"Authorization": f"Bearer {admin_token}"})
    assert hist.status_code == 200
    assert len(hist.json()) >= 9

    logs = client.get("/api/admin/delivery-logs", headers={"Authorization": f"Bearer {admin_token}"})
    assert logs.status_code == 200
    assert "email_logs" in logs.json()
    assert "push_logs" in logs.json()

    # 4. Plantation reminder batch endpoint works for Forest Officer / Admin
    rem = client.post(
        "/api/plantations/send-reminders?mode=LIVE",
        headers={"Authorization": f"Bearer {forest_token}"},
    )
    assert rem.status_code == 200
    assert "reminded_count" in rem.json()
