from pathlib import Path
from typing import Any, Optional
import cv2
import numpy as np
from PIL import ExifTags, Image


def _dms_to_decimal(dms, ref: str) -> Optional[float]:
    try:
        d = float(dms[0])
        m = float(dms[1])
        s = float(dms[2])
        val = d + (m / 60.0) + (s / 3600.0)
        if ref in ("S", "W"):
            val = -val
        return round(val, 7)
    except Exception:
        return None


def extract_exif_metadata(image_path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "exif_latitude": None,
        "exif_longitude": None,
        "exif_timestamp": None,
        "is_geotagged": False,
        "camera_make": None,
    }
    try:
        with Image.open(image_path) as img:
            exif_raw = img.getexif()
            if not exif_raw:
                return result
            exif = {ExifTags.TAGS.get(k, k): v for k, v in exif_raw.items()}
            result["camera_make"] = str(exif.get("Make")) if exif.get("Make") else None
            dt = exif.get("DateTimeOriginal") or exif.get("DateTime")
            if dt:
                result["exif_timestamp"] = str(dt)

            gps_ifd = exif_raw.get_ifd(0x8825) if hasattr(exif_raw, "get_ifd") else None
            if gps_ifd:
                gps = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_ifd.items()}
                lat = _dms_to_decimal(gps.get("GPSLatitude"), str(gps.get("GPSLatitudeRef", "N")))
                lng = _dms_to_decimal(gps.get("GPSLongitude"), str(gps.get("GPSLongitudeRef", "E")))
                if lat is not None and lng is not None:
                    result["exif_latitude"] = lat
                    result["exif_longitude"] = lng
                    result["is_geotagged"] = True
    except Exception:
        pass
    return result


def preprocess_and_extract_visual_indicators(image_path: Path) -> dict[str, Any]:
    """
    Performs genuine OpenCV + NumPy image preprocessing and computes objective
    visual vegetation & quality indicators (no fabricated ML predictions).
    """
    img_bgr = cv2.imread(str(image_path))
    if img_bgr is None:
        raise ValueError("Unable to decode uploaded image file.")

    height, width = img_bgr.shape[:2]
    resized = cv2.resize(img_bgr, (224, 224), interpolation=cv2.INTER_AREA)

    # Image quality checks: Laplacian sharpness & mean luminance
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(np.mean(gray))

    # Normalized RGB for Excess Green Index (ExG = 2G - R - B)
    b, g, r = cv2.split(resized.astype(np.float32) / 255.0)
    total = r + g + b + 1e-6
    rn, gn, bn = r / total, g / total, b / total
    exg = 2.0 * gn - rn - bn

    # Canopy / healthy foliage pixel ratio (ExG > 0.08)
    green_foliage_ratio = float(np.mean(exg > 0.08))

    # HSV analysis for chlorosis / dry / brownish bark or stressed foliage
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0]
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]

    yellow_brown_mask = ((hue >= 10) & (hue <= 30) & (sat >= 45) & (val >= 40))
    dry_stress_ratio = float(np.mean(yellow_brown_mask))

    # Bark/branch structural edge density
    edges = cv2.Canny(gray, 60, 150)
    structural_edge_density = float(np.mean(edges > 0))

    # Preliminary visual risk heuristic (clearly labeled non-authoritative)
    quality_ok = laplacian_var >= 35.0 and 35.0 <= mean_brightness <= 230.0
    if not quality_ok:
        preliminary_risk = "INCONCLUSIVE_IMAGE_QUALITY"
        health_summary = "Image blur or lighting outside optimal range; re-capture or field inspection advised."
    elif dry_stress_ratio > 0.35 and green_foliage_ratio < 0.12:
        preliminary_risk = "ELEVATED_STRESS_OBSERVED"
        health_summary = "High dry/chlorotic pixel ratio and low green canopy index observed in frame."
    elif green_foliage_ratio >= 0.25:
        preliminary_risk = "LOW_VISUAL_STRESS"
        health_summary = "Substantial green canopy index observed; structural stability still requires officer check."
    else:
        preliminary_risk = "MODERATE_REVIEW_NEEDED"
        health_summary = "Mixed bark/canopy frame; field officer inspection required to assess structural health."

    return {
        "original_dimensions": {"width": int(width), "height": int(height)},
        "preprocessed_size": "224x224",
        "quality_metrics": {
            "sharpness_laplacian_var": round(laplacian_var, 2),
            "mean_brightness": round(mean_brightness, 2),
            "image_quality_sufficient": quality_ok,
        },
        "visual_indicators": {
            "excess_green_foliage_ratio": round(green_foliage_ratio, 4),
            "yellow_brown_stress_ratio": round(dry_stress_ratio, 4),
            "structural_edge_density": round(structural_edge_density, 4),
            "health_summary": health_summary,
        },
        "preliminary_risk_category": preliminary_risk,
    }
