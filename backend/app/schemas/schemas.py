from datetime import datetime
import re
from typing import Any, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


def _strip_required_text(value: Any, label: str, min_len: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    cleaned = value.strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{label} must be at least {min_len} characters.")
    return cleaned


def _strip_optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _normalize_email(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Valid email address is required.")
    return value.strip().lower()


def _normalize_mobile(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Mobile number is required.")
    compact = re.sub(r"[\s\-().]+", "", value.strip())
    if not re.fullmatch(r"\+?\d{8,15}", compact):
        raise ValueError("Mobile number must contain 8 to 15 digits (optional leading +).")
    return compact


def _validate_password_policy(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Password is required.")
    if not value.strip():
        raise ValueError("Password cannot be blank or spaces only.")
    if len(value) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 bytes.")
    return value


class RegisterCitizenRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    mobile: str = Field(min_length=8, max_length=25)
    password: str = Field(min_length=8, max_length=72)
    address: Optional[str] = Field(default=None, max_length=500)

    @field_validator("full_name", mode="before")
    @classmethod
    def _clean_full_name(cls, v: Any) -> str:
        return _strip_required_text(v, "Full name", 2)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v: Any) -> str:
        return _normalize_email(v)

    @field_validator("mobile", mode="before")
    @classmethod
    def _clean_mobile(cls, v: Any) -> str:
        return _normalize_mobile(v)

    @field_validator("password")
    @classmethod
    def _clean_password(cls, v: str) -> str:
        return _validate_password_policy(v)

    @field_validator("address", mode="before")
    @classmethod
    def _clean_address(cls, v: Any) -> Optional[str]:
        return _strip_optional_text(v)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False

    @field_validator("identifier", mode="before")
    @classmethod
    def _clean_identifier(cls, v: Any) -> str:
        return _strip_required_text(v, "Email or mobile number", 3)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v: Any) -> str:
        return _normalize_email(v)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def _clean_new_password(cls, v: str) -> str:
        return _validate_password_policy(v)


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    mobile: Optional[str] = Field(default=None, min_length=8, max_length=25)
    address: Optional[str] = Field(default=None, max_length=500)
    designation: Optional[str] = Field(default=None, max_length=120)
    department: Optional[str] = Field(default=None, max_length=150)

    @field_validator("full_name", mode="before")
    @classmethod
    def _clean_full_name(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _strip_required_text(v, "Full name", 2)

    @field_validator("mobile", mode="before")
    @classmethod
    def _clean_mobile(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _normalize_mobile(v)

    @field_validator("address", "designation", "department", mode="before")
    @classmethod
    def _clean_opt(cls, v: Any) -> Optional[str]:
        return _strip_optional_text(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def _clean_new_password(cls, v: str) -> str:
        return _validate_password_policy(v)


class BootstrapAdminRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    mobile: str = Field(min_length=8, max_length=25)
    password: str = Field(min_length=8, max_length=72)
    designation: Optional[str] = Field(default="District Nodal Officer", max_length=120)
    department: Optional[str] = Field(default="District Administration", max_length=150)

    @field_validator("full_name", mode="before")
    @classmethod
    def _clean_full_name(cls, v: Any) -> str:
        return _strip_required_text(v, "Full name", 2)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v: Any) -> str:
        return _normalize_email(v)

    @field_validator("mobile", mode="before")
    @classmethod
    def _clean_mobile(cls, v: Any) -> str:
        return _normalize_mobile(v)

    @field_validator("password")
    @classmethod
    def _clean_password(cls, v: str) -> str:
        return _validate_password_policy(v)


class UserProfileOut(BaseModel):
    id: int
    full_name: str
    email: str
    mobile: str
    address: Optional[str] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    jurisdiction_id: Optional[int] = None
    is_active: bool
    roles: list[str]


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileOut


class TreeInput(BaseModel):
    species: str = Field(min_length=2, max_length=120)
    local_name: Optional[str] = Field(default=None, max_length=120)
    count: int = Field(ge=1, le=500)
    approximate_age_years: Optional[int] = Field(default=None, ge=0, le=500)
    condition: str = Field(min_length=2, max_length=80)
    reason_for_removal: str = Field(min_length=3, max_length=150)
    additional_explanation: Optional[str] = None


class CreateApplicationRequest(BaseModel):
    mode: str = Field(default="LIVE", pattern="^(LIVE|DEMO)$")
    save_as_draft: bool = False
    client_submission_uuid: Optional[str] = Field(default=None, max_length=64)
    applicant_name: str = Field(min_length=2, max_length=150)
    applicant_type: str = Field(min_length=2, max_length=60)
    mobile: str = Field(min_length=8, max_length=20)
    email: EmailStr
    address: str = Field(min_length=5)
    institution_name: Optional[str] = None
    department_name: Optional[str] = None

    district: str = Field(default="Kanniyakumari", min_length=2, max_length=100)
    taluk: str = Field(min_length=2, max_length=100)
    village: str = Field(min_length=2, max_length=120)
    survey_number: str = Field(min_length=1, max_length=60)
    subdivision_number: Optional[str] = None
    land_classification: str = Field(min_length=2, max_length=80)
    ownership_details: str = Field(min_length=3)

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    declaration_accepted: bool = False

    trees: list[TreeInput] = Field(min_length=1)


class SubmitDraftRequest(BaseModel):
    declaration_accepted: bool = True


class AssignOfficerRequest(BaseModel):
    officer_id: int
    role_code: str = Field(pattern="^(VAO|TAHSILDAR|FOREST_OFFICER|SUB_COLLECTOR)$")


class WorkflowActionRequest(BaseModel):
    action: str = Field(pattern="^(FORWARD|RETURN_CLARIFICATION|APPROVE|REJECT)$")
    remarks: str = Field(min_length=3, max_length=2000)
    permitted_tree_count: Optional[int] = Field(default=None, ge=0)
    conditions: Optional[str] = None
    required_saplings: Optional[int] = Field(default=None, ge=0)
    plantation_deadline_days: int = Field(default=45, ge=7, le=365)


class CitizenClarificationRequest(BaseModel):
    remarks: str = Field(min_length=3, max_length=2000)


class InspectionCreateRequest(BaseModel):
    application_id: int
    client_submission_uuid: Optional[str] = None
    gps_latitude: float = Field(ge=-90.0, le=90.0)
    gps_longitude: float = Field(ge=-180.0, le=180.0)
    gps_accuracy_meters: Optional[float] = None
    species_verified: str = Field(min_length=2, max_length=150)
    health_observations: str = Field(min_length=3)
    land_observations: str = Field(min_length=3)
    remarks: str = Field(min_length=3)
    recommendation: str = Field(pattern="^(APPROVE|APPROVE_WITH_CONDITIONS|REJECT|CLARIFICATION)$")
    captured_at: Optional[datetime] = None


class RemovalRecordRequest(BaseModel):
    actual_removed_count: int = Field(ge=0, le=500)
    removal_date: Optional[datetime] = None
    gps_latitude: float = Field(ge=-90.0, le=90.0)
    gps_longitude: float = Field(ge=-180.0, le=180.0)
    remarks: Optional[str] = None


class PlantationRegisterRequest(BaseModel):
    application_id: int
    planted_count: int = Field(ge=1, le=5000)
    species_planted: str = Field(min_length=2, max_length=200)
    planting_date: Optional[datetime] = None
    gps_latitude: float = Field(ge=-90.0, le=90.0)
    gps_longitude: float = Field(ge=-180.0, le=180.0)


class SaplingUpdateRequest(BaseModel):
    status: str = Field(pattern="^(ALIVE|DEAD|NEEDS_INSPECTION|REPLACED|UNKNOWN)$")
    height_cm: Optional[float] = Field(default=None, ge=0, le=2000)
    notes: Optional[str] = None


class SatelliteAreaCreateRequest(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    taluk: str = Field(min_length=2, max_length=100)
    mode: str = Field(default="LIVE", pattern="^(LIVE|DEMO)$")
    coordinates: list[list[float]] = Field(min_length=4)


class SatelliteAlertVerifyRequest(BaseModel):
    alert_status: str = Field(pattern="^(ASSIGNED|VERIFIED_BENIGN|VERIFIED_UNAUTHORIZED|INCONCLUSIVE)$")
    verification_notes: str = Field(min_length=3)


class AdminCreateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    mobile: str = Field(min_length=8, max_length=25)
    password: str = Field(min_length=8, max_length=72)
    role_code: str
    jurisdiction_id: Optional[int] = None
    designation: Optional[str] = None
    department: Optional[str] = None

    @field_validator("full_name", mode="before")
    @classmethod
    def _clean_full_name(cls, v: Any) -> str:
        return _strip_required_text(v, "Full name", 2)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v: Any) -> str:
        return _normalize_email(v)

    @field_validator("mobile", mode="before")
    @classmethod
    def _clean_mobile(cls, v: Any) -> str:
        return _normalize_mobile(v)

    @field_validator("password")
    @classmethod
    def _clean_password(cls, v: str) -> str:
        return _validate_password_policy(v)


class AdminUpdateUserRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    mobile: Optional[str] = Field(default=None, min_length=8, max_length=25)
    role_code: Optional[str] = None
    jurisdiction_id: Optional[int] = None
    designation: Optional[str] = None
    department: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("full_name", mode="before")
    @classmethod
    def _clean_full_name(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _strip_required_text(v, "Full name", 2)

    @field_validator("mobile", mode="before")
    @classmethod
    def _clean_mobile(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _normalize_mobile(v)


class WorkflowRuleCreateRequest(BaseModel):
    rule_name: str = Field(min_length=3, max_length=150)
    description: Optional[str] = None
    land_classification: Optional[str] = None
    species_category: Optional[str] = None
    min_trees: int = Field(default=1, ge=1)
    max_trees: Optional[int] = None
    stage_sequence: list[str]
    competent_authority_role: str
    requires_forest_inspection: bool = True
    plantation_ratio: int = Field(default=5, ge=1)
    priority: int = Field(default=50, ge=1)


class GisLayerUploadRequest(BaseModel):
    layer_name: str = Field(min_length=3, max_length=150)
    layer_type: str = Field(pattern="^(SURVEY_BOUNDARY|LAND_CLASSIFICATION|FOREST_FRINGE)$")
    source_label: str = Field(min_length=3, max_length=120)
    is_sample: bool = False
    geojson_data: dict[str, Any]


class GisLayerToggleRequest(BaseModel):
    is_active: bool


class SystemSettingUpdateRequest(BaseModel):
    value: str = Field(min_length=1, max_length=500)
    description: Optional[str] = None


class GEEFetchRequest(BaseModel):
    area_id: int
    before_start: str = Field(min_length=10, max_length=30)
    before_end: str = Field(min_length=10, max_length=30)
    after_start: str = Field(min_length=10, max_length=30)
    after_end: str = Field(min_length=10, max_length=30)
    drop_threshold: float = Field(default=-0.20, ge=-0.95, le=-0.05)
    max_cloud_pct: float = Field(default=35.0, ge=5.0, le=90.0)


class FcmTokenRegisterRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    platform: str = Field(default="WEB", max_length=40)
    device_label: Optional[str] = Field(default=None, max_length=150)


class PushTestRequest(BaseModel):
    title: str = Field(default="TREE GUARD Test Push", min_length=2, max_length=120)
    message: str = Field(default="Firebase Cloud Messaging test alert from TREE GUARD.", min_length=2, max_length=500)


class SmtpTestRequest(BaseModel):
    recipient_email: EmailStr

