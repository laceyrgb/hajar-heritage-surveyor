import numpy as np
from scripts.eos_indices import compute_index, change, colorize, INDEX_FUNCS


def _bands():
    return {b: np.full((4, 4), v, np.float32) for b, v in
            {"B02": 10, "B03": 20, "B04": 40, "B05": 50, "B08": 80,
             "B8A": 85, "B11": 60, "B12": 30}.items()}


def test_ndvi():
    out = compute_index("eos_ndvi", _bands())  # (80-40)/(80+40) = 1/3
    assert np.allclose(out, 1 / 3, atol=1e-4)


def test_iron_ratio():
    out = compute_index("eos_iron", _bands())  # B04/B02 = 4.0
    assert np.allclose(out, 4.0, atol=1e-4)


def test_clay_ratio():
    out = compute_index("eos_clay", _bands())  # B11/B12 = 2.0
    assert np.allclose(out, 2.0, atol=1e-4)


def test_bsi():
    out = compute_index("eos_bsi", _bands())
    # ((60+40)-(80+10))/((60+40)+(80+10)) = 10/190
    assert np.allclose(out, 10 / 190, atol=1e-5)


def test_ndbi():
    out = compute_index("eos_ndbi", _bands())  # (60-80)/(60+80) = -1/7
    assert np.allclose(out, -1 / 7, atol=1e-4)


def test_all_indices_registered():
    for name in ["eos_ndvi", "eos_ndre", "eos_bsi", "eos_clay", "eos_iron",
                 "eos_ferrous", "eos_ndwi", "eos_mndwi", "eos_ndmi", "eos_ndbi",
                 "eos_bare_brightness"]:
        assert name in INDEX_FUNCS


def test_change():
    a = np.array([[0.5]], np.float32)
    b = np.array([[0.2]], np.float32)
    assert np.allclose(change(a, b), 0.3)


def test_colorize_shape_and_dtype():
    arr = np.linspace(-1, 1, 16).reshape(4, 4).astype(np.float32)
    rgb = colorize(arr, -1, 1)
    assert rgb.shape == (4, 4, 3)
    assert rgb.dtype == np.uint8
