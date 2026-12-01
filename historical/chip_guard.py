"""Reject CORONA chips that lack a real transform.

`georef.py`'s fallback hardcodes resolution=10 (Sentinel-2 GSD). At CORONA's
~2 m GSD that fallback is ~5x wrong, so CORONA chips without a transform+CRS
must fail loud rather than be silently mislocated.
"""

import json
from pathlib import Path


def find_chips_without_transform(chips_metadata):
    bad = []
    for chip in chips_metadata.get("chips", []):
        t = chip.get("transform")
        if not t or len(t) != 6 or not chip.get("crs"):
            bad.append(chip.get("id"))
    return bad


def assert_all_chips_have_transform(chips_metadata_path):
    meta = json.loads(Path(chips_metadata_path).read_text())
    bad = find_chips_without_transform(meta)
    if bad:
        raise ValueError(
            f"{len(bad)} CORONA chip(s) lack a transform/CRS and would hit the "
            f"resolution=10 Sentinel fallback in georef.py: {bad[:10]}")
    return len(meta.get("chips", []))
