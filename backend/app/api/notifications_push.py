from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_roles
from app.database.session import get_db
from app.models.entities import EmailDeliveryLog, FcmDeviceToken, PushDeliveryLog, User
from app.schemas.schemas import FcmTokenRegisterRequest, PushTestRequest
from app.services.notification_service import initialize_firebase_admin, send_fcm_push_to_user

router = APIRouter(prefix="/api", tags=["Push Notifications & Delivery Logs"])


@router.get("/push/status")
def get_push_status(current_user: User = Depends(get_current_user)):
    return initialize_firebase_admin()


@router.get("/push/devices")
def list_my_push_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(FcmDeviceToken)
        .filter(FcmDeviceToken.user_id == current_user.id, FcmDeviceToken.is_active.is_(True))
        .order_by(desc(FcmDeviceToken.created_at))
        .all()
    )
    return [
        {
            "id": r.id,
            "platform": r.platform,
            "device_label": r.device_label,
            "token_preview": f"{r.token[:10]}...{r.token[-6:]}",
            "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/push/register-token")
def register_push_device(
    payload: FcmTokenRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clean_tok = payload.token.strip()
    existing = db.query(FcmDeviceToken).filter(FcmDeviceToken.token == clean_tok).first()
    if existing:
        existing.user_id = current_user.id
        existing.platform = payload.platform.upper()
        existing.device_label = payload.device_label
        existing.is_active = True
        existing.last_used_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(existing)
        return {"id": existing.id, "registered": True}

    row = FcmDeviceToken(
        user_id=current_user.id,
        token=clean_tok,
        platform=payload.platform.upper(),
        device_label=payload.device_label or "Web Browser",
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "registered": True}


@router.delete("/push/unregister-token/{token_id}")
def unregister_push_device(
    token_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(FcmDeviceToken)
        .filter(FcmDeviceToken.id == token_id, FcmDeviceToken.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Device token not found.")
    row.is_active = False
    db.commit()
    return {"id": row.id, "unregistered": True}


@router.post("/push/test")
def send_test_push_to_me(
    payload: PushTestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = send_fcm_push_to_user(
        db=db,
        user_id=current_user.id,
        notification_type="TEST_PUSH",
        title=payload.title,
        message=payload.message,
    )
    db.commit()
    return res


@router.get("/admin/delivery-logs")
def get_delivery_logs(
    limit: int = Query(default=40, le=200),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    emails = db.query(EmailDeliveryLog).order_by(desc(EmailDeliveryLog.created_at)).limit(limit).all()
    pushes = db.query(PushDeliveryLog).order_by(desc(PushDeliveryLog.created_at)).limit(limit).all()
    return {
        "email_logs": [
            {
                "id": e.id,
                "recipient_email": e.recipient_email,
                "subject": e.subject,
                "notification_type": e.notification_type,
                "status": e.status,
                "attempts": e.attempts,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in emails
        ],
        "push_logs": [
            {
                "id": p.id,
                "user_id": p.user_id,
                "notification_type": p.notification_type,
                "title": p.title,
                "status": p.status,
                "error_message": p.error_message,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in pushes
        ],
    }
