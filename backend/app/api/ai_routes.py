from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from ai.inference.classifier import get_model_health, load_species_model, run_tree_assessment
from app.core.config import get_settings
from app.core.security import require_roles
from app.models.entities import User
from app.services.storage_service import save_upload_file

router = APIRouter(prefix="/api/ai", tags=["AI Tree Assessment"])


@router.get("/health")
def get_ai_model_health(
    current_user: User = Depends(
        require_roles("CITIZEN", "VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR", "ADMIN")
    ),
):
    health = get_model_health()
    return {
        "opencv_preprocessing_active": True,
        **health,
    }


@router.get("/status")
def get_ai_status(
    current_user: User = Depends(
        require_roles("CITIZEN", "VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR", "ADMIN")
    ),
):
    settings = get_settings()
    health = get_model_health()
    if settings.AI_MODEL_PATH and not health["model_loaded"] and health["status"] == "NOT_CONFIGURED":
        health = load_species_model(settings.AI_MODEL_PATH, settings.AI_LABELS_PATH)

    model_loaded = bool(health["model_loaded"])
    return {
        "opencv_preprocessing_active": True,
        "trained_species_model_loaded": model_loaded,
        "model_path_configured": bool(settings.AI_MODEL_PATH),
        "model_health": health,
        "status": "ACTIVE_WITH_TRAINED_MODEL" if model_loaded else "OPENCV_VISUAL_ONLY_SPECIES_UNKNOWN",
        "training_instructions": (
            "Train MobileNetV3-Small on Pl@ntNet-300K / iNaturalist Kanniyakumari tree images using "
            "`python ai/training/train_mobilenet.py --data-dir ./dataset` "
            "and set AI_MODEL_PATH & AI_LABELS_PATH in backend/.env."
        ),
    }


@router.post("/assess-photo")
async def assess_tree_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_roles("CITIZEN", "VAO", "TAHSILDAR", "FOREST_OFFICER", "SUB_COLLECTOR", "ADMIN")
    ),
):
    saved = await save_upload_file(file, "ai_assessments")
    settings = get_settings()
    try:
        report = run_tree_assessment(
            saved["absolute_path"],
            model_path=settings.AI_MODEL_PATH,
            labels_path=settings.AI_LABELS_PATH,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid image file for AI assessment: {exc}",
        ) from exc

    return {
        "filename": saved["original_filename"],
        "storage_provider": saved["storage_provider"],
        "assessment": report,
    }
