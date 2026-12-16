from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session, joinedload

from ai.inference.classifier import run_tree_assessment
from app.core.config import get_settings
from app.core.security import (
    get_current_user,
    require_roles,
    scope_applications_query,
    user_can_access_application,
    user_role_codes,
)
from app.database.session import get_db
from app.models.entities import (
    ApplicantDetail,
    Application,
    Approval,
    Document,
    Jurisdiction,
    LandDetail,
    OfficerAssignment,
    PlantationRecord,
    SystemSetting,
    Tree,
    TreePhoto,
    TreeRemoval,
    User,
    WorkflowHistory,
)
from app.schemas.schemas import (
    AssignOfficerRequest,
    CitizenClarificationRequest,
    CreateApplicationRequest,
    SubmitDraftRequest,
    WorkflowActionRequest,
)
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_and_push_notification, ws_manager
from app.services.storage_service import save_upload_file
from app.services.workflow_engine import (
    STAGE_ROLE_MAP,
    assign_jurisdiction_officers,
    get_next_stage,
    resolve_workflow_rule,
)

router = APIRouter(prefix="/api/applications", tags=["Applications"])

STAGE_TO_ROLE = STAGE_ROLE_MAP


def _get_default_plantation_ratio(db: Session) -> int:
    setting = db.query(SystemSetting).filter(SystemSetting.key == "default_plantation_ratio").first()
    if setting:
        try:
            val = int(setting.value)
            if val >= 1:
                return val
        except ValueError:
            pass
    return 5


def _serialize_application(
    app: Application,
    include_private: bool = True,
    default_plantation_ratio: int = 5,
) -> dict:
    total_trees = sum(t.count for t in app.trees)
    ratio = app.workflow_rule.plantation_ratio if app.workflow_rule else default_plantation_ratio
    data = {
        "id": app.id,
        "application_code": app.application_code,
        "mode": app.mode,
        "status": app.status,
        "current_stage": app.current_stage,
        "stage_sequence": app.stage_sequence,
        "competent_authority_role": app.competent_authority_role,
        "plantation_ratio": ratio,
        "declaration_accepted": bool(app.declaration_accepted),
        "latitude": app.latitude,
        "longitude": app.longitude,
        "submitted_at": app.submitted_at.isoformat() if app.submitted_at else None,
        "updated_at": app.updated_at.isoformat() if app.updated_at else None,
        "total_trees": total_trees,
        "land_detail": {
            "district": app.land_detail.district,
            "taluk": app.land_detail.taluk,
            "village": app.land_detail.village,
            "survey_number": app.land_detail.survey_number,
            "subdivision_number": app.land_detail.subdivision_number,
            "land_classification": app.land_detail.land_classification,
            "ownership_details": app.land_detail.ownership_details if include_private else "Restricted",
        }
        if app.land_detail
        else None,
        "trees": [
            {
                "id": t.id,
                "species": t.species,
                "local_name": t.local_name,
                "count": t.count,
                "approximate_age_years": t.approximate_age_years,
                "condition": t.condition,
                "reason_for_removal": t.reason_for_removal,
                "additional_explanation": t.additional_explanation if include_private else None,
            }
            for t in app.trees
        ],
        "workflow_history": [
            {
                "id": h.id,
                "stage": h.stage,
                "action": h.action,
                "actor_role": h.actor_role,
                "actor_name": h.actor.full_name if (include_private and h.actor) else h.actor_role,
                "remarks": h.remarks,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in app.workflow_history
        ],
        "approval": {
            "decision": app.approval.decision,
            "authority_role": app.approval.authority_role,
            "permitted_tree_count": app.approval.permitted_tree_count,
            "conditions": app.approval.conditions,
            "reason": app.approval.reason,
            "required_saplings": app.approval.required_saplings,
            "plantation_deadline": app.approval.plantation_deadline.isoformat()
            if app.approval.plantation_deadline
            else None,
            "decided_at": app.approval.decided_at.isoformat() if app.approval.decided_at else None,
        }
        if app.approval
        else None,
    }
    if include_private:
        data["applicant_detail"] = (
            {
                "applicant_name": app.applicant_detail.applicant_name,
                "applicant_type": app.applicant_detail.applicant_type,
                "mobile": app.applicant_detail.mobile,
                "email": app.applicant_detail.email,
                "address": app.applicant_detail.address,
                "institution_name": app.applicant_detail.institution_name,
                "department_name": app.applicant_detail.department_name,
            }
            if app.applicant_detail
            else None
        )
        data["tree_photos"] = [
            {
                "id": p.id,
                "original_filename": p.original_filename,
                "is_geotagged": p.is_geotagged,
                "exif_latitude": p.exif_latitude,
                "exif_longitude": p.exif_longitude,
                "ai_assessment": p.ai_assessment_json,
                "url": f"/api/files/tree_photo/{p.id}",
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in app.tree_photos
        ]
        data["documents"] = [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "original_filename": d.original_filename,
                "mime_type": d.mime_type,
                "size_bytes": d.size_bytes,
                "url": f"/api/files/document/{d.id}",
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in app.documents
        ]
        data["inspections"] = [
            {
                "id": ins.id,
                "gps_latitude": ins.gps_latitude,
                "gps_longitude": ins.gps_longitude,
                "species_verified": ins.species_verified,
                "health_observations": ins.health_observations,
                "land_observations": ins.land_observations,
                "remarks": ins.remarks,
                "recommendation": ins.recommendation,
                "gps_verification_note": ins.gps_verification_note,
                "captured_at": ins.captured_at.isoformat() if ins.captured_at else None,
                "photos": [
                    {
                        "id": ip.id,
                        "original_filename": ip.original_filename,
                        "url": f"/api/files/inspection_photo/{ip.id}",
                    }
                    for ip in ins.photos
                ],
            }
            for ins in app.inspections
        ]
        data["officer_assignments"] = [
            {
                "id": a.id,
                "officer_id": a.officer_id,
                "officer_name": a.officer.full_name if a.officer else None,
                "role_code": a.role_code,
                "is_active": a.is_active,
            }
            for a in app.assignments
            if a.is_active
        ]
        data["removal"] = (
            {
                "id": app.removal.id,
                "approved_count": app.removal.approved_count,
                "actual_removed_count": app.removal.actual_removed_count,
                "compliance_status": app.removal.compliance_status,
                "mismatch_flagged": app.removal.mismatch_flagged,
                "removal_date": app.removal.removal_date.isoformat() if app.removal.removal_date else None,
                "remarks": app.removal.remarks,
            }
            if app.removal
            else None
        )
        data["plantation"] = (
            {
                "id": app.plantation.id,
                "required_saplings": app.plantation.required_saplings,
                "planted_count": app.plantation.planted_count,
                "species_planted": app.plantation.species_planted,
                "compliance_status": app.plantation.compliance_status,
            }
            if app.plantation
            else None
        )
    return data


def _check_application_access(db: Session, app: Application, user: User) -> None:
    if not user_can_access_application(db, app, user):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to access this application outside your ownership or jurisdiction.",
        )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_application(
    payload: CreateApplicationRequest,
    request: Request,
    current_user: User = Depends(require_roles("CITIZEN", "ADMIN")),
    db: Session = Depends(get_db),
):
    default_ratio = _get_default_plantation_ratio(db)

    # Idempotent client_submission_uuid handling
    if payload.client_submission_uuid:
        existing = (
            db.query(Application)
            .filter(Application.client_submission_uuid == payload.client_submission_uuid)
            .first()
        )
        if existing:
            if existing.citizen_id != current_user.id and "ADMIN" not in user_role_codes(current_user):
                raise HTTPException(status_code=409, detail="Submission UUID conflict.")
            return _serialize_application(existing, include_private=True, default_plantation_ratio=default_ratio)

    if not payload.save_as_draft and not payload.declaration_accepted:
        raise HTTPException(status_code=400, detail="Applicant declaration must be accepted before submission.")

    total_trees = sum(t.count for t in payload.trees)
    species_names = [t.species for t in payload.trees]
    rule = resolve_workflow_rule(db, payload.land_classification, species_names, total_trees)

    jurisdiction = (
        db.query(Jurisdiction)
        .filter(
            Jurisdiction.taluk.ilike(payload.taluk.strip()),
            Jurisdiction.village.ilike(payload.village.strip()),
        )
        .first()
    )

    year = datetime.now(timezone.utc).year
    if payload.save_as_draft:
        prefix = "TG-DRAFT"
    else:
        prefix = "TG-DEMO" if payload.mode == "DEMO" else "TG-KKM"
    app_code = f"{prefix}-{year}-{uuid.uuid4().hex[:6].upper()}"

    first_stage = rule.stage_sequence[0] if rule.stage_sequence else "VAO_VERIFICATION"
    initial_status = "DRAFT" if payload.save_as_draft else "UNDER_REVIEW"
    initial_stage = "DRAFT" if payload.save_as_draft else first_stage

    app_obj = Application(
        application_code=app_code,
        client_submission_uuid=payload.client_submission_uuid,
        citizen_id=current_user.id,
        jurisdiction_id=jurisdiction.id if jurisdiction else None,
        workflow_rule_id=rule.id,
        mode=payload.mode,
        status=initial_status,
        current_stage=initial_stage,
        stage_sequence=rule.stage_sequence,
        competent_authority_role=rule.competent_authority_role,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location=f"SRID=4326;POINT({payload.longitude} {payload.latitude})",
        declaration_accepted=bool(payload.declaration_accepted),
    )
    db.add(app_obj)
    db.flush()

    db.add(
        ApplicantDetail(
            application_id=app_obj.id,
            applicant_name=payload.applicant_name.strip(),
            applicant_type=payload.applicant_type.strip(),
            mobile=payload.mobile.strip(),
            email=payload.email.lower(),
            address=payload.address.strip(),
            institution_name=payload.institution_name,
            department_name=payload.department_name,
        )
    )
    db.add(
        LandDetail(
            application_id=app_obj.id,
            district=payload.district.strip(),
            taluk=payload.taluk.strip(),
            village=payload.village.strip(),
            survey_number=payload.survey_number.strip(),
            subdivision_number=payload.subdivision_number,
            land_classification=payload.land_classification.strip(),
            ownership_details=payload.ownership_details.strip(),
        )
    )
    for t in payload.trees:
        db.add(
            Tree(
                application_id=app_obj.id,
                species=t.species.strip(),
                local_name=t.local_name,
                count=t.count,
                approximate_age_years=t.approximate_age_years,
                condition=t.condition.strip(),
                reason_for_removal=t.reason_for_removal.strip(),
                additional_explanation=t.additional_explanation,
            )
        )

    roles = user_role_codes(current_user)
    actor_role = roles[0] if roles else "CITIZEN"

    if payload.save_as_draft:
        db.add(
            WorkflowHistory(
                application_id=app_obj.id,
                stage="DRAFT",
                action="DRAFT_SAVED",
                actor_id=current_user.id,
                actor_role=actor_role,
                remarks="Saved as citizen draft.",
            )
        )
        record_audit_log(
            db,
            action="APPLICATION_DRAFT_SAVED",
            entity_type="Application",
            entity_id=app_code,
            user_id=current_user.id,
            user_role=actor_role,
            details={"mode": payload.mode, "total_trees": total_trees},
            ip_address=request.client.host if request.client else None,
        )
    else:
        db.add(
            WorkflowHistory(
                application_id=app_obj.id,
                stage="APPLICATION_SUBMITTED",
                action="SUBMITTED",
                actor_id=current_user.id,
                actor_role=actor_role,
                remarks=f"Application routed via rule '{rule.rule_name}' to {first_stage}.",
            )
        )
        assigned_ids = assign_jurisdiction_officers(
            db, app_obj, rule.stage_sequence, jurisdiction.id if jurisdiction else None
        )
        record_audit_log(
            db,
            action="APPLICATION_SUBMITTED",
            entity_type="Application",
            entity_id=app_code,
            user_id=current_user.id,
            user_role=actor_role,
            details={
                "mode": payload.mode,
                "rule": rule.rule_name,
                "total_trees": total_trees,
                "previous_status": None,
                "new_status": "UNDER_REVIEW",
                "new_stage": first_stage,
            },
            ip_address=request.client.host if request.client else None,
        )
        await create_and_push_notification(
            db,
            user_id=current_user.id,
            application_id=app_obj.id,
            notification_type="APPLICATION_SUBMITTED",
            title=f"Application Submitted ({app_code})",
            message=f"Your tree-cutting application has been routed to {first_stage.replace('_', ' ')}.",
        )
        for uid in assigned_ids:
            await create_and_push_notification(
                db,
                user_id=uid,
                application_id=app_obj.id,
                notification_type="APPLICATION_ASSIGNED",
                title=f"New Application Assigned ({app_code})",
                message=f"{total_trees} tree(s) in {payload.village}, {payload.taluk} awaiting verification.",
            )

    db.commit()
    db.refresh(app_obj)
    if not payload.save_as_draft:
        await ws_manager.broadcast_domain_event(
            entity="application",
            action="SUBMITTED",
            application_id=app_obj.id,
            application_code=app_obj.application_code,
            mode=app_obj.mode,
            target_user_ids=[app_obj.citizen_id],
        )
    return _serialize_application(app_obj, include_private=True, default_plantation_ratio=default_ratio)


@router.put("/{app_id}")
async def update_application(
    app_id: int,
    payload: CreateApplicationRequest,
    request: Request,
    current_user: User = Depends(require_roles("CITIZEN", "ADMIN")),
    db: Session = Depends(get_db),
):
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.applicant_detail),
            joinedload(Application.land_detail),
            joinedload(Application.trees),
        )
        .filter(Application.id == app_id)
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")

    roles = user_role_codes(current_user)
    if app_obj.citizen_id != current_user.id and "ADMIN" not in roles:
        raise HTTPException(status_code=403, detail="Only the application owner can edit this application.")
    if app_obj.status not in ("DRAFT", "CLARIFICATION_REQUIRED"):
        raise HTTPException(
            status_code=400,
            detail="Only DRAFT or CLARIFICATION_REQUIRED applications can be edited.",
        )

    if not payload.save_as_draft and app_obj.status == "DRAFT" and not payload.declaration_accepted:
        raise HTTPException(status_code=400, detail="Applicant declaration must be accepted before submission.")

    total_trees = sum(t.count for t in payload.trees)
    species_names = [t.species for t in payload.trees]
    rule = resolve_workflow_rule(db, payload.land_classification, species_names, total_trees)
    jurisdiction = (
        db.query(Jurisdiction)
        .filter(
            Jurisdiction.taluk.ilike(payload.taluk.strip()),
            Jurisdiction.village.ilike(payload.village.strip()),
        )
        .first()
    )

    prev_status = app_obj.status
    app_obj.jurisdiction_id = jurisdiction.id if jurisdiction else None
    app_obj.workflow_rule_id = rule.id
    app_obj.stage_sequence = rule.stage_sequence
    app_obj.competent_authority_role = rule.competent_authority_role
    app_obj.latitude = payload.latitude
    app_obj.longitude = payload.longitude
    app_obj.location = f"SRID=4326;POINT({payload.longitude} {payload.latitude})"
    app_obj.declaration_accepted = bool(payload.declaration_accepted)

    if app_obj.applicant_detail:
        app_obj.applicant_detail.applicant_name = payload.applicant_name.strip()
        app_obj.applicant_detail.applicant_type = payload.applicant_type.strip()
        app_obj.applicant_detail.mobile = payload.mobile.strip()
        app_obj.applicant_detail.email = payload.email.lower()
        app_obj.applicant_detail.address = payload.address.strip()
        app_obj.applicant_detail.institution_name = payload.institution_name
        app_obj.applicant_detail.department_name = payload.department_name

    if app_obj.land_detail:
        app_obj.land_detail.district = payload.district.strip()
        app_obj.land_detail.taluk = payload.taluk.strip()
        app_obj.land_detail.village = payload.village.strip()
        app_obj.land_detail.survey_number = payload.survey_number.strip()
        app_obj.land_detail.subdivision_number = payload.subdivision_number
        app_obj.land_detail.land_classification = payload.land_classification.strip()
        app_obj.land_detail.ownership_details = payload.ownership_details.strip()

    for old_tree in list(app_obj.trees):
        db.delete(old_tree)
    db.flush()
    for t in payload.trees:
        db.add(
            Tree(
                application_id=app_obj.id,
                species=t.species.strip(),
                local_name=t.local_name,
                count=t.count,
                approximate_age_years=t.approximate_age_years,
                condition=t.condition.strip(),
                reason_for_removal=t.reason_for_removal.strip(),
                additional_explanation=t.additional_explanation,
            )
        )

    actor_role = roles[0] if roles else "CITIZEN"
    if prev_status == "DRAFT" and not payload.save_as_draft:
        if app_obj.application_code.startswith("TG-DRAFT-"):
            prefix = "TG-DEMO" if app_obj.mode == "DEMO" else "TG-KKM"
            year = datetime.now(timezone.utc).year
            app_obj.application_code = f"{prefix}-{year}-{uuid.uuid4().hex[:6].upper()}"
        first_stage = rule.stage_sequence[0] if rule.stage_sequence else "VAO_VERIFICATION"
        app_obj.status = "UNDER_REVIEW"
        app_obj.current_stage = first_stage
        app_obj.submitted_at = datetime.now(timezone.utc)
        db.add(
            WorkflowHistory(
                application_id=app_obj.id,
                stage="APPLICATION_SUBMITTED",
                action="SUBMITTED",
                actor_id=current_user.id,
                actor_role=actor_role,
                remarks=f"Draft submitted and routed via rule '{rule.rule_name}' to {first_stage}.",
            )
        )
        assigned_ids = assign_jurisdiction_officers(
            db, app_obj, rule.stage_sequence, jurisdiction.id if jurisdiction else None
        )
        await create_and_push_notification(
            db,
            user_id=current_user.id,
            application_id=app_obj.id,
            notification_type="APPLICATION_SUBMITTED",
            title=f"Application Submitted ({app_obj.application_code})",
            message=f"Your draft application has been submitted and routed to {first_stage.replace('_', ' ')}.",
        )
        for uid in assigned_ids:
            await create_and_push_notification(
                db,
                user_id=uid,
                application_id=app_obj.id,
                notification_type="APPLICATION_ASSIGNED",
                title=f"New Application Assigned ({app_obj.application_code})",
                message=f"{total_trees} tree(s) in {payload.village}, {payload.taluk} awaiting verification.",
            )
        audit_action = "APPLICATION_SUBMITTED"
    else:
        audit_action = "APPLICATION_UPDATED"

    record_audit_log(
        db,
        action=audit_action,
        entity_type="Application",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=actor_role,
        details={"previous_status": prev_status, "new_status": app_obj.status, "total_trees": total_trees},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(app_obj)
    await ws_manager.broadcast_domain_event(
        entity="application",
        action=audit_action,
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return _serialize_application(app_obj, include_private=True, default_plantation_ratio=_get_default_plantation_ratio(db))


@router.post("/{app_id}/submit")
async def submit_draft_application(
    app_id: int,
    payload: SubmitDraftRequest,
    request: Request,
    current_user: User = Depends(require_roles("CITIZEN", "ADMIN")),
    db: Session = Depends(get_db),
):
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.workflow_rule),
        )
        .filter(Application.id == app_id)
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    roles = user_role_codes(current_user)
    if app_obj.citizen_id != current_user.id and "ADMIN" not in roles:
        raise HTTPException(status_code=403, detail="Only the application owner can submit this draft.")
    if app_obj.status != "DRAFT":
        raise HTTPException(status_code=400, detail="Only DRAFT applications can be submitted.")
    if not payload.declaration_accepted:
        raise HTTPException(status_code=400, detail="Applicant declaration must be accepted before submission.")

    total_trees = sum(t.count for t in app_obj.trees)
    species_names = [t.species for t in app_obj.trees]
    land_class = app_obj.land_detail.land_classification if app_obj.land_detail else "Patta Land"
    rule = resolve_workflow_rule(db, land_class, species_names, total_trees)
    first_stage = rule.stage_sequence[0] if rule.stage_sequence else "VAO_VERIFICATION"

    app_obj.workflow_rule_id = rule.id
    app_obj.stage_sequence = rule.stage_sequence
    app_obj.competent_authority_role = rule.competent_authority_role
    app_obj.declaration_accepted = True
    if app_obj.application_code.startswith("TG-DRAFT-"):
        prefix = "TG-DEMO" if app_obj.mode == "DEMO" else "TG-KKM"
        year = datetime.now(timezone.utc).year
        app_obj.application_code = f"{prefix}-{year}-{uuid.uuid4().hex[:6].upper()}"
    app_obj.status = "UNDER_REVIEW"
    app_obj.current_stage = first_stage
    app_obj.submitted_at = datetime.now(timezone.utc)

    actor_role = roles[0] if roles else "CITIZEN"
    db.add(
        WorkflowHistory(
            application_id=app_obj.id,
            stage="APPLICATION_SUBMITTED",
            action="SUBMITTED",
            actor_id=current_user.id,
            actor_role=actor_role,
            remarks=f"Draft submitted and routed via rule '{rule.rule_name}' to {first_stage}.",
        )
    )
    assigned_ids = assign_jurisdiction_officers(
        db, app_obj, rule.stage_sequence, app_obj.jurisdiction_id
    )
    record_audit_log(
        db,
        action="APPLICATION_SUBMITTED",
        entity_type="Application",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=actor_role,
        details={"previous_status": "DRAFT", "new_status": "UNDER_REVIEW", "new_stage": first_stage},
        ip_address=request.client.host if request.client else None,
    )
    await create_and_push_notification(
        db,
        user_id=current_user.id,
        application_id=app_obj.id,
        notification_type="APPLICATION_SUBMITTED",
        title=f"Application Submitted ({app_obj.application_code})",
        message=f"Your application has been routed to {first_stage.replace('_', ' ')}.",
    )
    village = app_obj.land_detail.village if app_obj.land_detail else "Jurisdiction"
    taluk = app_obj.land_detail.taluk if app_obj.land_detail else ""
    for uid in assigned_ids:
        await create_and_push_notification(
            db,
            user_id=uid,
            application_id=app_obj.id,
            notification_type="APPLICATION_ASSIGNED",
            title=f"New Application Assigned ({app_obj.application_code})",
            message=f"{total_trees} tree(s) in {village}, {taluk} awaiting verification.",
        )
    db.commit()
    db.refresh(app_obj)
    await ws_manager.broadcast_domain_event(
        entity="application",
        action="SUBMITTED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return _serialize_application(app_obj, include_private=True, default_plantation_ratio=_get_default_plantation_ratio(db))


@router.post("/{app_id}/assign")
async def assign_officer_to_application(
    app_id: int,
    payload: AssignOfficerRequest,
    request: Request,
    current_user: User = Depends(require_roles("ADMIN", "SUB_COLLECTOR")),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == app_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    _check_application_access(db, app_obj, current_user)

    officer = db.query(User).filter(User.id == payload.officer_id, User.is_active.is_(True)).first()
    if not officer:
        raise HTTPException(status_code=404, detail="Target active officer not found.")
    if payload.role_code not in user_role_codes(officer):
        raise HTTPException(
            status_code=400,
            detail=f"User {officer.full_name} does not hold role {payload.role_code}.",
        )

    db.query(OfficerAssignment).filter(
        OfficerAssignment.application_id == app_id,
        OfficerAssignment.role_code == payload.role_code,
        OfficerAssignment.is_active.is_(True),
    ).update({"is_active": False})

    db.add(
        OfficerAssignment(
            application_id=app_id,
            officer_id=officer.id,
            role_code=payload.role_code,
            assigned_by=current_user.id,
            is_active=True,
        )
    )
    actor_roles = user_role_codes(current_user)
    actor_role = "ADMIN" if "ADMIN" in actor_roles else actor_roles[0]
    record_audit_log(
        db,
        action="OFFICER_REASSIGNED",
        entity_type="Application",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=actor_role,
        details={"officer_id": officer.id, "officer_name": officer.full_name, "role_code": payload.role_code},
        ip_address=request.client.host if request.client else None,
    )
    await create_and_push_notification(
        db,
        user_id=officer.id,
        application_id=app_obj.id,
        notification_type="APPLICATION_ASSIGNED",
        title=f"Application Assigned ({app_obj.application_code})",
        message=f"You have been assigned as {payload.role_code.replace('_', ' ')} for {app_obj.application_code}.",
    )
    db.commit()
    await ws_manager.broadcast_domain_event(
        entity="application",
        action="OFFICER_ASSIGNED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id, officer.id],
    )
    return {"application_id": app_id, "officer_id": officer.id, "officer_name": officer.full_name, "role_code": payload.role_code}


@router.get("")
def list_applications(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    stage: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roles = set(user_role_codes(current_user))
    is_official = bool(roles.intersection({"ADMIN", "SUB_COLLECTOR", "TAHSILDAR", "VAO", "FOREST_OFFICER"}))

    q = (
        db.query(Application)
        .options(
            joinedload(Application.applicant_detail),
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.workflow_rule),
            joinedload(Application.assignments).joinedload(OfficerAssignment.officer),
            joinedload(Application.workflow_history).joinedload(WorkflowHistory.actor),
            joinedload(Application.approval),
            joinedload(Application.removal),
            joinedload(Application.plantation),
        )
        .filter(Application.mode == mode)
    )
    q = scope_applications_query(db, q, current_user)

    if is_official and status_filter != "DRAFT":
        q = q.filter(or_(Application.status != "DRAFT", Application.citizen_id == current_user.id))

    if status_filter:
        q = q.filter(Application.status == status_filter)
    if stage:
        q = q.filter(Application.current_stage == stage)
    if search:
        term = f"%{search.strip()}%"
        q = q.outerjoin(LandDetail).filter(
            or_(
                Application.application_code.ilike(term),
                LandDetail.village.ilike(term),
                LandDetail.survey_number.ilike(term),
            )
        )

    default_ratio = _get_default_plantation_ratio(db)
    apps = q.order_by(desc(Application.submitted_at)).all()
    return [_serialize_application(a, include_private=True, default_plantation_ratio=default_ratio) for a in apps]


@router.get("/track/{application_code}")
def track_application_public(application_code: str, db: Session = Depends(get_db)):
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.workflow_rule),
            joinedload(Application.workflow_history),
            joinedload(Application.approval),
        )
        .filter(
            Application.application_code == application_code.strip().upper(),
            Application.status != "DRAFT",
        )
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application ID not found.")
    return _serialize_application(app_obj, include_private=False, default_plantation_ratio=_get_default_plantation_ratio(db))


@router.get("/{app_id}")
def get_application_detail(
    app_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.applicant_detail),
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.tree_photos),
            joinedload(Application.documents),
            joinedload(Application.workflow_rule),
            joinedload(Application.assignments).joinedload(OfficerAssignment.officer),
            joinedload(Application.workflow_history).joinedload(WorkflowHistory.actor),
            joinedload(Application.inspections).joinedload(Application.inspections.property.mapper.class_.photos),
            joinedload(Application.approval),
            joinedload(Application.removal),
            joinedload(Application.plantation),
        )
        .filter(Application.id == app_id)
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    _check_application_access(db, app_obj, current_user)
    return _serialize_application(app_obj, include_private=True, default_plantation_ratio=_get_default_plantation_ratio(db))


@router.post("/{app_id}/photos")
async def upload_tree_photo(
    app_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == app_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    _check_application_access(db, app_obj, current_user)

    saved = await save_upload_file(file, f"app_{app_id}_photos")
    settings = get_settings()
    try:
        ai_report = run_tree_assessment(
            saved["absolute_path"],
            model_path=settings.AI_MODEL_PATH,
            labels_path=settings.AI_LABELS_PATH,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or corrupted image file: {exc}",
        ) from exc
    exif = ai_report.get("exif_metadata", {})

    photo = TreePhoto(
        application_id=app_id,
        uploaded_by=current_user.id,
        file_path=saved["relative_path"],
        storage_provider=saved["storage_provider"],
        storage_bucket=saved["storage_bucket"],
        original_filename=saved["original_filename"],
        mime_type=saved["mime_type"],
        size_bytes=saved["size_bytes"],
        exif_latitude=exif.get("exif_latitude"),
        exif_longitude=exif.get("exif_longitude"),
        exif_timestamp=exif.get("exif_timestamp"),
        is_geotagged=bool(exif.get("is_geotagged")),
        ai_assessment_json=ai_report,
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return {
        "id": photo.id,
        "original_filename": photo.original_filename,
        "is_geotagged": photo.is_geotagged,
        "ai_assessment": ai_report,
        "url": f"/api/files/tree_photo/{photo.id}",
    }


@router.post("/{app_id}/documents")
async def upload_document(
    app_id: int,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == app_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    _check_application_access(db, app_obj, current_user)

    saved = await save_upload_file(file, f"app_{app_id}_docs")
    doc = Document(
        application_id=app_id,
        uploaded_by=current_user.id,
        doc_type=doc_type.strip(),
        file_path=saved["relative_path"],
        storage_provider=saved["storage_provider"],
        storage_bucket=saved["storage_bucket"],
        original_filename=saved["original_filename"],
        mime_type=saved["mime_type"],
        size_bytes=saved["size_bytes"],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {
        "id": doc.id,
        "doc_type": doc.doc_type,
        "original_filename": doc.original_filename,
        "url": f"/api/files/document/{doc.id}",
    }


@router.post("/{app_id}/workflow")
async def execute_workflow_action(
    app_id: int,
    payload: WorkflowActionRequest,
    request: Request,
    current_user: User = Depends(
        require_roles("VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR", "ADMIN")
    ),
    db: Session = Depends(get_db),
):
    app_obj = (
        db.query(Application)
        .options(joinedload(Application.trees), joinedload(Application.workflow_rule))
        .filter(Application.id == app_id)
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    _check_application_access(db, app_obj, current_user)

    if app_obj.status in ("DRAFT", "APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail="Application in current status cannot execute workflow transitions.")

    user_roles = set(user_role_codes(current_user))
    required_role = STAGE_TO_ROLE.get(app_obj.current_stage)

    if "ADMIN" not in user_roles and required_role not in user_roles:
        raise HTTPException(
            status_code=403,
            detail=f"Current stage {app_obj.current_stage} requires role {required_role}.",
        )

    actor_role = required_role if required_role in user_roles else list(user_roles)[0]
    previous_status = app_obj.status
    previous_stage = app_obj.current_stage

    if payload.action == "FORWARD":
        next_stage = get_next_stage(app_obj.stage_sequence, app_obj.current_stage)
        if not next_stage:
            raise HTTPException(
                status_code=400,
                detail="This is the final decision stage; select APPROVE, REJECT, or RETURN_CLARIFICATION.",
            )
        app_obj.current_stage = next_stage
        app_obj.status = "UNDER_REVIEW"
        db.add(
            WorkflowHistory(
                application_id=app_obj.id,
                stage=app_obj.current_stage,
                action="FORWARDED",
                actor_id=current_user.id,
                actor_role=actor_role,
                remarks=payload.remarks.strip(),
            )
        )
        await create_and_push_notification(
            db,
            user_id=app_obj.citizen_id,
            application_id=app_obj.id,
            notification_type="APPLICATION_FORWARDED",
            title=f"Application Forwarded ({app_obj.application_code})",
            message=f"Moved to stage {next_stage.replace('_', ' ')} by {actor_role}.",
        )
        next_role = STAGE_TO_ROLE.get(next_stage)
        if next_role:
            assigned_next = (
                db.query(OfficerAssignment)
                .filter(
                    OfficerAssignment.application_id == app_obj.id,
                    OfficerAssignment.role_code == next_role,
                    OfficerAssignment.is_active.is_(True),
                )
                .all()
            )
            for asg in assigned_next:
                notif_type = "INSPECTION_SCHEDULED" if next_stage == "FOREST_REVIEW" else "APPLICATION_ASSIGNED"
                notif_title = (
                    f"Field Inspection Scheduled ({app_obj.application_code})"
                    if next_stage == "FOREST_REVIEW"
                    else f"Application Ready for {next_role.replace('_', ' ')} ({app_obj.application_code})"
                )
                notif_msg = (
                    f"Application {app_obj.application_code} has cleared revenue review and is ready for GPS field inspection."
                    if next_stage == "FOREST_REVIEW"
                    else f"Application {app_obj.application_code} forwarded from {actor_role.replace('_', ' ')} to {next_stage.replace('_', ' ')}."
                )
                await create_and_push_notification(
                    db,
                    user_id=asg.officer_id,
                    application_id=app_obj.id,
                    notification_type=notif_type,
                    title=notif_title,
                    message=notif_msg,
                )

    elif payload.action == "RETURN_CLARIFICATION":
        app_obj.status = "CLARIFICATION_REQUIRED"
        db.add(
            WorkflowHistory(
                application_id=app_obj.id,
                stage=app_obj.current_stage,
                action="CLARIFICATION_REQUESTED",
                actor_id=current_user.id,
                actor_role=actor_role,
                remarks=payload.remarks.strip(),
            )
        )
        await create_and_push_notification(
            db,
            user_id=app_obj.citizen_id,
            application_id=app_obj.id,
            notification_type="CLARIFICATION_REQUESTED",
            title=f"Clarification Required ({app_obj.application_code})",
            message=payload.remarks.strip(),
        )

    elif payload.action in ("APPROVE", "REJECT"):
        if "ADMIN" not in user_roles and app_obj.competent_authority_role not in user_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Only the configured competent authority ({app_obj.competent_authority_role}) can issue a final decision.",
            )
        total_requested = sum(t.count for t in app_obj.trees)
        species_str = ", ".join(sorted({t.species for t in app_obj.trees}))

        if payload.action == "APPROVE":
            permitted = (
                payload.permitted_tree_count
                if payload.permitted_tree_count is not None
                else total_requested
            )
            if permitted <= 0 or permitted > total_requested:
                raise HTTPException(
                    status_code=400,
                    detail=f"Permitted tree count must be between 1 and {total_requested}.",
                )
            ratio = app_obj.workflow_rule.plantation_ratio if app_obj.workflow_rule else _get_default_plantation_ratio(db)
            req_saplings = (
                payload.required_saplings
                if payload.required_saplings is not None
                else permitted * ratio
            )
            deadline = datetime.now(timezone.utc) + timedelta(days=payload.plantation_deadline_days)
            app_obj.status = "APPROVED"
            app_obj.current_stage = "REMOVAL_MONITORING"

            db.add(
                Approval(
                    application_id=app_obj.id,
                    authority_id=current_user.id,
                    authority_role=actor_role,
                    decision="APPROVED",
                    permitted_tree_count=permitted,
                    conditions=payload.conditions or "Comply with permitted count and compensatory plantation.",
                    reason=payload.remarks.strip(),
                    required_saplings=req_saplings,
                    plantation_deadline=deadline,
                )
            )
            db.add(
                TreeRemoval(
                    application_id=app_obj.id,
                    approved_count=permitted,
                    approved_species=species_str,
                    compliance_status="PENDING_REMOVAL",
                )
            )
            db.add(
                PlantationRecord(
                    application_id=app_obj.id,
                    mode=app_obj.mode,
                    required_saplings=req_saplings,
                    planted_count=0,
                    compliance_status="PENDING_PLANTATION",
                )
            )
            db.add(
                WorkflowHistory(
                    application_id=app_obj.id,
                    stage=app_obj.competent_authority_role + "_DECISION",
                    action="APPROVED",
                    actor_id=current_user.id,
                    actor_role=actor_role,
                    remarks=f"Approved {permitted} tree(s); {req_saplings} saplings required. {payload.remarks.strip()}",
                )
            )
            await create_and_push_notification(
                db,
                user_id=app_obj.citizen_id,
                application_id=app_obj.id,
                notification_type="APPLICATION_APPROVED",
                title=f"Permission Approved ({app_obj.application_code})",
                message=f"Approved for {permitted} tree(s). {req_saplings} compensatory saplings required.",
            )
        else:
            app_obj.status = "REJECTED"
            app_obj.current_stage = "CLOSED"
            db.add(
                Approval(
                    application_id=app_obj.id,
                    authority_id=current_user.id,
                    authority_role=actor_role,
                    decision="REJECTED",
                    permitted_tree_count=0,
                    reason=payload.remarks.strip(),
                    required_saplings=0,
                )
            )
            db.add(
                WorkflowHistory(
                    application_id=app_obj.id,
                    stage=app_obj.competent_authority_role + "_DECISION",
                    action="REJECTED",
                    actor_id=current_user.id,
                    actor_role=actor_role,
                    remarks=payload.remarks.strip(),
                )
            )
            await create_and_push_notification(
                db,
                user_id=app_obj.citizen_id,
                application_id=app_obj.id,
                notification_type="APPLICATION_REJECTED",
                title=f"Application Rejected ({app_obj.application_code})",
                message=payload.remarks.strip(),
            )

    record_audit_log(
        db,
        action=f"WORKFLOW_{payload.action}",
        entity_type="Application",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role=actor_role,
        details={
            "previous_status": previous_status,
            "new_status": app_obj.status,
            "previous_stage": previous_stage,
            "new_stage": app_obj.current_stage,
            "reason": payload.remarks[:250],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(app_obj)
    await ws_manager.broadcast_domain_event(
        entity="application",
        action=payload.action,
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return _serialize_application(app_obj, include_private=True, default_plantation_ratio=_get_default_plantation_ratio(db))


@router.post("/{app_id}/clarify")
async def submit_citizen_clarification(
    app_id: int,
    payload: CitizenClarificationRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_obj = db.query(Application).filter(Application.id == app_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    user_roles = set(user_role_codes(current_user))
    if app_obj.citizen_id != current_user.id and "ADMIN" not in user_roles:
        raise HTTPException(status_code=403, detail="Only the applicant owner can submit a clarification response.")
    if app_obj.status != "CLARIFICATION_REQUIRED":
        raise HTTPException(status_code=400, detail="Application is not currently awaiting citizen clarification.")

    previous_status = app_obj.status
    app_obj.status = "UNDER_REVIEW"
    db.add(
        WorkflowHistory(
            application_id=app_obj.id,
            stage=app_obj.current_stage,
            action="CLARIFICATION_SUBMITTED",
            actor_id=current_user.id,
            actor_role="CITIZEN",
            remarks=payload.remarks.strip(),
        )
    )
    assigned_stage_role = STAGE_TO_ROLE.get(app_obj.current_stage)
    if assigned_stage_role:
        assigned_officers = (
            db.query(OfficerAssignment)
            .filter(
                OfficerAssignment.application_id == app_obj.id,
                OfficerAssignment.role_code == assigned_stage_role,
                OfficerAssignment.is_active.is_(True),
            )
            .all()
        )
        for asg in assigned_officers:
            await create_and_push_notification(
                db,
                user_id=asg.officer_id,
                application_id=app_obj.id,
                notification_type="CLARIFICATION_SUBMITTED",
                title=f"Clarification Submitted ({app_obj.application_code})",
                message=f"Applicant responded to clarification at stage {app_obj.current_stage.replace('_', ' ')}.",
            )

    record_audit_log(
        db,
        action="CITIZEN_CLARIFICATION_SUBMITTED",
        entity_type="Application",
        entity_id=app_obj.application_code,
        user_id=current_user.id,
        user_role="CITIZEN",
        details={
            "previous_status": previous_status,
            "new_status": app_obj.status,
            "stage": app_obj.current_stage,
            "reason": payload.remarks[:250],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(app_obj)
    await ws_manager.broadcast_domain_event(
        entity="application",
        action="CLARIFICATION_SUBMITTED",
        application_id=app_obj.id,
        application_code=app_obj.application_code,
        mode=app_obj.mode,
        target_user_ids=[app_obj.citizen_id],
    )
    return _serialize_application(app_obj, include_private=True, default_plantation_ratio=_get_default_plantation_ratio(db))

