"""NDVI and cloud-mask maths (FR-5, FR-6). Pure numpy so it is easy to test."""
import numpy as np

# Sentinel-2 SCL classes treated as invalid: no data, saturated, cloud shadow,
# unclassified, cloud medium/high probability, thin cirrus, snow.
INVALID_SCL = (0, 1, 3, 7, 8, 9, 10, 11)
WATER_SCL = 6


def compute_ndvi(nir, red):
    nir = np.asarray(nir, dtype="float64")
    red = np.asarray(red, dtype="float64")
    denom = nir + red
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (nir - red) / denom
    out[denom == 0] = np.nan
    return out


def valid_mask(scl, cropland=None):
    """True where a pixel is clear land (and cropland, if a mask is given)."""
    scl = np.asarray(scl)
    ok = ~np.isin(scl, INVALID_SCL + (WATER_SCL,))
    if cropland is not None:
        ok &= np.asarray(cropland, dtype=bool)
    return ok


def zonal_ndvi(nir, red, scl, cropland=None, max_invalid_frac=0.7):
    """Mean NDVI over valid pixels. Returns (mean or nan, valid_px, invalid_frac)."""
    ndvi = compute_ndvi(nir, red)
    ok = valid_mask(scl, cropland) & np.isfinite(ndvi)
    zone = np.ones(ok.shape, bool) if cropland is None else np.asarray(cropland, bool)
    n_zone = int(zone.sum())
    n_ok = int(ok.sum())
    invalid = 1.0 - n_ok / n_zone if n_zone else 1.0
    if n_ok == 0 or invalid > max_invalid_frac:
        return float("nan"), n_ok, invalid
    return float(ndvi[ok].mean()), n_ok, invalid
