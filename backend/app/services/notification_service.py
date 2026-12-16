from collections import defaultdict
from datetime import datetime, timezone
from email.message import EmailMessage
import json
from pathlib import Path
import smtplib
from threading import Lock
import time
from typing import Any, Optional
from email_validator import EmailNotValidError, validate_email
from fastapi import WebSocket
import firebase_admin
from firebase_admin import credentials as fb_credentials, messaging as fb_messaging
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    EmailDeliveryLog,
    FcmDeviceToken,
    Notification,
    PushDeliveryLog,
    User,
)

_FB_LOCK = Lock()
_FB_APP: Optional[firebase_admin.App] = None
_FB_SIG = ""


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, list[WebSocket]] = defaultdict(list)
        self._user_roles: dict[int, set[str]] = defaultdict(set)

    async def connect(self, user_id: int, websocket: WebSocket, roles: Optional[list[str]] = None) -> None:
        await websocket.accept()
        self._connections[user_id].append(websocket)
        if roles:
            self._user_roles[user_id] = set(roles)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        if user_id in self._connections and websocket in self._connections[user_id]:
            self._connections[user_id].remove(websocket)
        if user_id in self._connections and not self._connections[user_id]:
            self._connections.pop(user_id, None)
            self._user_roles.pop(user_id, None)

    async def send_to_user(self, user_id: int, payload: dict) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._connections.get(user_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)

    async def broadcast_domain_event(
        self,
        entity: str,
        action: str,
        application_id: Optional[int] = None,
        application_code: Optional[str] = None,
        mode: str = "LIVE",
        target_user_ids: Optional[set[int] | list[int]] = None,
        include_officials: bool = True,
        extra: Optional[dict[str, Any]] = None,
    ) -> None:
        official_roles = {"ADMIN", "SUB_COLLECTOR", "TAHSILDAR", "VAO", "FOREST_OFFICER"}
        target_set = set(target_user_ids or [])
        payload: dict[str, Any] = {
            "event": "domain_update",
            "entity": entity,
            "action": action,
            "application_id": application_id,
            "application_code": application_code,
            "mode": mode,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if extra:
            payload.update(extra)

        for uid in list(self._connections.keys()):
            roles = self._user_roles.get(uid, set())
            if uid in target_set or (include_officials and bool(roles.intersection(official_roles))):
                await self.send_to_user(uid, payload)

    def active_connection_count(self) -> int:
        return sum(len(v) for v in self._connections.values())


ws_manager = ConnectionManager()


def test_smtp_connection() -> dict[str, Any]:
    settings = get_settings()
    host = (settings.SMTP_HOST or "").strip()
    from_email = settings.effective_smtp_from_email
    if not host or not from_email:
        return {
            "status": "NOT CONFIGURED",
            "configured": False,
            "message": "Set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL in backend/.env.",
        }
    try:
        validate_email(from_email, check_deliverability=False)
        with smtplib.SMTP(host, settings.SMTP_PORT, timeout=8) as server:
            server.ehlo()
            if settings.SMTP_PORT in (587, 25):
                try:
                    server.starttls()
                    server.ehlo()
                except smtplib.SMTPNotSupportedError:
                    pass
            user = settings.effective_smtp_username
            if user and settings.SMTP_PASSWORD:
                server.login(user, settings.SMTP_PASSWORD)
        return {
            "status": "CONNECTED",
            "configured": True,
            "message": f"SMTP connection & authentication succeeded against {host}:{settings.SMTP_PORT}.",
        }
    except smtplib.SMTPAuthenticationError:
        return {
            "status": "PERMISSION REQUIRED",
            "configured": True,
            "message": "SMTP server rejected username/password credentials.",
        }
    except Exception as exc:
        return {
            "status": "CONNECTION FAILED",
            "configured": True,
            "message": f"{type(exc).__name__}: {str(exc)[:220]}",
        }


def send_email_if_configured(
    to_email: str,
    subject: str,
    body: str,
    db: Optional[Session] = None,
    notification_type: str = "GENERAL",
    max_retries: int = 2,
) -> dict[str, Any]:
    settings = get_settings()
    clean_to = (to_email or "").strip()

    try:
        validated = validate_email(clean_to, check_deliverability=False)
        clean_to = validated.normalized
    except EmailNotValidError as exc:
        if db is not None:
            db.add(
                EmailDeliveryLog(
                    recipient_email=clean_to[:255] or "invalid",
                    subject=subject[:255],
                    notification_type=notification_type,
                    status="FAILED",
                    attempts=1,
                    error_message=f"Invalid email address: {exc}",
                )
            )
            db.flush()
        return {"sent": False, "status": "FAILED", "error": f"Invalid email: {exc}"}

    host = (settings.SMTP_HOST or "").strip()
    from_email = settings.effective_smtp_from_email
    if not host or not from_email:
        if db is not None:
            db.add(
                EmailDeliveryLog(
                    recipient_email=clean_to,
                    subject=subject[:255],
                    notification_type=notification_type,
                    status="NOT_CONFIGURED",
                    attempts=0,
                    error_message="SMTP credentials are not configured.",
                )
            )
            db.flush()
        return {"sent": False, "status": "NOT_CONFIGURED", "error": "SMTP not configured."}

    last_err = ""
    attempts = 0
    for attempt in range(1, max_retries + 2):
        attempts = attempt
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = from_email
            msg["To"] = clean_to
            msg.set_content(body)
            with smtplib.SMTP(host, settings.SMTP_PORT, timeout=10) as server:
                server.ehlo()
                if settings.SMTP_PORT in (587, 25):
                    try:
                        server.starttls()
                        server.ehlo()
                    except smtplib.SMTPNotSupportedError:
                        pass
                user = settings.effective_smtp_username
                if user and settings.SMTP_PASSWORD:
                    server.login(user, settings.SMTP_PASSWORD)
                server.send_message(msg)

            if db is not None:
                db.add(
                    EmailDeliveryLog(
                        recipient_email=clean_to,
                        subject=subject[:255],
                        notification_type=notification_type,
                        status="SENT",
                        attempts=attempts,
                    )
                )
                db.flush()
            return {"sent": True, "status": "SENT", "attempts": attempts}
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {str(exc)[:220]}"
            if attempt <= max_retries:
                time.sleep(0.25 * attempt)

    if db is not None:
        db.add(
            EmailDeliveryLog(
                recipient_email=clean_to,
                subject=subject[:255],
                notification_type=notification_type,
                status="FAILED",
                attempts=attempts,
                error_message=last_err,
            )
        )
        db.flush()
    return {"sent": False, "status": "FAILED", "attempts": attempts, "error": last_err}


_BACKEND_DIR = Path(__file__).resolve().parents[2]
_FCM_APP_NAME = "treeguard-fcm"


def _resolve_fcm_file_path(raw_path: str) -> Path:
    candidate = Path(raw_path.strip()).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    cwd_resolved = candidate.resolve()
    if cwd_resolved.exists():
        return cwd_resolved
    return (_BACKEND_DIR / candidate).resolve()


def _sanitize_firebase_error(exc: Exception) -> str:
    msg = str(exc) or ""
    if "PRIVATE KEY" in msg or "private_key" in msg:
        return f"{type(exc).__name__}: Invalid Firebase service account private key format."
    return f"{type(exc).__name__}: {msg[:200]}"


def initialize_firebase_admin() -> dict[str, Any]:
    """
    Initializes Firebase Admin SDK strictly once per credential configuration from
    FCM_SERVICE_ACCOUNT_FILE (preferred) or FCM_SERVICE_ACCOUNT_JSON.
    Validates service_account structure and project_id, and never exposes private keys.
    """
    global _FB_APP, _FB_SIG
    settings = get_settings()
    file_cfg = (settings.FCM_SERVICE_ACCOUNT_FILE or "").strip()
    json_cfg = (settings.FCM_SERVICE_ACCOUNT_JSON or "").strip()

    if not file_cfg and not json_cfg:
        return {
            "status": "NOT CONFIGURED",
            "configured": False,
            "message": (
                "Place your Firebase Admin SDK JSON inside backend/secrets/ and set "
                "FCM_SERVICE_ACCOUNT_FILE=./secrets/firebase-adminsdk.json in backend/.env."
            ),
        }

    with _FB_LOCK:
        try:
            cert_dict: dict[str, Any]
            cert_source: str | dict[str, Any]
            sig: str

            if file_cfg:
                resolved = _resolve_fcm_file_path(file_cfg)
                if not resolved.exists() or not resolved.is_file():
                    return {
                        "status": "NOT CONFIGURED",
                        "configured": True,
                        "message": "Firebase service account JSON file not found at configured FCM_SERVICE_ACCOUNT_FILE path.",
                    }
                if resolved.suffix.lower() != ".json":
                    return {
                        "status": "CONNECTION FAILED",
                        "configured": True,
                        "message": "FCM_SERVICE_ACCOUNT_FILE must point to a .json service account file.",
                    }
                cert_dict = json.loads(resolved.read_text(encoding="utf-8"))
                cert_source = str(resolved)
                stat = resolved.stat()
                sig = f"file:{resolved}:{stat.st_mtime_ns}:{cert_dict.get('project_id', '')}"
            elif json_cfg.startswith("{"):
                cert_dict = json.loads(json_cfg)
                cert_source = cert_dict
                sig = f"json:{hash(json_cfg)}:{cert_dict.get('project_id', '')}"
            else:
                resolved = _resolve_fcm_file_path(json_cfg)
                if not resolved.exists() or not resolved.is_file():
                    return {
                        "status": "NOT CONFIGURED",
                        "configured": True,
                        "message": "Firebase service account JSON file not found at configured path.",
                    }
                cert_dict = json.loads(resolved.read_text(encoding="utf-8"))
                cert_source = str(resolved)
                stat = resolved.stat()
                sig = f"file:{resolved}:{stat.st_mtime_ns}:{cert_dict.get('project_id', '')}"

            if not isinstance(cert_dict, dict) or cert_dict.get("type") != "service_account":
                return {
                    "status": "CONNECTION FAILED",
                    "configured": True,
                    "message": "Invalid Firebase JSON: expected type='service_account'.",
                }

            expected_project_id = str(cert_dict.get("project_id") or "").strip()
            client_email = str(cert_dict.get("client_email") or "").strip()
            private_key = str(cert_dict.get("private_key") or "").strip()
            if not expected_project_id or not client_email or "PRIVATE KEY" not in private_key:
                return {
                    "status": "CONNECTION FAILED",
                    "configured": True,
                    "message": "Invalid Firebase service account JSON: missing project_id, client_email, or private_key.",
                }

            # Return existing single initialized Firebase Admin app if unchanged
            if _FB_APP is not None and _FB_SIG == sig and _FB_APP.project_id == expected_project_id:
                return {
                    "status": "CONNECTED",
                    "configured": True,
                    "project_id": _FB_APP.project_id,
                    "message": f"Firebase Admin SDK active (project_id: {_FB_APP.project_id}).",
                }

            # Cleanly replace only if configuration/file actually changed
            try:
                existing = firebase_admin.get_app(_FCM_APP_NAME)
                if _FB_SIG == sig and existing.project_id == expected_project_id:
                    _FB_APP = existing
                    return {
                        "status": "CONNECTED",
                        "configured": True,
                        "project_id": _FB_APP.project_id,
                        "message": f"Firebase Admin SDK active (project_id: {_FB_APP.project_id}).",
                    }
                firebase_admin.delete_app(existing)
            except ValueError:
                pass

            cred = fb_credentials.Certificate(cert_source)
            app_instance = firebase_admin.initialize_app(
                cred,
                options={"projectId": expected_project_id},
                name=_FCM_APP_NAME,
            )
            if not app_instance.project_id or app_instance.project_id != expected_project_id:
                firebase_admin.delete_app(app_instance)
                _FB_APP = None
                _FB_SIG = ""
                return {
                    "status": "CONNECTION FAILED",
                    "configured": True,
                    "message": "Firebase project_id verification failed after initialization.",
                }

            _FB_APP = app_instance
            _FB_SIG = sig
            return {
                "status": "CONNECTED",
                "configured": True,
                "project_id": _FB_APP.project_id,
                "message": f"Firebase Admin SDK initialized (project_id: {_FB_APP.project_id}).",
            }
        except Exception as exc:
            _FB_APP = None
            _FB_SIG = ""
            return {
                "status": "CONNECTION FAILED",
                "configured": True,
                "message": _sanitize_firebase_error(exc),
            }


def send_fcm_push_to_user(
    db: Session,
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    data_payload: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    fb_status = initialize_firebase_admin()
    if fb_status["status"] != "CONNECTED" or _FB_APP is None:
        db.add(
            PushDeliveryLog(
                user_id=user_id,
                notification_type=notification_type,
                title=title[:200],
                status="NOT_CONFIGURED",
                error_message=fb_status["message"],
            )
        )
        db.flush()
        return {"sent_count": 0, "status": "NOT_CONFIGURED", "message": fb_status["message"]}

    tokens = (
        db.query(FcmDeviceToken)
        .filter(FcmDeviceToken.user_id == user_id, FcmDeviceToken.is_active.is_(True))
        .all()
    )
    if not tokens:
        db.add(
            PushDeliveryLog(
                user_id=user_id,
                notification_type=notification_type,
                title=title[:200],
                status="NO_TOKENS",
                error_message="User has no active registered push device tokens.",
            )
        )
        db.flush()
        return {"sent_count": 0, "status": "NO_TOKENS", "message": "No registered device tokens."}

    try:
        multicast = fb_messaging.MulticastMessage(
            notification=fb_messaging.Notification(title=title, body=message[:240]),
            data={k: str(v) for k, v in (data_payload or {"type": notification_type}).items()},
            tokens=[t.token for t in tokens],
        )
        batch_res = fb_messaging.send_each_for_multicast(multicast, app=_FB_APP)
        sent_count = 0
        now = datetime.now(timezone.utc)
        for idx, resp in enumerate(batch_res.responses):
            tok_row = tokens[idx]
            if resp.success:
                sent_count += 1
                tok_row.last_used_at = now
                db.add(
                    PushDeliveryLog(
                        user_id=user_id,
                        device_token_id=tok_row.id,
                        notification_type=notification_type,
                        title=title[:200],
                        status="SENT",
                    )
                )
            else:
                err_msg = str(resp.exception) if resp.exception else "Unknown FCM error"
                if "unregistered" in err_msg.lower() or "not-found" in err_msg.lower():
                    tok_row.is_active = False
                db.add(
                    PushDeliveryLog(
                        user_id=user_id,
                        device_token_id=tok_row.id,
                        notification_type=notification_type,
                        title=title[:200],
                        status="FAILED",
                        error_message=err_msg[:240],
                    )
                )
        db.flush()
        return {"sent_count": sent_count, "failed_count": batch_res.failure_count, "status": "SENT" if sent_count else "FAILED"}
    except Exception as exc:
        err = f"{type(exc).__name__}: {str(exc)[:220]}"
        db.add(
            PushDeliveryLog(
                user_id=user_id,
                notification_type=notification_type,
                title=title[:200],
                status="FAILED",
                error_message=err,
            )
        )
        db.flush()
        return {"sent_count": 0, "status": "FAILED", "message": err}


async def create_and_push_notification(
    db: Session,
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    application_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        application_id=application_id,
        notification_type=notification_type,
        title=title,
        message=message,
        is_read=False,
    )
    db.add(notif)
    db.flush()

    await ws_manager.send_to_user(
        user_id,
        {
            "event": "notification",
            "id": notif.id,
            "notification_type": notification_type,
            "title": title,
            "message": message,
            "application_id": application_id,
            "created_at": notif.created_at.isoformat() if notif.created_at else None,
        },
    )

    user = db.query(User).filter(User.id == user_id).first()
    if user and user.email:
        send_email_if_configured(
            to_email=user.email,
            subject=f"[TREE GUARD] {title}",
            body=message,
            db=db,
            notification_type=notification_type,
        )

    send_fcm_push_to_user(
        db=db,
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        data_payload={
            "type": notification_type,
            "application_id": str(application_id or ""),
        },
    )

    return notif
