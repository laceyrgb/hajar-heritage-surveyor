"""Model registry — single source of truth for every model lineage we train.

`models.json` holds one record per trained model (family + version); `MODELS.md`
is GENERATED from it so the human-readable registry can never drift from the
data. Ablation/training runs call `register(...)` to upsert a record, then
`render_markdown(...)` regenerates the doc.

A model FAMILY is a distinct lineage (different inputs / target / role). Forks
start a new family with `parent=None` and a `forked_from` note explaining the
relationship — e.g. the water prior forks off the RF surface model (it reuses
DEM/terrain inputs but predicts village-likelihood and gates the detector,
rather than continuing the RF site-probability v-series).

Usage:
  python model_registry.py render     # regenerate MODELS.md from models.json
"""
import json
import os
from typing import Dict, List

SCHEMA_VERSION = 1
JSON_PATH = "models.json"
MD_PATH = "MODELS.md"


def load(path: str = JSON_PATH) -> Dict:
    if not os.path.exists(path):
        return {"schema_version": SCHEMA_VERSION, "models": []}
    with open(path) as f:
        return json.load(f)


def save(data: Dict, path: str = JSON_PATH) -> None:
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def register(record: Dict, data: Dict) -> Dict:
    """Upsert `record` into `data` keyed by (family, version). Returns `data`."""
    key = (record["family"], record["version"])
    models: List[Dict] = data.setdefault("models", [])
    for i, m in enumerate(models):
        if (m["family"], m["version"]) == key:
            models[i] = record
            return data
    models.append(record)
    return data


def _families_in_order(models: List[Dict]) -> List[str]:
    seen: List[str] = []
    for m in models:
        if m["family"] not in seen:
            seen.append(m["family"])
    return seen


def render_markdown(data: Dict) -> str:
    """Render MODELS.md grouped by family: versions table + per-version
    strengths / weaknesses / tradeoffs."""
    models = data.get("models", [])
    lines: List[str] = []
    lines.append("# Model Registry")
    lines.append("")
    lines.append("> Generated from `models.json` — do not edit by hand; run "
                 "`python model_registry.py render`.")
    lines.append("> One section per model **family** (a distinct lineage). "
                 "Forks note their `forked_from` origin.")
    lines.append("")

    for fam in _families_in_order(models):
        rows = [m for m in models if m["family"] == fam]
        lines.append(f"## {fam}")
        forked = next((r.get("forked_from") for r in rows if r.get("forked_from")), None)
        if forked:
            lines.append(f"*Forked from:* {forked}")
        role = rows[-1].get("role")
        if role:
            lines.append(f"*Role:* {role}")
        lines.append("")
        lines.append("| Version | Type | Key metrics | Status |")
        lines.append("|---|---|---|---|")
        for r in rows:
            metrics = r.get("metrics") or {}
            mstr = ", ".join(f"{k}={v}" for k, v in metrics.items()) or "—"
            lines.append(f"| {r['version']} | {r.get('type','—')} | {mstr} | "
                         f"{r.get('status','—')} |")
        lines.append("")
        for r in rows:
            lines.append(f"### {fam} v{r['version']} — {r.get('name','')}")
            if r.get("training_data"):
                lines.append(f"- **Training data:** {r['training_data']}")
            if r.get("features"):
                lines.append(f"- **Features:** {', '.join(r['features'])}")
            if r.get("strengths"):
                lines.append("- **Strengths:** " + "; ".join(r["strengths"]))
            if r.get("weaknesses"):
                lines.append("- **Weaknesses:** " + "; ".join(r["weaknesses"]))
            if r.get("tradeoffs"):
                lines.append(f"- **Tradeoffs:** {r['tradeoffs']}")
            if r.get("artifacts"):
                lines.append(f"- **Artifacts:** {', '.join(r['artifacts'])}")
            if r.get("date"):
                lines.append(f"- **Recorded:** {r['date']}")
            lines.append("")
    return "\n".join(lines)


def main():
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    if cmd == "render":
        data = load()
        with open(MD_PATH, "w") as f:
            f.write(render_markdown(data))
        print(f"rendered {MD_PATH} from {JSON_PATH} "
              f"({len(data.get('models', []))} models)")
    else:
        print(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
