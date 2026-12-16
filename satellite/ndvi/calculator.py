from pathlib import Path
from typing import Any, Optional
import numpy as np
import rasterio


def compute_ndvi_from_bands(
    red_band_path: Path,
    nir_band_path: Path,
    scl_band_path: Optional[Path] = None,
) -> dict[str, Any]:
    """
    Calculates real Sentinel-2 NDVI = (B08 - B04) / (B08 + B04) using Rasterio and NumPy.
    Applies Sentinel-2 Scene Classification Layer (SCL) cloud/shadow masking if supplied.
    """
    with rasterio.open(red_band_path) as red_src, rasterio.open(nir_band_path) as nir_src:
        red = red_src.read(1).astype(np.float32)
        nir = nir_src.read(1).astype(np.float32)
        transform = red_src.transform
        crs = str(red_src.crs)

        if red.shape != nir.shape:
            raise ValueError(f"Band shape mismatch: Red {red.shape} vs NIR {nir.shape}")

        valid_mask = np.isfinite(red) & np.isfinite(nir) & ((nir + red) > 0)

        if scl_band_path and scl_band_path.exists():
            with rasterio.open(scl_band_path) as scl_src:
                scl = scl_src.read(1)
                if scl.shape == red.shape:
                    # Exclude cloud shadow (3), cloud medium (8), cloud high (9), thin cirrus (10)
                    valid_mask &= ~np.isin(scl, [3, 8, 9, 10])

        ndvi = np.full(red.shape, np.nan, dtype=np.float32)
        denom = nir + red
        ndvi[valid_mask] = (nir[valid_mask] - red[valid_mask]) / (denom[valid_mask] + 1e-6)
        ndvi = np.clip(ndvi, -1.0, 1.0)

        valid_vals = ndvi[np.isfinite(ndvi)]
        if valid_vals.size == 0:
            raise ValueError("No valid cloud-free pixels found for NDVI computation.")

        return {
            "ndvi_array": ndvi,
            "transform": transform,
            "crs": crs,
            "ndvi_mean": round(float(np.mean(valid_vals)), 4),
            "ndvi_min": round(float(np.min(valid_vals)), 4),
            "ndvi_max": round(float(np.max(valid_vals)), 4),
            "valid_pixel_count": int(valid_vals.size),
        }
