from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.entities import (
    Application,
    Jurisdiction,
    OfficerAssignment,
    Role,
    User,
    UserRole,
    WorkflowRule,
)

SCHEDULED_KEYWORDS = ("teak", "tectona", "rosewood", "dalbergia", "sandal", "santalum", "ebony")

STAGE_ROLE_MAP = {
    "VAO_VERIFICATION": "VAO",
    "TAHSILDAR_REVIEW": "TAHSILDAR",
    "FOREST_REVIEW": "FOREST_OFFICER",
    "SUB_COLLECTOR_DECISION": "SUB_COLLECTOR",
}


def classify_species_category(species_names: list[str]) -> str:
    joined = " ".join(s.lower() for s in species_names)
    for kw in SCHEDULED_KEYWORDS:
        if kw in joined:
            return "SCHEDULED"
    return "NON_SCHEDULED"


def resolve_workflow_rule(
    db: Session,
    land_classification: str,
    species_names: list[str],
    total_trees: int,
) -> WorkflowRule:
    species_cat = classify_species_category(species_names)
    rules = (
        db.query(WorkflowRule)
        .filter(WorkflowRule.is_active.is_(True))
        .order_by(WorkflowRule.priority.asc(), WorkflowRule.id.asc())
        .all()
    )
    for rule in rules:
        if rule.land_classification and rule.land_classification.lower() != land_classification.lower():
            continue
        if rule.species_category and rule.species_category.upper() != species_cat:
            continue
        if total_trees < rule.min_trees:
            continue
        if rule.max_trees is not None and total_trees > rule.max_trees:
            continue
        return rule

    # Fallback safe multi-tier rule if no custom rule matches
    if rules:
        return rules[0]
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="No active workflow rules configured.",
    )


def assign_jurisdiction_officers(
    db: Session,
    application: Application,
    stage_sequence: list[str],
    jurisdiction_id: Optional[int],
) -> list[int]:
    assigned_user_ids: list[int] = []
    roles_needed = {STAGE_ROLE_MAP[s] for s in stage_sequence if s in STAGE_ROLE_MAP}

    for role_code in roles_needed:
        role = db.query(Role).filter(Role.code == role_code).first()
        if not role:
            continue
        # Prefer active officer in the exact jurisdiction, otherwise any active officer with that role
        officer = None
        if jurisdiction_id:
            officer = (
                db.query(User)
                .join(UserRole, UserRole.user_id == User.id)
                .filter(
                    UserRole.role_id == role.id,
                    User.is_active.is_(True),
                    User.jurisdiction_id == jurisdiction_id,
                )
                .first()
            )
        if not officer:
            officer = (
                db.query(User)
                .join(UserRole, UserRole.user_id == User.id)
                .filter(UserRole.role_id == role.id, User.is_active.is_(True))
                .first()
            )
        if officer:
            db.add(
                OfficerAssignment(
                    application_id=application.id,
                    officer_id=officer.id,
                    role_code=role_code,
                    is_active=True,
                )
            )
            assigned_user_ids.append(officer.id)
    db.flush()
    return assigned_user_ids


def get_next_stage(stage_sequence: list[str], current_stage: str) -> Optional[str]:
    if current_stage not in stage_sequence:
        return None
    idx = stage_sequence.index(current_stage)
    if idx + 1 < len(stage_sequence):
        return stage_sequence[idx + 1]
    return None
