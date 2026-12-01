from pathlib import Path
from scripts.eos_fetch import plan_jobs, filter_existing, download_jobs

BOUNDS = {"west": 56.0, "east": 56.0, "south": 25.1, "north": 25.1}


def test_plan_jobs_provider_split():
    jobs = plan_jobs(BOUNDS, raw_bands=["B08"], hero={"eos_truecolor": "B04,B03,B02"},
                     zmin=12, zmax=13, raw_zmax=12)
    provs = {j[0] for j in jobs}
    assert "eos_B08" in provs and "eos_truecolor" in provs
    # raw band capped at raw_zmax=12, hero goes to zmax=13
    assert max(j[2] for j in jobs if j[0] == "eos_B08") == 12
    assert max(j[2] for j in jobs if j[0] == "eos_truecolor") == 13


def test_filter_existing(tmp_path):
    jobs = [("eos_B08", "B08", 12, 1, 1), ("eos_B08", "B08", 12, 1, 2)]
    d = tmp_path / "eos_B08" / "12" / "1"
    d.mkdir(parents=True)
    (d / "1.png").write_bytes(b"x")
    remaining = filter_existing(jobs, str(tmp_path))
    assert ("eos_B08", "B08", 12, 1, 1) not in remaining
    assert ("eos_B08", "B08", 12, 1, 2) in remaining


def test_download_budget_cap(tmp_path):
    jobs = [("eos_B08", "B08", 12, 1, i) for i in range(10)]
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return b"PNGDATA"

    res = download_jobs(jobs, "VIEW", "KEY", str(tmp_path),
                        max_requests=3, rpm=0, fetcher=fake_fetch)
    assert res["downloaded"] == 3
    assert res["skipped_budget"] is True
    assert len(calls) == 3
    assert sum(1 for _ in Path(tmp_path).rglob("*.png")) == 3


def test_download_atomic_and_resume(tmp_path):
    jobs = [("eos_B08", "B08", 12, 1, 1)]

    def fake_fetch(url):
        return b"PNGDATA"

    download_jobs(jobs, "VIEW", "KEY", str(tmp_path), 10, 0, fetcher=fake_fetch)
    # no leftover .part files
    assert list(Path(tmp_path).rglob("*.part")) == []
    # second run skips the existing tile
    remaining = filter_existing(jobs, str(tmp_path))
    assert remaining == []


def test_download_url_uses_view_and_band(tmp_path):
    seen = {}

    def fake_fetch(url):
        seen["url"] = url
        return b"X"

    download_jobs([("eos_truecolor", "B04,B03,B02", 13, 5, 7)], "VIEWID", "K",
                  str(tmp_path), 10, 0, fetcher=fake_fetch)
    assert "VIEWID/B04,B03,B02/13/5/7?api_key=K" in seen["url"]
