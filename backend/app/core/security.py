from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Iterable, Optional
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    subject: str,
    roles: list[str],
    extra: Optional[dict] = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": subject,
        "roles": roles,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(subject: str) -> str:
    token, _, _ = create_refresh_token_with_meta(subject)
    return token


def create_refresh_token_with_meta(subject: str) -> tuple[str, str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    jti = secrets.token_hex(16)
    payload = {
        "sub": subject,
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expire


def decode_token(token: str, expected_type: str = "access") -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") != expected_type:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    from app.models.entities import User

    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        )
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account inactive or not found",
        )
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    from app.models.entities import User

    if not credentials or not credentials.credentials:
        return None
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id = payload.get("sub")
        if not user_id:
            return None
        user = db.query(User).filter(User.id == int(user_id)).first()
        if not user or not user.is_active:
            return None
        return user
    except HTTPException:
        return None


def user_role_codes(user) -> list[str]:
    return [ur.role.code for ur in user.user_roles if ur.role]


def require_roles(*allowed_roles: str):
    allowed_set: set[str] = set(allowed_roles)

    def _dependency(current_user=Depends(get_current_user)):
        codes = set(user_role_codes(current_user))
        if not codes.intersection(allowed_set):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this action",
            )
        return current_user

    return _dependency


def has_any_role(user, roles: Iterable[str]) -> bool:
    return bool(set(user_role_codes(user)).intersection(set(roles)))


def _user_jurisdiction_scope(db: Session, user):
    from app.models.entities import Jurisdiction

    if not getattr(user, "jurisdiction_id", None):
        return None
    return db.query(Jurisdiction).filter(Jurisdiction.id == user.jurisdiction_id).first()


def user_can_access_application(db: Session, app, user) -> bool:
    from app.models.entities import Jurisdiction, OfficerAssignment

    roles = set(user_role_codes(user))
    if "ADMIN" in roles:
        return True
    if getattr(app, "citizen_id", None) == user.id:
        return True
    if not roles.intersection({"VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR"}):
        return False

    # Drafts are private to applicant owner & Admin until submitted
    if getattr(app, "status", None) == "DRAFT":
        return False

    # Explicit assignment grants access
    assigned = (
        db.query(OfficerAssignment.id)
        .filter(
            OfficerAssignment.application_id == app.id,
            OfficerAssignment.officer_id == user.id,
            OfficerAssignment.is_active.is_(True),
        )
        .first()
    )
    if assigned:
        return True

    user_jur = _user_jurisdiction_scope(db, user)
    if user_jur is None:
        return True

    app_jur = None
    if getattr(app, "jurisdiction_id", None):
        app_jur = db.query(Jurisdiction).filter(Jurisdiction.id == app.jurisdiction_id).first()

    if "SUB_COLLECTOR" in roles or "FOREST_OFFICER" in roles:
        if app_jur and app_jur.subdivision and user_jur.subdivision:
            return app_jur.subdivision.lower() == user_jur.subdivision.lower()
        return True

    if "TAHSILDAR" in roles:
        app_taluk = app.land_detail.taluk if getattr(app, "land_detail", None) else (app_jur.taluk if app_jur else None)
        if app_taluk and user_jur.taluk:
            return app_taluk.lower() == user_jur.taluk.lower()
        return False

    if "VAO" in roles:
        if getattr(app, "jurisdiction_id", None) == user_jur.id:
            return True
        app_village = app.land_detail.village if getattr(app, "land_detail", None) else (app_jur.village if app_jur else None)
        if app_village and user_jur.village:
            return app_village.lower() == user_jur.village.lower()
        return False

    return False


def scope_applications_query(db: Session, query, user):
    from sqlalchemy import exists, or_
    from app.models.entities import Application, Jurisdiction, LandDetail, OfficerAssignment

    roles = set(user_role_codes(user))
    if "ADMIN" in roles:
        return query
    if not roles.intersection({"VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR"}):
        return query.filter(Application.citizen_id == user.id)

    # Non-admin officials never see unsubmitted citizen drafts belonging to others
    query = query.filter(or_(Application.status != "DRAFT", Application.citizen_id == user.id))

    user_jur = _user_jurisdiction_scope(db, user)
    if user_jur is None:
        return query

    assigned_exists = exists().where(
        (OfficerAssignment.application_id == Application.id)
        & (OfficerAssignment.officer_id == user.id)
        & (OfficerAssignment.is_active.is_(True))
    )

    if "SUB_COLLECTOR" in roles or "FOREST_OFFICER" in roles:
        matching_jurs = [
            j[0]
            for j in db.query(Jurisdiction.id)
            .filter(Jurisdiction.subdivision.ilike(user_jur.subdivision))
            .all()
        ]
        return query.filter(
            or_(
                assigned_exists,
                Application.jurisdiction_id.in_(matching_jurs),
                Application.jurisdiction_id.is_(None),
            )
        )

    if "TAHSILDAR" in roles:
        matching_jurs = [
            j[0]
            for j in db.query(Jurisdiction.id)
            .filter(Jurisdiction.taluk.ilike(user_jur.taluk))
            .all()
        ]
        land_match = exists().where(
            (LandDetail.application_id == Application.id)
            & (LandDetail.taluk.ilike(user_jur.taluk))
        )
        return query.filter(
            or_(
                assigned_exists,
                Application.jurisdiction_id.in_(matching_jurs),
                land_match,
            )
        )

    if "VAO" in roles:
        land_match = exists().where(
            (LandDetail.application_id == Application.id)
            & (LandDetail.village.ilike(user_jur.village))
        )
        return query.filter(
            or_(
                assigned_exists,
                Application.jurisdiction_id == user_jur.id,
                land_match,
            )
        )

    return query


