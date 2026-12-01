"""Tests for model_registry — the models.json upsert + MODELS.md renderer."""
import json

import model_registry as mr


def _rec(family, version, **kw):
    base = dict(family=family, version=version, name=f"{family} {version}",
                type="t", parent=None, role="r", training_data="d",
                features=["f1"], metrics={"auc": 0.9}, artifacts=["a.py"],
                strengths=["s1"], weaknesses=["w1"], tradeoffs="trade",
                status="active", date="2026-06-01")
    base.update(kw)
    return base


def test_register_appends_new_record():
    data = {"schema_version": 1, "models": []}
    out = mr.register(_rec("rf-surface", "7"), data)
    assert len(out["models"]) == 1
    assert out["models"][0]["family"] == "rf-surface"


def test_register_upserts_same_family_version():
    data = {"schema_version": 1, "models": [_rec("water-prior", "0.1", status="old")]}
    out = mr.register(_rec("water-prior", "0.1", status="new"), data)
    assert len(out["models"]) == 1                 # replaced, not duplicated
    assert out["models"][0]["status"] == "new"


def test_register_keeps_distinct_versions():
    data = {"schema_version": 1, "models": [_rec("rf-surface", "6")]}
    out = mr.register(_rec("rf-surface", "7"), data)
    assert len(out["models"]) == 2


def test_render_groups_by_family():
    data = {"schema_version": 1, "models": [
        _rec("rf-surface", "7"), _rec("water-prior", "0.1")]}
    md = mr.render_markdown(data)
    assert "## rf-surface" in md
    assert "## water-prior" in md
    # versions appear
    assert "7" in md and "0.1" in md


def test_render_shows_strengths_and_weaknesses():
    data = {"schema_version": 1, "models": [
        _rec("water-prior", "0.1", strengths=["kills scree FPs"],
             weaknesses=["needs spectral"], tradeoffs="coarse 30m")]}
    md = mr.render_markdown(data)
    assert "kills scree FPs" in md
    assert "needs spectral" in md
    assert "coarse 30m" in md


def test_render_marks_fork_lineage():
    data = {"schema_version": 1, "models": [
        _rec("water-prior", "0.1", parent=None,
             forked_from="rf-surface (shared DEM inputs, new target)")]}
    md = mr.render_markdown(data)
    assert "rf-surface (shared DEM inputs, new target)" in md


def test_roundtrip_save_load(tmp_path):
    p = tmp_path / "models.json"
    data = {"schema_version": 1, "models": [_rec("yolo-detect", "3")]}
    mr.save(data, str(p))
    back = mr.load(str(p))
    assert back == data


def test_load_missing_returns_empty(tmp_path):
    p = tmp_path / "nope.json"
    data = mr.load(str(p))
    assert data["models"] == []
    assert data["schema_version"] == mr.SCHEMA_VERSION
