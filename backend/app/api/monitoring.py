from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.core.security import (
    get_current_user,
    require_roles,
    scope_applications_query,
    user_can_access_application,
    user_role_codes,
)
from app.database.session import get_db
from app.models.entities import (
    Application,
    PlantationRecord,
    RemovalEvidence,
    Sapling,
    SaplingUpdate,
    TreeRemoval,
    User,
    WorkflowHistory,
)
from app.schemas.schemas import PlantationRegisterRequest, RemovalRecordRequest, SaplingUpdateRequest
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_and_push_notification, ws_manager
from app.services.storage_service import save_upload_file

router = APIRouter(prefix="/api", tags=["Removal & Plantation Monitoring"])


@router.get("/removals")
def list_removals(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(TreeRemoval)
        .join(Application, TreeRemoval.application_id == Application.id)
        .options(
            joinedload(TreeRemoval.application).joinedload(Application.land_detail),
            joinedload(TreeRemoval.application).joinedload(Application.approval),
            joinedload(TreeRemoval.evidence),
        )
        .filter(Application.mode == mode)
    )
    q = scope_applications_query(db, q, current_user)

    rows = q.order_by(desc(TreeRemoval.created_at)).all()
    return [
        {
            "id": r.id,
            "application_id": r.application_id,
            "application_code": r.application.application_code if r.application else None,
            "taluk": r.application.land_detail.taluk if (r.application and r.application.land_detail) else None,
            "village": r.application.land_detail.village if (r.application and r.application.land_detail) else None,
            "approved_count": r.approved_count,
            "approved_species": r.approved_species,
            "approval_conditions": r.application.approval.conditions if (r.application and r.application.approval) else None,
            "actual_removed_count": r.actual_removed_count,
            "removal_date": r.removal_date.isoformat() if r.removal_date else None,
            "gps_latitude": r.gps_latitude,
            "gps_longitude": r.gps_longitude,
            "compliance_status": r.compliance_status,
            "mismatch_flagged": r.mismatch_flagged,
            "verified_at": r.verified_at.isoformat() if r.verified_at else None,
            "remarks": r.remarks,
            "evidence": [
                {
                    "id": e.id,
                    "phase": e.phase,
                    "original_filename": e.original_filename,
                    "url": f"/api/files/removal_evidence/{e.id}",
                }
                for e in r.evidence
            ],
        }
        for r in rows
    ]


@router.post("/removals/{application_id}/record")
async def record_tree_removal(
    application_id: int,
    payload: RemovalRecordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if not app_obj or app_obj.status != "APPROVED":
        raise HTTPException(
            status_code=400,
            detail="Tree removal cannot be recorded until application is validly APPROVED.",
        )

    roles = set(user_role_codes(current_user))
    is_authorized_officer = bool(roles.intersection({"FOREST_OFFICER", "ADMIN"})) and user_can_access_application(
        db, app_obj, current_user
    )
    if app_obj.citizen_id != current_user.id and not is_authorized_officer:
        raise HTTPException(status_code=403, detail="Not authorized to record removal for this application.")

    removal = db.query(TreeRemoval).filter(TreeRemoval.application_id == application_id).first()
    if not removal:
        raise HTTPException(status_code=404, detail="Removal monitoring record not found.")

    previous_status = removal.compliance_status
    mismatch = payload.actual_removed_count != removal.approved_count
    removal.actual_removed_count = payload.actual_removed_count
    removal.removal_date = payload.removal_date or datetime.now(timezone.utc)
    removal.gps_latitude = payload.gps_latitude
    removal.gps_longitude = payload.gps_longitude
    removal.location = f"SRID=4326;POINT({payload.gps_longitude} {payload.gps_latitude})"
    removal.mismatch_flagged = mismatch
    removal.remarks = payload.remarks

    if is_authorized_officer:
        removal.verified_by = current_user.id
        removal.verified_at = datetime.now(timezone.utc)
        removal.compliance_status = "MISMATCH_FLAGGED" if mismatch else "VERIFIED_COMPLIANT"
    else:
        removal.compliance_status = "EVIDENCE_SUBMITTED_PENDING_VERIFICATION"

    if not removal.evidence:
        removal.compliance_status = (
            "MISMATCH_AND_MISSING_EVIDENCE" if mismatch else "MISSING_PHOTO_EVIDENCE"
        )

    db.add(
        WorkflowHistory(
            application_id=app_obj.id,
            stage="REMOVAL_MONITORING",
            action="REMOVAL_RECORDED",
            actor_id=current_user.id,
            actor_role=list(roles)[0] if roles else "CITIZEN",
            remarks=f"Recorded {payload.actual_removed_count}/{removal.approved_count} removed. Status: {removal.compliance_status}",
        )
    )
    record_audit_log(
        db,
        action="TREE_REMOVAL_RECORDED",
        entity_type="TreeRemoval",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=list(roles)[0] if roles else "CITIZEN",
        details={
            "previous_status": previous_status,
            "new_status": removal.compliance_status,
            "actual_removed": payload.actual_removed_count,
            "approved": removal.approved_count,
            "mismatch": mismatch,
        },
    )
    db.commit()
    await ws_manager.broadcast_domain_event(
        entity="removal",
        action="RECORDED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return {"status": removal.compliance_status, "mismatch_flagged": mismatch}


@router.post("/removals/{application_id}/evidence")
async def upload_removal_evidence(
    application_id: int,
    phase: str = Form(..., pattern="^(BEFORE|AFTER)$"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")

    roles = set(user_role_codes(current_user))
    is_authorized_officer = bool(roles.intersection({"FOREST_OFFICER", "ADMIN"})) and user_can_access_application(
        db, app_obj, current_user
    )
    if app_obj.citizen_id != current_user.id and not is_authorized_officer:
        raise HTTPException(status_code=403, detail="Not authorized to upload removal evidence for this application.")

    removal = db.query(TreeRemoval).filter(TreeRemoval.application_id == application_id).first()
    if not removal:
        raise HTTPException(status_code=404, detail="Removal record not found (application must be approved first).")

    saved = await save_upload_file(file, f"removal_{removal.id}")
    ev = RemovalEvidence(
        removal_id=removal.id,
        phase=phase,
        file_path=saved["relative_path"],
        storage_provider=saved["storage_provider"],
        storage_bucket=saved["storage_bucket"],
        original_filename=saved["original_filename"],
        uploaded_by=current_user.id,
    )
    db.add(ev)
    if removal.compliance_status in ("MISSING_PHOTO_EVIDENCE", "MISMATCH_AND_MISSING_EVIDENCE"):
        removal.compliance_status = "MISMATCH_FLAGGED" if removal.mismatch_flagged else "EVIDENCE_SUBMITTED_PENDING_VERIFICATION"

    db.commit()
    db.refresh(ev)
    return {"id": ev.id, "phase": ev.phase, "url": f"/api/files/removal_evidence/{ev.id}"}


@router.post("/removals/{application_id}/verify")
async def verify_removal_compliance(
    application_id: int,
    compliant: bool = Form(...),
    remarks: str = Form(...),
    current_user: User = Depends(require_roles("FOREST_OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    if not user_can_access_application(db, app_obj, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to verify removals outside your jurisdiction.")

    removal = db.query(TreeRemoval).filter(TreeRemoval.application_id == application_id).first()
    if not removal:
        raise HTTPException(status_code=404, detail="Removal record not found.")

    previous_status = removal.compliance_status
    mismatch = (
        removal.actual_removed_count is not None
        and removal.actual_removed_count != removal.approved_count
    )
    removal.verified_by = current_user.id
    removal.verified_at = datetime.now(timezone.utc)
    removal.mismatch_flagged = mismatch
    removal.remarks = remarks.strip()
    removal.compliance_status = (
        "VERIFIED_COMPLIANT" if (compliant and not mismatch) else "NON_COMPLIANT_FLAGGED"
    )
    app_obj.current_stage = "PLANTATION_MONITORING"
    await create_and_push_notification(
        db,
        user_id=app_obj.citizen_id,
        application_id=app_obj.id,
        notification_type="REMOVAL_VERIFIED",
        title=f"Removal Verification Updated ({app_obj.application_code})",
        message=f"Compliance status: {removal.compliance_status}. {remarks.strip()}",
    )
    roles = user_role_codes(current_user)
    record_audit_log(
        db,
        action="TREE_REMOVAL_VERIFIED",
        entity_type="TreeRemoval",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=roles[0] if roles else "FOREST_OFFICER",
        details={
            "previous_status": previous_status,
            "new_status": removal.compliance_status,
            "compliant": compliant,
            "mismatch_flagged": mismatch,
            "reason": remarks.strip()[:250],
        },
    )
    db.commit()
    await ws_manager.broadcast_domain_event(
        entity="removal",
        action="VERIFIED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return {"compliance_status": removal.compliance_status, "mismatch_flagged": mismatch}


@router.get("/plantations")
def list_plantations(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(PlantationRecord)
        .join(Application, PlantationRecord.application_id == Application.id)
        .options(
            joinedload(PlantationRecord.application).joinedload(Application.land_detail),
            joinedload(PlantationRecord.saplings),
        )
        .filter(PlantationRecord.mode == mode)
    )
    q = scope_applications_query(db, q, current_user)

    results = []
    for p in q.order_by(desc(PlantationRecord.created_at)).all():
        verified_saplings = [s for s in p.saplings if s.last_verified_at is not None]
        alive_or_replaced = [
            s for s in verified_saplings if s.survival_status in ("ALIVE", "REPLACED")
        ]
        survival_rate = (
            round((len(alive_or_replaced) / len(verified_saplings)) * 100.0, 1)
            if verified_saplings
            else None
        )
        counts = {
            "ALIVE": sum(1 for s in p.saplings if s.survival_status == "ALIVE"),
            "DEAD": sum(1 for s in p.saplings if s.survival_status == "DEAD"),
            "NEEDS_INSPECTION": sum(1 for s in p.saplings if s.survival_status == "NEEDS_INSPECTION"),
            "REPLACED": sum(1 for s in p.saplings if s.survival_status == "REPLACED"),
            "UNKNOWN": sum(1 for s in p.saplings if s.survival_status == "UNKNOWN"),
        }
        results.append(
            {
                "id": p.id,
                "application_id": p.application_id,
                "application_code": p.application.application_code if p.application else None,
                "taluk": p.application.land_detail.taluk if (p.application and p.application.land_detail) else None,
                "village": p.application.land_detail.village if (p.application and p.application.land_detail) else None,
                "required_saplings": p.required_saplings,
                "planted_count": p.planted_count,
                "species_planted": p.species_planted,
                "planting_date": p.planting_date.isoformat() if p.planting_date else None,
                "gps_latitude": p.gps_latitude,
                "gps_longitude": p.gps_longitude,
                "compliance_status": p.compliance_status,
                "verified_sapling_count": len(verified_saplings),
                "verified_survival_rate_pct": survival_rate,
                "status_breakdown": counts,
                "saplings": [
                    {
                        "id": s.id,
                        "sapling_code": s.sapling_code,
                        "species": s.species,
                        "survival_status": s.survival_status,
                        "gps_latitude": s.gps_latitude,
                        "gps_longitude": s.gps_longitude,
                        "last_verified_at": s.last_verified_at.isoformat() if s.last_verified_at else None,
                    }
                    for s in p.saplings
                ],
            }
        )
    return results


@router.post("/plantations/register", status_code=status.HTTP_201_CREATED)
async def register_plantation(
    payload: PlantationRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == payload.application_id).first()
    if not app_obj or app_obj.status != "APPROVED":
        raise HTTPException(status_code=400, detail="Application must be approved before registering plantation.")
    if not user_can_access_application(db, app_obj, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to register plantation for this application.")

    roles = set(user_role_codes(current_user))
    is_authorized_officer = bool(roles.intersection({"FOREST_OFFICER", "ADMIN"})) and user_can_access_application(
        db, app_obj, current_user
    )
    if app_obj.citizen_id != current_user.id and not is_authorized_officer:
        raise HTTPException(status_code=403, detail="Not authorized to register plantation for this application.")

    plantation = (
        db.query(PlantationRecord)
        .filter(PlantationRecord.application_id == payload.application_id)
        .first()
    )
    if not plantation:
        raise HTTPException(status_code=404, detail="Plantation obligation record not found.")

    previous_status = plantation.compliance_status
    plantation.planted_count = payload.planted_count
    plantation.species_planted = payload.species_planted.strip()
    plantation.planting_date = payload.planting_date or datetime.now(timezone.utc)
    plantation.gps_latitude = payload.gps_latitude
    plantation.gps_longitude = payload.gps_longitude
    plantation.location = f"SRID=4326;POINT({payload.gps_longitude} {payload.gps_latitude})"
    plantation.compliance_status = (
        "ACTIVE_MONITORING"
        if payload.planted_count >= plantation.required_saplings
        else "PARTIAL_PLANTATION"
    )

    if is_authorized_officer:
        plantation.verified_by = current_user.id

    existing_count = len(plantation.saplings)
    to_create = min(payload.planted_count, 200) - existing_count
    for i in range(1, max(0, to_create) + 1):
        seq = existing_count + i
        slat = payload.gps_latitude + ((seq % 10) * 0.00008)
        slng = payload.gps_longitude + ((seq // 10) * 0.00008)
        code = f"SAP-{app_obj.application_code}-{seq:03d}"
        sap = Sapling(
            plantation_id=plantation.id,
            sapling_code=code,
            species=payload.species_planted.strip(),
            gps_latitude=slat,
            gps_longitude=slng,
            location=f"SRID=4326;POINT({slng} {slat})",
            survival_status="ALIVE" if is_authorized_officer else "NEEDS_INSPECTION",
            last_verified_at=datetime.now(timezone.utc) if is_authorized_officer else None,
            last_verified_by=current_user.id if is_authorized_officer else None,
        )
        db.add(sap)

    db.add(
        WorkflowHistory(
            application_id=app_obj.id,
            stage="PLANTATION_MONITORING",
            action="PLANTATION_REGISTERED",
            actor_id=current_user.id,
            actor_role=list(roles)[0] if roles else "CITIZEN",
            remarks=f"Registered {payload.planted_count} saplings ({payload.species_planted}).",
        )
    )
    record_audit_log(
        db,
        action="PLANTATION_REGISTERED",
        entity_type="PlantationRecord",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=list(roles)[0] if roles else "CITIZEN",
        details={
            "previous_status": previous_status,
            "new_status": plantation.compliance_status,
            "planted_count": payload.planted_count,
            "required_saplings": plantation.required_saplings,
        },
    )
    db.commit()
    await ws_manager.broadcast_domain_event(
        entity="plantation",
        action="REGISTERED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return {"plantation_id": plantation.id, "compliance_status": plantation.compliance_status}


@router.post("/plantations/saplings/{sapling_id}/update")
async def update_sapling_status(
    sapling_id: int,
    payload: SaplingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sap = db.query(Sapling).filter(Sapling.id == sapling_id).first()
    if not sap:
        raise HTTPException(status_code=404, detail="Sapling record not found.")

    plantation = db.query(PlantationRecord).filter(PlantationRecord.id == sap.plantation_id).first()
    app_obj = db.query(Application).filter(Application.id == plantation.application_id).first() if plantation else None
    if not app_obj:
        raise HTTPException(status_code=404, detail="Parent application for sapling not found.")

    roles = set(user_role_codes(current_user))
    is_authorized_officer = bool(roles.intersection({"FOREST_OFFICER", "ADMIN"})) and user_can_access_application(
        db, app_obj, current_user
    )
    if app_obj.citizen_id != current_user.id and not is_authorized_officer:
        raise HTTPException(status_code=403, detail="Not authorized to update sapling status for this application.")

    previous_status = sap.survival_status
    sap.survival_status = payload.status
    if is_authorized_officer:
        sap.last_verified_at = datetime.now(timezone.utc)
        sap.last_verified_by = current_user.id

    db.add(
        SaplingUpdate(
            sapling_id=sap.id,
            status=payload.status,
            height_cm=payload.height_cm,
            notes=payload.notes,
            updated_by=current_user.id,
            verified_by_officer=is_authorized_officer,
        )
    )

    await create_and_push_notification(
        db,
        user_id=app_obj.citizen_id,
        application_id=app_obj.id,
        notification_type="SAPLING_SURVIVAL_UPDATE",
        title=f"Sapling Update ({sap.sapling_code})",
        message=f"Status updated to {payload.status}.",
    )
    record_audit_log(
        db,
        action="SAPLING_STATUS_UPDATED",
        entity_type="Sapling",
        entity_id=sap.sapling_code,
        user_id=current_user.id,
        user_role=list(roles)[0] if roles else "CITIZEN",
        details={
            "previous_status": previous_status,
            "new_status": payload.status,
            "verified_by_officer": is_authorized_officer,
        },
    )
    db.commit()
    await ws_manager.broadcast_domain_event(
        entity="plantation",
        action="SAPLING_UPDATED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return {
        "sapling_code": sap.sapling_code,
        "survival_status": sap.survival_status,
        "verified_by_officer": is_authorized_officer,
    }


@router.post("/plantations/send-reminders")
async def send_plantation_reminders(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(require_roles("FOREST_OFFICER", "ADMIN")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(PlantationRecord)
        .join(Application, PlantationRecord.application_id == Application.id)
        .filter(
            PlantationRecord.mode == mode,
            PlantationRecord.compliance_status.in_(["PENDING_PLANTATION", "PARTIAL_PLANTATION"]),
        )
    )
    q = scope_applications_query(db, q, current_user)
    pending = q.all()
    notified = 0
    for rec in pending:
        app_obj = rec.application
        if not app_obj:
            continue
        await create_and_push_notification(
            db,
            user_id=app_obj.citizen_id,
            application_id=app_obj.id,
            notification_type="PLANTATION_REMINDER",
            title=f"Compensatory Plantation Reminder ({app_obj.application_code})",
            message=(
                f"Reminder: {rec.planted_count}/{rec.required_saplings} compensatory saplings registered. "
                "Please complete planting and submit GPS/sapling updates."
            ),
        )
        notified += 1
    db.commit()
    return {"reminded_count": notified, "mode": mode}


