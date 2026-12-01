"""Derive archaeological/heritage spectral indices locally from the raw band
stack. Render tiles are 8-bit stretched, so these are QUALITATIVE products
(visual prospection / change spotting), not calibrated reflectance.

Mirrors the conventions in 01b_enhanced_imagery.py:
  NDVI = ND(B8,B4);  BSI = ((B11+B4)-(B8+B2))/((B11+B4)+(B8+B2));
  CLAY = B11/B12;    IRON = B4/B2.
"""
import numpy as np


def _nd(a, b):
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    return (a - b) / (a + b + 1e-6)


def _ratio(a, b):
    return a.astype(np.float32) / (b.astype(np.float32) + 1e-6)


INDEX_FUNCS = {
    "eos_ndvi":  lambda B: _nd(B["B08"], B["B04"]),
    "eos_ndre":  lambda B: _nd(B["B08"], B["B05"]),
    "eos_bsi":   lambda B: ((B["B11"] + B["B04"]) - (B["B08"] + B["B02"])) /
                           ((B["B11"] + B["B04"]) + (B["B08"] + B["B02"]) + 1e-6),
    "eos_clay":  lambda B: _ratio(B["B11"], B["B12"]),
    "eos_iron":  lambda B: _ratio(B["B04"], B["B02"]),
    "eos_ferrous": lambda B: _ratio(B["B12"], B["B08"]),
    "eos_ndwi":  lambda B: _nd(B["B03"], B["B08"]),
    "eos_mndwi": lambda B: _nd(B["B03"], B["B11"]),
    "eos_ndmi":  lambda B: _nd(B["B08"], B["B11"]),
    "eos_ndbi":  lambda B: _nd(B["B11"], B["B08"]),
    "eos_bare_brightness": lambda B: (B["B04"] + B["B03"] + B["B02"]).astype(np.float32) / 3.0,
}


def compute_index(name, bands):
    """bands: dict mapping band name (e.g. 'B04') -> 2D float/uint8 array."""
    return INDEX_FUNCS[name](bands).astype(np.float32)


def change(a, b):
    """Difference of two same-shape index rasters (a - b), e.g. new vs old pass."""
    return a.astype(np.float32) - b.astype(np.float32)


def colorize(arr, vmin, vmax, cmap="RdYlGn"):
    """Map a float index raster to an 8-bit RGB image for dashboard PNGs."""
    import matplotlib  # matplotlib>=3.9: use matplotlib.colormaps, NOT cm.get_cmap
    norm = np.clip((arr - vmin) / (vmax - vmin + 1e-9), 0, 1)
    rgba = matplotlib.colormaps[cmap](norm)
    return (rgba[..., :3] * 255).astype(np.uint8)
