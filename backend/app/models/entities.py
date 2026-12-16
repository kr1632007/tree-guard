from datetime import datetime, timezone
from typing import Optional
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user_roles: Mapped[list["UserRole"]] = relationship(back_populates="role")


class Jurisdiction(Base):
    __tablename__ = "jurisdictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    district: Mapped[str] = mapped_column(String(100), nullable=False, default="Kanniyakumari")
    taluk: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    village: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    subdivision: Mapped[str] = mapped_column(String(120), nullable=False, default="Padmanabhapuram")
    boundary: Mapped[Optional[object]] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    is_sample_boundary: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("district", "taluk", "village", name="uq_jurisdiction_dtv"),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    mobile: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[Optional[str]] = mapped_column(Text)
    designation: Mapped[Optional[str]] = mapped_column(String(120))
    department: Mapped[Optional[str]] = mapped_column(String(150))
    jurisdiction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jurisdictions.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user_roles: Mapped[list["UserRole"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", foreign_keys="UserRole.user_id"
    )
    jurisdiction: Mapped[Optional["Jurisdiction"]] = relationship()


class UserRole(Base):
    __tablename__ = "user_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="user_roles", foreign_keys=[user_id])
    role: Mapped["Role"] = relationship(back_populates="user_roles")

    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_role"),)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RefreshTokenSession(Base):
    __tablename__ = "refresh_token_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jti_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorkflowRule(Base):
    __tablename__ = "workflow_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    land_classification: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    species_category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    min_trees: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_trees: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stage_sequence: Mapped[list] = mapped_column(JSON, nullable=False)
    competent_authority_role: Mapped[str] = mapped_column(String(40), nullable=False, default="SUB_COLLECTOR")
    requires_forest_inspection: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    plantation_ratio: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    client_submission_uuid: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True, index=True)
    citizen_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    jurisdiction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jurisdictions.id"), nullable=True)
    workflow_rule_id: Mapped[Optional[int]] = mapped_column(ForeignKey("workflow_rules.id"), nullable=True)
    mode: Mapped[str] = mapped_column(
        SAEnum("LIVE", "DEMO", name="data_mode_enum"), nullable=False, default="LIVE", index=True
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="SUBMITTED", index=True)
    current_stage: Mapped[str] = mapped_column(String(50), nullable=False, default="VAO_VERIFICATION", index=True)
    stage_sequence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    competent_authority_role: Mapped[str] = mapped_column(String(40), nullable=False, default="SUB_COLLECTOR")
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[object] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=True), nullable=False
    )
    declaration_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    citizen: Mapped["User"] = relationship(foreign_keys=[citizen_id])
    jurisdiction: Mapped[Optional["Jurisdiction"]] = relationship()
    workflow_rule: Mapped[Optional["WorkflowRule"]] = relationship()
    applicant_detail: Mapped[Optional["ApplicantDetail"]] = relationship(
        back_populates="application", uselist=False, cascade="all, delete-orphan"
    )
    land_detail: Mapped[Optional["LandDetail"]] = relationship(
        back_populates="application", uselist=False, cascade="all, delete-orphan"
    )
    trees: Mapped[list["Tree"]] = relationship(back_populates="application", cascade="all, delete-orphan")
    tree_photos: Mapped[list["TreePhoto"]] = relationship(back_populates="application", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="application", cascade="all, delete-orphan")
    workflow_history: Mapped[list["WorkflowHistory"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="WorkflowHistory.created_at"
    )
    assignments: Mapped[list["OfficerAssignment"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    inspections: Mapped[list["Inspection"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    approval: Mapped[Optional["Approval"]] = relationship(
        back_populates="application", uselist=False, cascade="all, delete-orphan"
    )
    removal: Mapped[Optional["TreeRemoval"]] = relationship(
        back_populates="application", uselist=False, cascade="all, delete-orphan"
    )
    plantation: Mapped[Optional["PlantationRecord"]] = relationship(
        back_populates="application", uselist=False, cascade="all, delete-orphan"
    )


class ApplicantDetail(Base):
    __tablename__ = "applicant_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    applicant_name: Mapped[str] = mapped_column(String(150), nullable=False)
    applicant_type: Mapped[str] = mapped_column(String(60), nullable=False)
    mobile: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    institution_name: Mapped[Optional[str]] = mapped_column(String(200))
    department_name: Mapped[Optional[str]] = mapped_column(String(200))

    application: Mapped["Application"] = relationship(back_populates="applicant_detail")


class LandDetail(Base):
    __tablename__ = "land_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    district: Mapped[str] = mapped_column(String(100), nullable=False, default="Kanniyakumari")
    taluk: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    village: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    survey_number: Mapped[str] = mapped_column(String(60), nullable=False)
    subdivision_number: Mapped[Optional[str]] = mapped_column(String(60))
    land_classification: Mapped[str] = mapped_column(String(80), nullable=False)
    ownership_details: Mapped[str] = mapped_column(Text, nullable=False)

    application: Mapped["Application"] = relationship(back_populates="land_detail")


class Tree(Base):
    __tablename__ = "trees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    species: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    local_name: Mapped[Optional[str]] = mapped_column(String(120))
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    approximate_age_years: Mapped[Optional[int]] = mapped_column(Integer)
    condition: Mapped[str] = mapped_column(String(80), nullable=False)
    reason_for_removal: Mapped[str] = mapped_column(String(150), nullable=False)
    additional_explanation: Mapped[Optional[str]] = mapped_column(Text)

    __table_args__ = (CheckConstraint("count >= 1", name="ck_tree_count_positive"),)

    application: Mapped["Application"] = relationship(back_populates="trees")


class TreePhoto(Base):
    __tablename__ = "tree_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="LOCAL", server_default="LOCAL")
    storage_bucket: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    exif_latitude: Mapped[Optional[float]] = mapped_column(Float)
    exif_longitude: Mapped[Optional[float]] = mapped_column(Float)
    exif_timestamp: Mapped[Optional[str]] = mapped_column(String(80))
    is_geotagged: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_assessment_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="tree_photos")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(80), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="LOCAL", server_default="LOCAL")
    storage_bucket: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="documents")


class WorkflowHistory(Base):
    __tablename__ = "workflow_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stage: Mapped[str] = mapped_column(String(50), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(40), nullable=False)
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    application: Mapped["Application"] = relationship(back_populates="workflow_history")
    actor: Mapped["User"] = relationship()


class OfficerAssignment(Base):
    __tablename__ = "officer_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    officer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role_code: Mapped[str] = mapped_column(String(40), nullable=False)
    assigned_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="assignments")
    officer: Mapped["User"] = relationship(foreign_keys=[officer_id])


class Inspection(Base):
    __tablename__ = "inspections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    inspector_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    client_submission_uuid: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True)
    gps_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    gps_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    gps_accuracy_meters: Mapped[Optional[float]] = mapped_column(Float)
    location: Mapped[object] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=True), nullable=False
    )
    species_verified: Mapped[str] = mapped_column(String(150), nullable=False)
    health_observations: Mapped[str] = mapped_column(Text, nullable=False)
    land_observations: Mapped[str] = mapped_column(Text, nullable=False)
    remarks: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(String(50), nullable=False)
    gps_verification_note: Mapped[str] = mapped_column(
        Text,
        default="Browser-reported GPS metadata recorded; subject to device sensor accuracy and cannot independently certify photo authenticity.",
    )
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="inspections")
    inspector: Mapped["User"] = relationship()
    photos: Mapped[list["InspectionPhoto"]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan"
    )


class InspectionPhoto(Base):
    __tablename__ = "inspection_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int] = mapped_column(
        ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="LOCAL", server_default="LOCAL")
    storage_bucket: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    exif_latitude: Mapped[Optional[float]] = mapped_column(Float)
    exif_longitude: Mapped[Optional[float]] = mapped_column(Float)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metadata_limitations_note: Mapped[str] = mapped_column(
        Text,
        default="Client-supplied coordinates or EXIF tags are self-reported by the capture device and require field verification.",
    )

    inspection: Mapped["Inspection"] = relationship(back_populates="photos")


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    authority_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    authority_role: Mapped[str] = mapped_column(String(40), nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    permitted_tree_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conditions: Mapped[Optional[str]] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    required_saplings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    plantation_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="approval")
    authority: Mapped["User"] = relationship()


class TreeRemoval(Base):
    __tablename__ = "tree_removals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    approved_count: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_species: Mapped[str] = mapped_column(String(150), nullable=False)
    actual_removed_count: Mapped[Optional[int]] = mapped_column(Integer)
    removal_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    gps_latitude: Mapped[Optional[float]] = mapped_column(Float)
    gps_longitude: Mapped[Optional[float]] = mapped_column(Float)
    location: Mapped[Optional[object]] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=True), nullable=True
    )
    compliance_status: Mapped[str] = mapped_column(String(50), default="PENDING_REMOVAL", nullable=False)
    mismatch_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="removal")
    verifier: Mapped[Optional["User"]] = relationship()
    evidence: Mapped[list["RemovalEvidence"]] = relationship(
        back_populates="removal", cascade="all, delete-orphan"
    )


class RemovalEvidence(Base):
    __tablename__ = "removal_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    removal_id: Mapped[int] = mapped_column(
        ForeignKey("tree_removals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phase: Mapped[str] = mapped_column(String(20), nullable=False)  # BEFORE | AFTER
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="LOCAL", server_default="LOCAL")
    storage_bucket: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    removal: Mapped["TreeRemoval"] = relationship(back_populates="evidence")


class PlantationRecord(Base):
    __tablename__ = "plantation_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    mode: Mapped[str] = mapped_column(
        SAEnum("LIVE", "DEMO", name="data_mode_enum", create_type=False), nullable=False, default="LIVE"
    )
    required_saplings: Mapped[int] = mapped_column(Integer, nullable=False)
    planted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    species_planted: Mapped[Optional[str]] = mapped_column(String(200))
    planting_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    gps_latitude: Mapped[Optional[float]] = mapped_column(Float)
    gps_longitude: Mapped[Optional[float]] = mapped_column(Float)
    location: Mapped[Optional[object]] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=True), nullable=True
    )
    compliance_status: Mapped[str] = mapped_column(String(50), default="PENDING_PLANTATION", nullable=False)
    verified_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="plantation")
    saplings: Mapped[list["Sapling"]] = relationship(
        back_populates="plantation", cascade="all, delete-orphan"
    )


class Sapling(Base):
    __tablename__ = "saplings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plantation_id: Mapped[int] = mapped_column(
        ForeignKey("plantation_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sapling_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    species: Mapped[str] = mapped_column(String(120), nullable=False)
    gps_latitude: Mapped[Optional[float]] = mapped_column(Float)
    gps_longitude: Mapped[Optional[float]] = mapped_column(Float)
    location: Mapped[Optional[object]] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=True), nullable=True
    )
    survival_status: Mapped[str] = mapped_column(String(30), default="UNKNOWN", nullable=False, index=True)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_verified_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    plantation: Mapped["PlantationRecord"] = relationship(back_populates="saplings")
    updates: Mapped[list["SaplingUpdate"]] = relationship(
        back_populates="sapling", cascade="all, delete-orphan", order_by="SaplingUpdate.created_at.desc()"
    )


class SaplingUpdate(Base):
    __tablename__ = "sapling_updates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sapling_id: Mapped[int] = mapped_column(
        ForeignKey("saplings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    height_cm: Mapped[Optional[float]] = mapped_column(Float)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    verified_by_officer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    sapling: Mapped["Sapling"] = relationship(back_populates="updates")
    updater: Mapped["User"] = relationship()


class SatelliteMonitoringArea(Base):
    __tablename__ = "satellite_monitoring_areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    taluk: Mapped[str] = mapped_column(String(100), nullable=False)
    mode: Mapped[str] = mapped_column(
        SAEnum("LIVE", "DEMO", name="data_mode_enum", create_type=False), nullable=False, default="LIVE"
    )
    geojson_polygon: Mapped[dict] = mapped_column(JSON, nullable=False)
    boundary: Mapped[object] = mapped_column(
        Geometry("POLYGON", srid=4326, spatial_index=True), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SatelliteImage(Base):
    __tablename__ = "satellite_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    area_id: Mapped[int] = mapped_column(
        ForeignKey("satellite_monitoring_areas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(
        SAEnum("LIVE", "DEMO", name="data_mode_enum", create_type=False), nullable=False, default="LIVE"
    )
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    acquisition_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cloud_cover_pct: Mapped[Optional[float]] = mapped_column(Float)
    ndvi_mean: Mapped[Optional[float]] = mapped_column(Float)
    ndvi_min: Mapped[Optional[float]] = mapped_column(Float)
    ndvi_max: Mapped[Optional[float]] = mapped_column(Float)
    red_band_path: Mapped[Optional[str]] = mapped_column(String(500))
    nir_band_path: Mapped[Optional[str]] = mapped_column(String(500))
    preview_image_path: Mapped[Optional[str]] = mapped_column(String(500))
    is_real_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    area: Mapped["SatelliteMonitoringArea"] = relationship()


class ChangeDetectionResult(Base):
    __tablename__ = "change_detection_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    area_id: Mapped[int] = mapped_column(
        ForeignKey("satellite_monitoring_areas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    before_image_id: Mapped[int] = mapped_column(ForeignKey("satellite_images.id"), nullable=False)
    after_image_id: Mapped[int] = mapped_column(ForeignKey("satellite_images.id"), nullable=False)
    mode: Mapped[str] = mapped_column(
        SAEnum("LIVE", "DEMO", name="data_mode_enum", create_type=False), nullable=False, default="LIVE"
    )
    ndvi_delta_mean: Mapped[float] = mapped_column(Float, nullable=False)
    potential_change_area_ha: Mapped[float] = mapped_column(Float, nullable=False)
    affected_geojson: Mapped[Optional[dict]] = mapped_column(JSON)
    affected_geometry: Mapped[Optional[object]] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True
    )
    classification_label: Mapped[str] = mapped_column(
        String(80), default="POTENTIAL VEGETATION CHANGE", nullable=False
    )
    caveat_notice: Mapped[str] = mapped_column(
        Text,
        default=(
            "Sentinel-2 10m-20m resolution NDVI drops indicate potential vegetation change only "
            "(which may reflect seasonal crops, pruning, cloud shadow, or weather) and require on-ground officer verification."
        ),
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    area: Mapped["SatelliteMonitoringArea"] = relationship()
    before_image: Mapped["SatelliteImage"] = relationship(foreign_keys=[before_image_id])
    after_image: Mapped["SatelliteImage"] = relationship(foreign_keys=[after_image_id])


class SatelliteAlert(Base):
    __tablename__ = "satellite_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    change_result_id: Mapped[int] = mapped_column(
        ForeignKey("change_detection_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    area_id: Mapped[int] = mapped_column(
        ForeignKey("satellite_monitoring_areas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(
        SAEnum("LIVE", "DEMO", name="data_mode_enum", create_type=False), nullable=False, default="LIVE"
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    severity: Mapped[str] = mapped_column(String(30), default="MEDIUM", nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[object] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=True), nullable=False
    )
    alert_status: Mapped[str] = mapped_column(String(40), default="OPEN", nullable=False, index=True)
    assigned_officer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    verification_notes: Mapped[Optional[str]] = mapped_column(Text)
    verified_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    change_result: Mapped["ChangeDetectionResult"] = relationship()
    area: Mapped["SatelliteMonitoringArea"] = relationship()
    assigned_officer: Mapped[Optional["User"]] = relationship(foreign_keys=[assigned_officer_id])


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    user_role: Mapped[Optional[str]] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(80))
    details_json: Mapped[Optional[dict]] = mapped_column(JSON)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    user: Mapped[Optional["User"]] = relationship()


class GisLayer(Base):
    __tablename__ = "gis_layers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    layer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    layer_type: Mapped[str] = mapped_column(String(60), nullable=False)  # SURVEY_BOUNDARY | LAND_CLASSIFICATION | FOREST_FRINGE
    source_label: Mapped[str] = mapped_column(String(120), nullable=False)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    geojson_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    uploaded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class FcmDeviceToken(Base):
    __tablename__ = "fcm_device_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="WEB", nullable=False)
    device_label: Mapped[Optional[str]] = mapped_column(String(150))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailDeliveryLog(Base):
    __tablename__ = "email_delivery_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(60), nullable=False, default="GENERAL")
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # SENT | FAILED | NOT_CONFIGURED
    attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class PushDeliveryLog(Base):
    __tablename__ = "push_delivery_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_token_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fcm_device_tokens.id", ondelete="SET NULL"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # SENT | FAILED | NOT_CONFIGURED | NO_TOKENS
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class IntegrationHealthCheck(Base):
    __tablename__ = "integration_health_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    integration_key: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    integration_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    details_message: Mapped[Optional[str]] = mapped_column(Text)
    checked_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


Index("ix_applications_mode_status", Application.mode, Application.status)

