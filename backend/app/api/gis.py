from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.core.security import get_optional_user, require_roles
from app.database.session import get_db
from app.models.entities import (
    Application,
    GisLayer,
    Jurisdiction,
    LandDetail,
    PlantationRecord,
    SatelliteAlert,
    User,
)
from app.schemas.schemas import GisLayerToggleRequest, GisLayerUploadRequest
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/gis", tags=["GIS Mapping"])


def _has_official_cadastral_layer(db: Session) -> bool:
    return (
        db.query(GisLayer.id)
        .filter(
            GisLayer.is_active.is_(True),
            GisLayer.is_sample.is_(False),
            GisLayer.layer_type == "SURVEY_BOUNDARY",
        )
        .first()
        is not None
    )


@router.get("/jurisdictions")
def list_jurisdictions(db: Session = Depends(get_db)):
    rows = db.query(Jurisdiction).order_by(Jurisdiction.taluk, Jurisdiction.village).all()
    return [
        {
            "id": j.id,
            "district": j.district,
            "taluk": j.taluk,
            "village": j.village,
            "subdivision": j.subdivision,
            "is_sample_boundary": j.is_sample_boundary,
        }
        for j in rows
    ]


@router.get("/features")
def get_gis_features(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    status: Optional[str] = Query(default=None),
    taluk: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    app_q = (
        db.query(Application)
        .options(
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.applicant_detail),
            joinedload(Application.inspections),
        )
        .filter(Application.mode == mode, Application.status != "DRAFT")
    )
    if status:
        app_q = app_q.filter(Application.status == status)
    if taluk:
        app_q = app_q.join(LandDetail).filter(LandDetail.taluk.ilike(taluk.strip()))

    features: list[dict] = []
    for a in app_q.all():
        species = ", ".join(sorted({t.species for t in a.trees})) or "Unspecified"
        total_trees = sum(t.count for t in a.trees)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [a.longitude, a.latitude]},
                "properties": {
                    "marker_kind": "APPLICATION",
                    "id": a.id,
                    "application_code": a.application_code,
                    "mode": a.mode,
                    "tree_species": species,
                    "tree_count": total_trees,
                    "survey_number": a.land_detail.survey_number if a.land_detail else None,
                    "taluk": a.land_detail.taluk if a.land_detail else None,
                    "applicant_type": a.applicant_detail.applicant_type if a.applicant_detail else "Citizen",
                    "location_label": f"{a.land_detail.village}, {a.land_detail.taluk}" if a.land_detail else "Kanniyakumari",
                    "application_status": a.status,
                    "current_stage": a.current_stage,
                    "inspection_status": "INSPECTED" if a.inspections else "PENDING_INSPECTION",
                },
            }
        )

    plant_q = (
        db.query(PlantationRecord)
        .options(joinedload(PlantationRecord.application).joinedload(Application.land_detail))
        .filter(PlantationRecord.mode == mode, PlantationRecord.gps_latitude.isnot(None))
    )
    for p in plant_q.all():
        if taluk and p.application and p.application.land_detail:
            if p.application.land_detail.taluk.lower() != taluk.strip().lower():
                continue
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [p.gps_longitude, p.gps_latitude]},
                "properties": {
                    "marker_kind": "PLANTATION",
                    "id": p.id,
                    "application_code": p.application.application_code if p.application else None,
                    "mode": p.mode,
                    "tree_species": p.species_planted or "Native Saplings",
                    "tree_count": p.planted_count,
                    "required_saplings": p.required_saplings,
                    "taluk": p.application.land_detail.taluk if (p.application and p.application.land_detail) else None,
                    "application_status": p.compliance_status,
                },
            }
        )

    alert_q = db.query(SatelliteAlert).options(joinedload(SatelliteAlert.area)).filter(SatelliteAlert.mode == mode)
    for al in alert_q.all():
        if taluk and al.area and al.area.taluk.lower() != taluk.strip().lower():
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [al.longitude, al.latitude]},
                "properties": {
                    "marker_kind": "SATELLITE_ALERT",
                    "id": al.id,
                    "title": al.title,
                    "severity": al.severity,
                    "taluk": al.area.taluk if al.area else None,
                    "mode": al.mode,
                    "application_status": al.alert_status,
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "mode": mode,
        "official_cadastral_configured": _has_official_cadastral_layer(db),
        "features": features,
    }


@router.get("/layers")
def list_gis_layers(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    q = db.query(GisLayer)
    if not include_inactive:
        q = q.filter(GisLayer.is_active.is_(True))
    layers = q.order_by(GisLayer.id.desc()).all()
    return [
        {
            "id": l.id,
            "layer_name": l.layer_name,
            "layer_type": l.layer_type,
            "source_label": l.source_label,
            "is_sample": l.is_sample,
            "is_active": l.is_active,
            "geojson_data": l.geojson_data,
        }
        for l in layers
    ]


@router.post("/layers")
def upload_gis_layer(
    payload: GisLayerUploadRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    if payload.geojson_data.get("type") not in ("FeatureCollection", "Feature"):
        raise HTTPException(status_code=400, detail="GeoJSON must be a FeatureCollection or Feature.")
    layer = GisLayer(
        layer_name=payload.layer_name.strip(),
        layer_type=payload.layer_type,
        source_label=payload.source_label.strip(),
        is_sample=payload.is_sample,
        geojson_data=payload.geojson_data,
        uploaded_by=current_user.id,
        is_active=True,
    )
    db.add(layer)
    record_audit_log(
        db,
        action="GIS_LAYER_IMPORTED",
        entity_type="GisLayer",
        entity_id=payload.layer_name,
        user_id=current_user.id,
        user_role="ADMIN",
        details={"is_sample": payload.is_sample, "layer_type": payload.layer_type},
    )
    db.commit()
    db.refresh(layer)
    return {"id": layer.id, "layer_name": layer.layer_name, "is_sample": layer.is_sample, "is_active": layer.is_active}


@router.patch("/layers/{layer_id}/toggle")
def toggle_gis_layer(
    layer_id: int,
    payload: Optional[GisLayerToggleRequest] = None,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    layer = db.query(GisLayer).filter(GisLayer.id == layer_id).first()
    if not layer:
        raise HTTPException(status_code=404, detail="GIS layer not found.")
    layer.is_active = payload.is_active if payload is not None else (not layer.is_active)
    record_audit_log(
        db,
        action="GIS_LAYER_TOGGLED",
        entity_type="GisLayer",
        entity_id=str(layer.id),
        user_id=current_user.id,
        user_role="ADMIN",
        details={"is_active": layer.is_active},
    )
    db.commit()
    return {"id": layer.id, "is_active": layer.is_active}


@router.delete("/layers/{layer_id}")
def delete_gis_layer(
    layer_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    layer = db.query(GisLayer).filter(GisLayer.id == layer_id).first()
    if not layer:
        raise HTTPException(status_code=404, detail="GIS layer not found.")
    db.delete(layer)
    record_audit_log(
        db,
        action="GIS_LAYER_DELETED",
        entity_type="GisLayer",
        entity_id=str(layer_id),
        user_id=current_user.id,
        user_role="ADMIN",
        details={"layer_name": layer.layer_name},
    )
    db.commit()
    return {"deleted": True, "id": layer_id}

