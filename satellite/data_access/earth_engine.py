import json
from pathlib import Path
import tempfile
from threading import Lock
from typing import Any, Optional
import zipfile
import ee
import httpx

from satellite.change_detection.detector import detect_potential_vegetation_change
from satellite.ndvi.calculator import compute_ndvi_from_bands

_GEE_LOCK = Lock()
_GEE_INITIALIZED = False
_GEE_CONFIG_SIGNATURE = ""


def _load_service_account_info(service_account_json: str) -> dict[str, Any]:
    raw = (service_account_json or "").strip()
    if not raw:
        raise ValueError("GEE_SERVICE_ACCOUNT_JSON is not configured.")
    if raw.startswith("{"):
        info = json.loads(raw)
    else:
        p = Path(raw)
        if not p.exists() or not p.is_file():
            raise FileNotFoundError("Configured GEE_SERVICE_ACCOUNT_JSON file does not exist.")
        info = json.loads(p.read_text(encoding="utf-8"))
    if "client_email" not in info or "private_key" not in info:
        raise ValueError("Invalid GEE service account JSON: missing client_email or private_key.")
    return info


def initialize_earth_engine(project_id: str = "", service_account_json: str = "") -> dict[str, Any]:
    """
    Authenticates and initializes Google Earth Engine safely.
    Never logs or returns private keys.
    """
    global _GEE_INITIALIZED, _GEE_CONFIG_SIGNATURE
    clean_project = (project_id or "").strip()
    clean_sa = (service_account_json or "").strip()

    if not clean_sa and not clean_project:
        return {
            "status": "NOT CONFIGURED",
            "configured": False,
            "message": "Set GEE_PROJECT_ID and GEE_SERVICE_ACCOUNT_JSON in backend/.env to enable Google Earth Engine Sentinel-2 retrieval.",
        }

    signature = f"{clean_project}:{hash(clean_sa)}"
    with _GEE_LOCK:
        try:
            if not _GEE_INITIALIZED or _GEE_CONFIG_SIGNATURE != signature:
                if clean_sa:
                    info = _load_service_account_info(clean_sa)
                    credentials = ee.ServiceAccountCredentials(
                        email=info["client_email"],
                        key_data=json.dumps(info),
                    )
                    if clean_project:
                        ee.Initialize(credentials=credentials, project=clean_project)
                    else:
                        ee.Initialize(credentials=credentials)
                else:
                    ee.Initialize(project=clean_project)
                _GEE_INITIALIZED = True
                _GEE_CONFIG_SIGNATURE = signature
            # Lightweight API probe to confirm Earth Engine authorization & project access
            ee.Number(1).getInfo()
            return {
                "status": "CONNECTED",
                "configured": True,
                "message": "Google Earth Engine initialized and authorized.",
            }
        except Exception as exc:
            _GEE_INITIALIZED = False
            msg = str(exc)
            lowered = msg.lower()
            if "permission" in lowered or "not registered" in lowered or "unauthorized" in lowered or "403" in lowered:
                st = "PERMISSION REQUIRED"
            elif isinstance(exc, FileNotFoundError) or "not configured" in lowered:
                st = "NOT CONFIGURED"
            else:
                st = "CONNECTION FAILED"
            return {
                "status": st,
                "configured": bool(clean_sa or clean_project),
                "message": f"{type(exc).__name__}: {msg[:240]}",
            }


def _mask_s2_sr_clouds(image: ee.Image) -> ee.Image:
    scl = image.select("SCL")
    # Exclude cloud shadow (3), cloud medium prob (8), cloud high prob (9), thin cirrus (10)
    clear_mask = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10))
    return image.updateMask(clear_mask).select(["B4", "B8", "SCL"])


def _download_band_geotiff(image: ee.Image, band: str, region: ee.Geometry, dest_path: Path, scale: int = 20) -> None:
    url = image.select([band]).getDownloadURL(
        {
            "scale": scale,
            "crs": "EPSG:4326",
            "region": region,
            "format": "GEO_TIFF",
        }
    )
    resp = httpx.get(url, timeout=60.0)
    resp.raise_for_status()
    content_type = resp.headers.get("content-type", "").lower()
    if "zip" in content_type or resp.content[:2] == b"PK":
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=True) as tmpz:
            tmpz.write(resp.content)
            tmpz.flush()
            with zipfile.ZipFile(tmpz.name, "r") as zf:
                tifs = [n for n in zf.namelist() if n.lower().endswith((".tif", ".tiff"))]
                if not tifs:
                    raise RuntimeError("Downloaded Earth Engine archive did not contain a GeoTIFF band.")
                dest_path.write_bytes(zf.read(tifs[0]))
    else:
        dest_path.write_bytes(resp.content)


def fetch_sentinel2_ndvi_change_gee(
    geojson_polygon: dict[str, Any],
    before_start: str,
    before_end: str,
    after_start: str,
    after_end: str,
    output_dir: Path,
    project_id: str = "",
    service_account_json: str = "",
    drop_threshold: float = -0.20,
    max_cloud_pct: float = 35.0,
) -> dict[str, Any]:
    """
    Queries COPERNICUS/S2_SR_HARMONIZED via Google Earth Engine, applies SCL cloud masking,
    downloads GeoTIFF B4/B8/SCL bands, and computes NDVI + potential vegetation change
    through the verified Rasterio/NumPy pipeline.
    """
    auth_check = initialize_earth_engine(project_id=project_id, service_account_json=service_account_json)
    if auth_check["status"] != "CONNECTED":
        raise RuntimeError(f"GEE_UNAVAILABLE ({auth_check['status']}): {auth_check['message']}")

    coords = geojson_polygon.get("coordinates", [])
    if not coords:
        raise ValueError("Monitoring area GeoJSON polygon coordinates are missing.")
    region = ee.Geometry.Polygon(coords)

    collection = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(region)
        .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", max_cloud_pct))
    )

    before_col = collection.filterDate(before_start, before_end)
    after_col = collection.filterDate(after_start, after_end)

    before_count = int(before_col.size().getInfo())
    after_count = int(after_col.size().getInfo())
    if before_count == 0 or after_count == 0:
        raise ValueError(
            f"Insufficient cloud-free Sentinel-2 scenes (before={before_count}, after={after_count}). "
            "Expand observation date window or increase cloud threshold."
        )

    before_cloud = float(before_col.aggregate_mean("CLOUDY_PIXEL_PERCENTAGE").getInfo() or 0.0)
    after_cloud = float(after_col.aggregate_mean("CLOUDY_PIXEL_PERCENTAGE").getInfo() or 0.0)

    before_comp = before_col.map(_mask_s2_sr_clouds).median().clip(region)
    after_comp = after_col.map(_mask_s2_sr_clouds).median().clip(region)

    output_dir.mkdir(parents=True, exist_ok=True)
    b_red = output_dir / "gee_before_B4.tif"
    b_nir = output_dir / "gee_before_B8.tif"
    a_red = output_dir / "gee_after_B4.tif"
    a_nir = output_dir / "gee_after_B8.tif"

    _download_band_geotiff(before_comp, "B4", region, b_red)
    _download_band_geotiff(before_comp, "B8", region, b_nir)
    _download_band_geotiff(after_comp, "B4", region, a_red)
    _download_band_geotiff(after_comp, "B8", region, a_nir)

    ndvi_before = compute_ndvi_from_bands(b_red, b_nir)
    ndvi_after = compute_ndvi_from_bands(a_red, a_nir)
    delta_report = detect_potential_vegetation_change(
        ndvi_before["ndvi_array"],
        ndvi_after["ndvi_array"],
        ndvi_before["transform"],
        drop_threshold=drop_threshold,
        pixel_area_m2=400.0,  # 20m GEE export scale = 400 m2/pixel
    )

    return {
        "provider": "Google Earth Engine (COPERNICUS/S2_SR_HARMONIZED)",
        "before_scene_count": before_count,
        "after_scene_count": after_count,
        "before_cloud_cover_pct": round(before_cloud, 2),
        "after_cloud_cover_pct": round(after_cloud, 2),
        "ndvi_before": ndvi_before,
        "ndvi_after": ndvi_after,
        "delta_report": delta_report,
        "band_paths": {
            "before_red": b_red,
            "before_nir": b_nir,
            "after_red": a_red,
            "after_nir": a_nir,
        },
    }
