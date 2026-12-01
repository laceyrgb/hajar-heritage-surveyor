"""Thin EOSDA API Connect client: scene search + render-tile URL.

No file I/O beyond reading the API key. The key is never logged.
Docs: https://doc.eos.com/docs/render/ , https://developers.eos.com/search_request.html
"""
import json
import os
from dataclasses import dataclass
from urllib.request import urlopen, Request

SEARCH_BASE = "https://api-connect.eos.com/api/lms/search/v2"
RENDER_BASE = "https://api-connect.eos.com/api/render"


@dataclass(frozen=True)
class Scene:
    view_id: str
    date: str
    cloud: float


def load_api_key(env_path=".env"):
    """Return EOS_API_KEY from the environment, else from a .env line.

    Raises RuntimeError if not found anywhere.
    """
    key = os.environ.get("EOS_API_KEY")
    if key:
        return key.strip()
    try:
        with open(env_path) as fh:
            for line in fh:
                if line.startswith("EOS_API_KEY="):
                    return line.split("=", 1)[1].strip()
    except FileNotFoundError:
        pass
    raise RuntimeError(
        "EOS_API_KEY not found. Set the env var or add it to .env "
        "(EOS_API_KEY=...). See RUN_LOCAL_DASHBOARD.md.")


def build_search_body(bounds, date_from, date_to, max_cloud, limit):
    w, e = bounds["west"], bounds["east"]
    s, n = bounds["south"], bounds["north"]
    ring = [[w, s], [e, s], [e, n], [w, n], [w, s]]  # closed ring
    return {
        "date": {"from": date_from, "to": date_to},
        "cloudCoverage": {"from": 0, "to": max_cloud},
        "shape": {"type": "Polygon", "coordinates": [ring]},
        "sort": [{"date": "desc"}],
        "fields": ["view_id", "date", "cloudCoverage"],
        "limit": limit,
        "page": 1,
    }


def parse_scenes(resp_json):
    """Accept the documented {'results': [...]} shape, tolerating field aliases."""
    results = resp_json.get("results")
    if results is None:
        results = resp_json.get("data", [])
    out = []
    for r in results:
        view = r.get("view_id") or r.get("viewId") or r.get("sceneID") or ""
        if not view:
            continue
        out.append(Scene(
            view_id=view,
            date=str(r.get("date", "")),
            cloud=float(r.get("cloudCoverage", r.get("cloud", 0)) or 0),
        ))
    return out


def render_tile_url(view_id, bands, z, x, y, api_key, base=RENDER_BASE):
    return f"{base}/{view_id}/{bands}/{z}/{x}/{y}?api_key={api_key}"


def search_scenes(bounds, dataset_id, date_from, date_to, max_cloud, api_key, limit=20):
    body = build_search_body(bounds, date_from, date_to, max_cloud, limit)
    url = f"{SEARCH_BASE}/{dataset_id}?api_key={api_key}"
    req = Request(url, data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=60) as resp:
        return parse_scenes(json.loads(resp.read().decode()))
