import os
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.entities import (
    ApplicantDetail,
    Application,
    Approval,
    AuditLog,
    ChangeDetectionResult,
    GisLayer,
    Inspection,
    Jurisdiction,
    LandDetail,
    Notification,
    OfficerAssignment,
    PlantationRecord,
    Role,
    Sapling,
    SaplingUpdate,
    SatelliteAlert,
    SatelliteImage,
    SatelliteMonitoringArea,
    SystemSetting,
    Tree,
    TreeRemoval,
    User,
    UserRole,
    WorkflowHistory,
    WorkflowRule,
)


def wkt_point(lat: float, lng: float) -> str:
    return f"SRID=4326;POINT({lng} {lat})"


def wkt_polygon(coords: list[list[float]]) -> str:
    ring = ", ".join(f"{pt[0]} {pt[1]}" for pt in coords)
    return f"SRID=4326;POLYGON(({ring}))"


def seed_database(db: Session, include_demo: bool = False) -> None:
    default_password = os.getenv("SEED_DEFAULT_PASSWORD", "TreeGuard@2026")

    # 1. Roles
    role_defs = [
        ("CITIZEN", "Citizen / Applicant", "Applies for tree-cutting permissions and tracks lifecycle."),
        ("VAO", "Village Administrative Officer", "Verifies land, survey numbers, and local records."),
        ("TAHSILDAR", "Tahsildar", "Reviews revenue records, land classification, and delegated approvals."),
        ("FOREST_OFFICER", "Forest Department / Field Officer", "Conducts GPS field inspections, removal & plantation verification."),
        ("SUB_COLLECTOR", "Sub-Collector / Approving Authority", "Competent statutory authority for final permission decisions."),
        ("ADMIN", "System / District Administrator", "Manages users, jurisdictions, workflow rules, GIS, and satellite alerts."),
    ]
    roles_map: dict[str, Role] = {}
    for code, name, desc in role_defs:
        role = db.query(Role).filter(Role.code == code).first()
        if not role:
            role = Role(code=code, name=name, description=desc)
            db.add(role)
            db.flush()
        roles_map[code] = role

    # 2. Jurisdictions (Kanniyakumari / Padmanabhapuram Subdivision)
    jurisdiction_defs = [
        ("Kanniyakumari", "Kalkulam", "Padmanabhapuram", "Padmanabhapuram"),
        ("Kanniyakumari", "Kalkulam", "Thuckalay", "Padmanabhapuram"),
        ("Kanniyakumari", "Kalkulam", "Eraniel", "Padmanabhapuram"),
        ("Kanniyakumari", "Thiruvattar", "Kulasekharam", "Padmanabhapuram"),
        ("Kanniyakumari", "Thiruvattar", "Pechiparai", "Padmanabhapuram"),
        ("Kanniyakumari", "Vilavancode", "Kuzhithurai", "Padmanabhapuram"),
        ("Kanniyakumari", "Killiyoor", "Killiyoor", "Padmanabhapuram"),
        ("Kanniyakumari", "Agastheeswaram", "Nagercoil", "Nagercoil"),
    ]
    jur_map: dict[str, Jurisdiction] = {}
    for dist, taluk, village, subdiv in jurisdiction_defs:
        jur = (
            db.query(Jurisdiction)
            .filter(
                Jurisdiction.district == dist,
                Jurisdiction.taluk == taluk,
                Jurisdiction.village == village,
            )
            .first()
        )
        if not jur:
            jur = Jurisdiction(
                district=dist,
                taluk=taluk,
                village=village,
                subdivision=subdiv,
                is_sample_boundary=True,
            )
            db.add(jur)
            db.flush()
        jur_map[village] = jur

    # 3. Users — ONLY seed test/demo accounts when include_demo=True (never in LIVE production).
    users_map: dict[str, User] = {}
    if include_demo:
        users_defs = [
            ("Arunachalam Nair", "citizen@treeguard.gov.in", "9443001001", "CITIZEN", "Padmanabhapuram", "Landowner", "Public"),
            ("Meenakshi Sundaram", "vao@treeguard.gov.in", "9443001002", "VAO", "Padmanabhapuram", "Village Administrative Officer", "Revenue Dept"),
            ("Karthikeyan R.", "tahsildar@treeguard.gov.in", "9443001003", "TAHSILDAR", "Thuckalay", "Tahsildar - Kalkulam", "Revenue Dept"),
            ("Dr. Selvamani K.", "forest@treeguard.gov.in", "9443001004", "FOREST_OFFICER", "Kulasekharam", "Forest Range Officer", "Forest Dept"),
            ("Sub-Collector Office", "subcollector@treeguard.gov.in", "9443001005", "SUB_COLLECTOR", "Padmanabhapuram", "Sub-Collector", "Office of the Sub-Collector"),
            ("District Admin", "admin@treeguard.gov.in", "9443001006", "ADMIN", "Padmanabhapuram", "District Nodal Officer", "District Administration"),
        ]
        for full_name, email, mobile, role_code, village, desig, dept in users_defs:
            user = db.query(User).filter(User.email == email).first()
            if not user:
                user = User(
                    full_name=full_name,
                    email=email,
                    mobile=mobile,
                    password_hash=hash_password(default_password),
                    address=f"{village}, Kanniyakumari District, Tamil Nadu",
                    designation=desig,
                    department=dept,
                    jurisdiction_id=jur_map[village].id,
                    is_active=True,
                )
                db.add(user)
                db.flush()
                db.add(UserRole(user_id=user.id, role_id=roles_map[role_code].id))
                db.flush()
            users_map[role_code] = user
    else:
        bootstrap_email = (os.getenv("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
        bootstrap_pw = (os.getenv("BOOTSTRAP_ADMIN_PASSWORD") or "").strip()
        if bootstrap_email and len(bootstrap_pw) >= 8:
            existing_admin = (
                db.query(User)
                .join(UserRole, UserRole.user_id == User.id)
                .filter(UserRole.role_id == roles_map["ADMIN"].id)
                .first()
            )
            if not existing_admin:
                admin_user = User(
                    full_name=os.getenv("BOOTSTRAP_ADMIN_NAME", "District Nodal Officer").strip(),
                    email=bootstrap_email,
                    mobile=os.getenv("BOOTSTRAP_ADMIN_MOBILE", "9443001099").strip(),
                    password_hash=hash_password(bootstrap_pw),
                    address="Padmanabhapuram, Kanniyakumari District, Tamil Nadu",
                    designation="District Nodal Officer",
                    department="District Administration",
                    jurisdiction_id=jur_map["Padmanabhapuram"].id,
                    is_active=True,
                )
                db.add(admin_user)
                db.flush()
                db.add(UserRole(user_id=admin_user.id, role_id=roles_map["ADMIN"].id))
                db.flush()
                users_map["ADMIN"] = admin_user

    # 4. Configurable Workflow Rules
    if db.query(WorkflowRule).count() == 0:
        rules = [
            WorkflowRule(
                rule_name="Scheduled / Protected Timber Species",
                description="Teak, Rosewood, Sandalwood, or Heritage species require full multi-tier VAO, Tahsildar, Forest Inspection, and Sub-Collector decision.",
                land_classification=None,
                species_category="SCHEDULED",
                min_trees=1,
                max_trees=None,
                stage_sequence=["VAO_VERIFICATION", "TAHSILDAR_REVIEW", "FOREST_REVIEW", "SUB_COLLECTOR_DECISION"],
                competent_authority_role="SUB_COLLECTOR",
                requires_forest_inspection=True,
                plantation_ratio=10,
                priority=10,
                is_active=True,
            ),
            WorkflowRule(
                rule_name="Government / Revenue Poramboke Land",
                description="All trees on Revenue Poramboke, Tank Bund, or Road Margin land require Forest verification and Sub-Collector approval.",
                land_classification="Government Poramboke",
                species_category=None,
                min_trees=1,
                max_trees=None,
                stage_sequence=["VAO_VERIFICATION", "TAHSILDAR_REVIEW", "FOREST_REVIEW", "SUB_COLLECTOR_DECISION"],
                competent_authority_role="SUB_COLLECTOR",
                requires_forest_inspection=True,
                plantation_ratio=10,
                priority=20,
                is_active=True,
            ),
            WorkflowRule(
                rule_name="Patta Land – Bulk Removal (>= 5 Trees)",
                description="Bulk felling of 5 or more trees on private Patta land escalates through Forest inspection to Sub-Collector.",
                land_classification="Patta Land",
                species_category=None,
                min_trees=5,
                max_trees=None,
                stage_sequence=["VAO_VERIFICATION", "TAHSILDAR_REVIEW", "FOREST_REVIEW", "SUB_COLLECTOR_DECISION"],
                competent_authority_role="SUB_COLLECTOR",
                requires_forest_inspection=True,
                plantation_ratio=5,
                priority=30,
                is_active=True,
            ),
            WorkflowRule(
                rule_name="Patta Land – Delegated Small Non-Scheduled (1–4 Trees)",
                description="Up to 4 non-scheduled trees on verified Patta land can be decided at Tahsildar delegated level after VAO check.",
                land_classification="Patta Land",
                species_category="NON_SCHEDULED",
                min_trees=1,
                max_trees=4,
                stage_sequence=["VAO_VERIFICATION", "TAHSILDAR_REVIEW"],
                competent_authority_role="TAHSILDAR",
                requires_forest_inspection=False,
                plantation_ratio=3,
                priority=40,
                is_active=True,
            ),
        ]
        db.add_all(rules)
        db.flush()

    default_rule = db.query(WorkflowRule).order_by(WorkflowRule.priority.asc()).first()

    # 5. System Settings
    settings_defs = [
        ("default_plantation_ratio", "5", "Default compensatory saplings required per felled tree when not overridden."),
        ("inspection_sla_days", "7", "Target turnaround days for field inspection completion."),
        ("district_name", "Kanniyakumari", "Primary operational district."),
        ("subdivision_office", "Office of the Sub-Collector, Padmanabhapuram", "Issuing government office."),
    ]
    for key, val, desc in settings_defs:
        if not db.query(SystemSetting).filter(SystemSetting.key == key).first():
            db.add(SystemSetting(key=key, value=val, description=desc))

    # 6. Sample GIS Layer (explicitly marked is_sample=True)
    if include_demo and db.query(GisLayer).count() == 0:
        sample_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Sample Padmanabhapuram Revenue Zone",
                        "taluk": "Kalkulam",
                        "classification": "Mixed Patta & Institutional Zone (SAMPLE)",
                        "note": "Illustrative boundary only — import official FMB/revenue GeoJSON for statutory boundaries.",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [77.310, 8.238],
                                [77.345, 8.238],
                                [77.345, 8.268],
                                [77.310, 8.268],
                                [77.310, 8.238],
                            ]
                        ],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Sample Pechiparai Eco-Sensitive Buffer",
                        "taluk": "Thiruvattar",
                        "classification": "Forest Fringe Buffer (SAMPLE)",
                        "note": "Illustrative buffer zone only — verify with official Forest Working Plan GeoJSON.",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [77.285, 8.425],
                                [77.330, 8.425],
                                [77.330, 8.460],
                                [77.285, 8.460],
                                [77.285, 8.425],
                            ]
                        ],
                    },
                },
            ],
        }
        db.add(
            GisLayer(
                layer_name="Sample Kanniyakumari Reference Zones (DEMO/SAMPLE)",
                layer_type="LAND_CLASSIFICATION",
                source_label="Sample Illustrative Layer (Not Official FMB)",
                is_sample=True,
                geojson_data=sample_geojson,
                uploaded_by=users_map["ADMIN"].id,
                is_active=True,
            )
        )

    # 7. DEMO MODE Sample Applications (strictly isolated with mode='DEMO')
    if include_demo and db.query(Application).filter(Application.mode == "DEMO").count() == 0:
        now = datetime.now(timezone.utc)
        demo_apps = [
            {
                "code": "TG-DEMO-2026-0001",
                "status": "APPROVED",
                "stage": "PLANTATION_MONITORING",
                "lat": 8.2512,
                "lng": 77.3264,
                "village": "Padmanabhapuram",
                "taluk": "Kalkulam",
                "survey": "214/3A",
                "land_class": "Patta Land",
                "species": "Tectona grandis (Teak)",
                "local_name": "Thekku",
                "count": 2,
                "reason": "Leaning dangerously over residential roof structure",
                "days_ago": 28,
            },
            {
                "code": "TG-DEMO-2026-0002",
                "status": "UNDER_REVIEW",
                "stage": "FOREST_REVIEW",
                "lat": 8.3180,
                "lng": 77.2925,
                "village": "Kulasekharam",
                "taluk": "Thiruvattar",
                "survey": "108/1B",
                "land_class": "Government Poramboke",
                "species": "Artocarpus heterophyllus (Jackfruit)",
                "local_name": "Pala",
                "count": 3,
                "reason": "Road widening alignment near culvert",
                "days_ago": 9,
            },
            {
                "code": "TG-DEMO-2026-0003",
                "status": "UNDER_REVIEW",
                "stage": "VAO_VERIFICATION",
                "lat": 8.2415,
                "lng": 77.3190,
                "village": "Thuckalay",
                "taluk": "Kalkulam",
                "survey": "89/4",
                "land_class": "Patta Land",
                "species": "Cocos nucifera (Coconut)",
                "local_name": "Thennai",
                "count": 4,
                "reason": "Root rot disease and cyclone hazard near school compound",
                "days_ago": 3,
            },
            {
                "code": "TG-DEMO-2026-0004",
                "status": "UNDER_REVIEW",
                "stage": "SUB_COLLECTOR_DECISION",
                "lat": 8.3021,
                "lng": 77.2248,
                "village": "Kuzhithurai",
                "taluk": "Vilavancode",
                "survey": "412/2C",
                "land_class": "Patta Land",
                "species": "Swietenia mahagoni (Mahogany)",
                "local_name": "Mahogany",
                "count": 6,
                "reason": "Authorized institutional building expansion",
                "days_ago": 15,
            },
            {
                "code": "TG-DEMO-2026-0005",
                "status": "REJECTED",
                "stage": "CLOSED",
                "lat": 8.4395,
                "lng": 77.3082,
                "village": "Pechiparai",
                "taluk": "Thiruvattar",
                "survey": "55/1",
                "land_class": "Government Poramboke",
                "species": "Dalbergia latifolia (Rosewood)",
                "local_name": "Eetti",
                "count": 2,
                "reason": "Clearing for private driveway access",
                "days_ago": 21,
            },
        ]

        created_apps: dict[str, Application] = {}
        for item in demo_apps:
            app_obj = Application(
                application_code=item["code"],
                citizen_id=users_map["CITIZEN"].id,
                jurisdiction_id=jur_map[item["village"]].id,
                workflow_rule_id=default_rule.id if default_rule else None,
                mode="DEMO",
                status=item["status"],
                current_stage=item["stage"],
                stage_sequence=[
                    "VAO_VERIFICATION",
                    "TAHSILDAR_REVIEW",
                    "FOREST_REVIEW",
                    "SUB_COLLECTOR_DECISION",
                ],
                competent_authority_role="SUB_COLLECTOR",
                latitude=item["lat"],
                longitude=item["lng"],
                location=wkt_point(item["lat"], item["lng"]),
                declaration_accepted=True,
                submitted_at=now - timedelta(days=item["days_ago"]),
            )
            db.add(app_obj)
            db.flush()
            created_apps[item["code"]] = app_obj

            db.add(
                ApplicantDetail(
                    application_id=app_obj.id,
                    applicant_name="Arunachalam Nair (Sample)",
                    applicant_type="Individual Landowner" if item["land_class"] == "Patta Land" else "Public Works Institution",
                    mobile="9443001001",
                    email="citizen@treeguard.gov.in",
                    address=f"{item['village']}, {item['taluk']} Taluk, Kanniyakumari",
                )
            )
            db.add(
                LandDetail(
                    application_id=app_obj.id,
                    district="Kanniyakumari",
                    taluk=item["taluk"],
                    village=item["village"],
                    survey_number=item["survey"],
                    subdivision_number="1",
                    land_classification=item["land_class"],
                    ownership_details="Sample Patta / Revenue record entry for demonstration mode.",
                )
            )
            db.add(
                Tree(
                    application_id=app_obj.id,
                    species=item["species"],
                    local_name=item["local_name"],
                    count=item["count"],
                    approximate_age_years=22,
                    condition="Mature / Hazardous Lean" if item["status"] == "APPROVED" else "Healthy Mature",
                    reason_for_removal=item["reason"],
                    additional_explanation="Sample DEMO record demonstrating end-to-end lifecycle.",
                )
            )
            db.add(
                WorkflowHistory(
                    application_id=app_obj.id,
                    stage="APPLICATION_SUBMITTED",
                    action="SUBMITTED",
                    actor_id=users_map["CITIZEN"].id,
                    actor_role="CITIZEN",
                    remarks="Sample application submitted in DEMO mode.",
                    created_at=now - timedelta(days=item["days_ago"]),
                )
            )
            # Assign officers for active workflow stages
            for rcode in ("VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR"):
                db.add(
                    OfficerAssignment(
                        application_id=app_obj.id,
                        officer_id=users_map[rcode].id,
                        role_code=rcode,
                        assigned_by=users_map["ADMIN"].id,
                    )
                )

        # Add full lifecycle records for DEMO-0001 (Approved -> Removed -> Plantation -> Saplings)
        app1 = created_apps["TG-DEMO-2026-0001"]
        db.add_all(
            [
                WorkflowHistory(
                    application_id=app1.id,
                    stage="VAO_VERIFICATION",
                    action="FORWARDED",
                    actor_id=users_map["VAO"].id,
                    actor_role="VAO",
                    remarks="Patta and survey number 214/3A verified.",
                    created_at=now - timedelta(days=26),
                ),
                WorkflowHistory(
                    application_id=app1.id,
                    stage="TAHSILDAR_REVIEW",
                    action="FORWARDED",
                    actor_id=users_map["TAHSILDAR"].id,
                    actor_role="TAHSILDAR",
                    remarks="Revenue records confirmed. Forwarded for Forest field inspection.",
                    created_at=now - timedelta(days=24),
                ),
                WorkflowHistory(
                    application_id=app1.id,
                    stage="FOREST_REVIEW",
                    action="INSPECTED_AND_RECOMMENDED",
                    actor_id=users_map["FOREST_OFFICER"].id,
                    actor_role="FOREST_OFFICER",
                    remarks="2 Teak trees confirmed leaning toward tiled roof; recommended conditional removal with 1:10 compensatory planting.",
                    created_at=now - timedelta(days=20),
                ),
                WorkflowHistory(
                    application_id=app1.id,
                    stage="SUB_COLLECTOR_DECISION",
                    action="APPROVED",
                    actor_id=users_map["SUB_COLLECTOR"].id,
                    actor_role="SUB_COLLECTOR",
                    remarks="Approved for 2 trees with mandatory 20 native saplings planted within 30 days.",
                    created_at=now - timedelta(days=18),
                ),
            ]
        )

        db.add(
            Inspection(
                application_id=app1.id,
                inspector_id=users_map["FOREST_OFFICER"].id,
                gps_latitude=8.2513,
                gps_longitude=77.3265,
                gps_accuracy_meters=4.5,
                location=wkt_point(8.2513, 77.3265),
                species_verified="Tectona grandis (Teak)",
                health_observations="Root plate partially lifted on west side; structural lean 18 degrees.",
                land_observations="Verified Patta homestead boundary in Padmanabhapuram.",
                remarks="Removal justified on safety grounds; compensatory plantation mandatory.",
                recommendation="APPROVE_WITH_CONDITIONS",
                captured_at=now - timedelta(days=20),
                synced_at=now - timedelta(days=20),
            )
        )

        db.add(
            Approval(
                application_id=app1.id,
                authority_id=users_map["SUB_COLLECTOR"].id,
                authority_role="SUB_COLLECTOR",
                decision="APPROVED",
                permitted_tree_count=2,
                conditions="1. Felling permitted only between 07:00 and 17:00. 2. Plant 20 native saplings (Neem/Pungam/Mahogany) and submit survival updates.",
                reason="Verified residential safety hazard after VAO, Tahsildar, and Forest Range Officer field verification.",
                required_saplings=20,
                plantation_deadline=now + timedelta(days=30),
                decided_at=now - timedelta(days=18),
            )
        )

        db.add(
            TreeRemoval(
                application_id=app1.id,
                approved_count=2,
                approved_species="Tectona grandis (Teak)",
                actual_removed_count=2,
                removal_date=now - timedelta(days=14),
                gps_latitude=8.2512,
                gps_longitude=77.3264,
                location=wkt_point(8.2512, 77.3264),
                compliance_status="VERIFIED_COMPLIANT",
                mismatch_flagged=False,
                verified_by=users_map["FOREST_OFFICER"].id,
                verified_at=now - timedelta(days=13),
                remarks="2 permitted Teak trees removed cleanly; count matches approval.",
            )
        )

        plantation = PlantationRecord(
            application_id=app1.id,
            mode="DEMO",
            required_saplings=20,
            planted_count=20,
            species_planted="Azadirachta indica (Neem) & Pongamia pinnata",
            planting_date=now - timedelta(days=10),
            gps_latitude=8.2520,
            gps_longitude=77.3271,
            location=wkt_point(8.2520, 77.3271),
            compliance_status="ACTIVE_MONITORING",
            verified_by=users_map["FOREST_OFFICER"].id,
        )
        db.add(plantation)
        db.flush()

        statuses = (
            ["ALIVE"] * 15
            + ["REPLACED"] * 2
            + ["NEEDS_INSPECTION"] * 2
            + ["DEAD"] * 1
        )
        for idx, st in enumerate(statuses, start=1):
            slat = 8.2520 + (idx % 5) * 0.00012
            slng = 77.3271 + (idx // 5) * 0.00012
            sap = Sapling(
                plantation_id=plantation.id,
                sapling_code=f"SAP-DEMO-0001-{idx:02d}",
                species="Azadirachta indica (Neem)" if idx % 2 == 1 else "Pongamia pinnata (Pungam)",
                gps_latitude=slat,
                gps_longitude=slng,
                location=wkt_point(slat, slng),
                survival_status=st,
                last_verified_at=now - timedelta(days=2),
                last_verified_by=users_map["FOREST_OFFICER"].id,
            )
            db.add(sap)
            db.flush()
            db.add(
                SaplingUpdate(
                    sapling_id=sap.id,
                    status=st,
                    height_cm=68.0 if st == "ALIVE" else 42.0,
                    notes=f"Sample field check recorded status: {st}",
                    updated_by=users_map["FOREST_OFFICER"].id,
                    verified_by_officer=True,
                )
            )

        # Also add workflow history for DEMO-0004 (awaiting Sub-Collector decision)
        app4 = created_apps["TG-DEMO-2026-0004"]
        db.add_all(
            [
                WorkflowHistory(
                    application_id=app4.id,
                    stage="VAO_VERIFICATION",
                    action="FORWARDED",
                    actor_id=users_map["VAO"].id,
                    actor_role="VAO",
                    remarks="Survey 412/2C institutional deed verified.",
                    created_at=now - timedelta(days=12),
                ),
                WorkflowHistory(
                    application_id=app4.id,
                    stage="TAHSILDAR_REVIEW",
                    action="FORWARDED",
                    actor_id=users_map["TAHSILDAR"].id,
                    actor_role="TAHSILDAR",
                    remarks="Forwarded for Forest inspection (>5 trees).",
                    created_at=now - timedelta(days=9),
                ),
                WorkflowHistory(
                    application_id=app4.id,
                    stage="FOREST_REVIEW",
                    action="INSPECTED_AND_RECOMMENDED",
                    actor_id=users_map["FOREST_OFFICER"].id,
                    actor_role="FOREST_OFFICER",
                    remarks="6 Mahogany trees measured; 30 compensatory saplings recommended.",
                    created_at=now - timedelta(days=5),
                ),
            ]
        )

        # Sample Satellite Monitoring Area & Potential Vegetation Change Alert (DEMO mode)
        area_coords = [
            [77.288, 8.428],
            [77.318, 8.428],
            [77.318, 8.452],
            [77.288, 8.452],
            [77.288, 8.428],
        ]
        area = SatelliteMonitoringArea(
            name="Pechiparai Watershed Buffer (DEMO)",
            taluk="Thiruvattar",
            mode="DEMO",
            geojson_polygon={"type": "Polygon", "coordinates": [area_coords]},
            boundary=wkt_polygon(area_coords),
            is_active=True,
        )
        db.add(area)
        db.flush()

        img_before = SatelliteImage(
            area_id=area.id,
            mode="DEMO",
            provider="Copernicus Sentinel-2 L2A (DEMO SAMPLE)",
            acquisition_date=now - timedelta(days=65),
            cloud_cover_pct=4.2,
            ndvi_mean=0.71,
            ndvi_min=0.28,
            ndvi_max=0.88,
            is_real_data=False,
        )
        img_after = SatelliteImage(
            area_id=area.id,
            mode="DEMO",
            provider="Copernicus Sentinel-2 L2A (DEMO SAMPLE)",
            acquisition_date=now - timedelta(days=5),
            cloud_cover_pct=6.1,
            ndvi_mean=0.58,
            ndvi_min=0.14,
            ndvi_max=0.84,
            is_real_data=False,
        )
        db.add_all([img_before, img_after])
        db.flush()

        patch_coords = [
            [77.299, 8.438],
            [77.305, 8.438],
            [77.305, 8.443],
            [77.299, 8.443],
            [77.299, 8.438],
        ]
        cdr = ChangeDetectionResult(
            area_id=area.id,
            before_image_id=img_before.id,
            after_image_id=img_after.id,
            mode="DEMO",
            ndvi_delta_mean=-0.13,
            potential_change_area_ha=1.84,
            affected_geojson={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "classification": "POTENTIAL VEGETATION CHANGE",
                            "ndvi_drop": -0.24,
                            "area_ha": 1.84,
                            "mode": "DEMO",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [patch_coords],
                        },
                    }
                ],
            },
            classification_label="POTENTIAL VEGETATION CHANGE",
        )
        db.add(cdr)
        db.flush()

        db.add(
            SatelliteAlert(
                change_result_id=cdr.id,
                area_id=area.id,
                mode="DEMO",
                title="Potential Vegetation Change — Pechiparai Buffer Sector B (DEMO)",
                severity="MEDIUM",
                latitude=8.4405,
                longitude=77.3020,
                location=wkt_point(8.4405, 77.3020),
                alert_status="OPEN",
                assigned_officer_id=users_map["FOREST_OFFICER"].id,
            )
        )

        # Sample Notifications & Audit Log
        db.add_all(
            [
                Notification(
                    user_id=users_map["CITIZEN"].id,
                    application_id=app1.id,
                    notification_type="APPLICATION_APPROVED",
                    title="Permission Approved (TG-DEMO-2026-0001)",
                    message="Sub-Collector approved removal of 2 Teak trees subject to 20 compensatory saplings.",
                    is_read=False,
                ),
                Notification(
                    user_id=users_map["FOREST_OFFICER"].id,
                    application_id=None,
                    notification_type="SATELLITE_CHANGE_ALERT",
                    title="Potential Vegetation Change Alert (DEMO)",
                    message="Sentinel-2 NDVI delta (-0.24) detected in Pechiparai Buffer Sector B. Ground verification required.",
                    is_read=False,
                ),
                AuditLog(
                    user_id=users_map["ADMIN"].id,
                    user_role="ADMIN",
                    action="SEED_DEMO_DATA",
                    entity_type="System",
                    entity_id="DEMO_INIT",
                    details_json={"note": "Initialized DEMO records and Kanniyakumari jurisdictions."},
                ),
            ]
        )

    db.commit()


if __name__ == "__main__":
    import sys

    include_demo_flag = "--include-demo" in sys.argv
    session = SessionLocal()
    try:
        seed_database(session, include_demo=include_demo_flag)
        print(f"SEED_COMPLETED_SUCCESSFULLY (include_demo={include_demo_flag})")
    finally:
        session.close()
