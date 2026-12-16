from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from ai.preprocessing.image_processor import extract_exif_metadata
from app.core.security import require_roles, scope_applications_query, user_can_access_application
from app.database.session import get_db
from app.models.entities import (
    Application,
    Inspection,
    InspectionPhoto,
    OfficerAssignment,
    User,
    WorkflowHistory,
)
from app.schemas.schemas import InspectionCreateRequest
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_and_push_notification, ws_manager
from app.services.storage_service import save_upload_file

router = APIRouter(prefix="/api/inspections", tags=["Field Inspections"])


def _serialize_inspection(ins: Inspection) -> dict:
    return {
        "id": ins.id,
        "application_id": ins.application_id,
        "application_code": ins.application.application_code if ins.application else None,
        "inspector_id": ins.inspector_id,
        "inspector_name": ins.inspector.full_name if ins.inspector else None,
        "client_submission_uuid": ins.client_submission_uuid,
        "gps_latitude": ins.gps_latitude,
        "gps_longitude": ins.gps_longitude,
        "gps_accuracy_meters": ins.gps_accuracy_meters,
        "species_verified": ins.species_verified,
        "health_observations": ins.health_observations,
        "land_observations": ins.land_observations,
        "remarks": ins.remarks,
        "recommendation": ins.recommendation,
        "gps_verification_note": ins.gps_verification_note,
        "captured_at": ins.captured_at.isoformat() if ins.captured_at else None,
        "synced_at": ins.synced_at.isoformat() if ins.synced_at else None,
        "photos": [
            {
                "id": p.id,
                "original_filename": p.original_filename,
                "exif_latitude": p.exif_latitude,
                "exif_longitude": p.exif_longitude,
                "metadata_limitations_note": p.metadata_limitations_note,
                "url": f"/api/files/inspection_photo/{p.id}",
            }
            for p in ins.photos
        ],
    }


@router.get("")
def list_inspections(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(
        require_roles("FOREST_OFFICER", "VAO", "TAHSILDAR", "SUB_COLLECTOR", "ADMIN")
    ),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Inspection)
        .join(Application, Inspection.application_id == Application.id)
        .options(
            joinedload(Inspection.application),
            joinedload(Inspection.inspector),
            joinedload(Inspection.photos),
        )
        .filter(Application.mode == mode)
    )
    q = scope_applications_query(db, q, current_user)
    rows = q.order_by(desc(Inspection.synced_at)).all()
    return [_serialize_inspection(r) for r in rows]


@router.get("/assigned")
def list_assigned_inspections(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(require_roles("FOREST_OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Application)
        .options(
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.applicant_detail),
        )
        .filter(Application.mode == mode, Application.current_stage == "FOREST_REVIEW", Application.status == "UNDER_REVIEW")
    )
    q = scope_applications_query(db, q, current_user)
    apps = q.order_by(desc(Application.submitted_at)).all()
    return [
        {
            "application_id": a.id,
            "application_code": a.application_code,
            "status": a.status,
            "latitude": a.latitude,
            "longitude": a.longitude,
            "village": a.land_detail.village if a.land_detail else None,
            "taluk": a.land_detail.taluk if a.land_detail else None,
            "survey_number": a.land_detail.survey_number if a.land_detail else None,
            "species": ", ".join(t.species for t in a.trees),
            "total_trees": sum(t.count for t in a.trees),
            "applicant_name": a.applicant_detail.applicant_name if a.applicant_detail else None,
        }
        for a in apps
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def submit_inspection(
    payload: InspectionCreateRequest,
    current_user: User = Depends(require_roles("FOREST_OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    # Prevent duplicate offline sync submissions
    if payload.client_submission_uuid:
        existing = (
            db.query(Inspection)
            .filter(Inspection.client_submission_uuid == payload.client_submission_uuid)
            .first()
        )
        if existing:
            return _serialize_inspection(existing)

    app_obj = db.query(Application).filter(Application.id == payload.application_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    if not user_can_access_application(db, app_obj, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to inspect applications outside your jurisdiction.")
    if not user_can_access_application(db, app_obj, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to submit field inspection for this jurisdiction.")

    captured_at = payload.captured_at or datetime.now(timezone.utc)
    ins = Inspection(
        application_id=app_obj.id,
        inspector_id=current_user.id,
        client_submission_uuid=payload.client_submission_uuid,
        gps_latitude=payload.gps_latitude,
        gps_longitude=payload.gps_longitude,
        gps_accuracy_meters=payload.gps_accuracy_meters,
        location=f"SRID=4326;POINT({payload.gps_longitude} {payload.gps_latitude})",
        species_verified=payload.species_verified.strip(),
        health_observations=payload.health_observations.strip(),
        land_observations=payload.land_observations.strip(),
        remarks=payload.remarks.strip(),
        recommendation=payload.recommendation,
        captured_at=captured_at,
        synced_at=datetime.now(timezone.utc),
    )
    db.add(ins)
    db.flush()

    db.add(
        WorkflowHistory(
            application_id=app_obj.id,
            stage="FOREST_REVIEW",
            action="FIELD_INSPECTION_SUBMITTED",
            actor_id=current_user.id,
            actor_role="FOREST_OFFICER",
            remarks=f"Recommendation: {payload.recommendation}. {payload.remarks.strip()}",
        )
    )
    record_audit_log(
        db,
        action="INSPECTION_SUBMITTED",
        entity_type="Inspection",
        entity_id=str(ins.id),
        user_id=current_user.id,
        user_role="FOREST_OFFICER",
        details={"application_code": app_obj.application_code, "recommendation": payload.recommendation},
    )
    await create_and_push_notification(
        db,
        user_id=app_obj.citizen_id,
        application_id=app_obj.id,
        notification_type="INSPECTION_COMPLETED",
        title=f"Field Inspection Completed ({app_obj.application_code})",
        message=f"Field Officer submitted inspection report (Recommendation: {payload.recommendation}).",
    )
    db.commit()
    db.refresh(ins)
    await ws_manager.broadcast_domain_event(
        entity="inspection",
        action="SUBMITTED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return _serialize_inspection(ins)


@router.post("/{inspection_id}/photos")
async def upload_inspection_photo(
    inspection_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("FOREST_OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    ins = db.query(Inspection).options(joinedload(Inspection.application)).filter(Inspection.id == inspection_id).first()
    if not ins:
        raise HTTPException(status_code=404, detail="Inspection not found.")
    if ins.application and not user_can_access_application(db, ins.application, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to upload photos for this inspection.")
    saved = await save_upload_file(file, f"inspection_{inspection_id}")
    exif = extract_exif_metadata(saved["absolute_path"])
    photo = InspectionPhoto(
        inspection_id=inspection_id,
        file_path=saved["relative_path"],
        storage_provider=saved["storage_provider"],
        storage_bucket=saved["storage_bucket"],
        original_filename=saved["original_filename"],
        exif_latitude=exif.get("exif_latitude"),
        exif_longitude=exif.get("exif_longitude"),
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return {
        "id": photo.id,
        "original_filename": photo.original_filename,
        "exif_latitude": photo.exif_latitude,
        "exif_longitude": photo.exif_longitude,
        "metadata_limitations_note": photo.metadata_limitations_note,
        "url": f"/api/files/inspection_photo/{photo.id}",
    }
