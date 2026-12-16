import sys
from pathlib import Path
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy.exc import SQLAlchemyError

from ai.inference.classifier import load_species_model
from app.api import (
    admin_reports,
    ai_routes,
    applications,
    auth,
    gis,
    inspections,
    integrations,
    monitoring,
    notifications_push,
    satellite_routes,
)
from app.core.config import get_settings
from app.core.security import decode_token
from app.database.session import ensure_postgis_extension
from app.services.notification_service import initialize_firebase_admin, ws_manager

logger = logging.getLogger(__name__)
settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_postgis_extension()
    load_species_model(settings.AI_MODEL_PATH, settings.AI_LABELS_PATH)
    if settings.FCM_SERVICE_ACCOUNT_FILE.strip() or settings.FCM_SERVICE_ACCOUNT_JSON.strip():
        initialize_firebase_admin()
    yield


app = FastAPI(
    title="TREE GUARD API",
    description="AI-Powered Digital Tree-Cutting Permission & Monitoring Platform — Office of the Sub-Collector, Padmanabhapuram (KKH-42)",
    version=settings.APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX.strip() or None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    expose_headers=["Content-Disposition", "X-Storage-Provider"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    cleaned_errors = []
    for err in exc.errors():
        item = {
            "type": err.get("type"),
            "loc": list(err.get("loc") or ()),
            "msg": str(err.get("msg", "Invalid input.")),
        }
        if item["msg"].startswith("Value error, "):
            item["msg"] = item["msg"][len("Value error, "):]
        cleaned_errors.append(item)
    return JSONResponse(status_code=422, content=jsonable_encoder({"detail": cleaned_errors}))


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
    logger.exception("Unhandled SQLAlchemy error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database service error. Verify PostgreSQL + PostGIS connectivity and schema migrations."
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Unexpected server error while processing your request."},
    )

app.include_router(auth.router)
app.include_router(applications.router)
app.include_router(inspections.router)
app.include_router(ai_routes.router)
app.include_router(gis.router)
app.include_router(monitoring.router)
app.include_router(satellite_routes.router)
app.include_router(notifications_push.router)
app.include_router(integrations.router)
app.include_router(admin_reports.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "TREE GUARD FastAPI Backend",
        "version": settings.APP_VERSION,
        "docs_url": "/api/docs",
    }


@app.websocket("/ws/notifications")
async def notifications_websocket(
    websocket: WebSocket,
    token: str = Query(...),
):
    try:
        payload = decode_token(token, expected_type="access")
        user_id = int(payload["sub"])
        roles = [str(r) for r in (payload.get("roles") or [])]
    except Exception:
        await websocket.close(code=4001)
        return

    await ws_manager.connect(user_id, websocket, roles=roles)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
