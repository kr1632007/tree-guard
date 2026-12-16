import tempfile
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, text
from sqlalchemy.orm import Session

from ai.inference.classifier import get_model_health, load_species_model
from app.core.config import get_settings
from app.core.security import require_roles
from app.database.session import get_db
from app.models.entities import IntegrationHealthCheck, User
from app.schemas.schemas import SmtpTestRequest
from app.services.audit_service import record_audit_log
from app.services.notification_service import (
    initialize_firebase_admin,
    send_email_if_configured,
    test_smtp_connection,
    ws_manager,
)
from app.services.storage_service import test_supabase_storage
from satellite.data_access.copernicus import test_copernicus_cdse_connection
from satellite.data_access.earth_engine import initialize_earth_engine

router = APIRouter(prefix="/api/admin/integrations", tags=["Admin Integration Health"])

VALID_STATUSES = {
    "CONNECTED",
    "NOT CONFIGURED",
    "CONNECTION FAILED",
    "MODEL MISSING",
    "PERMISSION REQUIRED",
    "DISABLED",
}

INTEGRATION_CATALOG: dict[str, dict[str, str]] = {
    "onnx_ai_model": {
        "name": "ONNX AI Model",
        "instructions": (
            "Train MobileNetV3-Small with `python ai/training/train_mobilenet.py --data-dir ./dataset` "
            "and set AI_MODEL_PATH + AI_LABELS_PATH in backend/.env."
        ),
    },
    "google_earth_engine": {
        "name": "Google Earth Engine",
        "instructions": (
            "Register a Google Cloud Project with Earth Engine API enabled, create a Service Account JSON key, "
            "and set GEE_PROJECT_ID and GEE_SERVICE_ACCOUNT_JSON in backend/.env."
        ),
    },
    "copernicus_cdse": {
        "name": "Copernicus CDSE",
        "instructions": (
            "Register at dataspace.copernicus.eu, create an OAuth2 client, and set "
            "CDSE_CLIENT_ID and CDSE_CLIENT_SECRET in backend/.env."
        ),
    },
    "smtp_email": {
        "name": "SMTP Email",
        "instructions": (
            "Set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL in backend/.env."
        ),
    },
    "firebase_push": {
        "name": "Firebase Push",
        "instructions": (
            "Place your Firebase Admin SDK JSON inside backend/secrets/firebase-adminsdk.json, "
            "set FCM_SERVICE_ACCOUNT_FILE=./secrets/firebase-adminsdk.json in backend/.env, "
            "and configure public VITE_FIREBASE_* + VITE_FIREBASE_VAPID_KEY in frontend .env."
        ),
    },
    "supabase_storage": {
        "name": "Supabase Storage",
        "instructions": (
            "Create a private bucket ('treeguard-evidence') in Supabase Storage and set "
            "SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, and SUPABASE_BUCKET in backend/.env."
        ),
    },
    "postgresql_postgis": {
        "name": "PostgreSQL/PostGIS",
        "instructions": "Configure DATABASE_URL in backend/.env with PostgreSQL 15+ and PostGIS extension enabled.",
    },
    "websocket_notifications": {
        "name": "WebSocket Notifications",
        "instructions": "Built-in FastAPI WebSocket endpoint at /ws/notifications (active automatically when API server runs).",
    },
    "local_file_storage": {
        "name": "Local File Storage",
        "instructions": "Verify UPLOAD_DIR exists and has read/write permissions for private RBAC-protected file fallback.",
    },
}


def _normalize_status(raw: str) -> str:
    upper = (raw or "").strip().upper().replace("_", " ")
    if upper in VALID_STATUSES:
        return upper
    if "NOT CONFIGURED" in upper:
        return "NOT CONFIGURED"
    if "MODEL MISSING" in upper:
        return "MODEL MISSING"
    if "PERMISSION" in upper:
        return "PERMISSION REQUIRED"
    if "DISABLED" in upper:
        return "DISABLED"
    return "CONNECTION FAILED"


def _run_probe(integration_key: str, db: Session) -> tuple[str, str]:
    settings = get_settings()

    if integration_key == "onnx_ai_model":
        if not settings.AI_MODEL_PATH.strip():
            return "NOT CONFIGURED", "AI_MODEL_PATH is not set; species classification returns UNKNOWN."
        health = load_species_model(settings.AI_MODEL_PATH, settings.AI_LABELS_PATH)
        st = _normalize_status(health["status"])
        msg = (
            f"Loaded ONNX session (input={health['input_shape']}, classes={health['labels_count']})."
            if health["model_loaded"]
            else (health["error"] or "Model file missing or invalid.")
        )
        return st, msg

    if integration_key == "google_earth_engine":
        res = initialize_earth_engine(settings.GEE_PROJECT_ID, settings.GEE_SERVICE_ACCOUNT_JSON)
        return _normalize_status(res["status"]), res["message"]

    if integration_key == "copernicus_cdse":
        res = test_copernicus_cdse_connection(settings.CDSE_CLIENT_ID, settings.CDSE_CLIENT_SECRET)
        return _normalize_status(res["status"]), res["message"]

    if integration_key == "smtp_email":
        res = test_smtp_connection()
        return _normalize_status(res["status"]), res["message"]

    if integration_key == "firebase_push":
        res = initialize_firebase_admin()
        st = _normalize_status(res["status"])
        msg = res["message"]
        if st == "CONNECTED" and res.get("project_id"):
            msg = f"Firebase Admin SDK verified for project '{res['project_id']}' (initialized once via FCM_SERVICE_ACCOUNT_FILE)."
        return st, msg

    if integration_key == "supabase_storage":
        res = test_supabase_storage()
        return _normalize_status(res["status"]), res["message"]

    if integration_key == "postgresql_postgis":
        try:
            ver = db.execute(text("SELECT PostGIS_Version()")).scalar()
            return "CONNECTED", f"PostgreSQL connected with PostGIS {ver}."
        except Exception as exc:
            return "CONNECTION FAILED", f"{type(exc).__name__}: {str(exc)[:200]}"

    if integration_key == "websocket_notifications":
        active_cnt = ws_manager.active_connection_count()
        return "CONNECTED", f"WebSocket notification broker active at /ws/notifications ({active_cnt} active socket(s))."

    if integration_key == "local_file_storage":
        try:
            root = settings.upload_root
            with tempfile.NamedTemporaryFile(dir=root, prefix=".health_", delete=True) as tmp:
                tmp.write(b"ok")
                tmp.flush()
            return "CONNECTED", f"Private upload directory writable ({root.name})."
        except Exception as exc:
            return "CONNECTION FAILED", f"{type(exc).__name__}: {str(exc)[:200]}"

    raise HTTPException(status_code=404, detail=f"Unknown integration key: {integration_key}")


def _build_integration_row(integration_key: str, db: Session) -> dict[str, Any]:
    meta = INTEGRATION_CATALOG[integration_key]
    latest = (
        db.query(IntegrationHealthCheck)
        .filter(IntegrationHealthCheck.integration_key == integration_key)
        .order_by(desc(IntegrationHealthCheck.checked_at))
        .first()
    )
    last_ok = (
        db.query(IntegrationHealthCheck)
        .filter(
            IntegrationHealthCheck.integration_key == integration_key,
            IntegrationHealthCheck.status == "CONNECTED",
        )
        .order_by(desc(IntegrationHealthCheck.checked_at))
        .first()
    )
    return {
        "key": integration_key,
        "name": meta["name"],
        "status": latest.status if latest else "NOT CONFIGURED",
        "details_message": latest.details_message if latest else "Click 'Test Connection' to run an active probe.",
        "last_checked_at": latest.checked_at.isoformat() if latest else None,
        "last_success_at": last_ok.checked_at.isoformat() if last_ok else None,
        "configuration_instructions": meta["instructions"],
    }


@router.get("")
def get_integrations_overview(
    run_checks: bool = Query(default=True),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    if run_checks:
        for key, meta in INTEGRATION_CATALOG.items():
            st, msg = _run_probe(key, db)
            db.add(
                IntegrationHealthCheck(
                    integration_key=key,
                    integration_name=meta["name"],
                    status=st,
                    details_message=msg,
                    checked_by=current_user.id,
                )
            )
        db.commit()

    return {
        "integrations": [_build_integration_row(key, db) for key in INTEGRATION_CATALOG],
    }


@router.post("/{integration_key}/test")
def test_single_integration(
    integration_key: str,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    if integration_key not in INTEGRATION_CATALOG:
        raise HTTPException(status_code=404, detail="Unknown integration key.")
    meta = INTEGRATION_CATALOG[integration_key]
    st, msg = _run_probe(integration_key, db)
    row = IntegrationHealthCheck(
        integration_key=integration_key,
        integration_name=meta["name"],
        status=st,
        details_message=msg,
        checked_by=current_user.id,
    )
    db.add(row)
    record_audit_log(
        db,
        action="INTEGRATION_HEALTH_TESTED",
        entity_type="IntegrationHealthCheck",
        entity_id=integration_key,
        user_id=current_user.id,
        user_role="ADMIN",
        details={"status": st},
    )
    db.commit()
    return _build_integration_row(integration_key, db)


@router.post("/test-all")
def test_all_integrations(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    for key, meta in INTEGRATION_CATALOG.items():
        st, msg = _run_probe(key, db)
        db.add(
            IntegrationHealthCheck(
                integration_key=key,
                integration_name=meta["name"],
                status=st,
                details_message=msg,
                checked_by=current_user.id,
            )
        )
    record_audit_log(
        db,
        action="INTEGRATION_HEALTH_TEST_ALL",
        entity_type="IntegrationHealthCheck",
        entity_id="ALL",
        user_id=current_user.id,
        user_role="ADMIN",
    )
    db.commit()
    return {"integrations": [_build_integration_row(key, db) for key in INTEGRATION_CATALOG]}


@router.post("/smtp_email/send-test")
def send_smtp_test_email(
    payload: SmtpTestRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    res = send_email_if_configured(
        to_email=payload.recipient_email,
        subject="[TREE GUARD] SMTP Integration Test",
        body="This is a live SMTP verification email from TREE GUARD (Office of the Sub-Collector, Padmanabhapuram).",
        db=db,
        notification_type="SMTP_TEST",
        max_retries=1,
    )
    db.commit()
    return res


@router.get("/history")
def get_integration_history(
    limit: int = Query(default=60, le=200),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(IntegrationHealthCheck)
        .order_by(desc(IntegrationHealthCheck.checked_at))
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "integration_key": r.integration_key,
            "integration_name": r.integration_name,
            "status": r.status,
            "details_message": r.details_message,
            "checked_at": r.checked_at.isoformat() if r.checked_at else None,
        }
        for r in rows
    ]
