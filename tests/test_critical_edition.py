"""Tests for the critical-apparatus builder (schema v2) and the release schema guard."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import build_critical_edition as bce  # noqa: E402
import collation_core as cc  # noqa: E402


def _synth_collation():
    toks = {
        "pts": cc.tokenize_witness("Saṃghassa vā vāṇṇaṃ tatra tumhe assatha yev'; assa", "pts"),
        "sc": cc.tokenize_witness("saṅghassa vā vaṇṇaṃ tatra tumhehi assatha yevassa"),
        "thai": cc.tokenize_witness("Saṃghassa vā vaṇṇaṃ tatra tumhe bhikkhave assatha yevassa"),
    }
    res = cc.collate_tokens(toks)
    return {
        "schema": "collation/2", "algorithm_version": cc.ALGORITHM_VERSION,
        "id": "dn1", "collection": "dn", "base": "pts",
        "witnesses": res["witnesses"], "sigla": {w: cc.SIGLA[w] for w in res["witnesses"]},
        "word_counts": {w: len(t) for w, t in toks.items()},
        "alignment": res["alignment"], "stats": res["stats"], "apparatus": res["apparatus"],
    }


def _build(coll=None):
    return bce.build_sutta_critical(
        coll or _synth_collation(), "dn1",
        bce.DATA_DIR / "collation" / "dn" / "dn1_collation.json",
        "data/dpd/dpd.db", "2026-11-19T00:00:00Z")


class TestBuildSuttaCritical:
    def test_top_level_fields(self):
        ed = _build()
        assert ed["schema_version"] == 2
        assert ed["base"] == "pts"
        assert ed["sigla"] == {"pts": "Ee", "sc": "M", "thai": "Se"}
        assert ed["apparatus_count"] == len(ed["apparatus"]) > 0
        assert set(ed["categories"]) == set(cc.CATEGORIES)

    def test_no_selection_or_rejection(self):
        ed = _build()
        for e in ed["apparatus"]:
            assert "selected" not in e and "rejected" not in e and "confidence" not in e
            assert e["category"] in cc.CATEGORIES
            assert sum(1 for r in e["readings"] if r.get("base")) == 1

    def test_entries_cover_expected_categories(self):
        cats = {e["category"] for e in _build()["apparatus"]}
        assert {"orthographic", "morphological", "addition", "word_division"} <= cats

    def test_provenance(self):
        prov = _build()["provenance"]
        assert prov["builder"] == "build_critical_edition.py"
        assert prov["collation_algorithm_version"] == cc.ALGORITHM_VERSION
        assert prov["dpd_source"] == "data/dpd/dpd.db"

    def test_rejects_old_schema(self):
        with pytest.raises(ValueError):
            _build({"errors": [], "variants": [], "uncertain": []})


class TestReleaseSchemaGuard:
    def _load_guard(self):
        import importlib.util
        path = Path(__file__).parent.parent / "scripts" / "release_check.py"
        spec = importlib.util.spec_from_file_location("release_check", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def _write(self, tmp_path, obj):
        d = tmp_path / "dn"
        d.mkdir(exist_ok=True)
        (d / "dn1_critical.json").write_text(json.dumps(obj), encoding="utf-8")

    def test_passes_on_v2(self, tmp_path, monkeypatch):
        guard = self._load_guard()
        self._write(tmp_path, _build())
        monkeypatch.setattr(guard, "CRITICAL_DIR", tmp_path)
        assert guard.check_critical_schema() is True

    def test_fails_on_v1(self, tmp_path, monkeypatch):
        guard = self._load_guard()
        self._write(tmp_path, {"schema_version": 1, "apparatus": [], "apparatus_count": 0,
                               "provenance": {}})
        monkeypatch.setattr(guard, "CRITICAL_DIR", tmp_path)
        assert guard.check_critical_schema() is False

    def test_fails_on_truncated_apparatus(self, tmp_path, monkeypatch):
        guard = self._load_guard()
        ed = _build()
        ed["apparatus_count"] += 5
        self._write(tmp_path, ed)
        monkeypatch.setattr(guard, "CRITICAL_DIR", tmp_path)
        assert guard.check_critical_schema() is False


class TestBuildWritesFiles:
    def test_build_writes_critical_files(self, tmp_path, monkeypatch):
        import collate_nikaya as cn
        coll = tmp_path / "collation" / "dn"
        coll.mkdir(parents=True)
        synth = _synth_collation()
        cn.dump_collation(synth, coll / "dn1_collation.json")
        crit = tmp_path / "critical"
        (crit / "dn").mkdir(parents=True)
        (crit / "dn" / "dn99_critical.json").write_text("{}")  # stale
        monkeypatch.setattr(bce, "COLLATION_DIR", tmp_path / "collation")
        monkeypatch.setattr(bce, "CRITICAL_DIR", crit)
        monkeypatch.setattr(bce, "_dpd_source", lambda: "data/dpd/dpd.db")
        assert bce.build() == 1
        ed = json.loads((crit / "dn" / "dn1_critical.json").read_text(encoding="utf-8"))
        assert ed["apparatus_count"] == len(synth["apparatus"])
        assert not (crit / "dn" / "dn99_critical.json").exists()
        summ = json.loads((crit / "_critical_summary.json").read_text())
        assert summ["total_apparatus_entries"] == len(synth["apparatus"])


def test_apparatus_status_per_book(tmp_path, monkeypatch):
    import json as _json
    import build_critical_edition as bce
    (tmp_path / "_apparatus_status.json").write_text(_json.dumps({
        "abhidhamma": {"status": "provisional"},
        "abhidhamma/vibhanga": {"status": "final"}}))
    monkeypatch.setattr(bce, "COLLATION_DIR", tmp_path)
    assert bce.apparatus_status("abhidhamma", "patthana") == "provisional"
    assert bce.apparatus_status("abhidhamma", "vibhanga") == "final"
    assert bce.apparatus_status("abhidhamma") == "provisional"
    assert bce.apparatus_status("dn", "dn1") == "final"


def test_install_keeps_curated_status(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "install_collation", Path(__file__).parent.parent / "scripts" / "install_collation.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    run, dest = tmp_path / "run", tmp_path / "dest"
    (run / "dn").mkdir(parents=True)
    (run / "dn" / "dn1_collation.json").write_text("{}")
    (run / "_apparatus_status.json").write_text('{"abhidhamma": {"status": "provisional"}}')
    dest.mkdir()
    (dest / "_apparatus_status.json").write_text('{"abhidhamma/kathavatthu": {"status": "final"}}')
    assert m.install(run, dest) == 1
    assert "kathavatthu" in (dest / "_apparatus_status.json").read_text()
    assert (dest / "dn" / "dn1_collation.json").exists()
