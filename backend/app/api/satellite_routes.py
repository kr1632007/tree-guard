from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.security import require_roles
from app.database.session import get_db
from app.models.entities import (
    ChangeDetectionResult,
    Role,
    SatelliteAlert,
    SatelliteImage,
    SatelliteMonitoringArea,
    User,
    UserRole,
)
from app.schemas.schemas import GEEFetchRequest, SatelliteAlertVerifyRequest, SatelliteAreaCreateRequest
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_and_push_notification, ws_manager
from app.services.storage_service import save_upload_file
from satellite.change_detection.detector import detect_potential_vegetation_change
from satellite.data_access.copernicus import check_satellite_provider_status
from satellite.data_access.earth_engine import fetch_sentinel2_ndvi_change_gee
from satellite.ndvi.calculator import compute_ndvi_from_bands

router = APIRouter(prefix="/api/satellite", tags=["Sentinel-2 Satellite Monitoring"])


async def _notify_forest_officers_of_alert(
    db: Session,
    alert: SatelliteAlert,
    area: SatelliteMonitoringArea,
    ndvi_delta_mean: float,
    area_ha: float,
) -> None:
    forest_role = db.query(Role).filter(Role.code == "FOREST_OFFICER").first()
    if not forest_role:
        return
    officers = (
        db.query(User)
        .join(UserRole, UserRole.user_id == User.id)
        .filter(UserRole.role_id == forest_role.id, User.is_active.is_(True))
        .all()
    )
    for officer in officers:
        await create_and_push_notification(
            db,
            user_id=officer.id,
            notification_type="SATELLITE_CHANGE_ALERT",
            title=f"Potential Vegetation Change — {area.name}",
            message=(
                f"Sentinel-2 analysis detected potential vegetation change ({area_ha} ha, "
                f"mean NDVI delta {ndvi_delta_mean}). Ground verification is required."
            ),
        )


@router.get("/status")
def get_satellite_status(
    verify_live: bool = Query(default=False),
    current_user: User = Depends(
        require_roles("FOREST_OFFICER", "SUB_COLLECTOR", "ADMIN")
    ),
):
    settings = get_settings()
    return check_satellite_provider_status(
        cdse_client_id=settings.CDSE_CLIENT_ID,
        cdse_client_secret=settings.CDSE_CLIENT_SECRET,
        gee_service_account_json=settings.GEE_SERVICE_ACCOUNT_JSON,
        gee_project_id=settings.GEE_PROJECT_ID,
        verify_live=verify_live,
    )


@router.get("/areas")
def list_monitoring_areas(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(
        require_roles("FOREST_OFFICER", "SUB_COLLECTOR", "TAHSILDAR", "ADMIN")
    ),
    db: Session = Depends(get_db),
):
    areas = (
        db.query(SatelliteMonitoringArea)
        .filter(SatelliteMonitoringArea.mode == mode, SatelliteMonitoringArea.is_active.is_(True))
        .all()
    )
    return [
        {
            "id": a.id,
            "name": a.name,
            "taluk": a.taluk,
            "mode": a.mode,
            "geojson_polygon": a.geojson_polygon,
        }
        for a in areas
    ]


@router.post("/areas", status_code=status.HTTP_201_CREATED)
def create_monitoring_area(
    payload: SatelliteAreaCreateRequest,
    current_user: User = Depends(require_roles("ADMIN", "FOREST_OFFICER")),
    db: Session = Depends(get_db),
):
    coords = payload.coordinates
    if coords[0] != coords[-1]:
        coords = coords + [coords[0]]
    ring = ", ".join(f"{pt[0]} {pt[1]}" for pt in coords)
    area = SatelliteMonitoringArea(
        name=payload.name.strip(),
        taluk=payload.taluk.strip(),
        mode=payload.mode,
        geojson_polygon={"type": "Polygon", "coordinates": [coords]},
        boundary=f"SRID=4326;POLYGON(({ring}))",
        is_active=True,
    )
    db.add(area)
    db.flush()
    record_audit_log(
        db,
        action="SATELLITE_AREA_CREATED",
        entity_type="SatelliteMonitoringArea",
        entity_id=str(area.id),
        user_id=current_user.id,
        details={"name": area.name, "taluk": area.taluk, "mode": area.mode},
    )
    db.commit()
    db.refresh(area)
    return {"id": area.id, "name": area.name, "taluk": area.taluk, "mode": area.mode}


@router.get("/alerts")
def list_satellite_alerts(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(
        require_roles("FOREST_OFFICER", "SUB_COLLECTOR", "TAHSILDAR", "ADMIN")
    ),
    db: Session = Depends(get_db),
):
    alerts = (
        db.query(SatelliteAlert)
        .options(
            joinedload(SatelliteAlert.area),
            joinedload(SatelliteAlert.change_result).joinedload(ChangeDetectionResult.before_image),
            joinedload(SatelliteAlert.change_result).joinedload(ChangeDetectionResult.after_image),
        )
        .filter(SatelliteAlert.mode == mode)
        .order_by(desc(SatelliteAlert.created_at))
        .all()
    )
    return [
        {
            "id": al.id,
            "mode": al.mode,
            "title": al.title,
            "severity": al.severity,
            "latitude": al.latitude,
            "longitude": al.longitude,
            "alert_status": al.alert_status,
            "area_name": al.area.name if al.area else None,
            "taluk": al.area.taluk if al.area else None,
            "verification_notes": al.verification_notes,
            "verified_at": al.verified_at.isoformat() if al.verified_at else None,
            "created_at": al.created_at.isoformat() if al.created_at else None,
            "change_result": {
                "classification_label": al.change_result.classification_label,
                "ndvi_delta_mean": al.change_result.ndvi_delta_mean,
                "potential_change_area_ha": al.change_result.potential_change_area_ha,
                "affected_geojson": al.change_result.affected_geojson,
                "caveat_notice": al.change_result.caveat_notice,
                "before_date": al.change_result.before_image.acquisition_date.isoformat()
                if al.change_result.before_image
                else None,
                "before_ndvi_mean": al.change_result.before_image.ndvi_mean
                if al.change_result.before_image
                else None,
                "before_is_real": al.change_result.before_image.is_real_data
                if al.change_result.before_image
                else False,
                "after_date": al.change_result.after_image.acquisition_date.isoformat()
                if al.change_result.after_image
                else None,
                "after_ndvi_mean": al.change_result.after_image.ndvi_mean
                if al.change_result.after_image
                else None,
                "after_is_real": al.change_result.after_image.is_real_data
                if al.change_result.after_image
                else False,
            }
            if al.change_result
            else None,
        }
        for al in alerts
    ]


@router.post("/analyze-rasters")
async def analyze_uploaded_sentinel_rasters(
    area_id: int = Form(...),
    before_date: str = Form(...),
    after_date: str = Form(...),
    drop_threshold: float = Form(default=-0.20),
    before_red: UploadFile = File(...),
    before_nir: UploadFile = File(...),
    after_red: UploadFile = File(...),
    after_nir: UploadFile = File(...),
    before_scl: Optional[UploadFile] = File(default=None),
    after_scl: Optional[UploadFile] = File(default=None),
    current_user: User = Depends(require_roles("ADMIN", "FOREST_OFFICER")),
    db: Session = Depends(get_db),
):
    area = db.query(SatelliteMonitoringArea).filter(SatelliteMonitoringArea.id == area_id).first()
    if not area:
        raise HTTPException(status_code=404, detail="Monitoring area not found.")

    b_red = await save_upload_file(before_red, "sat_rasters")
    b_nir = await save_upload_file(before_nir, "sat_rasters")
    a_red = await save_upload_file(after_red, "sat_rasters")
    a_nir = await save_upload_file(after_nir, "sat_rasters")
    b_scl = await save_upload_file(before_scl, "sat_rasters") if before_scl else None
    a_scl = await save_upload_file(after_scl, "sat_rasters") if after_scl else None

    try:
        ndvi_b = compute_ndvi_from_bands(
            b_red["absolute_path"], b_nir["absolute_path"], b_scl["absolute_path"] if b_scl else None
        )
        ndvi_a = compute_ndvi_from_bands(
            a_red["absolute_path"], a_nir["absolute_path"], a_scl["absolute_path"] if a_scl else None
        )
        delta_report = detect_potential_vegetation_change(
            ndvi_b["ndvi_array"],
            ndvi_a["ndvi_array"],
            ndvi_b["transform"],
            drop_threshold=drop_threshold,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Raster NDVI processing error: {exc}") from exc

    img_b = SatelliteImage(
        area_id=area.id,
        mode=area.mode,
        provider="Sentinel-2 GeoTIFF (Uploaded Live Raster)",
        acquisition_date=datetime.fromisoformat(before_date),
        ndvi_mean=ndvi_b["ndvi_mean"],
        ndvi_min=ndvi_b["ndvi_min"],
        ndvi_max=ndvi_b["ndvi_max"],
        red_band_path=b_red["relative_path"],
        nir_band_path=b_nir["relative_path"],
        is_real_data=True,
    )
    img_a = SatelliteImage(
        area_id=area.id,
        mode=area.mode,
        provider="Sentinel-2 GeoTIFF (Uploaded Live Raster)",
        acquisition_date=datetime.fromisoformat(after_date),
        ndvi_mean=ndvi_a["ndvi_mean"],
        ndvi_min=ndvi_a["ndvi_min"],
        ndvi_max=ndvi_a["ndvi_max"],
        red_band_path=a_red["relative_path"],
        nir_band_path=a_nir["relative_path"],
        is_real_data=True,
    )
    db.add_all([img_b, img_a])
    db.flush()

    cdr = ChangeDetectionResult(
        area_id=area.id,
        before_image_id=img_b.id,
        after_image_id=img_a.id,
        mode=area.mode,
        ndvi_delta_mean=delta_report["ndvi_delta_mean"],
        potential_change_area_ha=delta_report["potential_change_area_ha"],
        affected_geojson=delta_report["affected_geojson"],
        classification_label="POTENTIAL VEGETATION CHANGE",
        caveat_notice=delta_report["caveat_notice"],
    )
    db.add(cdr)
    db.flush()

    coords = area.geojson_polygon.get("coordinates", [[]])[0]
    centroid_lng = sum(c[0] for c in coords) / max(len(coords), 1) if coords else 77.32
    centroid_lat = sum(c[1] for c in coords) / max(len(coords), 1) if coords else 8.25

    alert = None
    if delta_report["changed_pixel_count"] > 0:
        alert = SatelliteAlert(
            change_result_id=cdr.id,
            area_id=area.id,
            mode=area.mode,
            title=f"Potential Vegetation Change — {area.name}",
            severity="HIGH" if delta_report["potential_change_area_ha"] >= 1.0 else "MEDIUM",
            latitude=centroid_lat,
            longitude=centroid_lng,
            location=f"SRID=4326;POINT({centroid_lng} {centroid_lat})",
            alert_status="OPEN",
        )
        db.add(alert)
        db.flush()
        await _notify_forest_officers_of_alert(
            db, alert, area, cdr.ndvi_delta_mean, cdr.potential_change_area_ha
        )

    record_audit_log(
        db,
        action="SATELLITE_RASTER_CHANGE_ANALYZED",
        entity_type="ChangeDetectionResult",
        entity_id=str(cdr.id),
        user_id=current_user.id,
        details={"ndvi_delta_mean": cdr.ndvi_delta_mean, "area_ha": cdr.potential_change_area_ha},
    )
    db.commit()
    await ws_manager.broadcast_domain_event(entity="satellite", action="RASTER_ANALYZED", mode=area.mode)
    return {
        "change_detection_id": cdr.id,
        "classification_label": cdr.classification_label,
        "ndvi_before_mean": img_b.ndvi_mean,
        "ndvi_after_mean": img_a.ndvi_mean,
        "ndvi_delta_mean": cdr.ndvi_delta_mean,
        "potential_change_area_ha": cdr.potential_change_area_ha,
        "alert_created": alert.id if alert else None,
        "caveat_notice": cdr.caveat_notice,
    }


@router.post("/fetch-gee")
async def fetch_and_analyze_gee_sentinel2(
    payload: GEEFetchRequest,
    current_user: User = Depends(require_roles("ADMIN", "FOREST_OFFICER")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not (settings.GEE_SERVICE_ACCOUNT_JSON.strip() or settings.GEE_PROJECT_ID.strip()):
        raise HTTPException(
            status_code=424,
            detail=(
                "Google Earth Engine credentials are NOT CONFIGURED. Set GEE_PROJECT_ID and "
                "GEE_SERVICE_ACCOUNT_JSON in backend/.env, or use local Sentinel-2 GeoTIFF band upload."
            ),
        )

    area = db.query(SatelliteMonitoringArea).filter(SatelliteMonitoringArea.id == payload.area_id).first()
    if not area:
        raise HTTPException(status_code=404, detail="Monitoring area not found.")

    out_dir = (settings.upload_root / "gee_rasters" / f"area_{area.id}_{uuid.uuid4().hex[:8]}").resolve()
    try:
        res = fetch_sentinel2_ndvi_change_gee(
            geojson_polygon=area.geojson_polygon,
            before_start=payload.before_start,
            before_end=payload.before_end,
            after_start=payload.after_start,
            after_end=payload.after_end,
            output_dir=out_dir,
            project_id=settings.GEE_PROJECT_ID,
            service_account_json=settings.GEE_SERVICE_ACCOUNT_JSON,
            drop_threshold=payload.drop_threshold,
            max_cloud_pct=payload.max_cloud_pct,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=424, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GEE Sentinel-2 retrieval failed: {exc}") from exc

    ndvi_b = res["ndvi_before"]
    ndvi_a = res["ndvi_after"]
    delta_report = res["delta_report"]
    bands = res["band_paths"]

    img_b = SatelliteImage(
        area_id=area.id,
        mode=area.mode,
        provider=res["provider"],
        acquisition_date=datetime.fromisoformat(f"{payload.before_end[:10]}T00:00:00+00:00"),
        cloud_cover_pct=res["before_cloud_cover_pct"],
        ndvi_mean=ndvi_b["ndvi_mean"],
        ndvi_min=ndvi_b["ndvi_min"],
        ndvi_max=ndvi_b["ndvi_max"],
        red_band_path=str(bands["before_red"].relative_to(settings.upload_root)),
        nir_band_path=str(bands["before_nir"].relative_to(settings.upload_root)),
        is_real_data=True,
    )
    img_a = SatelliteImage(
        area_id=area.id,
        mode=area.mode,
        provider=res["provider"],
        acquisition_date=datetime.fromisoformat(f"{payload.after_end[:10]}T00:00:00+00:00"),
        cloud_cover_pct=res["after_cloud_cover_pct"],
        ndvi_mean=ndvi_a["ndvi_mean"],
        ndvi_min=ndvi_a["ndvi_min"],
        ndvi_max=ndvi_a["ndvi_max"],
        red_band_path=str(bands["after_red"].relative_to(settings.upload_root)),
        nir_band_path=str(bands["after_nir"].relative_to(settings.upload_root)),
        is_real_data=True,
    )
    db.add_all([img_b, img_a])
    db.flush()

    cdr = ChangeDetectionResult(
        area_id=area.id,
        before_image_id=img_b.id,
        after_image_id=img_a.id,
        mode=area.mode,
        ndvi_delta_mean=delta_report["ndvi_delta_mean"],
        potential_change_area_ha=delta_report["potential_change_area_ha"],
        affected_geojson=delta_report["affected_geojson"],
        classification_label="POTENTIAL VEGETATION CHANGE",
        caveat_notice=delta_report["caveat_notice"],
    )
    db.add(cdr)
    db.flush()

    coords = area.geojson_polygon.get("coordinates", [[]])[0]
    centroid_lng = sum(c[0] for c in coords) / max(len(coords), 1) if coords else 77.32
    centroid_lat = sum(c[1] for c in coords) / max(len(coords), 1) if coords else 8.25

    alert = None
    if delta_report["changed_pixel_count"] > 0:
        alert = SatelliteAlert(
            change_result_id=cdr.id,
            area_id=area.id,
            mode=area.mode,
            title=f"Potential Vegetation Change (Sentinel-2 GEE) — {area.name}",
            severity="HIGH" if delta_report["potential_change_area_ha"] >= 1.0 else "MEDIUM",
            latitude=centroid_lat,
            longitude=centroid_lng,
            location=f"SRID=4326;POINT({centroid_lng} {centroid_lat})",
            alert_status="OPEN",
        )
        db.add(alert)
        db.flush()
        await _notify_forest_officers_of_alert(
            db, alert, area, cdr.ndvi_delta_mean, cdr.potential_change_area_ha
        )

    record_audit_log(
        db,
        action="SATELLITE_GEE_CHANGE_ANALYZED",
        entity_type="ChangeDetectionResult",
        entity_id=str(cdr.id),
        user_id=current_user.id,
        details={
            "provider": res["provider"],
            "before_scenes": res["before_scene_count"],
            "after_scenes": res["after_scene_count"],
            "ndvi_delta_mean": cdr.ndvi_delta_mean,
            "area_ha": cdr.potential_change_area_ha,
        },
    )
    db.commit()
    await ws_manager.broadcast_domain_event(entity="satellite", action="GEE_ANALYZED", mode=area.mode)
    return {
        "change_detection_id": cdr.id,
        "provider": res["provider"],
        "before_scene_count": res["before_scene_count"],
        "after_scene_count": res["after_scene_count"],
        "classification_label": cdr.classification_label,
        "ndvi_before_mean": img_b.ndvi_mean,
        "ndvi_after_mean": img_a.ndvi_mean,
        "ndvi_delta_mean": cdr.ndvi_delta_mean,
        "potential_change_area_ha": cdr.potential_change_area_ha,
        "alert_created": alert.id if alert else None,
        "caveat_notice": cdr.caveat_notice,
    }


@router.post("/alerts/{alert_id}/verify")
async def verify_satellite_alert(
    alert_id: int,
    payload: SatelliteAlertVerifyRequest,
    current_user: User = Depends(require_roles("FOREST_OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    alert = db.query(SatelliteAlert).filter(SatelliteAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Satellite alert not found.")
    alert.alert_status = payload.alert_status
    alert.verification_notes = payload.verification_notes.strip()
    alert.verified_by = current_user.id
    alert.verified_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="SATELLITE_ALERT_VERIFIED",
        entity_type="SatelliteAlert",
        entity_id=str(alert_id),
        user_id=current_user.id,
        details={"status": payload.alert_status},
    )
    db.commit()
    await ws_manager.broadcast_domain_event(entity="satellite", action="ALERT_VERIFIED", mode=alert.mode)
    return {"id": alert.id, "alert_status": alert.alert_status}
