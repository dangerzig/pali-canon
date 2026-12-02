"""Apparatus exports (CSV for R) and LaTeX typesetting of the v2 apparatus (fast tier)."""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import build_critical_edition as bce  # noqa: E402
import collation_core as cc  # noqa: E402
from pali import apparatus as pa  # noqa: E402

SC_SEGMENTS = [
    {"id": "dn1:0.1", "pali": "Dīgha Nikāya"},
    {"id": "dn1:1.6.3", "pali": "Saṅghassa vā vaṇṇaṃ bhāseyyuṃ, tatra tumhehi na ānando."},
    {"id": "dn1:1.6.4", "pali": "Tatra ce tumhe assatha, tumhaṃ yevassa tena antarāyo."},
]
PTS = "Saṃghassa vā vāṇṇaṃ bhāseyyuṃ tatra tumhe na ānando tatra ce tumhe assatha tumhaṃ yev'; assa tena antarāyo"
THAI = "Saṃghassa vā vaṇṇaṃ bhāseyyuṃ tatra tumhehi na ānando tatra ce tumhe bhikkhave assatha tumhaṃ yevassa tena antarāyo"


def _make_data(tmp_path):
    import collate_nikaya as cn
    sc_text = cn.clean_sc_segments(SC_SEGMENTS)
    toks = {"pts": cc.tokenize_witness(PTS, "pts"), "sc": cc.tokenize_witness(sc_text),
            "thai": cc.tokenize_witness(THAI, "thai")}
    res = cc.collate_tokens(toks, sc_segments=cn.sc_token_segments(SC_SEGMENTS), page_prefix="D i ")
    coll = {"schema": "collation/2", "algorithm_version": cc.ALGORITHM_VERSION, "id": "dn1",
            "collection": "dn", "base": "pts", "witnesses": res["witnesses"],
            "sigla": {w: cc.SIGLA[w] for w in res["witnesses"]},
            "word_counts": {w: len(t) for w, t in toks.items()}, "alignment": res["alignment"],
            "stats": res["stats"], "apparatus": res["apparatus"]}
    ed = bce.build_sutta_critical(coll, "dn1", tmp_path / "x.json", "data/dpd/dpd.db", "now")
    (tmp_path / "critical" / "dn").mkdir(parents=True)
    (tmp_path / "critical" / "dn" / "dn1_critical.json").write_text(json.dumps(ed, ensure_ascii=False))
    (tmp_path / "canonical" / "dn").mkdir(parents=True)
    (tmp_path / "canonical" / "dn" / "dn1.json").write_text(json.dumps(
        {"title_pali": "Brahmajāla", "segments": SC_SEGMENTS}, ensure_ascii=False))
    return ed


def test_sc_segment_locators(tmp_path):
    ed = _make_data(tmp_path)
    segs = {e["sc_seg"] for e in ed["apparatus"]}
    assert segs <= {"dn1:1.6.3", "dn1:1.6.4"}
    assert all(e.get("page") is None or e["page"].startswith("D i") for e in ed["apparatus"])


def test_export_apparatus_csv(tmp_path):
    ed = _make_data(tmp_path)
    out = tmp_path / "apparatus.csv"
    n = pa.export_apparatus_csv(tmp_path, str(out))
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    assert n == len(rows) == sum(len(e["readings"]) for e in ed["apparatus"])
    add = [r for r in rows if r["category"] == "addition"]
    assert add and add[0]["reading"] == "bhikkhave" and add[0]["witnesses"] == "Se"
    assert {r["witnesses"] for r in rows if r["is_base"] == "True"} >= {"Ee"}


def test_export_stats_csv(tmp_path):
    _make_data(tmp_path)
    out = tmp_path / "stats.csv"
    pa.export_apparatus_stats_csv(tmp_path, str(out))
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    assert {"collection", "witness", "category", "n"} == set(rows[0])
    assert any(r["witness"] == "Se" and r["category"] == "addition" for r in rows)


def test_note_relative_to_printed_witness(tmp_path):
    ed = _make_data(tmp_path)
    notes = [pa.note_for_witness_text(e, "sc") for e in ed["apparatus"]]
    assert "Saṅghassa] Saṃghassa Ee Se" in notes
    assert any(n.startswith("tumhehi] tumhe Ee") for n in notes)
    assert any("yev' assa Ee" in n for n in notes)


def test_typeset_includes_apparatus(tmp_path, monkeypatch):
    import typeset_critical as tc
    _make_data(tmp_path)
    monkeypatch.setattr(tc, "DATA_DIR", tmp_path)
    tex = tc.generate_sutta_latex("dn", "dn1")
    assert "\\edtext{Saṅghassa}{\\Afootnote{Saṃghassa Ee Se}}" in tex
    assert "\\edtext{yevassa}{\\Afootnote{yev' assa Ee}}" in tex
    assert "add. bhikkhave Se" in tex
    assert tex.count("\\pstart") == tex.count("\\pend") == 2
    plain = tc.generate_sutta_latex("dn", "dn1", include_variants=False)
    assert "\\edtext" not in plain


def test_token_offsets_roundtrip():
    s = "Evaṁ me sutaṁ—ekaṁ …pe… iratā-pe-yogo bhikkhusatehī”ti."
    t = cc.tokenize_witness(s, "sc", offsets=True)
    assert t.keys == cc.tokenize_witness(s, "sc").keys
    assert [s[a:b] for a, b in t.offsets] == ["Evaṁ", "me", "sutaṁ", "ekaṁ", "…pe…", "iratā",
                                                "-pe-", "yogo", "bhikkhusatehī”ti"]
