#!/usr/bin/env python3
"""Generate training_sites_stats.json from training_sites_database.py."""
from __future__ import annotations
import json
from collections import Counter
from datetime import datetime, UTC
from pathlib import Path
import importlib.util

base = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('training_sites_database', base / 'training_sites_database.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

sites = mod.get_all_sites()
stats = {
    'version': '3.0',
    'canonical_source': 'training_sites_database.py',
    'generated_at': datetime.now(UTC).replace(microsecond=0).isoformat().replace('+00:00', 'Z'),
    'total_sites': len(sites),
    'country_counts': dict(sorted(Counter(s['country'] for s in sites).items())),
    'category_counts': {mod.CATEGORY_NAMES[k]: v for k, v in sorted(Counter(s['category'] for s in sites).items())},
    'accuracy_counts': dict(sorted(Counter(s['accuracy'] for s in sites).items())),
    'hajar_aoi_sites': len(mod.get_hajar_aoi_sites()),
}
(base / 'training_sites_stats.json').write_text(json.dumps(stats, indent=2) + "\n", encoding='utf-8')
print(f"Wrote {base / 'training_sites_stats.json'}")
