"""Tests for the collation core (src/collation_core.py) and the collator glue.

Fast tier: synthetic inputs only, no corpus and no DPD needed (a tiny DPD
SQLite file is built in tmp_path where an annotator is required).
"""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import collation_core as cc  # noqa: E402


def T(text, w="sc"):
    return cc.tokenize_witness(text, w)


def collate(**texts):
    toks = {w: T(t, w) for w, t in texts.items() if t is not None}
    return cc.collate_tokens(toks)


def entry_at(res, start):
    return [e for e in res["apparatus"] if e["pts"][0] == start]


def reading(e, wit):
    return next(r for r in e["readings"] if wit in r["wits"])


# ---------------------------------------------------------------- tokenizer

class TestTokenizer:
    def test_encoding_only_folds(self):
        t = T("Saṁghassa Saṃghassa saṅghassa")
        assert t.keys == ["saṃghassa", "saṃghassa", "saṅghassa"]  # ṁ->ṃ only; ṅ kept

    def test_hyphenated_compound_is_one_token(self):
        t = T("addhāna-magga-paṭipanno hoti", "pts")
        assert t.keys == ["addhānamaggapaṭipanno", "hoti"]
        assert t.surface[0] == "addhāna-magga-paṭipanno"

    def test_internal_quote_does_not_split(self):
        assert T("bhikkhusatehī”ti").keys == ["bhikkhusatehīti"]
        assert T("saṃvijjatī’’ti").keys == ["saṃvijjatīti"]

    def test_pts_elision_mark_kept_on_surface(self):
        t = T("tumhaṃ yev'; assa", "pts")
        assert t.keys == ["tumhaṃ", "yev", "assa"]
        assert t.surface[1] == "yev'"
        assert t.flags[1] & cc.FLAG_ELIDED

    def test_peyyala_markers_canonical(self):
        for s in ("loko…pe…", "iratā-pe-yogo", "tassa .pe. hoti", "[pe", "evaṃ …la… hoti", "so …pa… hoti"):
            assert cc.PEYYALA_TOKEN in T(s).keys, s
        t = T("iratā-pe-yogo")
        assert t.keys == ["iratā", "pe", "yogo"]

    def test_page_break_is_metadata_not_token(self):
        t = T("eko dve \x00PB3\x00 tayo", "pts")
        assert t.keys == ["eko", "dve", "tayo"]
        assert t.page_breaks == [(2, "3")]


# ---------------------------------------------------------------- orthography

class TestOrthoKey:
    @pytest.mark.parametrize("a,b", [
        ("saṃghassa", "saṅghassa"),       # nasal before consonant
        ("evam", "evaṃ"),                 # final nasal
        ("paññāpenti", "paññapenti"),     # medial vowel length
        ("ubbillāvitattaṃ", "ubbilāvitattaṃ"),  # gemination
        ("nāḷandaṃ", "nālandaṃ"),         # ḷ/l
        ("paṭhavī", "pathavī"),           # retroflex/dental
        ("vyākaroti", "byākaroti"),       # vy/by
    ])
    def test_equal(self, a, b):
        assert cc.ortho_key(a) == cc.ortho_key(b)

    @pytest.mark.parametrize("a,b", [
        ("bhikkhu", "bhikkhū"),           # final vowel length is morphology
        ("dhamma", "dhammaṃ"),            # presence of a nasal ending
        ("pāṭika", "pāthika"),            # aspiration kept
        ("nādika", "nātika"),             # voicing kept
    ])
    def test_unequal(self, a, b):
        assert cc.ortho_key(a) != cc.ortho_key(b)

    def test_features_named(self):
        assert cc.ortho_features("saṃghassa", "saṅghassa") == ["nasal"]
        assert cc.ortho_features("vāṇṇaṃ", "vaṇṇaṃ") == ["vowel_length"]


class TestSandhiEqual:
    @pytest.mark.parametrize("split,joined", [
        (("evam", "āha"), ("evamāha",)),
        (("yev", "assa"), ("yevassa",)),
        (("bhikkhusaṃghañ", "ca"), ("bhikkhusaṅghañca",)),
        (("ten", "upasaṃkami"), ("tenupasaṅkami",)),
        (("pan", "etaṃ"), ("panetaṃ",)),
        (("yena", "āyasmā"), ("yenāyasmā",)),
        (("ca", "eva"), ("ceva",)),
        (("bhikkhusatehī", "ti"), ("bhikkhusatehīti",)),
        (("paṭhamaṃ", "jhānaṃ"), ("paṭhamajjhānaṃ",)),     # nasal assimilated at junction
    ])
    def test_word_division(self, split, joined):
        assert cc.sandhi_equal(split, joined)

    @pytest.mark.parametrize("split,joined", [
        (("bhikkhusaṃghañ", "ca"), ("bhikkhusaṃghañ",)),   # omission, not division
        (("tumhe", "assatha"), ("tumhehi",)),
        (("dhammo", "ca"), ("dhammañca",)),
    ])
    def test_not_word_division(self, split, joined):
        assert not cc.sandhi_equal(split, joined)


# ---------------------------------------------------------------- alignment

def _check_cover(links, n, m):
    """Links are monotone and cover each token of both sides exactly once."""
    ia = ib = 0
    for a0, a1, b0, b1 in links:
        assert a0 == ia and b0 == ib
        ia, ib = a1, b1
    assert (ia, ib) == (n, m)


class TestAlignPair:
    def test_identical(self):
        a = "evaṃ me sutaṃ ekaṃ samayaṃ".split()
        links = cc.align_pair(a, list(a))
        assert links == [(i, i + 1, i, i + 1) for i in range(5)]

    def test_merge_two_to_one(self):
        a = "anubaddhā honti bhikkhusaṃghañ ca atha kho".split()
        b = "anubaddhā honti bhikkhusaṅghañca atha kho".split()
        links = cc.align_pair(a, b)
        _check_cover(links, len(a), len(b))
        assert (2, 4, 2, 3) in links

    def test_one_to_two_split(self):
        a = "so evamāha bhagavā".split()
        b = "so evam āha bhagavā".split()
        links = cc.align_pair(a, b)
        assert (1, 2, 1, 3) in links

    def test_similarity_not_position(self):
        # difflib paired positionally inside replace blocks; NW pairs by similarity
        a = "x tumhe assatha y".split()
        b = "x tumhe bhikkhave assatha y".split()
        links = cc.align_pair(a, b)
        assert (2, 2, 2, 3) in links          # bhikkhave inserted, not paired with assatha
        assert (2, 3, 3, 4) in links

    def test_omission_not_merged(self):
        a = "honti bhikkhusaṃghañ ca atha".split()
        b = "honti bhikkhusaṃghañ atha".split()
        links = cc.align_pair(a, b)
        assert (1, 2, 1, 2) in links and (2, 3, 2, 2) in links

    def test_repetitive_formula_unique_anchor(self):
        f = "rūpaṃ aniccaṃ vedanā aniccā saññā aniccā".split()
        a = f + ["eko"] + f + ["dve"] + f
        b = f + ["eko"] + f + ["dve"] + f
        b[9] = "aniccaṃ"  # one variant in the middle repetition
        links = cc.align_pair(a, b)
        _check_cover(links, len(a), len(b))
        assert (9, 10, 9, 10) in links

    def test_deterministic(self):
        a = "eko dve tayo cattāro pañca cha satta".split()
        b = "eko tayo dve cattāri pañca satta cha".split()
        assert cc.align_pair(a, b) == cc.align_pair(a, b)

    def test_large_unanchored_block_chunked(self):
        a = [f"a{i}" for i in range(800)]
        b = [f"b{i}" for i in range(700)]
        st = cc.PairStats()
        links = cc.align_pair(a, b, st)
        _check_cover(links, 800, 700)
        assert st.unanchored_tokens == 800


# ---------------------------------------------------------------- classification

class TestClassifyReading:
    @pytest.mark.parametrize("base,rdg,cat", [
        (("saṃghassa",), ("saṅghassa",), "orthographic"),
        (("vāṇṇaṃ",), ("vaṇṇaṃ",), "orthographic"),
        (("yev", "assa"), ("yevassa",), "word_division"),
        (("evam", "āha"), ("evamāha",), "word_division"),
        (("bhikkhusaṃghañ", "ca"), ("bhikkhusaṃghañca",), "word_division"),
        (("ten", "upasaṃkami"), ("tenupasaṅkami",), "word_division"),
        (("tumhe",), ("tumhehi",), "morphological"),
        (("bhikkhu",), ("bhikkhū",), "morphological"),
        (("ubbillāvitā",), ("ubbilāvino",), "morphological"),
        (("āha",), ("avoca",), "lexical"),
        ((), ("bhikkhave",), "addition"),
        (("bhikkhave",), (), "omission"),
        (("pe",), ("rūpaṃ", "aniccaṃ"), "peyyala"),
        ((), ("pe",), "peyyala"),
    ])
    def test_categories(self, base, rdg, cat):
        assert cc.classify_reading(base, rdg)[0] == cat

    def test_identical_is_none(self):
        assert cc.classify_reading(("eko",), ("eko",)) == (None, [])

    def test_no_evaluative_categories(self):
        assert set(cc.CATEGORIES) == {"orthographic", "word_division", "morphological",
                                      "lexical", "omission", "addition", "peyyala"}
        assert "error" not in cc.CATEGORIES and "uncertain" not in cc.CATEGORIES

    def test_division_with_spelling_feature(self):
        cat, feats = cc.classify_reading(("ten", "upasaṃkami"), ("tenupasaṅkami",))
        assert cat == "word_division" and "orthographic" in feats

    def test_sandhi_feature(self):
        cat, feats = cc.classify_reading(("yena", "āyasmā"), ("yenāyasmā",))
        assert cat == "word_division" and "sandhi" in feats


# ---------------------------------------------------------------- multi-witness

DN1_PTS = ("Saṃghassa vā vāṇṇaṃ bhāseyyuṃ tatra tumhe na ānando "
           "tatra ce tumhe assatha ānandino tumhaṃ yev'; assa tena antarāyo")
DN1_SC = ("Saṅghassa vā vaṇṇaṃ bhāseyyuṃ tatra tumhehi na ānando "
          "tatra ce tumhe assatha ānandino tumhaṃ yevassa tena antarāyo")
DN1_THAI = ("Saṃghassa vā vaṇṇaṃ bhāseyyuṃ tatra tumhehi na ānando "
            "tatra ce tumhe bhikkhave assatha ānandino tumhaṃ yevassa tena antarāyo")


class TestCollateTokens:
    def test_every_difference_recorded(self):
        res = collate(pts=DN1_PTS, sc=DN1_SC, vri=DN1_SC, thai=DN1_THAI)
        cats = {tuple(e["pts"]): e["category"] for e in res["apparatus"]}
        assert cats[(0, 1)] == "orthographic"         # Saṃghassa / saṅghassa recorded, not folded
        assert cats[(2, 3)] == "orthographic"         # vāṇṇaṃ / vaṇṇaṃ (third occurrence position)
        assert cats[(5, 6)] == "morphological"        # tumhe / tumhehi
        assert cats[(11, 11)] == "addition"            # Se adds bhikkhave
        assert cats[(14, 16)] == "word_division"       # yev' assa / yevassa

    def test_witness_only_reading_is_kept(self):
        res = collate(pts=DN1_PTS, sc=DN1_SC, vri=DN1_SC, thai=DN1_THAI)
        e = entry_at(res, 11)[0]
        assert reading(e, "thai")["text"] == "bhikkhave"
        assert reading(e, "thai").get("singular") is True
        assert reading(e, "sc").get("base") is True   # SC agrees with PTS in lacking it

    def test_single_witness_difference_reaches_apparatus(self):
        # only Ce differs: earlier releases dropped this ("unknown")
        res = collate(pts="eko dve tayo", sc="eko dve tayo", vri="eko dve tayo", bjt="eko dvi tayo")
        assert len(res["apparatus"]) == 1
        assert res["apparatus"][0]["readings"][1]["wits"] == ["bjt"]

    def test_absent_witness_is_omission_not_agreement(self):
        res = collate(pts="eko dve tayo cattāro", sc="eko dve tayo cattāro", thai="eko cattāro")
        e = entry_at(res, 1)[0]
        assert e["category"] == "omission"
        assert reading(e, "thai")["text"] == ""
        assert e["pts"] == [1, 3]                       # omission run merged

    def test_unavailable_witness_not_counted(self):
        res = collate(pts="eko dve", sc="eko dve")
        assert res["witnesses"] == ["pts", "sc"]
        assert res["apparatus"] == []

    def test_additions_of_several_witnesses_aligned(self):
        res = collate(pts="eko tayo", sc="eko dve tayo", vri="eko dve tayo", bjt="eko dvi tayo")
        adds = entry_at(res, 1)
        assert len(adds) == 1
        texts = {r["text"]: r["wits"] for r in adds[0]["readings"]}
        assert texts == {"": ["pts"], "dve": ["sc", "vri"], "dvi": ["bjt"]}

    def test_page_metadata_on_entries(self):
        toks = {"pts": T("eko dve \x00PB3\x00 tayo cattāro", "pts"), "sc": T("eko dve tayo cattāri")}
        res = cc.collate_tokens(toks, page_prefix="D i ")
        assert res["apparatus"][0]["page"] == "D i 3"
        assert res["alignment"]["sc"]["identical_rate"] == 0.75

    def test_sc_segment_locator(self):
        toks = {"pts": T("eko dve tayo", "pts"), "sc": T("eko dvi tayo")}
        res = cc.collate_tokens(toks, sc_segments=["x:1.1", "x:1.1", "x:1.2"])
        assert res["apparatus"][0]["sc_seg"] == "x:1.1"

    def test_every_witness_token_in_exactly_one_unit(self):
        toks = {w: T(t, w) for w, t in dict(pts=DN1_PTS, sc=DN1_SC, thai=DN1_THAI).items()}
        links = {w: cc.align_pair(toks["pts"].keys, toks[w].keys) for w in ("sc", "thai")}
        units = cc.build_units("pts", toks, links)
        for w in ("pts", "sc", "thai"):
            covered = []
            for u in units:
                lo, hi = u.spans[w]
                covered.extend(range(lo, hi))
            assert covered == list(range(len(toks[w]))), w

    def test_stats_by_witness_and_category(self):
        res = collate(pts=DN1_PTS, sc=DN1_SC, vri=DN1_SC, thai=DN1_THAI)
        st = res["stats"]
        assert st["entries"] == len(res["apparatus"])
        assert sum(st["entries_by_category"].values()) == st["entries"]
        assert st["readings_by_witness"]["thai"]["addition"] == 1
        assert st["readings_by_witness"]["sc"]["agrees_with_base"] >= 1

    def test_weak_pairing_flag(self):
        res = collate(pts="eko āha tayo", sc="eko avoca tayo")
        r = reading(res["apparatus"][0], "sc")
        assert r["category"] == "lexical" and r["weak_pairing"] is True and r["sim"] < 0.5


# ---------------------------------------------------------------- DPD annotation

def _tiny_dpd(tmp_path):
    db = tmp_path / "dpd.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE lookup (lookup_key TEXT PRIMARY KEY, headwords TEXT, roots TEXT, "
                "deconstructor TEXT, variant TEXT, see TEXT, spelling TEXT, grammar TEXT, help TEXT, "
                "abbrev TEXT, abbrev_other TEXT, epd TEXT, rpd TEXT, other TEXT, sinhala TEXT, "
                "devanagari TEXT, thai TEXT)")
    rows = [("tumhe", "[1]", ""), ("yevassa", "", '["yeva + assa"]'), ("tumhehi", "[1]", "")]
    for k, hw, dec in rows:
        con.execute("INSERT INTO lookup VALUES (?,?,'',?,'','','','','','','','','','','','','')", (k, hw, dec))
    con.commit()
    con.close()
    return db


class TestDpdAnnotator:
    def test_values(self, tmp_path):
        dpd = cc.DpdAnnotator(_tiny_dpd(tmp_path))
        assert dpd("tumhe") == "form"
        assert dpd("yevassa") == "sandhi"
        assert dpd("yev") is None

    def test_fails_closed(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            cc.DpdAnnotator(tmp_path / "missing.db")

    def test_annotation_in_readings(self, tmp_path):
        dpd = cc.DpdAnnotator(_tiny_dpd(tmp_path))
        toks = {"pts": T("tumhe yev'; assa", "pts"), "sc": T("tumhehi yevassa")}
        res = cc.collate_tokens(toks, dpd=dpd)
        e = res["apparatus"][0]
        assert reading(e, "sc")["dpd"] == ["form"]
        assert reading(e, "pts")["dpd"] == ["form"]


# ---------------------------------------------------------------- collator glue

class TestCollatorGlue:
    def test_clean_gretil_page_markers_and_heads(self):
        import collate_nikaya as cn
        raw = ("bhāseyyuṃ,\n\nD. i. 1. 7] OF PRAISE AND BLAME. 3\n\n tatra tumhehi "
               "hoti. [page 002] 2 MAHĀVAGGA. [I. 1. 2-2. 2. atha kho bhagavā")
        toks = cc.tokenize_witness(cn.clean_gretil_text(raw), "pts")
        assert toks.keys == ["bhāseyyuṃ", "tatra", "tumhehi", "hoti", "atha", "kho", "bhagavā"]
        assert toks.page_breaks == [(1, "3"), (4, "2")]

    def test_pts_editorial_abbreviations_are_peyyala(self):
        import collate_nikaya as cn
        for raw, keys in [("saddho hoti Text as in xxxiii. xvi ante. Atha", ["saddho", "hoti", "pe", "atha"]),
                          ("ghānāy. . . . pe . . . hoti", ["ghānāy", "pe", "hoti"]),
                          ("dhammā (as in last corresponding answer) Yassa", ["dhammā", "pe", "yassa"])]:
            assert cc.tokenize_witness(cn.clean_gretil_text(raw), "pts").keys == keys

    def test_sc_headings_excluded(self):
        import collate_nikaya as cn
        assert cn.is_sc_heading("dn1:0.2") and cn.is_sc_heading("dn1:1.0") and cn.is_sc_heading("dn1:1.11.0")
        assert not cn.is_sc_heading("dn1:1.1.1") and not cn.is_sc_heading("dhp1:10")
        segs = [{"id": "dn1:1.0", "pali": "1. Paribbājakakathā"}, {"id": "dn1:1.1.1", "pali": "Evaṃ me sutaṃ"}]
        assert cn.clean_sc_segments(segs) == "Evaṃ me sutaṃ"
        assert cn.sc_token_segments(segs) == ["dn1:1.1.1"] * 3

    def test_no_cap_anywhere(self):
        import inspect
        import collate_nikaya as cn
        src = inspect.getsource(cn) + inspect.getsource(cc)
        assert "max_variants" not in src

    def test_concordance_overrides_files(self, tmp_path, monkeypatch):
        import collate_nikaya as cn
        (tmp_path / "alignment").mkdir()
        (tmp_path / "bjt-parsed" / "an").mkdir(parents=True)
        (tmp_path / "bjt-parsed" / "an" / "an4_7.json").write_text(json.dumps({"text": "eko dve"}))
        (tmp_path / "alignment" / "an_concordance.json").write_text(json.dumps(
            {"mappings": {"an4_1": {"bjt": ["an4_7"], "thai": []}}}))
        monkeypatch.setattr(cn, "DATA_DIR", tmp_path)
        cn._concordances.clear()
        data = cn.apply_concordance("an", "an4_1", {"gretil": {"text": "x"}, "thai": {"text": "y"}})
        assert data["bjt"]["text"].split() == ["eko", "dve"]
        assert "thai" not in data
        cn._concordances.clear()

    def test_dump_collation_roundtrip(self, tmp_path):
        import collate_nikaya as cn
        obj = {"schema": "collation/2", "algorithm_version": cc.ALGORITHM_VERSION, "id": "dn1",
               "stats": {"entries": 2}, "apparatus": [{"n": 1}, {"n": 2}]}
        p = tmp_path / "dn1_collation.json"
        cn.dump_collation(obj, p)
        assert json.loads(p.read_text()) == obj
        assert cn._is_current(p)


class TestCollatorSmoke:
    """End-to-end on a tiny synthetic data tree (catches loader/glue errors)."""

    def _tree(self, tmp_path):
        def w(rel, obj):
            f = tmp_path / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        w("gretil-parsed/sn/sn1_1.json", {"text": "Evam me sutaṃ. [page 002] 2 DEVATĀ-SAṂYUTTA I. ekaṃ samayaṃ bhagavā", "volume": 1})
        w("vri-parsed/sn/sn1_1.json", {"text": "Evaṃ me sutaṃ ekaṃ samayaṃ bhagavā"})
        w("vri-parsed/sn/_summary.json", {"samyutta_counts": {"1": 1}})
        w("canonical/sn/sn1.json", {"suttas": [{"id": "sn1.1", "segments": [
            {"id": "sn1.1:0.1", "pali": "Saṁyutta Nikāya"},
            {"id": "sn1.1:1.1", "pali": "Evaṁ me sutaṁ—ekaṁ samayaṁ bhagavā"}]}]})
        w("alignment/sn_bjt_mapping.json", {"mappings": {"sn1.1": {"bjt_files": ["sn1-1"], "confidence": 0.9}}})
        w("bjt-parsed/sn/sn1-1.json", {"text": "Evaṃ me sutaṃ ekaṃ samayaṃ bhagavā"})
        w("thai-parsed/sn/sn1_1.json", {"text": "evaṃ me sutaṃ [3] ekaṃ samayaṃ bhikkhave bhagavā"})

    def test_sn_end_to_end(self, tmp_path, monkeypatch):
        import collate_nikaya as cn
        self._tree(tmp_path)
        monkeypatch.setattr(cn, "DATA_DIR", tmp_path)
        monkeypatch.setattr(cn, "_dpd", lambda k: None)
        cn._bjt_mappings.clear()
        cn._sc_file_cache.clear()
        jobs = cn.collection_jobs("sn")
        assert [j[0] for j in jobs] == ["sn1_1"]
        res = cn.collate_sutta_sn("sn1.1")
        assert "error" not in res, res
        assert res["witnesses"] == ["pts", "sc", "vri", "bjt", "thai"]
        cats = {e["base"]: e["category"] for e in res["apparatus"]}
        assert cats["Evam"] == "orthographic"
        assert any(e["category"] == "addition" for e in res["apparatus"])   # Se bhikkhave
        assert res["pts_page_breaks"] == 1
        assert all(e.get("sc_seg", "").startswith("sn1.1:1") for e in res["apparatus"])
        out = cn.run_collection("sn", out_dir=tmp_path / "out")
        assert out["texts_collated"] == 1
        cn._bjt_mappings.clear()
        cn._sc_file_cache.clear()
