from datetime import datetime, timedelta, timezone
import logging
import re
import secrets
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token_with_meta,
    decode_token,
    get_current_user,
    hash_password,
    hash_token,
    user_role_codes,
    verify_password,
)
from app.database.session import get_db
from app.models.entities import PasswordResetToken, RefreshTokenSession, Role, User, UserRole
from app.schemas.schemas import (
    AuthTokenResponse,
    BootstrapAdminRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterCitizenRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserProfileOut,
)
from app.services.audit_service import record_audit_log
from app.services.notification_service import send_email_if_configured

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _normalize_mobile_lookup(raw: str) -> str:
    return re.sub(r"[\s\-().]+", "", raw.strip())


def _ensure_role(db: Session, code: str, name: str, description: str) -> Role:
    role = db.query(Role).filter(Role.code == code).first()
    if role:
        return role
    try:
        with db.begin_nested():
            role = Role(code=code, name=name, description=description)
            db.add(role)
            db.flush()
            return role
    except IntegrityError:
        existing = db.query(Role).filter(Role.code == code).first()
        if existing:
            return existing
        raise


def _resolve_duplicate_user_conflict(db: Session, clean_email: str, clean_mobile: str, exc: IntegrityError) -> HTTPException:
    db.rollback()
    try:
        if db.query(User.id).filter(User.email == clean_email).first():
            return HTTPException(status_code=409, detail="This email address is already registered.")
        if db.query(User.id).filter(User.mobile == clean_mobile).first():
            return HTTPException(status_code=409, detail="This mobile number is already registered.")
    except SQLAlchemyError:
        db.rollback()

    err_msg = str(getattr(exc, "orig", exc)).lower()
    if "email" in err_msg:
        return HTTPException(status_code=409, detail="This email address is already registered.")
    if "mobile" in err_msg:
        return HTTPException(status_code=409, detail="This mobile number is already registered.")
    return HTTPException(status_code=409, detail="An account with these details already exists.")


def _serialize_user(user: User) -> UserProfileOut:
    return UserProfileOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        address=user.address,
        designation=user.designation,
        department=user.department,
        jurisdiction_id=user.jurisdiction_id,
        is_active=user.is_active,
        roles=user_role_codes(user),
    )


def _is_https_request(request: Request | None) -> bool:
    if request is None:
        return False
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").split(",")[0].strip().lower()
    return proto == "https"


def _cookie_security_attrs(request: Request | None) -> tuple[bool, str]:
    settings = get_settings()
    secure = bool(settings.COOKIE_SECURE or _is_https_request(request))
    samesite = "none" if secure else "lax"
    return secure, samesite


def _set_refresh_cookie(
    response: Response,
    refresh_token: str,
    remember_me: bool,
    request: Request | None = None,
) -> None:
    settings = get_settings()
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400 if remember_me else 86400
    secure, samesite = _cookie_security_attrs(request)
    response.set_cookie(
        key="tg_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=max_age,
        path="/api/auth",
    )


def _issue_refresh_session(
    db: Session,
    response: Response,
    user_id: int,
    remember_me: bool,
    request: Request | None = None,
) -> None:
    refresh, jti, expires_at = create_refresh_token_with_meta(str(user_id))
    db.add(
        RefreshTokenSession(
            jti_hash=hash_token(jti),
            user_id=user_id,
            expires_at=expires_at,
        )
    )
    _set_refresh_cookie(response, refresh, remember_me=remember_me, request=request)


@router.get("/bootstrap-status")
def get_bootstrap_status(db: Session = Depends(get_db)):
    try:
        admin_exists = (
            db.query(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .filter(Role.code == "ADMIN")
            .first()
            is not None
        )
        return {"needs_initial_admin": not admin_exists}
    except SQLAlchemyError as exc:
        logger.exception("Database error while checking bootstrap status")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable. Verify PostgreSQL connection and schema migrations.",
        ) from exc


@router.post("/bootstrap-admin", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def bootstrap_initial_admin(
    payload: BootstrapAdminRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    clean_email = payload.email.strip().lower()
    clean_mobile = _normalize_mobile_lookup(payload.mobile)
    try:
        admin_role = _ensure_role(
            db,
            code="ADMIN",
            name="System / District Administrator",
            description="Manages users, jurisdictions, workflow rules, GIS, and satellite alerts.",
        )

        existing_admin = (
            db.query(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .filter(UserRole.role_id == admin_role.id)
            .first()
        )
        if existing_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Initial administrator has already been initialized. Contact an existing District Administrator.",
            )

        if db.query(User.id).filter(User.email == clean_email).first():
            raise HTTPException(status_code=409, detail="This email address is already registered.")
        if db.query(User.id).filter(User.mobile == clean_mobile).first():
            raise HTTPException(status_code=409, detail="This mobile number is already registered.")

        user = User(
            full_name=payload.full_name.strip(),
            email=clean_email,
            mobile=clean_mobile,
            password_hash=hash_password(payload.password),
            address="Padmanabhapuram, Kanniyakumari District, Tamil Nadu",
            designation=(payload.designation or "District Nodal Officer").strip(),
            department=(payload.department or "District Administration").strip(),
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=admin_role.id))
        _issue_refresh_session(db, response, user.id, remember_me=True, request=request)
        record_audit_log(
            db,
            action="INITIAL_ADMIN_BOOTSTRAPPED",
            entity_type="User",
            entity_id=str(user.id),
            user_id=user.id,
            user_role="ADMIN",
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(user)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        raise _resolve_duplicate_user_conflict(db, clean_email, clean_mobile, exc) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error during admin bootstrap")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while creating administrator account.",
        ) from exc

    roles = user_role_codes(user)
    access = create_access_token(str(user.id), roles)
    return AuthTokenResponse(access_token=access, user=_serialize_user(user))


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_citizen(
    payload: RegisterCitizenRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    clean_email = payload.email.strip().lower()
    clean_mobile = _normalize_mobile_lookup(payload.mobile)
    try:
        if db.query(User.id).filter(User.email == clean_email).first():
            raise HTTPException(status_code=409, detail="This email address is already registered.")
        if db.query(User.id).filter(User.mobile == clean_mobile).first():
            raise HTTPException(status_code=409, detail="This mobile number is already registered.")

        citizen_role = _ensure_role(
            db,
            code="CITIZEN",
            name="Citizen / Applicant",
            description="Applies for tree-cutting permissions and tracks lifecycle.",
        )

        user = User(
            full_name=payload.full_name.strip(),
            email=clean_email,
            mobile=clean_mobile,
            password_hash=hash_password(payload.password),
            address=payload.address.strip() if payload.address else None,
            designation="Applicant",
            department="Public",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=citizen_role.id))
        _issue_refresh_session(db, response, user.id, remember_me=True, request=request)
        record_audit_log(
            db,
            action="CITIZEN_REGISTERED",
            entity_type="User",
            entity_id=str(user.id),
            user_id=user.id,
            user_role="CITIZEN",
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(user)
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise _resolve_duplicate_user_conflict(db, clean_email, clean_mobile, exc) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error during citizen registration")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable. Please verify PostgreSQL connection and try again.",
        ) from exc

    roles = user_role_codes(user)
    access = create_access_token(str(user.id), roles)
    return AuthTokenResponse(access_token=access, user=_serialize_user(user))


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ident_email = payload.identifier.strip().lower()
    ident_mobile = _normalize_mobile_lookup(payload.identifier)
    try:
        user = (
            db.query(User)
            .filter(or_(User.email == ident_email, User.mobile == ident_mobile))
            .first()
        )
        if not user or not verify_password(payload.password, user.password_hash):
            record_audit_log(
                db,
                action="LOGIN_FAILED",
                entity_type="User",
                details={"identifier": ident_email},
                ip_address=request.client.host if request.client else None,
            )
            db.commit()
            raise HTTPException(status_code=401, detail="Invalid email/mobile or password.")

        if not user.is_active:
            raise HTTPException(status_code=403, detail="Account is deactivated. Contact District Administrator.")

        roles = user_role_codes(user)
        access = create_access_token(str(user.id), roles)
        _issue_refresh_session(db, response, user.id, remember_me=payload.remember_me, request=request)

        record_audit_log(
            db,
            action="USER_LOGIN",
            entity_type="User",
            entity_id=str(user.id),
            user_id=user.id,
            user_role=roles[0] if roles else None,
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        return AuthTokenResponse(access_token=access, user=_serialize_user(user))
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error during login")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable. Please try again.",
        ) from exc


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    tg_refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if not tg_refresh_token:
        raise HTTPException(status_code=401, detail="No refresh session present.")
    payload = decode_token(tg_refresh_token, expected_type="refresh")
    user_id = payload.get("sub")
    jti = payload.get("jti")
    if not user_id or not jti:
        raise HTTPException(status_code=401, detail="Invalid refresh session.")

    now = datetime.now(timezone.utc)
    session_row = (
        db.query(RefreshTokenSession)
        .filter(RefreshTokenSession.jti_hash == hash_token(jti))
        .first()
    )
    if not session_row or session_row.revoked_at is not None or session_row.expires_at < now:
        raise HTTPException(status_code=401, detail="Refresh session has been revoked or expired.")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Session invalid.")

    # Rotate refresh token on every use
    session_row.revoked_at = now
    _issue_refresh_session(db, response, user.id, remember_me=True, request=request)
    db.commit()

    roles = user_role_codes(user)
    access = create_access_token(str(user.id), roles)
    return AuthTokenResponse(access_token=access, user=_serialize_user(user))


@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    tg_refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    revoked_user_id = None
    if tg_refresh_token:
        try:
            payload = decode_token(tg_refresh_token, expected_type="refresh")
            jti = payload.get("jti")
            revoked_user_id = int(payload["sub"]) if payload.get("sub") else None
            if jti:
                session_row = (
                    db.query(RefreshTokenSession)
                    .filter(
                        RefreshTokenSession.jti_hash == hash_token(jti),
                        RefreshTokenSession.revoked_at.is_(None),
                    )
                    .first()
                )
                if session_row:
                    session_row.revoked_at = datetime.now(timezone.utc)
        except HTTPException:
            pass

    secure, samesite = _cookie_security_attrs(request)
    response.delete_cookie(key="tg_refresh_token", path="/api/auth", secure=secure, samesite=samesite)
    record_audit_log(
        db,
        action="USER_LOGOUT",
        entity_type="Session",
        user_id=revoked_user_id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserProfileOut)
@router.get("/profile", response_model=UserProfileOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.patch("/me", response_model=UserProfileOut)
@router.patch("/profile", response_model=UserProfileOut)
def update_my_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.mobile and payload.mobile.strip() != current_user.mobile:
        clash = (
            db.query(User)
            .filter(User.mobile == payload.mobile.strip(), User.id != current_user.id)
            .first()
        )
        if clash:
            raise HTTPException(status_code=409, detail="Mobile number is already in use.")
        current_user.mobile = payload.mobile.strip()
    if payload.full_name:
        current_user.full_name = payload.full_name.strip()
    if payload.address is not None:
        current_user.address = payload.address.strip()
    role_codes = set(user_role_codes(current_user))
    is_official = bool(role_codes.intersection({"ADMIN", "SUB_COLLECTOR", "TAHSILDAR", "VAO", "FOREST_OFFICER"}))
    if is_official:
        if payload.designation is not None:
            current_user.designation = payload.designation.strip() or None
        if payload.department is not None:
            current_user.department = payload.department.strip() or None
    record_audit_log(
        db,
        action="PROFILE_UPDATED",
        entity_type="User",
        entity_id=str(current_user.id),
        user_id=current_user.id,
        user_role=user_role_codes(current_user)[0] if user_role_codes(current_user) else None,
    )
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc)
    db.query(RefreshTokenSession).filter(
        RefreshTokenSession.user_id == current_user.id,
        RefreshTokenSession.revoked_at.is_(None),
    ).update({"revoked_at": now})
    record_audit_log(
        db,
        action="PASSWORD_CHANGED",
        entity_type="User",
        entity_id=str(current_user.id),
        user_id=current_user.id,
        user_role=user_role_codes(current_user)[0] if user_role_codes(current_user) else None,
    )
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            )
        )
        db.commit()
        email_res = send_email_if_configured(
            user.email,
            "TREE GUARD Password Reset",
            f"Use this reset token within 30 minutes: {raw_token}",
            db=db,
            notification_type="PASSWORD_RESET",
        )
        db.commit()
        sent = bool(email_res.get("sent"))
        return {
            "message": (
                "Password reset instructions have been sent to your registered email."
                if sent
                else "Password reset token generated, but SMTP Email delivery is NOT CONFIGURED on this server. Contact the District Administrator to configure SMTP or assist with account recovery."
            ),
            "email_provider_configured": sent,
        }
    return {
        "message": "If an active account exists for that email, a password reset instruction has been processed.",
        "email_provider_configured": False,
    }


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == hash_token(payload.token),
            PasswordResetToken.used_at.is_(None),
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    if not token_record or token_record.expires_at < now:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")

    user = db.query(User).filter(User.id == token_record.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    token_record.used_at = now
    db.query(RefreshTokenSession).filter(
        RefreshTokenSession.user_id == user.id,
        RefreshTokenSession.revoked_at.is_(None),
    ).update({"revoked_at": now})
    record_audit_log(db, action="PASSWORD_RESET", entity_type="User", entity_id=str(user.id), user_id=user.id)
    db.commit()
    return {"message": "Password reset successfully."}

