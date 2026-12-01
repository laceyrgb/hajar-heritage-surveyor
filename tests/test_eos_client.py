import pytest
from eos_client import (load_api_key, build_search_body, parse_scenes,
                        render_tile_url, Scene)


def test_load_api_key_from_env(monkeypatch):
    monkeypatch.setenv("EOS_API_KEY", "abc123")
    assert load_api_key() == "abc123"


def test_load_api_key_from_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("EOS_API_KEY", raising=False)
    p = tmp_path / ".env"
    p.write_text("OTHER=1\nEOS_API_KEY=fromfile\n")
    assert load_api_key(env_path=str(p)) == "fromfile"


def test_load_api_key_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("EOS_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        load_api_key(env_path=str(tmp_path / "nope.env"))


def test_build_search_body_shape():
    b = {"west": 56.0, "east": 56.3, "south": 25.1, "north": 25.7}
    body = build_search_body(b, "2026-03-01", "2026-06-20", 10, 20)
    assert body["cloudCoverage"]["to"] == 10
    assert body["date"]["from"] == "2026-03-01"
    ring = body["shape"]["coordinates"][0]
    assert body["shape"]["type"] == "Polygon"
    assert len(ring) == 5 and ring[0] == ring[-1]  # closed ring


def test_parse_scenes():
    resp = {"results": [
        {"view_id": "S2/40/Q/.../0", "date": "2026-06-15", "cloudCoverage": 3.2},
        {"view_id": "S2/40/Q/.../1", "date": "2026-06-10", "cloudCoverage": 8.0},
    ]}
    scenes = parse_scenes(resp)
    assert scenes[0] == Scene(view_id="S2/40/Q/.../0", date="2026-06-15", cloud=3.2)
    assert len(scenes) == 2


def test_parse_scenes_field_aliases():
    resp = {"data": [{"viewId": "S2/x/0", "date": "2026-06-15", "cloud": 5}]}
    scenes = parse_scenes(resp)
    assert scenes[0].view_id == "S2/x/0" and scenes[0].cloud == 5.0


def test_render_tile_url():
    url = render_tile_url("S2/40/Q/AB/2026/6/15/0", "B04,B03,B02", 13, 5001, 3500, "KEY")
    assert url == ("https://api-connect.eos.com/api/render/"
                   "S2/40/Q/AB/2026/6/15/0/B04,B03,B02/13/5001/3500?api_key=KEY")
