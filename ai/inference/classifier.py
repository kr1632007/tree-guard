import json
from pathlib import Path
from threading import Lock
from typing import Any, Optional
import cv2
import numpy as np
import onnxruntime as ort

from ai.preprocessing.image_processor import (
    extract_exif_metadata,
    preprocess_and_extract_visual_indicators,
)

EXPECTED_HEIGHT = 224
EXPECTED_WIDTH = 224
EXPECTED_CHANNELS = 3
CONFIDENCE_THRESHOLD = 0.55

_MODEL_LOCK = Lock()
_MODEL_STATE: dict[str, Any] = {
    "model_path": "",
    "labels_path": "",
    "session": None,
    "input_name": None,
    "output_name": None,
    "input_shape": None,
    "output_shape": None,
    "labels": [],
    "status": "NOT_CONFIGURED",
    "error": None,
}


def _validate_input_dims(shape: list[Any]) -> tuple[bool, str]:
    if len(shape) != 4:
        return False, f"Expected 4D NCHW input tensor, got shape {shape}."
    c, h, w = shape[1], shape[2], shape[3]
    if isinstance(c, int) and c != EXPECTED_CHANNELS:
        return False, f"Expected {EXPECTED_CHANNELS} RGB channels at dim 1, got {c}."
    if isinstance(h, int) and h != EXPECTED_HEIGHT:
        return False, f"Expected height {EXPECTED_HEIGHT} at dim 2, got {h}."
    if isinstance(w, int) and w != EXPECTED_WIDTH:
        return False, f"Expected width {EXPECTED_WIDTH} at dim 3, got {w}."
    return True, "OK"


def load_species_model(model_path: str = "", labels_path: str = "") -> dict[str, Any]:
    """
    Loads and validates the ONNX tree species model at startup or on configuration change.
    Never creates fake weights.
    """
    with _MODEL_LOCK:
        clean_model = (model_path or "").strip()
        clean_labels = (labels_path or "").strip()

        _MODEL_STATE["model_path"] = clean_model
        _MODEL_STATE["labels_path"] = clean_labels
        _MODEL_STATE["session"] = None
        _MODEL_STATE["input_name"] = None
        _MODEL_STATE["output_name"] = None
        _MODEL_STATE["input_shape"] = None
        _MODEL_STATE["output_shape"] = None
        _MODEL_STATE["labels"] = []
        _MODEL_STATE["error"] = None

        if not clean_model:
            _MODEL_STATE["status"] = "NOT_CONFIGURED"
            return get_model_health()

        resolved_model = Path(clean_model)
        if not resolved_model.exists() or not resolved_model.is_file():
            _MODEL_STATE["status"] = "MODEL_MISSING"
            _MODEL_STATE["error"] = f"ONNX model file not found at configured path."
            return get_model_health()

        if resolved_model.suffix.lower() != ".onnx":
            _MODEL_STATE["status"] = "CONNECTION_FAILED"
            _MODEL_STATE["error"] = f"Unsupported model extension '{resolved_model.suffix}'; expected .onnx."
            return get_model_health()

        try:
            sess = ort.InferenceSession(
                str(resolved_model),
                providers=["CPUExecutionProvider"],
            )
            inputs = sess.get_inputs()
            outputs = sess.get_outputs()
            if not inputs or not outputs:
                raise ValueError("ONNX model has no input or output tensors.")

            in_shape = list(inputs[0].shape)
            out_shape = list(outputs[0].shape)
            valid_dims, dim_msg = _validate_input_dims(in_shape)
            if not valid_dims:
                raise ValueError(dim_msg)

            labels: list[str] = []
            if clean_labels:
                resolved_labels = Path(clean_labels)
                if not resolved_labels.exists():
                    raise FileNotFoundError("Labels JSON file not found at AI_LABELS_PATH.")
                loaded_labels = json.loads(resolved_labels.read_text(encoding="utf-8"))
                if not isinstance(loaded_labels, list) or not all(isinstance(x, str) for x in loaded_labels):
                    raise ValueError("AI_LABELS_PATH must contain a JSON array of species names.")
                labels = loaded_labels

            if len(out_shape) >= 2 and isinstance(out_shape[-1], int) and labels and len(labels) != out_shape[-1]:
                raise ValueError(
                    f"Label count ({len(labels)}) does not match ONNX output class dimension ({out_shape[-1]})."
                )

            _MODEL_STATE["session"] = sess
            _MODEL_STATE["input_name"] = inputs[0].name
            _MODEL_STATE["output_name"] = outputs[0].name
            _MODEL_STATE["input_shape"] = in_shape
            _MODEL_STATE["output_shape"] = out_shape
            _MODEL_STATE["labels"] = labels
            _MODEL_STATE["status"] = "CONNECTED"
            _MODEL_STATE["error"] = None
        except Exception as exc:
            _MODEL_STATE["session"] = None
            _MODEL_STATE["status"] = "CONNECTION_FAILED"
            _MODEL_STATE["error"] = f"{type(exc).__name__}: {exc}"

        return get_model_health()


def get_model_health() -> dict[str, Any]:
    return {
        "status": _MODEL_STATE["status"],
        "model_configured": bool(_MODEL_STATE["model_path"]),
        "model_loaded": _MODEL_STATE["session"] is not None,
        "labels_count": len(_MODEL_STATE["labels"]),
        "input_shape": _MODEL_STATE["input_shape"],
        "output_shape": _MODEL_STATE["output_shape"],
        "error": _MODEL_STATE["error"],
    }


def preprocess_image_for_onnx(image_path: Path) -> np.ndarray:
    img = cv2.imread(str(image_path))
    if img is None or img.size == 0:
        raise ValueError("Invalid or unreadable image file.")
    resized = cv2.resize(img, (EXPECTED_WIDTH, EXPECTED_HEIGHT), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    norm = (rgb - mean) / std
    nchw = np.transpose(norm, (2, 0, 1))[None, ...].astype(np.float32)
    if nchw.shape != (1, EXPECTED_CHANNELS, EXPECTED_HEIGHT, EXPECTED_WIDTH):
        raise ValueError(f"Unexpected preprocessed tensor shape: {nchw.shape}")
    return nchw


def run_tree_assessment(
    image_path: Path,
    model_path: str = "",
    labels_path: str = "",
) -> dict[str, Any]:
    """
    Executes real OpenCV preprocessing + ONNX Runtime inference if a valid trained
    ONNX model is loaded. Strictly returns UNKNOWN or INCONCLUSIVE when weights
    are missing, unconfigured, or below confidence threshold.
    """
    exif = extract_exif_metadata(image_path)
    cv_report = preprocess_and_extract_visual_indicators(image_path)

    predicted_species = "UNKNOWN"
    prediction_confidence: Optional[float] = None
    top_predictions: list[dict[str, Any]] = []
    model_status = "MODEL_NOT_CONFIGURED"
    verification_status = "INCONCLUSIVE_EXPERT_VERIFICATION_REQUIRED"

    clean_model = (model_path or "").strip()
    clean_labels = (labels_path or "").strip()
    if clean_model and (
        clean_model != _MODEL_STATE["model_path"]
        or clean_labels != _MODEL_STATE["labels_path"]
        or (_MODEL_STATE["session"] is None and _MODEL_STATE["status"] == "NOT_CONFIGURED")
    ):
        load_species_model(clean_model, clean_labels)

    session = _MODEL_STATE["session"]
    labels = _MODEL_STATE["labels"]
    if session is None:
        if _MODEL_STATE["status"] == "MODEL_MISSING":
            model_status = "MODEL_MISSING"
        elif _MODEL_STATE["status"] == "CONNECTION_FAILED":
            model_status = f"MODEL_LOAD_ERROR: {_MODEL_STATE['error']}"
        else:
            model_status = "MODEL_NOT_CONFIGURED"
    else:
        try:
            tensor = preprocess_image_for_onnx(image_path)
            outputs = session.run(
                [_MODEL_STATE["output_name"]],
                {_MODEL_STATE["input_name"]: tensor},
            )
            logits = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
            if logits.size == 0:
                raise ValueError("ONNX model returned empty logits vector.")
            exp_scores = np.exp(logits - np.max(logits))
            probs = exp_scores / np.sum(exp_scores)

            ranked_indices = np.argsort(-probs)[: min(3, probs.size)]
            for idx in ranked_indices:
                idx_i = int(idx)
                label_name = labels[idx_i] if idx_i < len(labels) else f"CLASS_{idx_i}"
                top_predictions.append(
                    {"species": label_name, "confidence": round(float(probs[idx_i]), 4)}
                )

            best_idx = int(ranked_indices[0])
            best_prob = float(probs[best_idx])

            if not labels or best_idx >= len(labels):
                predicted_species = "INCONCLUSIVE"
                prediction_confidence = round(best_prob, 4)
                model_status = "LABELS_MISSING_OR_MISMATCHED"
                verification_status = "INCONCLUSIVE_EXPERT_VERIFICATION_REQUIRED"
            elif best_prob >= CONFIDENCE_THRESHOLD:
                predicted_species = labels[best_idx]
                prediction_confidence = round(best_prob, 4)
                model_status = "ONNX_RUNTIME_INFERENCE_ACTIVE"
                verification_status = "AI_ADVISORY_PENDING_OFFICER_VERIFICATION"
            else:
                predicted_species = "INCONCLUSIVE"
                prediction_confidence = round(best_prob, 4)
                model_status = "ONNX_MODEL_LOW_CONFIDENCE"
                verification_status = "INCONCLUSIVE_EXPERT_VERIFICATION_REQUIRED"
        except Exception as exc:
            model_status = f"INFERENCE_ERROR: {type(exc).__name__}"
            predicted_species = "UNKNOWN"
            prediction_confidence = None

    return {
        "predicted_species": predicted_species,
        "prediction_confidence": prediction_confidence,
        "top_predictions": top_predictions,
        "model_status": model_status,
        "verification_status": verification_status,
        "advisory_notice": (
            "AI output is advisory only and never determines tree-cutting permission. "
            "If species returns UNKNOWN or INCONCLUSIVE, trained Kanniyakumari species weights "
            "have not been loaded or confidence was below threshold; Forest Officer verification is mandatory."
        ),
        "exif_metadata": exif,
        **cv_report,
    }
