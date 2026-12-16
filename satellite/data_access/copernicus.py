from typing import Any
import httpx

from satellite.data_access.earth_engine import initialize_earth_engine


def test_copernicus_cdse_connection(client_id: str, client_secret: str) -> dict[str, Any]:
    cid = (client_id or "").strip()
    csec = (client_secret or "").strip()
    if not cid or not csec:
        return {
            "status": "NOT CONFIGURED",
            "configured": False,
            "message": "Set CDSE_CLIENT_ID and CDSE_CLIENT_SECRET from dataspace.copernicus.eu in backend/.env.",
        }
    try:
        fetch_copernicus_token(cid, csec)
        return {
            "status": "CONNECTED",
            "configured": True,
            "message": "Copernicus Data Space Ecosystem OAuth token verified.",
        }
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        st = "PERMISSION REQUIRED" if code in (401, 403) else "CONNECTION FAILED"
        return {
            "status": st,
            "configured": True,
            "message": f"CDSE token endpoint returned HTTP {code}.",
        }
    except Exception as exc:
        return {
            "status": "CONNECTION FAILED",
            "configured": True,
            "message": f"{type(exc).__name__}: {str(exc)[:200]}",
        }


def check_satellite_provider_status(
    cdse_client_id: str,
    cdse_client_secret: str,
    gee_service_account_json: str,
    gee_project_id: str = "",
    verify_live: bool = False,
) -> dict[str, Any]:
    cdse_configured = bool((cdse_client_id or "").strip() and (cdse_client_secret or "").strip())
    gee_configured = bool((gee_service_account_json or "").strip() or (gee_project_id or "").strip())

    gee_status = "NOT CONFIGURED"
    cdse_status = "NOT CONFIGURED"
    if verify_live:
        gee_res = initialize_earth_engine(project_id=gee_project_id, service_account_json=gee_service_account_json)
        gee_status = gee_res["status"]
        cdse_res = test_copernicus_cdse_connection(cdse_client_id, cdse_client_secret)
        cdse_status = cdse_res["status"]
    else:
        if gee_configured:
            gee_status = "CONFIGURED_NOT_TESTED"
        if cdse_configured:
            cdse_status = "CONFIGURED_NOT_TESTED"

    return {
        "copernicus_cdse_configured": cdse_configured,
        "copernicus_cdse_status": cdse_status,
        "google_earth_engine_configured": gee_configured,
        "google_earth_engine_project_configured": bool((gee_project_id or "").strip()),
        "google_earth_engine_status": gee_status,
        "live_raster_upload_supported": True,
        "status": "CONFIGURED" if (cdse_configured or gee_configured) else "CREDENTIALS_REQUIRED_FOR_CLOUD_FETCH",
        "setup_instructions": (
            "1. Google Earth Engine (preferred): Create a Google Cloud Project with Earth Engine API enabled, "
            "register at code.earthengine.google.com, create a Service Account JSON key, and set "
            "GEE_PROJECT_ID & GEE_SERVICE_ACCOUNT_JSON in backend/.env. "
            "2. Copernicus CDSE: Create an OAuth client at dataspace.copernicus.eu and set CDSE_CLIENT_ID & CDSE_CLIENT_SECRET. "
            "3. Offline/Manual: Upload Sentinel-2 Band 04 (Red) & Band 08 (NIR) GeoTIFF files directly below."
        ),
    }


def fetch_copernicus_token(client_id: str, client_secret: str) -> str:
    if not client_id or not client_secret:
        raise ValueError("Copernicus CDSE credentials are not configured.")
    token_url = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    resp = httpx.post(
        token_url,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]
