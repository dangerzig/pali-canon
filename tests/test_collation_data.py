"""Corpus-tier checks of the regenerated collation and apparatus (schema v2).

Run with the full data:  pytest -m corpus tests/test_collation_data.py
"""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent / "data"
COLL = ROOT / "collation"
CRIT = ROOT / "critical"
CATS = {"orthographic", "word_division", "morphological", "lexical", "omission", "addition", "peyyala"}

pytestmark = pytest.mark.corpus


def _files(d, suffix):
    return sorted(p for p in d.glob(f"*/*{suffix}") if not p.name.startswith("_"))


@pytest.fixture(scope="module")
def collations():
    files = _files(COLL, "_collation.json")
    if not files:
        pytest.skip("no collation output")
    return files


def test_all_collation_files_are_v2_and_complete(collations):
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        assert d["schema"] == "collation/2", f
        st = d["stats"]
        assert st["entries"] == len(d["apparatus"]), f            # never capped
        assert sum(st["entries_by_category"].values()) == st["entries"], f
        for e in d["apparatus"]:
            assert e["category"] in CATS
            assert sum(1 for r in e["readings"] if r.get("base")) == 1
            wits = [w for r in e["readings"] for w in r["wits"]]
            assert sorted(wits) == sorted(d["witnesses"]), f       # every available witness exactly once


def test_dn1_figure_entries():
    f = COLL / "dn" / "dn1_collation.json"
    if not f.exists():
        pytest.skip("no DN 1 collation")
    d = json.loads(f.read_text(encoding="utf-8"))
    by_base = {}
    for e in d["apparatus"]:
        by_base.setdefault(e["base"], []).append(e)
    # vāṇṇaṃ: one entry (third occurrence, after Saṃghassa vā), orthographic, Ee singular
    (v,) = by_base["vāṇṇaṃ"]
    assert v["category"] == "orthographic" and v.get("page") == "D i 3"
    # Saṃghassa vs saṅghassa is recorded (no silent fold)
    assert any(e["category"] == "orthographic" for e in by_base["Saṃghassa"])
    # yev' assa / yevassa: word division
    assert any("word_division" in e["categories"] for e in by_base["yev' assa"])
    # Se's added bhikkhave (tatra ce tumhe bhikkhave assatha) is in the apparatus
    adds = [e for e in d["apparatus"] if e["category"] == "addition"
            and any(r["text"] == "bhikkhave" and r["wits"] == ["thai"] for r in e["readings"])]
    assert adds


def test_critical_files_match_collations(collations):
    if not CRIT.exists():
        pytest.skip("no critical output")
    for f in collations:
        coll = f.parent.name
        cid = f.name.replace("_collation.json", "")
        c = CRIT / coll / f"{cid}_critical.json"
        assert c.exists(), c
        ed = json.loads(c.read_text(encoding="utf-8"))
        assert ed["schema_version"] == 2
        assert ed["apparatus_count"] == len(ed["apparatus"]) == json.loads(f.read_text())["stats"]["entries"]


def test_stats_file_reproducible(collations, tmp_path):
    import subprocess
    import sys
    out = tmp_path / "stats.json"
    subprocess.run([sys.executable, str(Path(__file__).parent.parent / "scripts" / "collation_stats.py"),
                    "--collation-dir", str(COLL), "--out", str(out)], check=True)
    s = json.loads(out.read_text())
    docs = [json.loads(f.read_text()) for f in collations]
    total = sum(d["stats"]["entries"] for d in docs if not d.get("excluded_from_stats"))
    assert {(x["collection"], x["id"]) for x in s["excluded_texts"]} == {("kn", "cnd")}
    assert s["scopes"]["all"]["ALL"]["entries"] == total


SHORT_OK = {"ca", "na", "vā", "pi", "hi", "te", "me", "so", "no", "ti", "ce", "sā", "yo", "tu",
            "ve", "mā", "ko", "a", "u", "e", "va", "vo", "ye", "yā", "tā", "ma", "ha", "ta", "nu",
            "su", "re", "he", "pe", "kho", "taṃ", "yaṃ", "maṃ", "naṃ", "kaṃ"}


def test_pts_base_tokens_are_words(collations):
    """Regression (coordinator 2026-11-20): PTS base tokens of one or two letters
    that are not Pāli words (abbreviations, references, numerals) must be < 0.1%
    of entries. Elided forms written with an apostrophe (t' eva) are words."""
    import re
    bad = entries = 0
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["apparatus"]:
            entries += 1
            toks = e["base"].split()
            if any(len(t) <= 2 and not t.endswith(("'", "’")) and not t.startswith(("'", "’")) and t.lower() not in SHORT_OK
                   or re.fullmatch(r"[IVXLC]+|[ivxlc]{2,}", t) for t in toks):
                bad += 1
    assert bad < 0.001 * entries, (bad, entries)
