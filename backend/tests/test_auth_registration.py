import os
from pathlib import Path
import sys
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://treeguard:treeguard_test@127.0.0.1:5432/treeguard_test",
)
os.environ["DATABASE_URL"] = TEST_DB_URL

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.security import verify_password  # noqa: E402
from app.database.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import AuditLog, RefreshTokenSession, Role, User, UserRole  # noqa: E402


@pytest.fixture(scope="module")
def isolated_engine():
    engine = create_engine(TEST_DB_URL, pool_pre_ping=True, future=True)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def isolated_db(isolated_engine):
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=isolated_engine, future=True)
    db = TestingSessionLocal()
    try:
        # Clean auth/audit tables before each test case for strict test isolation
        db.query(AuditLog).delete()
        db.query(RefreshTokenSession).delete()
        db.query(UserRole).delete()
        db.query(User).delete()
        db.query(Role).delete()
        db.commit()
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(isolated_db):
    def _override_get_db():
        try:
            yield isolated_db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def test_citizen_registration_auto_creates_role_persists_user_and_allows_login(client: TestClient, isolated_db):
    # Ensure roles table starts completely empty (unseeded DB scenario)
    assert isolated_db.query(Role).count() == 0

    suffix = uuid.uuid4().hex[:6]
    email = f"Citizen.{suffix}@Example.COM"
    raw_mobile = f" 98421-{int(suffix, 16) % 100000:05d} "
    expected_mobile = raw_mobile.strip().replace("-", "")
    password = f"StrongPass@{suffix}"

    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "  Rajesh Kumar S.  ",
            "email": f"  {email}  ",
            "mobile": raw_mobile,
            "address": "  Padmanabhapuram, Kalkulam Taluk  ",
            "password": password,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["access_token"]
    assert body["token_type"] == "bearer"
    assert body["user"]["full_name"] == "Rajesh Kumar S."
    assert body["user"]["email"] == email.lower()
    assert body["user"]["mobile"] == expected_mobile
    assert body["user"]["address"] == "Padmanabhapuram, Kalkulam Taluk"
    assert body["user"]["roles"] == ["CITIZEN"]
    assert client.cookies.get("tg_refresh_token")

    # Verify persistent PostgreSQL row, bcrypt hash, CITIZEN role mapping, and audit log
    persisted = isolated_db.query(User).filter(User.email == email.lower()).first()
    assert persisted is not None
    assert persisted.password_hash != password
    assert persisted.password_hash.startswith("$2")
    assert verify_password(password, persisted.password_hash) is True
    assert [ur.role.code for ur in persisted.user_roles] == ["CITIZEN"]
    assert isolated_db.query(AuditLog).filter(
        AuditLog.action == "CITIZEN_REGISTERED",
        AuditLog.entity_id == str(persisted.id),
    ).first() is not None

    # Verify login works with email (case-insensitive)
    login_email = client.post(
        "/api/auth/login",
        json={"identifier": email.upper(), "password": password, "remember_me": True},
    )
    assert login_email.status_code == 200, login_email.text
    token = login_email.json()["access_token"]
    assert login_email.json()["user"]["id"] == persisted.id
    assert login_email.json()["user"]["roles"] == ["CITIZEN"]

    # Verify login works with formatted mobile number
    login_mobile = client.post(
        "/api/auth/login",
        json={"identifier": raw_mobile, "password": password, "remember_me": False},
    )
    assert login_mobile.status_code == 200, login_mobile.text
    assert login_mobile.json()["user"]["id"] == persisted.id

    # Verify authenticated /api/auth/me works with issued token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email.lower()

    # Verify wrong password is rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"identifier": email.lower(), "password": "WrongPassword123"},
    )
    assert bad_login.status_code == 401


def test_duplicate_email_returns_409_with_specific_message(client: TestClient, isolated_db):
    first = client.post(
        "/api/auth/register",
        json={
            "full_name": "First Applicant",
            "email": "duplicate.check@example.com",
            "mobile": "9842100011",
            "password": "ValidPassword@2026",
        },
    )
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/auth/register",
        json={
            "full_name": "Second Applicant",
            "email": "  DUPLICATE.CHECK@Example.COM ",
            "mobile": "9842100099",
            "password": "ValidPassword@2026",
        },
    )
    assert second.status_code == 409
    assert "email address is already registered" in second.json()["detail"].lower()
    assert isolated_db.query(User).count() == 1


def test_duplicate_mobile_returns_409_with_specific_message(client: TestClient, isolated_db):
    first = client.post(
        "/api/auth/register",
        json={
            "full_name": "First Mobile Owner",
            "email": "mobile1@example.com",
            "mobile": "9842100022",
            "password": "ValidPassword@2026",
        },
    )
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/auth/register",
        json={
            "full_name": "Second Mobile Owner",
            "email": "mobile2@example.com",
            "mobile": "98421-00022",
            "password": "ValidPassword@2026",
        },
    )
    assert second.status_code == 409
    assert "mobile number is already registered" in second.json()["detail"].lower()
    assert isolated_db.query(User).count() == 1


@pytest.mark.parametrize(
    "payload,expected_field",
    [
        (
            {
                "full_name": "   ",
                "email": "valid1@example.com",
                "mobile": "9842100033",
                "password": "ValidPassword@2026",
            },
            "full_name",
        ),
        (
            {
                "full_name": "Valid User",
                "email": "not-an-email",
                "mobile": "9842100033",
                "password": "ValidPassword@2026",
            },
            "email",
        ),
        (
            {
                "full_name": "Valid User",
                "email": "valid2@example.com",
                "mobile": "abc12345",
                "password": "ValidPassword@2026",
            },
            "mobile",
        ),
        (
            {
                "full_name": "Valid User",
                "email": "valid3@example.com",
                "mobile": "12345",
                "password": "ValidPassword@2026",
            },
            "mobile",
        ),
        (
            {
                "full_name": "Valid User",
                "email": "valid4@example.com",
                "mobile": "9842100034",
                "password": "short",
            },
            "password",
        ),
        (
            {
                "full_name": "Valid User",
                "email": "valid5@example.com",
                "mobile": "9842100035",
                "password": "        ",
            },
            "password",
        ),
        (
            {
                "full_name": "Valid User",
                "email": "valid6@example.com",
                "mobile": "9842100036",
                "password": "A" * 80,
            },
            "password",
        ),
    ],
)
def test_invalid_registration_inputs_return_422(client: TestClient, payload: dict, expected_field: str):
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 422, res.text
    detail = res.json().get("detail")
    assert isinstance(detail, list) and len(detail) > 0
    assert any(expected_field in (err.get("loc") or []) for err in detail)


def test_database_integrity_and_operational_errors_return_structured_json(client: TestClient, isolated_db, monkeypatch):
    rollback_calls = {"count": 0}
    orig_rollback = isolated_db.rollback

    def _tracked_rollback():
        rollback_calls["count"] += 1
        return orig_rollback()

    monkeypatch.setattr(isolated_db, "rollback", _tracked_rollback)

    # 1. Simulate IntegrityError race on commit
    def _raise_integrity():
        raise IntegrityError("INSERT INTO users ...", {}, Exception("duplicate key value violates unique constraint ix_users_email"))

    monkeypatch.setattr(isolated_db, "commit", _raise_integrity)
    r_conflict = client.post(
        "/api/auth/register",
        json={
            "full_name": "Race User",
            "email": "race@example.com",
            "mobile": "9842100044",
            "password": "ValidPassword@2026",
        },
    )
    assert r_conflict.status_code == 409
    assert "detail" in r_conflict.json()
    assert rollback_calls["count"] >= 1

    # 2. Simulate OperationalError (database outage) on commit -> clean 503 JSON, no plain-text 500
    def _raise_operational():
        raise OperationalError("SELECT 1", {}, Exception("connection to server at 127.0.0.1 failed"))

    monkeypatch.setattr(isolated_db, "commit", _raise_operational)
    r_db_down = client.post(
        "/api/auth/register",
        json={
            "full_name": "Outage User",
            "email": "outage@example.com",
            "mobile": "9842100045",
            "password": "ValidPassword@2026",
        },
    )
    assert r_db_down.status_code == 503
    assert "database" in r_db_down.json()["detail"].lower()
    assert rollback_calls["count"] >= 2


def test_cors_preflight_allows_frontend_origin_with_credentials(client: TestClient):
    res = client.options(
        "/api/auth/register",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type,Authorization",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert res.headers.get("access-control-allow-credentials") == "true"
