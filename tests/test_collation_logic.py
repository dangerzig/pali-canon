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


@pytest.fixture(autouse=True)
def _no_dpd_lexicon(monkeypatch):
    """Logic tests use the ending list, not the DPD lexicon, unless they ask."""
    monkeypatch.setattr(cc, "HEADWORDS", None)
    monkeypatch.setattr(cc, "SPLITS", None)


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

    def test_stray_control_character(self):
        assert T("eko\x01 dve …pe… tayo").keys == ["eko", "dve", "pe", "tayo"]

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
        ("udāyi", "udāyī"),               # final vowel length (since 2.7.3)
    ])
    def test_equal(self, a, b):
        assert cc.ortho_key(a) == cc.ortho_key(b)

    @pytest.mark.parametrize("a,b", [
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
        (("bhikkhu",), ("bhikkhū",), "orthographic"),     # final length folded (2.7.3)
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
                          ("dhammā [Text as in xxxiii. 2.1 (xvi), ante,237] Atha", ["dhammā", "pe", "atha"]),
                          ("dhammā (as in last corresponding answer) Yassa", ["dhammā", "pe", "yassa"])]:
            assert cc.tokenize_witness(cn.clean_gretil_text(raw), "pts").keys == keys

    def test_pts_word_abbreviations_and_references(self):
        import collate_nikaya as cn
        cases = [
            ("kodho c. u., upanāho c. u., makkho", ["kodho", "pe", "upanāho", "pe", "makkho"]),
            ("na so bhikkhu ā. u. dh. deseyya", ["na", "so", "bhikkhu", "pe", "deseyya"]),
            ("ekissā āp. saṃc. sukkav. pañcāhaparivāsaṃ", ["ekissā", "pe", "pañcāhaparivāsaṃ"]),
            ("bhāvessati a- a- maggam || pe || Kūṭam (I--IV). 1. Sāvatthi",
             ["bhāvessati", "pe", "maggam", "pe", "kūṭam", "sāvatthi"]),
            ("assamaṃ. // ApTha_1,1.2 // Asakkharā", ["assamaṃ", "asakkharā"]),
            ("Kāmasuttaniddeso. Sn_IV,1.1(=766): Kāmaṃ", ["kāmasuttaniddeso", "kāmaṃ"]),
            ("pāpaṃ (Cfr. Dhp. vv.328-30 & p.108.) saddhiṃ", ["pāpaṃ", "saddhiṃ"]),
            ("dve? (i) Nāmañ ca. (ii) Avijjā", ["dve", "nāmañ", "ca", "avijjā"]),
            ("I. Tena samayena", ["tena", "samayena"]),
            ("kho II Tena samayena V hoti (iii) so ii. ca", ["kho", "tena", "samayena", "hoti", "so", "ca"]),
            ("V 1 M 1 Avg 2 Āh 2 Na-Ās 9 Na-hetupaccayā", ["pe", "nahetupaccayā"]),
            ("(The text of this Sutta is identical with that of Sutta No. 35.) Evam", ["pe", "evam"]),
            ("muñjamhā tv eva, Kathañ c Ānanda", ["muñjamhā", "tv", "eva", "kathañ", "c", "ānanda"]),
            ("paccayo. 5. The cases where samanantarapaccayo obtains are the same as in 4. Yesaṃ",
             ["paccayo", "yesaṃ"]),
            ("hetupaccayā? (ix) Siyā (ix, a) Avyākataṃ (g) kusalo", ["hetupaccayā", "siyā", "avyākataṃ", "kusalo"]),
            ("I.- SAṂGAHO Dhātuk_I.1 Rūpakkhandho", ["saṃgaho", "rūpakkhandho"]),
            ("sabbe te ab.-mūlena ekamūlā", ["sabbe", "te", "pe", "mūlena", "ekamūlā"]),
            # Pāli words containing 'to', 'as' after a diacritic are not English
            ("pāto ca Tāvatiṃsesu pātur ahosi || evam eva Jetavane antarahito devesu Tāvatiṃsesu",
             ["pāto", "ca", "tāvatiṃsesu", "pātur", "ahosi", "evam", "eva", "jetavane", "antarahito",
              "devesu", "tāvatiṃsesu"]),
            ("Subhan t' eva hoti so. Atha. na ca. ahan. Tena", ["subhan", "t", "eva", "hoti", "so", "atha", "na", "ca", "ahan", "tena"]),
        ]
        for raw, keys in cases:
            assert cc.tokenize_witness(cn.clean_gretil_text(raw), "pts").keys == keys, raw

    def test_witness_editorial_labels(self):
        import collate_nikaya as cn
        assert cc.tokenize_witness(cn.clean_vri_text("1 . (Ka) ye keci (Kha) ye vā"), "vri").keys == ["ye", "keci", "ye", "vā"]
        assert cc.tokenize_witness(cn.clean_bjt_text("vattabbe?\n\nSa. Paṭikkhepo: nahevaṃ\n\nPa. Pu: puggalo", kathavatthu=True), "bjt").keys == ["vattabbe", "nahevaṃ", "puggalo"]
        assert cc.tokenize_witness(cn.clean_sc_segments([{"id": "ps1.1:1.1", "pali": "<b>Kiṃ sīlan</b>ti cetanā"}]), "sc").keys == ["kiṃ", "sīlanti", "cetanā"]
        assert cc.tokenize_witness(cn.clean_gretil_text("ARIYAVAGGO CXLV. Sāvatthi CCI kho"), "pts").keys == ["ariyavaggo", "sāvatthi", "kho"]

    def test_dense_abbreviation_books(self):
        import collate_nikaya as cn
        raw = "Y. kāma. anuseti, t. vici. anusetīti? Āmantā. tesaṃ itthind na uppajjati hoti. tassa tv eva"
        keys = cc.tokenize_witness(cn.dense_abbreviations(cn.clean_gretil_text(raw)), "pts").keys
        assert keys == ["pe", "anuseti", "pe", "anusetīti", "āmantā", "tesaṃ", "pe", "na", "uppajjati",
                        "hoti", "tassa", "tv", "eva"]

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

    def test_dump_collation_roundtrip(self, tmp_path):
        import collate_nikaya as cn
        obj = {"schema": "collation/2", "algorithm_version": cc.ALGORITHM_VERSION, "id": "dn1",
               "stats": {"entries": 2}, "apparatus": [{"n": 1}, {"n": 2}]}
        p = tmp_path / "dn1_collation.json"
        cn.dump_collation(obj, p)
        assert json.loads(p.read_text()) == obj
        assert cn._is_current(p)


class TestCollatorSmoke:
    """End-to-end on a tiny synthetic concordance tree (loader/glue errors, boundary slips)."""

    def _tree(self, tmp_path):
        def w(rel, obj):
            f = tmp_path / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        # unit 1 ends with "evaṃ me" in Se only (boundary slip); unit 2 = AN 8.1-like
        vols = {
            "gretil": "atha kho bhagavā pakkāmi. [page 150] Evam me sutaṃ ekaṃ samayaṃ bhagavā viharati",
            "vri": "atha kho bhagavā pakkāmi. Evaṃ me sutaṃ ekaṃ samayaṃ bhagavā viharati",
            "thai": "atha kho bhagavā pakkāmi evaṃ me [3] sutaṃ ekaṃ samayaṃ bhikkhave bhagavā viharati",
        }
        cut = {"gretil": vols["gretil"].index("[page"), "vri": vols["vri"].index("Evaṃ"),
               "thai": vols["thai"].index("[3]")}
        dirs = {"gretil": "gretil-parsed", "vri": "vri-parsed", "thai": "thai-parsed"}
        units = {"an1.1": {}, "an1.2": {"pts": "A iv 150"}}
        for wit, text in vols.items():
            f = f"{dirs[wit]}/an/vol.json"
            w(f, {"text": text})
            units["an1.1"][wit] = {"spans": [[f, 0, cut[wit]]], "score": [0.9, 0.9]}
            units["an1.2"][wit] = {"spans": [[f, cut[wit], len(text)]], "score": [0.9, 0.9]}
        w("concordance/an.json", {"collection": "an", "units": units})
        w("canonical/an/an1.json", {"suttas": [
            {"id": "an1.1", "segments": [{"id": "an1.1:1.1", "pali": "Atha kho bhagavā pakkāmi."}]},
            {"id": "an1.2", "segments": [{"id": "an1.2:0.1", "pali": "Aṅguttara Nikāya"},
                                         {"id": "an1.2:1.1", "pali": "Evaṁ me sutaṁ—ekaṁ samayaṁ bhagavā viharati"}]}]})

    def test_an_end_to_end(self, tmp_path, monkeypatch):
        import collate_nikaya as cn
        self._tree(tmp_path)
        monkeypatch.setattr(cn, "DATA_DIR", tmp_path)
        monkeypatch.setattr(cn, "_dpd", lambda k: None)
        assert [j[0] for j in cn.collection_jobs("an")] == ["an1_1", "an1_2"]
        res = cn.collate_unit("an", "an1.2")
        assert "error" not in res, res
        assert res["witnesses"] == ["pts", "sc", "vri", "thai"]
        # Se lacks "evaṃ me" here because it ends Se's previous unit: suppressed
        assert res["stats"]["boundary_slips_suppressed"] + res["stats"]["boundary_slip_readings_flagged"] >= 1
        assert not any(e["category"] == "omission" for e in res["apparatus"])
        assert any(e["category"] == "addition" for e in res["apparatus"])      # Se bhikkhave stays
        assert res["apparatus"][0]["page"] == "A iv 150"
        assert all(e.get("sc_seg", "").startswith("an1.2:1") for e in res["apparatus"])
        out = cn.run_collection("an", out_dir=tmp_path / "out")
        assert out["texts_collated"] == 2
        import witness_units as wu
        wu.DATA_DIR = cn.REPO_DIR / "data"
        wu.concordance.cache_clear(); wu._file_text.cache_clear(); wu._sc_index.cache_clear()


class TestBoundarySlips:
    def test_word_held_by_previous_unit(self):
        # AN 4.10: PTS and Ce begin "me bhikkhave"; M Be Se "Cattārome bhikkhave";
        # "cattāro" ends PTS's and Ce's previous unit
        toks = {"pts": T("me bhikkhave yogā", "pts"), "sc": T("Cattārome bhikkhave yogā"),
                "bjt": T("me bhikkhave yogā")}
        nb = {"pts": (("paribbaje", "ti", "cattāro"), ()), "bjt": (("ti", "cattāro"), ()),
              "sc": (("paribbajeti",), ())}
        res = cc.collate_tokens(toks, neighbours=nb)
        assert res["apparatus"] == []
        assert res["stats"]["boundary_slips_suppressed"] == 1

    def test_real_difference_after_slip_kept(self):
        # AN 3.79: Se's unit starts with "paññāyāti" (end of AN 3.78 in PTS), then
        # "athakho" against PTS "Atha kho": the addition is a slip, the division is real
        toks = {"pts": T("Atha kho āyasmā ānando", "pts"), "thai": T("paññāyāti athakho āyasmā ānando")}
        nb = {"pts": (("samasamo", "paññāyā", "ti"), ()), "thai": (("sulabharūpo", "samasamo"), ())}
        res = cc.collate_tokens(toks, neighbours=nb)
        assert [e["category"] for e in res["apparatus"]] == ["word_division"]
        assert res["stats"]["boundary_slips_suppressed"] == 1

    def test_genuine_initial_omission_kept(self):
        toks = {"pts": T("evam me sutaṃ ekaṃ", "pts"), "thai": T("sutaṃ ekaṃ")}
        nb = {"pts": (("pakkāmi",), ()), "thai": (("pakkāmi",), ())}
        res = cc.collate_tokens(toks, neighbours=nb)
        assert res["apparatus"][0]["category"] == "omission"
        assert res["stats"]["boundary_slips_suppressed"] == 0

    def test_interior_not_affected(self):
        toks = {"pts": T("a b c d e f g h", "pts"), "sc": T("a b c e f g h")}
        nb = {"pts": ((), ()), "sc": (("d",), ("d",))}
        res = cc.collate_tokens(toks, neighbours=nb)
        assert res["apparatus"][0]["category"] == "omission"


class TestPeyyalaPerReading:
    def test_abbreviation_does_not_hide_spelling(self):
        cat, feats = cc.classify_reading(("vacīsaṃkhārā", "pe"), ("vacīsaṅkhārā", "rūpaṃ", "aniccaṃ"))
        assert cat == "orthographic" and "peyyala" in feats

    def test_abbreviation_does_not_hide_division(self):
        cat, _ = cc.classify_reading(("catutthajjhānaṃ", "pe"), ("catutthaṃ", "jhānaṃ", "upasampajja"))
        assert cat == "word_division"

    def test_pure_abbreviation(self):
        assert cc.classify_reading(("pe",), ("rūpaṃ", "aniccaṃ"))[0] == "peyyala"
        assert cc.classify_reading(("eko", "pe"), ("eko", "rūpaṃ"))[0] == "peyyala"

    def test_entry_category_prefers_real_variant(self):
        res = collate(pts="eko rūpaṃ aniccaṃ vedanā aniccā dve tayo", sc="eko pe dve tayo",
                      bjt="eko rūpaṃ aniccaṃ vedanā aniccā dvi tayo")
        cats = [e["category"] for e in res["apparatus"]]
        assert "lexical" in cats or "morphological" in cats

    def test_addition_not_masked_when_base_does_not_abbreviate(self):
        # Se abbreviates, Ce adds a word Ee lacks: Ce's addition is real
        res = collate(pts="eko dve tayo cattāro", thai="eko pe cattāro", bjt="eko dve bhikkhave tayo cattāro")
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if r["wits"] == ["bjt"]}
        assert "addition" in cats


class TestPeyyalaWindowAndHeadings:
    def test_written_out_near_but_not_adjacent_to_pe(self):
        # sn35.101-like: Ce writes out; Ee abbreviates three words later
        res = collate(pts="taṃ vo pahīnaṃ hitāya sukhāya bhavissati pe mano na",
                      bjt="taṃ vo pahīnaṃ kāyo na tumhākaṃ taṃ pajahatha hitāya sukhāya bhavissati sotaṃ mano na")
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if not r.get("base")}
        assert "addition" not in cats

    def test_heading_flagged_and_not_counted(self):
        res = collate(pts="dhammo Vasavatti atha", sc="dhammo Vasavattisuttāni atha")
        e = res["apparatus"][0]
        assert e.get("heading") is True
        assert sum(res["stats"]["entries_by_category"].values()) == 0
        assert res["stats"]["heading_entries"] == 1

    def test_heading_per_reading(self):
        # sn52.5: Se sārīputto is a spelling variant; Ce kaṇṭakīsuttaṃ is a title
        res = collate(pts="atha Sāriputto āyasmā", thai="atha sārīputto āyasmā",
                      bjt="atha kaṇṭakīsuttaṃ āyasmā")
        e = res["apparatus"][0]
        assert not e.get("heading") and e["category"] == "orthographic"
        assert any(r.get("heading") for r in e["readings"])
        assert res["stats"]["entries_by_category"]["orthographic"] == 1

    def test_caps_title_is_heading(self):
        res = collate(pts="cāti OGHAVAGGO atha", sc="cāti ogharāsi atha")
        assert res["apparatus"][0].get("heading") is True


class TestHubComposition:
    def test_compose_covers_all_tokens(self):
        base = "eko pe cha".split()
        hub = "eko dve tayo cattāro pañca cha".split()
        wit = "eko dve tayo bhikkhave cattāro pañca cha".split()
        l = cc.compose_links(cc.align_pair(base, hub), cc.align_pair(hub, wit), 3, 6, 7)
        _check_cover(l, 3, 7)

    def test_hub_keeps_witnesses_consistent(self):
        toks = {"pts": T("eko pe cha", "pts"), "sc": T("eko dve tayo cattāro cha"),
                "vri": T("eko dve tayo cattāro cha"), "bjt": T("eko dve tayo catāro cha")}
        res = cc.collate_tokens(toks, hub="sc")
        # Be agrees with M everywhere: never in a reading of its own
        assert all(r["wits"] != ["vri"] for e in res["apparatus"] for r in e["readings"])
        assert any(r["wits"] == ["bjt"] and r["text"] == "catāro" or "catāro" in r["text"]
                   for e in res["apparatus"] for r in e["readings"])


class TestUnitAnchoring:
    def test_unit_anchored_covers_and_aligns(self):
        h = "eko dve tayo cattāro pañca cha satta aṭṭha nava dasa ekādasa dvādasa".split()
        w = "eko dve tayo cattāro pañca cha satta aṭṭha nava dasa ekādasa dvādasa".split()
        L = cc.unit_anchored_align(h, [0, 6], w)
        _check_cover(L, len(h), len(w))
        assert all(h[a0] == w[b0] for a0, a1, b0, b1 in L)


class TestCeChainedLabels:
    def test_chained_speaker_labels_removed(self):
        import collate_nikaya as cn
        out = cn.clean_bjt_text("okkameyyā'ti. Sa.Paṭiññā: āmantā. Pa.Anu: nanu taṃ Anu.Ṭha: hañci", kathavatthu=True)
        assert out.split() == ["okkameyyā'ti.", "āmantā.", "nanu", "taṃ", "hañci"]


class TestDifferentLine:
    def test_other_line_is_one_reading(self):
        res = collate(pts="dāyakato visujjhati Sā dakkhiṇā n' ev' ubhato visujjhati Yo vītarāgo",
                      sc="dāyakato visujjhati Na taṃ dānaṃ vipulapphalanti brūmi Yo vītarāgo")
        app = [e for e in res["apparatus"] if not e.get("heading")]
        assert len(app) == 1 and app[0]["category"] == "lexical"
        assert app[0]["base"] == "Sā dakkhiṇā n' ev' ubhato visujjhati"

    def test_similar_line_keeps_word_entries(self):
        res = collate(pts="evaṃ me sutaṃ ekaṃ samayaṃ bhagavā", sc="evam me sutaṃ ekaṃ samayam bhagavā")
        assert len(res["apparatus"]) == 2


class TestUddanaAtTitlePosition:
    def test_base_uddana_m_lacks_is_heading(self):
        toks = {"pts": T("bhikkhave ti yodhā parisā mitto vaggo", "pts"),
                "sc": T("bhikkhave ti tatiyo paṇṇāsako niṭṭhito"),
                "bjt": T("bhikkhave ti yodhā parisāmitto vaggo")}
        mask = [False, False, True, True, True]
        res = cc.collate_tokens(toks, sc_heading=(mask, {5}))
        assert all(e.get("heading") for e in res["apparatus"]), [(e["base"], e.get("heading")) for e in res["apparatus"]]


class TestWitnessLabelsAndTitles:
    def test_bjt_titles_labels_letters(self):
        import collate_nikaya as cn
        t = ("ādikammikassāti. \n\nPañcamasikkhāpadaṃ\n\n1. Tena samayena\n\n(Devatā:)\n\nKathañca bhikkhu"
             "\n\nPa. Anuyogo: nanu vuttaṃ ārakā'ti a attheva\n\nKaṇṭakīsuttaṃ\n\nevaṃ vutte")
        out = cn.clean_bjt_text(t, kathavatthu=True).split()
        for w in ("Pañcamasikkhāpadaṃ", "(Devatā:)", "Devatā", "Anuyogo:", "a", "Kaṇṭakīsuttaṃ"):
            assert w not in out
        assert out[-2:] == ["evaṃ", "vutte"] and "attheva" in out

    def test_vri_section_heading_line(self):
        import collate_nikaya as cn
        assert "Pacchājātapaccayādi" not in cn.clean_vri_text("paccayo. \n\nPacchājātapaccayādi \n\n162 . Sappītiko").split()


class TestPeyyalaOwnMarker:
    def test_omission_next_to_the_witness_own_marker(self):
        # Ee writes out a long list; M abbreviates with pe right where it lacks
        # the words, far (> 8 base words) from any marker in the base
        b = "ime diṭṭhiṭṭhānā evaṃgahitā evaṃparāmaṭṭhā evaṃgatikā bhavissanti evaṃabhisamparāyā ti tañca tathāgato pajānāti tato ca uttaritaraṃ pajānāti"
        m = "ime diṭṭhiṭṭhānā pe tato ca uttaritaraṃ pajānāti"
        res = collate(pts=b, sc=m)
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if not r.get("base")}
        assert "omission" not in cats and "peyyala" in cats

    def test_fused_pts_marker(self):
        import collate_nikaya as cn
        assert cn.clean_gretil_text("sassato loko tipe asassato").split() == ["sassato", "loko", "ti", "…pe…", "asassato"]


class TestExpansionBesideMarker:
    def test_written_out_where_another_has_only_the_marker(self):
        res = collate(pts="pāpabhikkhu ahosi sattamaṃ",
                      sc="pāpabhikkhu ahosi pe sattamaṃ",
                      bjt="pāpabhikkhu ahosi so tassa kammassa vipākena sattamaṃ")
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if r["wits"] == ["bjt"]}
        assert cats == {"peyyala"}


class TestMorphologyStrict:
    @pytest.mark.parametrize("b,r,cat", [
        (("mayaṃ",), ("mayampi",), "addition"),            # enclitic pi added
        (("musā", "ti"), ("musā",), "omission"),            # quotative ti dropped
        (("ajānīye", "ca"), ("ājānīyeva",), "lexical"),     # ca exchanged for va
        (("tassa",), ("tasseva",), "addition"),             # eva attached
        (("santuṭṭo",), ("santuṭṭho",), "lexical"),         # stem-internal aspiration
        (("parisandeti",), ("parisanneti",), "lexical"),    # stem-internal nd/nn
        (("tatrūpapatti",), ("tatruppatti",), "lexical"),   # different stem
        (("vattababo",), ("vattabbo",), "lexical"),         # misspelling
        (("pariññeyayaṃ",), ("pariññeyyaṃ",), "lexical"),   # misspelling
        (("kaṇikārā",), ("kaṇṇikārā",), "orthographic"),    # gemination, also of nasals
        (("tumhe",), ("tumhehi",), "morphological"),
        (("paṭijāgaronti",), ("paṭijāgarenti",), "morphological"),
        (("ubbillāvitā",), ("ubbilāvino",), "morphological"),
        (("bhagavā",), ("bhagavato",), "morphological"),
    ])
    def test_categories(self, b, r, cat):
        c, f = cc.classify_reading(b, r)
        assert c == cat, (b, r, c, f)
        if cat in ("addition", "omission") or b == ("ajānīye", "ca"):
            assert "particle" in f


class TestTruncationNeedsEvidence:
    def test_prefix_without_marker_is_not_peyyala(self):
        res = collate(pts="sā ca paññā hoti kusalā", sc="sā ca paññāpanaṃ hoti kusalā")
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if not r.get("base")}
        assert "peyyala" not in cats

    def test_prefix_in_dense_book_is_truncation(self):
        toks = {"pts": T("sā ca paññā hoti kusalā", "pts"), "sc": T("sā ca paññāpanaṃ hoti kusalā")}
        res = cc.collate_tokens(toks, dense_abbreviation=True)
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if not r.get("base")}
        assert cats == {"peyyala"}

    def test_no_expansion_chain_far_from_any_marker(self):
        words = " ".join(f"w{i}x" for i in range(60))
        res = collate(pts="pe " + words + " ante", sc="ka kha ga " + words + " ante puna")
        far = [e for e in res["apparatus"] if e["pts"][0] > 40]
        assert far and all(e["category"] != "peyyala" for e in far)


class TestEvidentTruncation:
    def test_cut_word_and_nidana_stay_peyyala(self):
        res = collate(pts="Sāvatthi Atha kho thullaccayāp", sc="Sāvatthinidānaṃ Atha kho thullaccayāpattikkhandhena")
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"] if not r.get("base")}
        assert cats == {"peyyala"}

    def test_list_word_is_not_a_title(self):
        assert not cc._is_title_reading(["suttaṃ", "geyyaṃ", "veyyākaraṇassa", "hetu"])
        assert cc._is_title_reading(["kaṇṭakīsuttaṃ"]) and cc._is_title_reading(["dasakaṃ", "niṭṭhitaṃ"])


class TestTitleWordsOnlyAtTitles:
    def test_ordinals_in_prose_are_not_headings(self):
        res = collate(pts="vivicc' eva kāmehi paṭhamaṃ jhānaṃ upasampajja viharati dutiyaṃ pi",
                      sc="vivicceva kāmehi paṭhamajjhānaṃ upasampajja viharati dutiyampi")
        assert not any(e.get("heading") for e in res["apparatus"])

    def test_body_segment_blocks_title_words(self):
        toks = {"pts": T("idaṃ vuccati suttaṃ bhikkhave", "pts"), "sc": T("idaṃ vuccati suttanti bhikkhave")}
        res = cc.collate_tokens(toks, sc_heading=([False] * 4, set()))
        assert not any(e.get("heading") for e in res["apparatus"])


class TestSameLettersNeverParticle:
    @pytest.mark.parametrize("b,r", [
        (("saṃkhārā", "ti"), ("saṅkhārāti",)),
        (("sabbam", "atthīti"), ("sabbamatthiti",)),
        (("paraṃ", "maraṇā", "ti"), ("parammaraṇāti",)),
        (("saṃkhatan", "ti"), ("saṅkhatanti",)),
        (("paṇam", "atimāpeti"), ("pāṇamatimāpeti",)),
        (("saccikaṭṭhaparamaṭṭhenāti",), ("saccikaṭṭhaparamatthenā", "ti")),
    ])
    def test_joined_letters_equal_is_not_addition_or_omission(self, b, r):
        assert cc.ortho_key("".join(b)) == cc.ortho_key("".join(r))
        assert cc.classify_reading(b, r)[0] not in ("addition", "omission")

    def test_verb_endings_are_not_particles(self):
        assert cc.classify_reading(("deseti",), ("desesi",))[0] not in ("addition", "omission")


class TestMorphology7b:
    @pytest.mark.parametrize("b,r,cat", [
        (("udāyi",), ("udāyī",), "orthographic"),                 # final vowel length
        (("paṇḍakasaññī",), ("paṇḍakasaññi",), "orthographic"),
        (("saddhammaṃ",), ("saddhammanti",), "addition"),         # fused ti, ṃ -> n
        (("buddhānasāsananti",), ("buddhānasāsanaṃ",), "omission"),
        (("sakkosi",), ("sakkoti",), "morphological"),            # no syllable elision (2.8): an ending
        (("taṃ",), ("taññeva",), "addition"),
        (("bhīto",), ("bhītova",), "addition"),
        (("ām", "ayya"), ("āma", "ayya"), "word_division"),       # elided vowel
        (("evam", "eva"), ("evamevaṃ",), "word_division"),        # niggahīta + division
        (("metaṃ",), ("me",), "lexical"),                          # me + etaṃ
        (("vedanā",), ("vedanaṃ",), "morphological"),
        (("cavanadhammaṃ", "yeva"), ("cavanadhammaññeva",), "word_division"),  # same particle
        (("khippaṃ", "yeva"), ("khippameva",), "word_division"),
        (("desissāmi",), ("desessāmi",), "lexical"),                # e/i spelling, not an ending
    ])
    def test_categories(self, b, r, cat):
        assert cc.classify_reading(b, r)[0] == cat

    def test_dpd_decides_morphology(self, monkeypatch):
        import collate_nikaya as cn
        if not cn.DPD_DB.exists():
            pytest.skip("no DPD database")
        monkeypatch.setattr(cc, "HEADWORDS", cn.dpd_headwords)
        assert cc.classify_reading(("paṭicca",), ("paṭicci",))[0] == "lexical"     # paṭicci: not a DPD form
        assert cc.classify_reading(("tathāgato",), ("tathāgatā",))[0] == "morphological"
        assert cc.classify_reading(("samāpajjissasi",), ("samāpajjasi",))[0] == "morphological"
        monkeypatch.setattr(cc, "SPLITS", cn.dpd_splits)
        assert cc.classify_reading(("mayaṃ",), ("mayampi",))[0] == "addition"        # DPD: mayaṃ + api
        assert cc.classify_reading(("gacchanti",), ("gacchaṃ",))[0] != "omission"   # verb ending, not ti
        assert cc.classify_reading(("deseti",), ("desesi",))[0] == "morphological"


class TestDisplacedFormula:
    def test_copy_paired_with_the_wrong_repeat_is_realigned(self):
        b = "p q r s t a b c d e u v w x a b c d e k l m n o".split()
        w = list(b)
        n = len(b)
        # displaced: base's first 'a b c d e' unpaired, witness's second copy unpaired
        L = [(i, i + 1, i, i + 1) for i in range(5)]
        L += [(i, i + 1, 5, 5) for i in range(5, 10)]
        L += [(i, i + 1, i - 5, i - 4) for i in range(10, 19)]
        L += [(19, 19, 14 + d, 15 + d) for d in range(5)]
        L += [(i, i + 1, i, i + 1) for i in range(19, n)]
        fixed, k = cc.repair_displaced(L, b, w)
        assert k >= 1 and cc._n_ident(fixed, b, w) == n


class TestStaggeredAdditions:
    def test_same_added_text_placed_apart_is_merged(self):
        toks = {"pts": T("ca", "pts"), "sc": T("ca yaṃ taṃ ariyā"),
                "vri": T("ca yaṃ taṃ ariyā"), "bjt": T("ca yantaṃ ariyā")}
        U = cc.Unit
        units = [U((0, 1), {"pts": (0, 1), "sc": (0, 1), "vri": (0, 1), "bjt": (0, 1)}),
                 U((1, 1), {"pts": (1, 1), "sc": (1, 2), "vri": (1, 1), "bjt": (1, 1)}),
                 U((1, 1), {"pts": (1, 1), "sc": (2, 4), "vri": (1, 4), "bjt": (1, 3)})]
        out, n = cc.merge_staggered(units, toks, "pts")
        assert n == 1 and len(out) == 2
        assert out[1].spans == {"pts": (1, 1), "sc": (1, 4), "vri": (1, 4), "bjt": (1, 3)}


class TestPeyyalaWindowPerEntry:
    def test_no_chaining_away_from_the_marker(self):
        words = "dhammā rūpaṃ vedanā saññā saṅkhārā viññāṇaṃ cakkhu sotaṃ ghānaṃ jivhā kāyo mano rūpā saddā gandhā rasā".split()
        b = ["pe"] + words
        w = ["rūpaṃ"] + words[:]          # w writes out where the base abbreviates
        w[7] = "cakkhuṃ"                     # a variant 6 words on (chains the run)
        w.insert(14, "puna")                 # an addition 14 words after the marker
        res = cc.collate_tokens({"pts": T(" ".join(b).replace("pe", "…pe…"), "pts"), "sc": T(" ".join(w))})
        add = [e for e in res["apparatus"] if any(r["text"] == "puna" for r in e["readings"])]
        assert add and add[0]["category"] == "addition"


class TestSplitWords:
    def test_compound_divided_differently_is_one_unit(self):
        toks = {"pts": T("na ca hetu-dhammehi", "pts"), "sc": T("na ca hetūhi dhammehi")}
        U = cc.Unit
        units = [U((0, 2), {"pts": (0, 2), "sc": (0, 2)}),
                 U((2, 2), {"pts": (2, 2), "sc": (2, 3)}),
                 U((2, 3), {"pts": (2, 3), "sc": (3, 4)})]
        out, n = cc.merge_split_words(units, toks, "pts")
        assert n == 1 and out[-1].spans == {"pts": (2, 3), "sc": (2, 4)}

    def test_real_addition_next_to_same_word_kept(self):
        toks = {"pts": T("evaṃ vutte", "pts"), "sc": T("evaṃ evaṃ vutte")}
        U = cc.Unit
        units = [U((0, 0), {"pts": (0, 0), "sc": (0, 1)}), U((0, 1), {"pts": (0, 1), "sc": (1, 2)})]
        assert cc.merge_split_words(units, toks, "pts")[1] == 0


class TestSuspectWitnesses:
    def test_absolute_and_relative_screen(self):
        al = {"sc": {"identical_rate": 0.6}, "vri": {"identical_rate": 0.62},
              "bjt": {"identical_rate": 0.19}, "thai": {"identical_rate": 0.05}}
        s = cc.suspect_witnesses(al)
        assert set(s) == {"bjt", "thai"}
        al["sc"]["identical_rate"] = 0.40   # M itself low: abbreviated base, not a wrong text
        assert set(cc.suspect_witnesses(al)) == {"thai"}


class TestDocumentedFolds:
    def test_retroflex_dental_and_vy_by_are_orthographic(self):
        # docs/critical_edition_schema.md and docs/collation_method.md §5
        assert cc.classify_reading(("paṭhavī",), ("pathavī",))[0] == "orthographic"
        assert cc.classify_reading(("vyākaroti",), ("byākaroti",))[0] == "orthographic"


class TestHeadingSegmentExtraction:
    def test_uddana_block_inside_other_section_closes(self):
        sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
        import extract_sc_heading_segments as x
        t = {"a:1": "<p class='end'>{}</p>",
             "a:2": "<section class='vinaya-vinita'><section class='uddana'><p class='uddana-intro'>{}</p>",
             "a:3": "<blockquote class='uddanagatha'><p><span class='verse-line'>{}</span>",
             "a:4": "<span class='verse-line'>{}</span></p></blockquote></section>",
             "a:5": "<p>{}</p>",
             "a:6": "<h3>{}</h3>",
             "a:7": "<p>{}</p></section>"}
        assert x.heading_segments(t) == ["a:1", "a:2", "a:3", "a:4", "a:6"]


class TestMergeBest:
    def test_piecewise_choice(self):
        bk = list("abcxdefg")
        wk = list("abcydefg")
        good = [(0, 1, 0, 1), (1, 2, 1, 2), (2, 3, 2, 3), (3, 4, 3, 4), (4, 5, 4, 5), (5, 6, 5, 6), (6, 7, 6, 7), (7, 8, 7, 8)]
        bad = [(0, 1, 0, 1), (1, 2, 1, 2), (2, 3, 2, 3), (3, 4, 3, 3), (4, 5, 3, 4), (5, 6, 4, 6), (6, 7, 6, 7), (7, 8, 7, 8)]
        out, taken = cc.merge_best(bad, good, bk, wk)
        assert cc._n_ident(out, bk, wk) == 7 and taken
        out2, taken2 = cc.merge_best(good, bad, bk, wk)
        assert out2 == good and not taken2

    def test_paragraph_starts(self):
        assert cc.paragraph_starts(["dn1:1.1", "dn1:1.1", "dn1:1.2", "dn1:2.1"]) == [0, 3]


class TestMarkupHeadings:
    def test_uddana_and_title_gap_by_markup(self):
        toks = {"pts": T("evaṃ me sutaṃ ekaṃ samayaṃ bhagavā viharati", "pts"),
                "sc": T("evaṃ me sutaṃ ekaṃ samayaṃ bhagavā viharati paṭhamaṃ khettaṃ vajjiputto"),
                "bjt": T("kasisuttaṃ evaṃ me sutaṃ ekaṃ samayaṃ bhagavā viharati paṭhamaṃ khetto vajjiputto")}
        mask = [False] * 7 + [True, True, True]
        res = cc.collate_tokens(toks, sc_heading=(mask, {0}))
        app = res["apparatus"]
        assert app and all(e.get("heading") for e in app)
        assert {e["heading_by"] for e in app} == {"markup"}
        assert res["stats"]["heading_entries_by"] == {"markup": len(app)}

    def test_unit_end_heading_is_per_reading(self):
        # 2.9.5: after M's last word Ee prints the next title, Se its colophon
        # title, and Ce writes out the abbreviated text: Ce's reading is
        # counted (peyyāla), the title readings are headings
        e = {"pts": [9, 10], "readings": [
            {"text": "Nāgo", "wits": ["pts"], "base": True, "_keys": ("nāgo",)},
            {"text": "", "wits": ["sc", "vri"], "category": "omission", "_keys": ()},
            {"text": "maggaṃ bhāveti", "wits": ["bjt"], "category": "lexical", "_keys": ("maggaṃ", "bhāveti")},
            {"text": "nāgasuttaṃ", "wits": ["thai"], "category": "lexical", "_keys": ("nāgasuttaṃ",)}]}
        assert cc._unit_end_heading(e, [cc._strip_title_ending("nāgasutta")], {"bjt"}) is False
        h = {r["text"]: bool(r.get("heading")) for r in e["readings"] if not r.get("base")}
        assert h == {"": True, "maggaṃ bhāveti": False, "nāgasuttaṃ": True}
        assert e["category"] == "peyyala" and e["readings"][2]["category"] == "peyyala"

    def test_unit_end_paratext_stays_heading(self):
        # a homage formula or uddāna words (no abbreviation written out) stay
        # headings; with M's uddāna in the entry the whole entry is a heading
        e = {"pts": [9, 9], "readings": [
            {"text": "", "wits": ["pts", "sc"], "base": True, "_keys": ()},
            {"text": "Dasamaṃ", "wits": ["vri"], "category": "addition", "_keys": ("dasamaṃ",)},
            {"text": "sammāsambuddhassa", "wits": ["bjt"], "category": "addition", "_keys": ("sammāsambuddhassa",)}]}
        assert cc._unit_end_heading(e, []) is True
        e = {"pts": [9, 9], "loc": {"sc": [3, 5]}, "readings": [
            {"text": "", "wits": ["pts"], "base": True, "_keys": ()},
            {"text": "Bālapaṇḍito devadūtañca", "wits": ["sc"], "category": "addition",
             "_keys": ("bālapaṇḍito", "devadūtañca")},
            {"text": "paṇḍitabhūmi devadūto", "wits": ["thai"], "category": "peyyala",
             "_keys": ("paṇḍitabhūmi", "devadūto")}]}
        assert cc._unit_end_heading(e, [], {"thai"}) is True

    def test_unit_end_expansion_is_counted(self):
        e = {"pts": [9, 9], "readings": [
            {"text": "", "wits": ["pts", "sc"], "base": True, "_keys": ()},
            {"text": "paññāya abhisamayo", "wits": ["bjt"], "category": "peyyala",
             "features": ["addition", "expansion"], "_keys": ("paññāya", "abhisamayo")}]}
        assert cc._unit_end_heading(e, []) is False
        assert e["category"] == "peyyala" and not e["readings"][1].get("heading")

    def test_unit_end_expansion_needs_text_support(self):
        # 2.9.6: a unit-end reading is counted only when most of its words
        # occur in the unit in the base or another witness; paratext (uddāna,
        # editors' notes, a lone next-unit nidāna, ordinals) stays a heading
        uk = {w: {cc.ortho_key(k) for k in ks} for w, ks in
              {"pts": ("paññāya", "abhisamayo", "bhikkhave"), "sc": ("bhikkhave",),
               "bjt": ("rūpaṃ", "aniccaṃ")}.items()}
        def ent(text, keys):
            return {"pts": [9, 9], "readings": [
                {"text": "", "wits": ["pts", "sc"], "base": True, "_keys": ()},
                {"text": text, "wits": ["bjt"], "category": "peyyala",
                 "features": ["addition", "expansion"], "_keys": keys}]}
        e = ent("paññāya abhisamayo", ("paññāya", "abhisamayo"))
        assert cc._unit_end_heading(e, [], unit_keys=uk) is False
        for keys in [("cuddasamo", "tatruddānaṃ", "tathāgataṃ"), ("antaritapāṭho", "machasaṃ"),
                     ("imo", "iti", "machasaṃ", "potthake", "na"), ("sāvatthi",),
                     ("sāvatthinidānaṃ",), ("dasamaṃ",), ("pe",), ("gaṅgāpeyyālaṃ",)]:
            e = ent(" ".join(keys), keys)
            assert cc._unit_end_heading(e, [], unit_keys=uk) is True, keys
        # words not in the unit (another unit's text): stays a heading
        e = ent("rūpaṃ aniccaṃ", ("rūpaṃ", "aniccaṃ"))
        assert cc._unit_end_heading(e, [], unit_keys=uk) is True
        # one expansion split over entries is judged as a whole: a supported
        # short fragment of an unsupported expansion stays a heading
        e = ent("bhikkhave", ("bhikkhave",))
        ww = {"bjt": ["bhikkhave", "rūpaṃ", "aniccaṃ", "vedanā"]}
        assert cc._unit_end_heading(e, [], unit_keys=uk, wit_words=ww) is True
        e = ent("bhikkhave", ("bhikkhave",))
        ww = {"bjt": ["bhikkhave", "paññāya", "abhisamayo", "vedanā"]}
        assert cc._unit_end_heading(e, [], unit_keys=uk, wit_words=ww) is False

    def test_unit_end_paratext_words(self):
        assert cc._unit_end_paratext(("tassuddānaṃ",))
        assert cc._unit_end_paratext(("namo", "tassa", "sammāsambuddhassa"))
        assert cc._unit_end_paratext(("rājagahe", "nidānaṃ"))
        assert not cc._unit_end_paratext(("sāvatthiyaṃ", "viharati", "jetavane", "anāthapiṇḍikassa"))
        assert not cc._unit_end_paratext(("dukkhaṃ", "aniccaṃ"))

    def test_text_variant_outside_markup_is_kept(self):
        toks = {"pts": T("evaṃ me sutaṃ", "pts"), "sc": T("evaṃ me sūtaṃ")}
        res = cc.collate_tokens(toks, sc_heading=([False, False, False], set()))
        assert [e.get("heading") for e in res["apparatus"]] == [None]


class TestPtsEnglishRemnants:
    def test_reading_is_peyyala_and_notes_dropped(self):
        import collate_nikaya as cn
        toks = cn.clean_gretil_text("rūpaṃ reading itthindriyaṃ the also dhammā").split()
        assert "reading" not in toks and "the" not in toks and "also" not in toks
        assert "…pe…" in toks and "dhammā" in toks


class TestPageLabels:
    def test_volume_in_sentinel(self):
        import collate_nikaya as cn
        t = cn.label_pages(cn.clean_gretil_text("[page 023] Tena samayena [page 024] buddho"), "suttavibhanga1")
        assert [lab for _, lab in cc.tokenize_witness(t, "pts").page_breaks] == ["Vin iii 23", "Vin iii 24"]


class TestPtsInstructions:
    def test_notes_become_peyyala(self):
        import collate_nikaya as cn
        t = ("Adhigato kho repeat from p.167 1.31 to p.173 1.6; bhikkhave substitute rājakumāra) āharanti "
             "aṅgehi (=ch. 2-5. Instead of tajjaniyakammaṃ read niyassakammaṃ) idha "
             "akusalā ti? (Answer as opposite, substituting akusala-.) Ye keci (Sāriputta) ca")
        toks = cn.clean_gretil_text(t).split()
        for w in ("repeat", "substitute", "rājakumāra)", "Instead", "tajjaniyakammaṃ", "Answer", "opposite", "ch."):
            assert w not in toks
        assert "(Sāriputta)" in toks and "āharanti" in toks and toks.count("…pe…") >= 3


class TestCeEnglishNotes:
    def test_notes_and_filler_removed(self):
        import collate_nikaya as cn
        out = cn.clean_bjt_text("asaṅgahitaṃ. [Page 24 of BJT is Missing] kakakakakaka aaaaaa 116. Cakkhu "
                                "vattabbe [Two and half pages missing 2.] iddhibalena dhammā[a. PTS Page 258] attheva")
        assert out.split() == ["asaṅgahitaṃ.", "116.", "Cakkhu", "vattabbe", "iddhibalena", "dhammā", "attheva"]


class TestBaseGap:
    def _e(self, p, k, wits=("sc", "vri", "bjt")):
        return {"pts": [p, p], "readings": [{"text": "", "wits": ["pts"], "base": True},
                                           {"text": " ".join(["x"] * k), "wits": list(wits)}]}

    def test_long_run_without_base_is_gap(self):
        app = [self._e(10, 300), self._e(10, 250), self._e(11, 40)]
        assert cc.mark_base_gaps(app, "pts") == 2
        assert app[0].get("base_gap") and app[1].get("base_gap") and not app[2].get("base_gap")

    def test_one_witness_is_not_gap(self):
        app = [self._e(10, 600, wits=("thai",))]
        assert cc.mark_base_gaps(app, "pts") == 0


class TestWitnessNonText:
    def test_bjt_page_labels(self):
        import collate_nikaya as cn
        t = cn.clean_bjt_text("sacchikātabbā. \n\nPiṭuva:474\n\nKatame tayo ahosi. Piṭu aṃka:112 Atha")
        assert "Piṭu" not in t and "474" not in t and "Katame" in t and "Atha" in t

    def test_thai_tata_and_stray_h(self):
        import collate_nikaya as cn
        t = cn.clean_thai_text("gantata vā tikkhattata .pe.h [142] bhikkhuṃ .h atha")
        assert t.split()[:3] == ["gantuṃ", "vā", "tikkhattuṃ"]
        assert " h " not in f" {t} " and ".h" not in t


class TestDisplacedAdditionAndShortRun:
    # both extensions are experimental and off by default (2.9.1); the
    # function itself is exercised here directly
    def test_switches_off_by_default(self):
        assert cc.DISPLACED_ADDITIONS is False and cc.DISPLACED_SHORT_RUNS is False

    def test_addition_at_wrong_copy_realigned(self):
        b = "p q r s t a b c d e u v w x a b c d e k l m n o".split()
        w = list(b)
        n = len(b)
        # witness-first view of a displaced addition: the witness's first copy
        # unpaired, the base's second copy unpaired
        L = [(i, i + 1, i, i + 1) for i in range(5)]
        L += [(i, i + 1, 5, 5) for i in range(5, 10)]
        L += [(i, i + 1, i - 5, i - 4) for i in range(10, 19)]
        L += [(19, 19, 14 + d, 15 + d) for d in range(5)]
        L += [(i, i + 1, i, i + 1) for i in range(19, n)]
        base_first = cc._swap(L)          # as collate_tokens holds it
        fixed, k = cc.repair_displaced(cc._swap(base_first), w, b)
        assert k >= 1 and cc._n_ident(cc._swap(fixed), b, w) == n

    def test_short_run_with_long_word_is_tried(self, monkeypatch):
        monkeypatch.setattr(cc, "DISPLACED_SHORT_RUNS", True)
        b = "paṭhavīdhātu āpodhātu tejodhātu nirujjhanti seyyathīdaṃ paṭhavīdhātu āpodhātu".split()
        w = "paṭhavīdhātu āpodhātu tejodhātu nirujjhanti seyyathīdaṃ paṭhavīdhātu āpodhātu".split()
        L = [(0, 1, 0, 1), (1, 2, 1, 2), (2, 3, 2, 3), (3, 4, 3, 4), (4, 5, 4, 4),
             (5, 5, 4, 5), (5, 6, 5, 6), (6, 7, 6, 7)]
        fixed, k = cc.repair_displaced(L, b, w)
        assert cc._n_ident(fixed, b, w) == len(b)
        monkeypatch.setattr(cc, "DISPLACED_SHORT_RUNS", False)
        _, k = cc.repair_displaced(L, b, w)
        assert k == 0


class TestNidanaAbbreviation:
    def test_place_nidanam_is_marker(self):
        import collate_nikaya as cn
        assert cn.mark_nidana("Sāvatthi nidānaṃ Atha kho").split() == ["Sāvatthi", "…pe…", "Atha", "kho"]
        assert cn.mark_nidana("sāvatthinidānaṃ atha").split() == ["sāvatthi", "…pe…", "atha"]
        assert cn.mark_nidana("dukkhassa nidānaṃ").split() == ["dukkhassa", "nidānaṃ"]


class TestStaggeredNotWithBase:
    def test_merge_does_not_swallow_word_division(self):
        toks = {"pts": T("avipākan ti āmantā kusalaṃ", "pts"), "sc": T("avipākanti āmantā"),
                "bjt": T("avipākanti kusalaṃ āmantā")}
        U = cc.Unit
        units = [U((0, 2), {"pts": (0, 2), "sc": (0, 1), "bjt": (0, 1)}),
                 U((2, 3), {"pts": (2, 3), "sc": (1, 2), "bjt": (1, 3)}),
                 U((3, 4), {"pts": (3, 4), "sc": (2, 2), "bjt": (3, 3)})]
        out, n = cc.merge_staggered(units, toks, "pts")
        assert all(u.base != (0, 4) for u in out) and (0, 2) in [u.base for u in out]

    def _units(self, first):
        toks = {"pts": T(first + " sādh āvuso ti", "pts"), "sc": T("kho sādhāvusoti"),
                "bjt": T("kho sādhāvusoti")}
        U = cc.Unit
        units = [U((0, 1), {"pts": (0, 1), "sc": (0, 1), "bjt": (0, 0)}),
                 U((1, 4), {"pts": (1, 4), "sc": (1, 2), "bjt": (0, 2)})]
        return cc.merge_staggered(units, toks, "pts")

    def test_division_guard_stops_merge_outside_peyyala(self):
        out, n = self._units("ca")
        assert n == 0 and len(out) == 2

    def test_division_guard_not_inside_peyyala_window(self):
        # a written-out formula against Ee '…pe… Sādh' āvuso ti' stays one entry
        out, n = self._units("…pe…")
        assert n == 1 and len(out) == 1


class TestNextUnitTitle:
    def test_next_title_at_unit_end_is_heading(self):
        toks = {"pts": T("pajānātīti Eso attā", "pts"), "sc": T("pajānātīti")}
        res = cc.collate_tokens(toks, next_title=T("Soattāsutta").keys)
        assert all(e.get("heading") for e in res["apparatus"])
        res2 = cc.collate_tokens(toks, next_title=T("Kammasutta").keys)
        assert not all(e.get("heading") for e in res2["apparatus"])


class TestLongBoundarySlip:
    def test_long_run_in_witness_previous_unit_is_a_slip(self):
        b = "nāhaṃ bhikkhave sañcetanikānaṃ kammānaṃ katānaṃ upacitānaṃ appaṭisaṃveditvā byantībhāvaṃ vadāmi sa kho so"
        se = "sa kho so"
        toks = {"pts": T(b, "pts"), "thai": T(se)}
        prev_tail_se = tuple(T("dukkhassantakiriyaṃ vadāmi " + " ".join(b.split()[:-3])).keys)
        nb = {"pts": ((), ()), "thai": (prev_tail_se, ())}
        res = cc.collate_tokens(toks, neighbours=nb)
        assert not [e for e in res["apparatus"] if not e.get("heading")]
        assert res["stats"]["boundary_slips_suppressed"] >= 1


class TestParticlesV29:
    def test_elided_single_consonant(self):
        assert cc.classify_reading(("na", "c", "attakilamatha"), ("na", "ca", "attakilamatha"))[0] == "word_division"

    def test_ca_eva_fused(self):
        assert cc.classify_reading(("adhammakamman", "ca"), ("adhammakammañceva",)) == ("addition", ["addition", "particle"])

    def test_dpd_particles_and_pronouns(self, monkeypatch):
        import collate_nikaya as cn
        if not cn.DPD_DB.exists():
            pytest.skip("no DPD database")
        monkeypatch.setattr(cc, "HEADWORDS", cn.dpd_headwords)
        monkeypatch.setattr(cc, "SPLITS", cn.dpd_splits)
        assert cc.classify_reading(("katamaṃ", "nu"), ("katamannu",))[0] == "word_division"
        assert cc.classify_reading(("yaṃ", "rūpā"), ("ye", "rūpā"))[0] == "morphological"
        assert cc.classify_reading(("ca",), ("ce",))[0] == "lexical"

    def test_short_form_plus_particle(self, monkeypatch):
        # 2.9.5: a short form with an attached particle the DPD confirms is a
        # particle addition, not morphology; yad / yaṃ is a sandhi spelling
        import collate_nikaya as cn
        if not cn.DPD_DB.exists():
            pytest.skip("no DPD database")
        monkeypatch.setattr(cc, "HEADWORDS", cn.dpd_headwords)
        monkeypatch.setattr(cc, "SPLITS", cn.dpd_splits)
        for a, b in (("ye", "yepi"), ("me", "meti"), ("te", "teva"), ("so", "sopi"), ("ahu", "ahudeva")):
            assert cc.classify_reading((a,), (b,)) == ("addition", ["addition", "particle"]), (a, b)
        assert cc.classify_reading(("yad",), ("yaṃ",))[0] == "orthographic"
        assert cc.classify_reading(("yan",), ("yaṃ",))[0] == "orthographic"
        assert cc.classify_reading(("yaṃ",), ("ye",))[0] == "morphological"
        assert cc.classify_reading(("jānāti",), ("jānanti",))[0] == "morphological"


class TestDuplicateWithSlip:
    def test_mixed_slip_merge_keeps_witness_counted(self):
        e = {"readings": [{"text": "dhamme", "wits": ["pts", "sc"], "base": True},
                          {"text": "", "wits": ["bjt"], "category": "omission"},
                          {"text": "", "wits": ["thai"], "category": "peyyala", "boundary_slip": True}]}
        cc._merge_duplicate_readings(e, 4)
        r = [x for x in e["readings"] if not x.get("base")][0]
        assert r["wits"] == ["bjt", "thai"] and not r.get("boundary_slip")
        cc._recategorize(e)
        assert e["category"] == "omission"
        assert r["slip_wits"] == ["thai"]
        assert cc.witness_category(r, "thai") is None and cc.witness_category(r, "bjt") == "omission"

    def test_slip_and_expansion_keep_entry_peyyala(self):
        # M/Be/Se expand an abbreviation; Ce's same (empty) reading is a slip:
        # the merged reading stays peyyāla and Ce is not counted (2.9.5)
        e = {"readings": [{"text": "me", "wits": ["pts"], "base": True},
                          {"text": "", "wits": ["sc", "vri", "thai"], "category": "peyyala",
                           "features": ["omission", "expansion"]},
                          {"text": "", "wits": ["bjt"], "category": "omission", "boundary_slip": True}]}
        cc._merge_duplicate_readings(e, 5)
        r = e["readings"][1]
        assert r["category"] == "peyyala" and r["slip_wits"] == ["bjt"]
        assert not r.get("boundary_slip") and not r.get("expansion_wits")
        assert e["category"] == "peyyala"
        assert [cc.witness_category(r, w) for w in r["wits"]] == ["peyyala", "peyyala", None, "peyyala"]

    def test_all_slipped_stays_slip(self):
        e = {"readings": [{"text": "me", "wits": ["pts"], "base": True},
                          {"text": "", "wits": ["sc"], "category": "omission", "boundary_slip": True},
                          {"text": "", "wits": ["bjt"], "category": "peyyala", "boundary_slip": True}]}
        cc._merge_duplicate_readings(e, 5)
        r = e["readings"][1]
        assert r.get("boundary_slip") and not r.get("slip_wits")

    def test_three_way_merge_keeps_each_status(self):
        e = {"readings": [{"text": "a", "wits": ["pts"], "base": True},
                          {"text": "", "wits": ["sc"], "category": "peyyala", "features": ["expansion"]},
                          {"text": "", "wits": ["vri"], "category": "omission"},
                          {"text": "", "wits": ["thai"], "category": "omission", "boundary_slip": True}]}
        assert cc._merge_duplicate_readings(e, 5) == 2
        r = e["readings"][1]
        assert r["category"] == "omission" and r["expansion_wits"] == ["sc"] and r["slip_wits"] == ["thai"]
        st = cc._stats([dict(e, category="omission", pts=[0, 1])], "pts", ["pts", "sc", "vri", "thai"], 1, 1, 1)
        rbw = st["readings_by_witness"]
        assert rbw["sc"] == {"peyyala": 1} and rbw["vri"] == {"omission": 1} and rbw["thai"] == {}


class TestEvidentTruncationSandhi:
    def test_sandhi_m_and_elision_are_not_cuts(self):
        # 2.9.5: sandhi m and elision are not cuts
        assert cc._evident_truncation(("thullaccayāp",), ("thullaccayāpattikkhandhena",))
        assert not cc._evident_truncation(("idam",), ("idampimassa",))
        assert not cc._evident_truncation(("yam",), ("yampāyasmā",))
        el = cc._elided_keys("Idh' āvuso")
        assert "idh" in el and not cc._evident_truncation(("idh",), ("idhāvuso",), el)
        assert cc._evident_truncation(("idh",), ("idhāvuso",))


class TestSandhiDivision:
    def test_assimilation_and_elided_n(self):
        # 2.9.5: one word-division unit, not an omission plus a lexical reading
        k = lambda t: tuple(cc.tokenize_witness(t, "pts").keys)
        assert cc.sandhi_equal(k("taṃ yev' ettha"), k("taññevettha"))
        assert cc.sandhi_equal(k("n' eva attavyābādhāya pi"), k("nevattabyābādhāyapi"))
        assert not cc.sandhi_equal(k("Saṃkhatā ca dhātu"), k("saṅkhatādhātu"))
        # the nasal rule still holds (a regression of the first 2.9.4 run)
        assert cc.sandhi_equal(k("kathaṃ nu kho"), k("kathannukho"))
        assert cc.sandhi_equal(k("kiṃ nānākaraṇaṃ"), k("kinnānākaraṇaṃ"))
        toks = {"pts": T("evaṃ taṃ yev' ettha hoti", "pts"), "sc": T("evaṃ taññevettha hoti")}
        app = cc.collate_tokens(toks)["apparatus"]
        assert [(e["base"], e["category"]) for e in app] == [("taṃ yev' ettha", "word_division")]


class TestNotASlip:
    def test_ordinals_and_abbreviated_close(self):
        # 2.9.5: colophon ordinals and an abbreviated close are not slips
        assert cc._not_a_slip(("navamaṃ",)) and cc._not_a_slip(("aṭṭhārasamaṃ",))
        assert cc._not_a_slip(("dasamo",)) and cc._not_a_slip(("vīsatimaṃ",))
        assert cc._not_a_slip((cc.PEYYALA_TOKEN, "amatadvāraṃ", "āhacca"))
        assert not cc._not_a_slip(("me", "bhikkhave")) and not cc._not_a_slip(())

    def test_ordinal_kept_by_boundary_slips(self):
        app = [{"pts": [5, 5], "readings": [
            {"text": "", "wits": ["pts"], "base": True, "_keys": ()},
            {"text": "Dasamaṃ", "wits": ["sc"], "category": "addition", "_keys": ("dasamaṃ",)}],
            "category": "addition"}]
        nb = {"pts": ((), ("dasamaṃ", "evaṃ")), "sc": ((), ("evaṃ", "me"))}
        assert cc._boundary_slips(app, 5, "pts", nb) == []
        assert not app[0]["readings"][1].get("boundary_slip")


class TestUniqueReadings:
    def test_same_text_one_reading(self):
        e = {"readings": [{"text": "", "wits": ["pts", "sc"], "base": True},
                          {"text": "kho me", "wits": ["bjt"], "category": "peyyala", "features": ["addition", "expansion"]},
                          {"text": "kho me", "wits": ["vri", "thai"], "category": "addition"}]}
        assert cc._merge_duplicate_readings(e, 5) == 1
        assert [r["text"] for r in e["readings"]] == ["", "kho me"]
        r = e["readings"][1]
        assert r["wits"] == ["vri", "bjt", "thai"] and r["category"] == "addition" and r["expansion_wits"] == ["bjt"]


class TestPageBreakHyphen:
    def test_word_divided_by_page_break_is_one_token(self):
        import collate_nikaya as cn
        t = cn.clean_gretil_text("sambuddho pathamā- [page 104] bhisambuddho ti puna")
        tk = cc.tokenize_witness(t, "pts")
        assert tk.keys == ["sambuddho", "pathamābhisambuddho", "ti", "puna"]
        assert tk.page_breaks == [(2, "104")]
        assert "…pe…" not in t

    def test_spaced_hyphen_and_sentence_break(self):
        # 2.9.5: 'nīvaraṇasam - [page 252] payuttā' is one word; 'hoti- [page]
        # Kathaṃ' (two known words, unknown joined form) is a sentence break;
        # 'saha- [page] Jāto' (sahajāto) is one word
        import collate_nikaya as cn
        S = cn._sentinel
        j = cn.join_page_break_hyphens
        assert j(f"nīvaraṇasam - {S(252)} payuttā dhammā").split()[0] == "nīvaraṇasam-payuttā"
        assert "Kathaṃ" in j(f"vedanā hoti- {S(10)} Kathaṃ ca").split()
        assert j(f"saha- {S(3)} Jāto").split()[0] == "saha-Jāto"
        assert j(f"word -- {S(5)} next").split()[:2] == ["word", "--"]


class TestFailedRerunRemovesStaleOutput:
    def test_stale_file_removed_and_failure_kept(self, tmp_path, monkeypatch):
        import collate_nikaya as cn
        out = tmp_path / "dn"
        out.mkdir()
        stale = out / "dn1_collation.json"
        stale.write_text(json.dumps({"schema": "collation/2", "id": "dn1", "stats": {}}))
        monkeypatch.setattr(cn, "collection_jobs", lambda c: [("dn1", None, ())])
        monkeypatch.setattr(cn, "_out_name", lambda c, t: f"{t}_collation.json")
        monkeypatch.setattr(cn, "_run_job", lambda job: (job[0], {"error": "boom"}, 0.0))
        monkeypatch.setattr(cn, "get_dpd", lambda: None)
        summary = cn.run_collection("dn", tmp_path, force=True)
        assert not stale.exists()
        assert "boom" in summary["texts_skipped"]["dn1"]


class TestApadanaColophonAbbreviation:
    def test_a_ti_is_peyyala(self):
        import collate_nikaya as cn
        assert cn.clean_gretil_text("bhikkhu imā …pe… a-ti Ekamandāriyattherassa").split() == \
            ["bhikkhu", "imā", "…pe…", "…pe…", "Ekamandāriyattherassa"]


class TestKvLabelsOnlyInKathavatthu:
    def test_pronoun_sa_and_noun_anuyogo_survive_elsewhere(self):
        import collate_nikaya as cn
        out = cn.clean_bjt_text("Sa kho so bhikkhu rājā cakkavattī. Anuyogo paccavekkhanā dhammānaṃ").split()
        assert out[0] == "Sa" and "Anuyogo" in out
        kv = cn.clean_bjt_text("Pa. Anuyogo: nanu vuttaṃ", kathavatthu=True).split()
        assert kv == ["nanu", "vuttaṃ"]


class TestKvCeNoise:
    def test_kv_labels_and_citations(self):
        import collate_nikaya as cn
        t = ("lokanti. \n\nPa. Paṭiññā: āmantā. \n\nSa. A: sveva puggalo \n\nAnu. Ā: yaṃ tattha "
             "\n\n5. Pa. Niga: na hevaṃ \n\nPa.Ṭiññā: āmantā. \n\n2. Sapu: tathāgatabalaṃ Pa. Paṭu: na "
             "\n\n[A.] Suttanipāta - nāḷakasutta \n\n108. iccetaṃ kusalaṃ [B] attheva")
        out = cn.clean_bjt_text(t, kathavatthu=True).split()
        for w in ("A:", "Ā:", "Niga:", "Ṭiññā:", "Sapu:", "Paṭu:", "Paṭiññā:", "[A.]", "Suttanipāta", "[B]"):
            assert w not in out
        assert "sveva" in out and "attheva" in out and "āmantā." in out


class TestDivisionGuardPerWitness:
    def _app(self, toks):
        r = cc.collate_tokens({w: cc.tokenize_witness(t, w) for w, t in toks.items()})
        return [(e["category"], e["base"]) for e in r["apparatus"]]

    def test_merge_across_division_when_others_become_equal(self):
        # 2.9.6 (SN 22.15): M/Be/Se 'aniccaṃ yadaniccaṃ' vs Ee
        # 'aniccam yad aniccaṃ' is one word-division entry, not a shifted
        # chain with a spurious addition
        assert cc.DIVISION_GUARD_PER_WITNESS
        app = self._app({"pts": "rūpaṃ aniccaṃ viññāṇam aniccam yad aniccaṃ taṃ dukkhaṃ",
                         "sc": "rūpaṃ aniccaṃ viññāṇaṃ aniccaṃ yadaniccaṃ taṃ dukkhaṃ",
                         "vri": "rūpaṃ aniccaṃ viññāṇaṃ aniccaṃ yadaniccaṃ taṃ dukkhaṃ",
                         "bjt": "rūpaṃ aniccaṃ viññāṇaṃ aniccā yadaniccaṃ taṃ dukkhaṃ",
                         "thai": "rūpaṃ aniccaṃ viññāṇaṃ aniccaṃ yadaniccaṃ taṃ dukkhaṃ"})
        assert app == [("word_division", "viññāṇam aniccam yad aniccaṃ")]
        app = self._app({"pts": "so evam āha ahosīti Evam āvuso ti so bhagavā",
                         "sc": "so evam āha ahosī’ti Evamāvuso’ti so bhagavā",
                         "bjt": "so evam āha ahosī Ti evamāvuso'ti so bhagavā",
                         "thai": "so evam āha ahosī’ti Evamāvuso’ti so bhagavā"})
        assert app == [("word_division", "ahosīti Evam āvuso ti")]

    def test_division_is_not_swallowed(self):
        app = self._app({"pts": "na vattabbaṃ avipākan ti āmantā kusalaṃ",
                         "sc": "na vattabbaṃ avipākanti āmantā kusalaṃ",
                         "bjt": "na vattabbaṃ avipākan ti kusalaṃ",
                         "thai": "na vattabbaṃ avipākanti kusalaṃ"})
        assert app == [("word_division", "avipākan ti"), ("omission", "āmantā")]


class TestEditorialNotesV296:
    def test_note_vocabulary(self):
        T_ = lambda t: cc.tokenize_witness(t).keys
        for t in ("Ayaṃ pāṭho machasaṃ potthake na dissate", "Uddāne loke ti suttanāmaṃ",
                  "bhavanti Uddāne āraddhaviriyo'ti padañca sammādiṭṭhiyā ti", "Anvāsattotipi pāṭho",
                  "Na kalyāṇarāmo syāmapotthake", "Machasaṃ", "Sāvatthiyaṃ simu"):
            assert cc._editorial_note(T_(t)), t
        # canonical words are not notes: potthaka 'bark cloth', uddāne alone,
        # and a siglum inside a long passage (its other words are text)
        for t in ("navo pi bhikkhave potthako dubbaṇṇo", "Varapotthake kambale ca", "uddāne vuttaṃ",
                  "evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati machasaṃ jetavane"):
            assert not cc._editorial_note(T_(t)), t

    def test_note_reading_is_not_counted(self):
        app = [{"pts": [3, 3], "category": "addition", "readings": [
            {"text": "", "wits": ["pts", "sc"], "base": True, "_keys": ()},
            {"text": "Uddāne loke ti suttanāmaṃ", "wits": ["bjt"], "category": "addition",
             "_keys": ("uddāne", "loke", "ti", "suttanāmaṃ")}]},
            {"pts": [5, 6], "category": "lexical", "readings": [
            {"text": "x", "wits": ["pts"], "base": True, "_keys": ("x",)},
            {"text": "y", "wits": ["sc"], "category": "orthographic", "_keys": ("y",)},
            {"text": "pāṭho", "wits": ["bjt"], "category": "lexical", "_keys": ("pāṭho",)}]}]
        assert cc._editorial_note_readings(app) == 2
        assert app[0]["heading"] and app[0]["heading_by"] == "editorial_note"
        assert not app[1].get("heading") and app[1]["category"] == "orthographic"


class TestKvLabelsV296:
    def test_lowercase_spaced_and_midline_labels(self):
        import collate_nikaya as cn
        t = ("Anu. Ṭha: hañci arahato pahīnaṃ, anu. Pā: no ca vata re vattabbe \n\n"
             "Sa anu: dhammataṇhā \n\n14.Sa:pu: sotāpatti \n\nAnu, pā: no ca \n\n"
             "Pa. Paṭi: na hevaṃ vattabbe -pesa.Anu: sīlaṃ \n\n anu. Ā: tena hi \n\n"
             "Niggaṇhātī'ti pa. Paṭi: na hevaṃ \n\nAnu ṭha: hañci \n\n"
             "taṃ anāsavanti Paṭi- na hevaṃ \n\n1. Cakkhu - pa. A. \n\nvaḍḍhati - pu. \n\nPa.Paṭi' na")
        out = cn.clean_bjt_text(t, kathavatthu=True).split()
        labels = {"sa", "pa", "anu", "pā", "paṭi", "ṭha", "pu", "ā", "a"}
        assert not [w for w in out if w.strip(".:,'’-").lower() in labels], out
        for w in ("hañci", "pahīnaṃ,", "dhammataṇhā", "sotāpatti", "sīlaṃ", "tena", "anāsavanti", "Cakkhu"):
            assert w in out
        # text 'pa' (an abbreviation) and Sa/Anu outside the Kathāvatthu are kept
        assert "pa" in cn.clean_bjt_text("jivhaṃ upādāya pa kāyaṃ", kathavatthu=True).split()
        assert cn.clean_bjt_text("Sa anu: x").split()[:2] == ["Sa", "anu:"]


class TestApadanaSplit:
    def test_split_at_theri_heading(self):
        import collate_nikaya as cn
        text = "thera eka dve Apadānapāḷi Therīapadānapāḷi Sumedhāvaggo theri"
        assert cn.split_apadana(text, "tha-ap").split()[-1] == "Apadānapāḷi"
        assert cn.split_apadana(text, "thi-ap").startswith("Therīapadānapāḷi")
        assert cn.split_apadana("x Therī apadāna pāḷi y", "thi-ap").endswith("y")

    def test_jataka_title_is_heading(self):
        assert cc._is_title_reading(["jarūdapānajātakaṃ"])
        assert cc._is_title_reading(["therikāpadānaṃ"])


class TestJoinedWitnessWords:
    def test_hub_merge_survives_composition(self):
        toks = {"pts": T("satta bojjhaṃgā ariyo kileso ceva kilesasampayutto ca anottappaṃ", "pts"),
                "sc": T("satta bojjhaṅgā ariyo kileso ceva kilesasampayutto ca anottappaṃ"),
                "bjt": T("sattabojjhaṅgā ariyo kileso ceva kilesasampayutto ca anottappaṃ"),
                "thai": T("satta bojjhaṅgā ariyo kilesocevakilesasampayuttoca anottappaṃ")}
        res = cc.collate_tokens(toks, hub="sc")
        cats = {r["text"]: r.get("category") for e in res["apparatus"] for r in e["readings"]}
        assert cats["sattabojjhaṅgā"] == "word_division"
        assert cats["kilesocevakilesasampayuttoca"] == "word_division"
        assert "omission" not in cats.values()


class TestTruncation:
    def test_cut_words_are_abbreviations(self):
        assert cc.classify_reading(("atthipaccayena",), ("atthi",))[0] == "peyyala"
        assert cc.classify_reading(("cittasamuṭṭhānaṃ",), ("cittasamu",))[0] == "peyyala"

    def test_inflection_is_not_truncation(self):
        assert cc.classify_reading(("dhamma",), ("dhammassa",))[0] == "morphological"
        assert cc.classify_reading(("brahmacariyaṃ",), ("brahmacariyapariyosānaṃ",))[0] == "lexical"


class TestPeyyalaRuns:
    def test_expansion_run_is_one_entry(self):
        res = collate(pts="eko rūpaṃ aniccaṃ vedanā aniccā dve tayo", sc="eko pe dve tayo",
                      vri="eko pe dve tayo")
        assert len(res["apparatus"]) <= 2
        assert {e["category"] for e in res["apparatus"]} == {"peyyala"}

    def test_written_out_against_abbreviation_is_not_addition(self):
        res = collate(pts="eko pe dve tayo", sc="eko rūpaṃ aniccaṃ vedanā aniccā dve tayo")
        cats = {r.get("category") for e in res["apparatus"] for r in e["readings"]}
        assert "addition" not in cats and "omission" not in cats
        assert "peyyala" in cats


class TestHeadingKeepsCategory:
    def test_heading_entry_with_only_heading_readings_keeps_category(self):
        e = {"category": "addition", "categories": ["addition"], "heading": True,
             "readings": [{"text": "", "wits": ["pts"], "base": True},
                          {"text": "niṭṭhito", "wits": ["bjt"], "category": "addition", "heading": True}]}
        cc._recategorize_after_merge(e)
        assert e["category"] == "addition"

    def test_merged_heading_readings_never_null(self):
        # an10.132 at the first 2.9.4 run: Ce's slip and Se's heading omission
        # merged, every reading a heading -> the category was null
        e = {"category": "lexical", "heading": True, "readings": [
            {"text": "Dasa", "wits": ["pts"], "base": True},
            {"text": "Dasamaṃ", "wits": ["sc", "vri"], "category": "lexical", "heading": True},
            {"text": "", "wits": ["bjt"], "category": "omission", "boundary_slip": True},
            {"text": "", "wits": ["thai"], "category": "omission", "heading": True}]}
        cc._merge_duplicate_readings(e, 5)
        cc._recategorize_after_merge(e)
        assert e["category"] == "lexical"

    def test_non_heading_entry_is_recategorized(self):
        e = {"category": "addition", "categories": ["addition"],
             "readings": [{"text": "", "wits": ["pts"], "base": True},
                          {"text": "x", "wits": ["bjt"], "category": "lexical"}]}
        cc._recategorize_after_merge(e)
        assert e["category"] == "lexical"
