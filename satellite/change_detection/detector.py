from typing import Any
import numpy as np
from rasterio.features import shapes
from shapely.geometry import mapping, shape


def detect_potential_vegetation_change(
    ndvi_before: np.ndarray,
    ndvi_after: np.ndarray,
    transform: Any,
    drop_threshold: float = -0.20,
    pixel_area_m2: float = 100.0,
) -> dict[str, Any]:
    """
    Compares NDVI arrays between two periods and extracts polygons where
    dNDVI = (after - before) <= drop_threshold.
    Strictly labels output as POTENTIAL VEGETATION CHANGE requiring ground officer verification.
    """
    if ndvi_before.shape != ndvi_after.shape:
        raise ValueError("Before and after NDVI rasters must have identical dimensions.")

    valid = np.isfinite(ndvi_before) & np.isfinite(ndvi_after)
    delta = np.full(ndvi_before.shape, np.nan, dtype=np.float32)
    delta[valid] = ndvi_after[valid] - ndvi_before[valid]

    valid_deltas = delta[valid]
    ndvi_delta_mean = round(float(np.mean(valid_deltas)), 4) if valid_deltas.size > 0 else 0.0

    change_mask = (valid & (delta <= drop_threshold)).astype(np.uint8)
    changed_pixels = int(np.sum(change_mask))
    potential_change_area_ha = round((changed_pixels * pixel_area_m2) / 10000.0, 4)

    features = []
    if changed_pixels > 0:
        for geom_dict, val in shapes(change_mask, mask=(change_mask == 1), transform=transform):
            if int(val) == 1:
                poly = shape(geom_dict)
                features.append(
                    {
                        "type": "Feature",
                        "properties": {
                            "classification": "POTENTIAL VEGETATION CHANGE",
                            "drop_threshold": drop_threshold,
                        },
                        "geometry": mapping(poly),
                    }
                )

    return {
        "classification_label": "POTENTIAL VEGETATION CHANGE",
        "ndvi_delta_mean": ndvi_delta_mean,
        "changed_pixel_count": changed_pixels,
        "potential_change_area_ha": potential_change_area_ha,
        "affected_geojson": {"type": "FeatureCollection", "features": features},
        "caveat_notice": (
            "Sentinel-2 10m-20m resolution cannot prove individual tree removal. "
            "NDVI drops may arise from seasonal crop cycles, pruning, cloud shadows, or weather; "
            "field officer verification is mandatory."
        ),
    }
