from collections import Counter
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.core.security import (
    get_current_user,
    hash_password,
    require_roles,
    scope_applications_query,
    user_can_access_application,
    user_role_codes,
)
from app.database.session import get_db
from app.models.entities import (
    Application,
    AuditLog,
    Document,
    Inspection,
    InspectionPhoto,
    Jurisdiction,
    Notification,
    PlantationRecord,
    RemovalEvidence,
    Role,
    Sapling,
    SatelliteAlert,
    SystemSetting,
    TreePhoto,
    TreeRemoval,
    User,
    UserRole,
    WorkflowRule,
)
from app.schemas.schemas import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    SystemSettingUpdateRequest,
    WorkflowRuleCreateRequest,
)
from app.services.audit_service import record_audit_log
from app.services.export_service import generate_csv_bytes, generate_excel_bytes, generate_pdf_bytes
from app.services.storage_service import delete_stored_file, read_private_file_bytes

router = APIRouter(prefix="/api", tags=["Notifications, Analytics, Reports & Admin"])


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "application_id": n.application_id,
            "notification_type": n.notification_type,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.user_id == current_user.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.get("/public/overview")
def get_public_overview(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    db: Session = Depends(get_db),
):
    apps = (
        db.query(Application)
        .options(
            joinedload(Application.approval),
            joinedload(Application.plantation).joinedload(PlantationRecord.saplings),
            joinedload(Application.trees),
        )
        .filter(Application.mode == mode, Application.status != "DRAFT")
        .all()
    )
    total_apps = len(apps)
    approved_apps = sum(1 for a in apps if a.status == "APPROVED")
    pending_apps = sum(1 for a in apps if a.status in ("SUBMITTED", "UNDER_REVIEW", "CLARIFICATION_REQUIRED"))
    rejected_apps = sum(1 for a in apps if a.status == "REJECTED")
    trees_permitted = sum(a.approval.permitted_tree_count for a in apps if a.approval and a.approval.decision == "APPROVED")
    saplings_required = sum(a.plantation.required_saplings for a in apps if a.plantation)
    saplings_planted = sum(a.plantation.planted_count for a in apps if a.plantation)
    all_saplings = [s for a in apps if a.plantation for s in a.plantation.saplings]
    verified_saplings = [s for s in all_saplings if s.last_verified_at is not None]
    living_saplings = sum(1 for s in verified_saplings if s.survival_status in ("ALIVE", "REPLACED"))
    survival_rate = round((living_saplings / len(verified_saplings)) * 100.0, 1) if verified_saplings else None

    total_jurisdictions = db.query(func.count(Jurisdiction.id)).scalar() or 0
    total_taluks = db.query(func.count(func.distinct(Jurisdiction.taluk))).scalar() or 0

    return {
        "mode": mode,
        "authority": "Office of the Sub-Collector, Padmanabhapuram",
        "total_jurisdictions": total_jurisdictions,
        "total_taluks": total_taluks,
        "total_applications": total_apps,
        "approved_applications": approved_apps,
        "pending_applications": pending_apps,
        "rejected_applications": rejected_apps,
        "trees_permitted": trees_permitted,
        "saplings_required": saplings_required,
        "saplings_planted": saplings_planted,
        "verified_survival_rate_pct": survival_rate,
    }


@router.get("/reports/summary")
def get_public_summary_report(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    format: Optional[str] = Query(default=None, pattern="^(csv|json)$"),
    db: Session = Depends(get_db),
):
    apps = (
        db.query(Application)
        .options(
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.approval),
            joinedload(Application.plantation).joinedload(PlantationRecord.saplings),
            joinedload(Application.removal),
        )
        .filter(Application.mode == mode, Application.status != "DRAFT")
        .all()
    )
    taluk_stats: dict[str, dict[str, int]] = {}
    species_counts: Counter = Counter()
    monthly_counts: Counter = Counter()
    land_counts: Counter = Counter()

    for a in apps:
        taluk = a.land_detail.taluk if a.land_detail else "Unspecified"
        bucket = taluk_stats.setdefault(
            taluk,
            {
                "total": 0,
                "approved": 0,
                "pending": 0,
                "rejected": 0,
                "trees_approved": 0,
                "saplings_required": 0,
                "saplings_planted": 0,
            },
        )
        bucket["total"] += 1
        if a.status == "APPROVED":
            bucket["approved"] += 1
        elif a.status == "REJECTED":
            bucket["rejected"] += 1
        else:
            bucket["pending"] += 1
        if a.approval and a.approval.decision == "APPROVED":
            bucket["trees_approved"] += a.approval.permitted_tree_count or 0
        if a.plantation:
            bucket["saplings_required"] += a.plantation.required_saplings or 0
            bucket["saplings_planted"] += a.plantation.planted_count or 0
        if a.submitted_at:
            monthly_counts[a.submitted_at.strftime("%Y-%m")] += 1
        if a.land_detail:
            land_counts[a.land_detail.land_classification] += 1
        for t in a.trees:
            species_counts[t.species.split("(")[0].strip()] += t.count

    if format == "csv":
        headers = ["Taluk", "Total Applications", "Approved", "Under Review", "Rejected", "Trees Permitted", "Saplings Required", "Saplings Planted"]
        rows = [
            [
                t,
                d["total"],
                d["approved"],
                d["pending"],
                d["rejected"],
                d["trees_approved"],
                d["saplings_required"],
                d["saplings_planted"],
            ]
            for t, d in sorted(taluk_stats.items())
        ]
        return Response(
            content=generate_csv_bytes(headers, rows),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="treeguard_public_summary_{mode.lower()}.csv"'},
        )

    overview = get_public_overview(mode=mode, db=db)
    sorted_taluks = sorted(taluk_stats.items(), key=lambda x: -x[1]["total"])
    return {
        "kpis": {
            "total_applications": overview["total_applications"],
            "approved_applications": overview["approved_applications"],
            "pending_applications": overview["pending_applications"],
            "rejected_applications": overview["rejected_applications"],
            "trees_approved_for_removal": overview["trees_permitted"],
            "saplings_required": overview["saplings_required"],
            "saplings_planted": overview["saplings_planted"],
            "verified_survival_rate_pct": overview["verified_survival_rate_pct"],
        },
        "taluk_summary": [
            {
                "taluk": k,
                "total_applications": v["total"],
                "approved_applications": v["approved"],
                "pending_applications": v["pending"],
                "rejected_applications": v["rejected"],
                "trees_approved": v["trees_approved"],
                "saplings_required": v["saplings_required"],
                "saplings_planted": v["saplings_planted"],
            }
            for k, v in sorted_taluks
        ],
        "by_taluk": [
            {"taluk": k, "count": v["total"], **v} for k, v in sorted_taluks
        ],
        "charts": {
            "monthly_applications": [{"month": k, "applications": v} for k, v in sorted(monthly_counts.items())],
            "by_taluk": [{"taluk": k, "count": v["total"]} for k, v in sorted_taluks],
            "by_species": [{"species": k, "trees": v} for k, v in species_counts.most_common(8)],
            "by_land_classification": [{"classification": k, "count": v} for k, v in land_counts.most_common()],
        },
    }


@router.get("/notifications/unread-count")
def get_unread_notifications_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cnt = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .count()
    )
    return {"unread_count": cnt}


@router.get("/analytics/dashboard")
def get_dashboard_analytics(
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roles = set(user_role_codes(current_user))
    is_official = bool(roles.intersection({"ADMIN", "SUB_COLLECTOR", "TAHSILDAR", "VAO", "FOREST_OFFICER"}))

    app_q = (
        db.query(Application)
        .options(
            joinedload(Application.land_detail),
            joinedload(Application.trees),
            joinedload(Application.approval),
            joinedload(Application.removal),
            joinedload(Application.plantation).joinedload(PlantationRecord.saplings),
            joinedload(Application.inspections),
        )
        .filter(Application.mode == mode, Application.status != "DRAFT")
    )
    app_q = scope_applications_query(db, app_q, current_user)

    apps = app_q.all()
    total_apps = len(apps)
    approved_apps = sum(1 for a in apps if a.status == "APPROVED")
    rejected_apps = sum(1 for a in apps if a.status == "REJECTED")
    pending_apps = sum(1 for a in apps if a.status in ("SUBMITTED", "UNDER_REVIEW", "CLARIFICATION_REQUIRED"))
    inspection_pending = sum(1 for a in apps if a.current_stage == "FOREST_REVIEW" and a.status == "UNDER_REVIEW")

    trees_approved = sum(a.approval.permitted_tree_count for a in apps if a.approval and a.approval.decision == "APPROVED")
    verified_removals = sum(
        (a.removal.actual_removed_count or 0)
        for a in apps
        if a.removal and a.removal.verified_at is not None
    )

    saplings_required = sum(a.plantation.required_saplings for a in apps if a.plantation)
    saplings_planted = sum(a.plantation.planted_count for a in apps if a.plantation)
    all_saplings = [s for a in apps if a.plantation for s in a.plantation.saplings]
    verified_living = sum(
        1 for s in all_saplings if s.last_verified_at is not None and s.survival_status in ("ALIVE", "REPLACED")
    )
    verified_total_saplings = sum(1 for s in all_saplings if s.last_verified_at is not None)
    survival_rate = (
        round((verified_living / verified_total_saplings) * 100.0, 1)
        if verified_total_saplings > 0
        else None
    )

    satellite_alerts_count = db.query(SatelliteAlert).filter(SatelliteAlert.mode == mode).count() if is_official else 0

    monthly_counts: Counter = Counter()
    taluk_counts: Counter = Counter()
    species_counts: Counter = Counter()
    land_counts: Counter = Counter()
    stage_counts: Counter = Counter()

    for a in apps:
        if a.submitted_at:
            monthly_counts[a.submitted_at.strftime("%Y-%m")] += 1
        if a.land_detail:
            taluk_counts[a.land_detail.taluk] += 1
            land_counts[a.land_detail.land_classification] += 1
        for t in a.trees:
            species_counts[t.species.split("(")[0].strip()] += t.count
        stage_counts[a.current_stage] += 1

    return {
        "mode": mode,
        "kpis": {
            "total_applications": total_apps,
            "approved_applications": approved_apps,
            "pending_applications": pending_apps,
            "rejected_applications": rejected_apps,
            "inspection_pending": inspection_pending,
            "trees_approved_for_removal": trees_approved,
            "verified_removals": verified_removals,
            "saplings_required": saplings_required,
            "saplings_planted": saplings_planted,
            "verified_living_saplings": verified_living,
            "verified_survival_rate_pct": survival_rate,
            "satellite_alerts": satellite_alerts_count,
        },
        "charts": {
            "monthly_applications": [{"month": k, "applications": v} for k, v in sorted(monthly_counts.items())],
            "by_taluk": [{"taluk": k, "count": v} for k, v in taluk_counts.most_common()],
            "by_species": [{"species": k, "trees": v} for k, v in species_counts.most_common(8)],
            "by_land_classification": [{"classification": k, "count": v} for k, v in land_counts.most_common()],
            "pending_by_stage": [{"stage": k.replace("_", " "), "count": v} for k, v in stage_counts.items()],
        },
    }


@router.get("/admin/users")
def admin_list_users(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    users = db.query(User).options(joinedload(User.user_roles).joinedload(UserRole.role)).order_by(User.id).all()
    return [
        {
            "id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "mobile": u.mobile,
            "designation": u.designation,
            "department": u.department,
            "jurisdiction_id": u.jurisdiction_id,
            "is_active": u.is_active,
            "roles": user_role_codes(u),
        }
        for u in users
    ]


@router.post("/admin/users")
def admin_create_user(
    payload: AdminCreateUserRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.code == payload.role_code).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role code.")
    clean_email = payload.email.strip().lower()
    clean_mobile = payload.mobile.strip()
    if db.query(User.id).filter(User.email == clean_email).first():
        raise HTTPException(status_code=409, detail="This email address is already registered.")
    if db.query(User.id).filter(User.mobile == clean_mobile).first():
        raise HTTPException(status_code=409, detail="This mobile number is already registered.")

    user = User(
        full_name=payload.full_name.strip(),
        email=clean_email,
        mobile=clean_mobile,
        password_hash=hash_password(payload.password),
        designation=payload.designation,
        department=payload.department,
        jurisdiction_id=payload.jurisdiction_id,
        is_active=True,
    )
    try:
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id, assigned_by=current_user.id))
        record_audit_log(
            db,
            action="ADMIN_USER_CREATED",
            entity_type="User",
            entity_id=str(user.id),
            user_id=current_user.id,
            user_role="ADMIN",
            details={"role": payload.role_code, "email": user.email},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": user.id, "email": user.email, "role": payload.role_code}


@router.patch("/admin/users/{user_id}")
def admin_update_user(
    user_id: int,
    payload: AdminUpdateUserRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    user = db.query(User).options(joinedload(User.user_roles).joinedload(UserRole.role)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.mobile is not None and payload.mobile.strip() != user.mobile:
        clash = db.query(User).filter(User.mobile == payload.mobile.strip(), User.id != user.id).first()
        if clash:
            raise HTTPException(status_code=409, detail="Mobile number is already in use.")
        user.mobile = payload.mobile.strip()
    if payload.jurisdiction_id is not None:
        user.jurisdiction_id = payload.jurisdiction_id
    if payload.designation is not None:
        user.designation = payload.designation.strip() or None
    if payload.department is not None:
        user.department = payload.department.strip() or None
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="Cannot deactivate your own active admin account.")
        user.is_active = payload.is_active
    if payload.role_code is not None:
        new_role = db.query(Role).filter(Role.code == payload.role_code).first()
        if not new_role:
            raise HTTPException(status_code=400, detail="Invalid role code.")
        db.query(UserRole).filter(UserRole.user_id == user.id).delete()
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=new_role.id, assigned_by=current_user.id))

    record_audit_log(
        db,
        action="ADMIN_USER_UPDATED",
        entity_type="User",
        entity_id=str(user.id),
        user_id=current_user.id,
        user_role="ADMIN",
        details={"role_code": payload.role_code, "jurisdiction_id": payload.jurisdiction_id},
    )
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "mobile": user.mobile,
        "designation": user.designation,
        "department": user.department,
        "jurisdiction_id": user.jurisdiction_id,
        "is_active": user.is_active,
        "roles": user_role_codes(user),
    }


@router.patch("/admin/users/{user_id}/toggle")
def admin_toggle_user(
    user_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own active admin account.")
    user.is_active = not user.is_active
    record_audit_log(
        db,
        action="ADMIN_USER_TOGGLED",
        entity_type="User",
        entity_id=str(user.id),
        user_id=current_user.id,
        user_role="ADMIN",
        details={"is_active": user.is_active},
    )
    db.commit()
    return {"id": user.id, "is_active": user.is_active}


@router.get("/admin/workflow-rules")
def list_workflow_rules(
    current_user: User = Depends(require_roles("ADMIN", "SUB_COLLECTOR")),
    db: Session = Depends(get_db),
):
    rules = db.query(WorkflowRule).order_by(WorkflowRule.priority.asc()).all()
    return [
        {
            "id": r.id,
            "rule_name": r.rule_name,
            "description": r.description,
            "land_classification": r.land_classification,
            "species_category": r.species_category,
            "min_trees": r.min_trees,
            "max_trees": r.max_trees,
            "stage_sequence": r.stage_sequence,
            "competent_authority_role": r.competent_authority_role,
            "requires_forest_inspection": r.requires_forest_inspection,
            "plantation_ratio": r.plantation_ratio,
            "priority": r.priority,
            "is_active": r.is_active,
        }
        for r in rules
    ]


@router.post("/admin/workflow-rules")
def create_workflow_rule(
    payload: WorkflowRuleCreateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    if db.query(WorkflowRule).filter(WorkflowRule.rule_name == payload.rule_name.strip()).first():
        raise HTTPException(status_code=409, detail="Workflow rule with this name already exists.")
    if payload.priority is not None:
        conflict = (
            db.query(WorkflowRule)
            .filter(WorkflowRule.priority == payload.priority, WorkflowRule.is_active.is_(True))
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=409,
                detail=f"An active workflow rule with priority {payload.priority} already exists ({conflict.rule_name}).",
            )
    rule = WorkflowRule(**payload.model_dump(), is_active=True)
    db.add(rule)
    record_audit_log(
        db,
        action="WORKFLOW_RULE_CREATED",
        entity_type="WorkflowRule",
        entity_id=payload.rule_name,
        user_id=current_user.id,
        user_role="ADMIN",
        details={"competent_authority": payload.competent_authority_role, "ratio": payload.plantation_ratio},
    )
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "rule_name": rule.rule_name}


@router.patch("/admin/workflow-rules/{rule_id}/toggle")
def toggle_workflow_rule(
    rule_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    rule = db.query(WorkflowRule).filter(WorkflowRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    rule.is_active = not rule.is_active
    record_audit_log(
        db,
        action="WORKFLOW_RULE_TOGGLED",
        entity_type="WorkflowRule",
        entity_id=rule.rule_name,
        user_id=current_user.id,
        user_role="ADMIN",
        details={"is_active": rule.is_active},
    )
    db.commit()
    return {"id": rule.id, "is_active": rule.is_active}


@router.get("/admin/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, le=500),
    current_user: User = Depends(require_roles("ADMIN", "SUB_COLLECTOR")),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit).all()
    return [
        {
            "id": l.id,
            "user_id": l.user_id,
            "user_role": l.user_role,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details_json,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@router.get("/admin/settings")
def get_system_settings(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemSetting).order_by(SystemSetting.key).all()
    return [{"key": r.key, "value": r.value, "description": r.description} for r in rows]


@router.patch("/admin/settings/{key}")
def update_system_setting(
    key: str,
    payload: SystemSettingUpdateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    clean_key = key.strip()
    setting = db.query(SystemSetting).filter(SystemSetting.key == clean_key).first()
    prev_val = setting.value if setting else None
    if setting:
        setting.value = payload.value.strip()
        if payload.description is not None:
            setting.description = payload.description.strip()
    else:
        setting = SystemSetting(
            key=clean_key,
            value=payload.value.strip(),
            description=payload.description.strip() if payload.description else None,
        )
        db.add(setting)
    record_audit_log(
        db,
        action="SYSTEM_SETTING_UPDATED",
        entity_type="SystemSetting",
        entity_id=clean_key,
        user_id=current_user.id,
        user_role="ADMIN",
        details={"previous_value": prev_val, "new_value": setting.value},
    )
    db.commit()
    db.refresh(setting)
    return {"key": setting.key, "value": setting.value, "description": setting.description}


@router.get("/reports/export")
def export_report(
    report_type: str = Query(
        default="applications",
        pattern="^(applications|approvals|pending|removals|inspections|plantations|saplings|satellite_alerts|summary)$",
    ),
    format: str = Query(default="csv", pattern="^(csv|xlsx|pdf)$"),
    mode: str = Query(default="LIVE", pattern="^(LIVE|DEMO)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roles = set(user_role_codes(current_user))
    is_official = bool(roles.intersection({"ADMIN", "SUB_COLLECTOR", "TAHSILDAR", "VAO", "FOREST_OFFICER"}))

    headers: list[str] = []
    rows: list[list] = []
    title = f"{report_type.replace('_', ' ').title()} ({mode} MODE)"

    if report_type in ("applications", "pending", "approvals", "summary"):
        q = (
            db.query(Application)
            .options(joinedload(Application.land_detail), joinedload(Application.trees), joinedload(Application.approval))
            .filter(Application.mode == mode, Application.status != "DRAFT")
        )
        q = scope_applications_query(db, q, current_user)
        if report_type == "pending":
            q = q.filter(Application.status.in_(["SUBMITTED", "UNDER_REVIEW", "CLARIFICATION_REQUIRED"]))
        elif report_type == "approvals":
            q = q.filter(Application.status == "APPROVED")
        headers = ["Application ID", "Mode", "Taluk", "Village", "Survey No", "Species", "Count", "Status", "Stage"]
        for a in q.order_by(desc(Application.submitted_at)).all():
            rows.append([
                a.application_code,
                a.mode,
                a.land_detail.taluk if a.land_detail else "",
                a.land_detail.village if a.land_detail else "",
                a.land_detail.survey_number if a.land_detail else "",
                ", ".join(t.species for t in a.trees),
                sum(t.count for t in a.trees),
                a.status,
                a.current_stage,
            ])
    elif report_type == "removals":
        q = db.query(TreeRemoval).join(Application).filter(Application.mode == mode)
        q = scope_applications_query(db, q, current_user)
        headers = ["Application ID", "Approved Count", "Actual Removed", "Mismatch", "Compliance Status"]
        for r in q.all():
            rows.append([r.application.application_code, r.approved_count, r.actual_removed_count, r.mismatch_flagged, r.compliance_status])
    elif report_type == "inspections":
        if not is_official:
            raise HTTPException(status_code=403, detail="Inspection export is restricted to authorized officers.")
        q = db.query(Inspection).join(Application).filter(Application.mode == mode)
        q = scope_applications_query(db, q, current_user)
        headers = ["Application ID", "Species Verified", "Recommendation", "GPS Lat", "GPS Lng", "Synced At"]
        for ins in q.all():
            rows.append([ins.application.application_code, ins.species_verified, ins.recommendation, ins.gps_latitude, ins.gps_longitude, ins.synced_at])
    elif report_type == "plantations":
        q = db.query(PlantationRecord).join(Application).filter(PlantationRecord.mode == mode)
        q = scope_applications_query(db, q, current_user)
        headers = ["Application ID", "Required Saplings", "Planted Count", "Species", "Compliance Status"]
        for p in q.all():
            rows.append([p.application.application_code, p.required_saplings, p.planted_count, p.species_planted, p.compliance_status])
    elif report_type == "saplings":
        q = db.query(Sapling).join(PlantationRecord).join(Application).filter(Application.mode == mode)
        q = scope_applications_query(db, q, current_user)
        headers = ["Sapling ID", "Species", "Survival Status", "Verified At"]
        for s in q.all():
            rows.append([s.sapling_code, s.species, s.survival_status, s.last_verified_at])
    elif report_type == "satellite_alerts":
        if not is_official:
            raise HTTPException(status_code=403, detail="Satellite alert export is restricted to authorized officers.")
        headers = ["Alert ID", "Title", "Severity", "Status", "Lat", "Lng"]
        for al in db.query(SatelliteAlert).filter(SatelliteAlert.mode == mode).all():
            rows.append([al.id, al.title, al.severity, al.alert_status, al.latitude, al.longitude])

    filename = f"treeguard_{report_type}_{mode.lower()}.{format}"
    if format == "csv":
        content = generate_csv_bytes(headers, rows)
        media = "text/csv"
    elif format == "xlsx":
        content = generate_excel_bytes(report_type, headers, rows)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        content = generate_pdf_bytes(title, "Office of the Sub-Collector, Padmanabhapuram", headers, rows)
        media = "application/pdf"

    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/files/{kind}/{item_id}")
def download_private_file(
    kind: str,
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roles = set(user_role_codes(current_user))
    is_admin = "ADMIN" in roles

    rel_path: Optional[str] = None
    storage_provider = "LOCAL"
    storage_bucket: Optional[str] = None
    owner_id: Optional[int] = None
    app_obj: Optional[Application] = None
    filename = "file"
    media_type = "application/octet-stream"

    if kind == "document":
        doc = db.query(Document).options(joinedload(Document.application)).filter(Document.id == item_id).first()
        if doc:
            rel_path = doc.file_path
            storage_provider = doc.storage_provider
            storage_bucket = doc.storage_bucket
            app_obj = doc.application
            owner_id = app_obj.citizen_id if app_obj else doc.uploaded_by
            filename = doc.original_filename
            media_type = doc.mime_type or media_type
    elif kind == "tree_photo":
        photo = db.query(TreePhoto).options(joinedload(TreePhoto.application)).filter(TreePhoto.id == item_id).first()
        if photo:
            rel_path = photo.file_path
            storage_provider = photo.storage_provider
            storage_bucket = photo.storage_bucket
            app_obj = photo.application
            owner_id = app_obj.citizen_id if app_obj else photo.uploaded_by
            filename = photo.original_filename
            media_type = photo.mime_type or media_type
    elif kind == "inspection_photo":
        ip = (
            db.query(InspectionPhoto)
            .options(joinedload(InspectionPhoto.inspection).joinedload(Inspection.application))
            .filter(InspectionPhoto.id == item_id)
            .first()
        )
        if ip:
            rel_path = ip.file_path
            storage_provider = ip.storage_provider
            storage_bucket = ip.storage_bucket
            app_obj = ip.inspection.application if ip.inspection else None
            owner_id = app_obj.citizen_id if app_obj else None
            filename = ip.original_filename
    elif kind == "removal_evidence":
        ev = (
            db.query(RemovalEvidence)
            .options(joinedload(RemovalEvidence.removal).joinedload(TreeRemoval.application))
            .filter(RemovalEvidence.id == item_id)
            .first()
        )
        if ev:
            rel_path = ev.file_path
            storage_provider = ev.storage_provider
            storage_bucket = ev.storage_bucket
            app_obj = ev.removal.application if ev.removal else None
            owner_id = app_obj.citizen_id if app_obj else ev.uploaded_by
            filename = ev.original_filename
    else:
        raise HTTPException(status_code=400, detail="Invalid file kind.")

    if not rel_path:
        raise HTTPException(status_code=404, detail="File record not found.")

    if not is_admin:
        if app_obj is not None:
            if not user_can_access_application(db, app_obj, current_user):
                raise HTTPException(status_code=403, detail="Not authorized to access this private file.")
        elif owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to access this private file.")

    content, resolved_provider = read_private_file_bytes(
        rel_path, storage_provider=storage_provider, storage_bucket=storage_bucket
    )
    safe_name = filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Storage-Provider": resolved_provider,
        },
    )


@router.delete("/files/{kind}/{item_id}")
def delete_private_file(
    kind: str,
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roles = set(user_role_codes(current_user))
    is_admin = "ADMIN" in roles

    record = None
    owner_id: Optional[int] = None
    if kind == "document":
        record = db.query(Document).options(joinedload(Document.application)).filter(Document.id == item_id).first()
        if record:
            owner_id = record.application.citizen_id if record.application else record.uploaded_by
    elif kind == "tree_photo":
        record = db.query(TreePhoto).options(joinedload(TreePhoto.application)).filter(TreePhoto.id == item_id).first()
        if record:
            owner_id = record.application.citizen_id if record.application else record.uploaded_by
    elif kind == "inspection_photo":
        record = db.query(InspectionPhoto).options(joinedload(InspectionPhoto.inspection)).filter(InspectionPhoto.id == item_id).first()
        if record:
            owner_id = record.inspection.inspector_id if record.inspection else None
    elif kind == "removal_evidence":
        record = db.query(RemovalEvidence).filter(RemovalEvidence.id == item_id).first()
        if record:
            owner_id = record.uploaded_by
    else:
        raise HTTPException(status_code=400, detail="Invalid file kind.")

    if not record:
        raise HTTPException(status_code=404, detail="File record not found.")
    if not is_admin and owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this file.")

    deletion_res = delete_stored_file(
        record.file_path,
        storage_provider=record.storage_provider,
        storage_bucket=record.storage_bucket,
    )
    db.delete(record)
    record_audit_log(
        db,
        action="PRIVATE_FILE_DELETED",
        entity_type=kind,
        entity_id=str(item_id),
        user_id=current_user.id,
        details=deletion_res,
    )
    db.commit()
    return {"deleted": True, **deletion_res}


