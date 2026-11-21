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
        assert sum(st["entries_by_category"].values()) + st.get("heading_entries", 0) == st["entries"], f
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
    # yev' assa / yevassa: word division (since 2.6 one unit with the preceding
    # tumhaṃ, so Se tumhaññevassa is one reading, not a lexical reading plus an omission)
    assert any("word_division" in e["categories"]
               for k, es in by_base.items() if "yev' assa" in k for e in es)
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
    total = sum(d["stats"]["entries"] - d["stats"].get("heading_entries", 0)
                for d in docs if not d.get("excluded_from_stats"))
    assert {(x["collection"], x["id"]) for x in s["excluded_texts"]} == {("kn", "cnd")}
    assert s["scopes"]["all"]["ALL"]["entries"] == total
    assert s["scopes"]["all"]["ALL"]["heading_entries"] == sum(
        d["stats"].get("heading_entries", 0) for d in docs if not d.get("excluded_from_stats"))


SHORT_OK = {"ca", "na", "vā", "pi", "hi", "te", "me", "so", "no", "ti", "ce", "sā", "yo", "tu",
            "ve", "mā", "ko", "a", "u", "e", "va", "vo", "ye", "yā", "tā", "ma", "ha", "ta", "nu",
            "su", "re", "he", "pe", "cā", "sa", "si", "vā", "pī", "kho", "taṃ", "yaṃ", "maṃ", "naṃ", "kaṃ"}


ROMAN = (r"(?=[IVXLCDM])M{0,4}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\.?"
         r"|(?=[ivxlc]{2})c{0,3}(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})\.?")
VOWELS = "aāiīuūeoAĀIĪUŪEO"


def implausible(tokens):
    """Base tokens that are not Pāli words: one or two letters not in SHORT_OK and
    not an elision (marked with an apostrophe, or a vowel-less form such as tv,
    c, n before a vowel-initial word), or a Roman numeral."""
    import re
    out = []
    for i, t in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if re.fullmatch(ROMAN, t) and t:
            out.append(t)
            continue
        if len(t) > 2 or t.lower() in SHORT_OK or t.endswith(("'", "’")) or t.startswith(("'", "’")):
            continue
        if not any(ch in VOWELS for ch in t) and nxt[:1] in VOWELS + "'’":
            continue
        out.append(t)
    return out


def test_pts_base_tokens_are_words(collations):
    """Regression (coordinator 2026-11-20): entries whose PTS base contains a token
    that is not a Pāli word (abbreviation, reference, numeral) must be < 0.1%."""
    bad = entries = 0
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["apparatus"]:
            entries += 1
            if implausible(e["base"].split()):
                bad += 1
    assert bad < 0.001 * entries, (bad, entries)


def test_pts_text_not_lost_in_cleaning(collations):
    """Regression (2.2.2): an over-broad cleaning rule deleted whole SN suttas.
    Every concordance unit keeps at least 80% of the PTS tokens the concordance
    counted for it (cleaning removes only apparatus, not text)."""
    conc_dir = ROOT / "concordance"
    if not conc_dir.exists():
        pytest.skip("no concordance")
    short = []
    for coll in ("dn", "mn", "sn", "an"):
        units = json.loads((conc_dir / f"{coll}.json").read_text())["units"]
        for f in (COLL / coll).glob("*_collation.json"):
            d = json.loads(f.read_text(encoding="utf-8"))
            rec = units.get(d.get("unit"), {}).get("gretil") or {}
            n = rec.get("tokens")
            if n and n >= 50 and d["stats"]["base_tokens"] < 0.8 * n:
                short.append((d["id"], d["stats"]["base_tokens"], n))
    assert not short, short[:10]


def _has_pe(text):
    import re
    return bool(re.search(r"(?:^|\s)(?:…pe…|-pe-|\.pe\.|pe|…la…|…pa…|la|pa)(?:\s|$)", text)) or "…pe…" in text


def test_pe_readings_follow_per_reading_rule(collations):
    """Round 3, item 4: wherever a reading (or the base) contains an abbreviation,
    the other readings' categories were computed by the per-reading rule: either
    peyyala, or a real category carrying the feature 'peyyala' (the pe and the
    written-out words were set aside), or the reading has no pe and differs from
    the base where the base has none either (a normal comparison)."""
    bad = []
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["apparatus"]:
            base_pe = _has_pe(e["base"])
            for r in e["readings"]:
                if r.get("base") or r.get("boundary_slip"):
                    continue
                if not (base_pe or _has_pe(r["text"])):
                    continue
                feats = r.get("features", [])
                if r["category"] == "peyyala" or "peyyala" in feats or "expansion" in feats:
                    continue
                bad.append((d["id"], e["n"], e["base"][:40], r["text"][:40], r["category"]))
    assert not bad, (len(bad), bad[:10])


def test_one_apparatus_status_file_read_everywhere(collations):
    """A single status file (data/collation/_apparatus_status.json); the critical
    files and the stats carry what it says, per book."""
    import sys
    sys.path.insert(0, str(ROOT.parent / "src"))
    import build_critical_edition as bce
    status_files = sorted(p.name for p in COLL.glob("*status*.json"))
    assert status_files == ["_apparatus_status.json"], status_files
    status = json.loads((COLL / "_apparatus_status.json").read_text())
    if not CRIT.exists():
        pytest.skip("no critical output")
    for f in collations:
        coll, cid = f.parent.name, f.name.replace("_collation.json", "")
        ed = json.loads((CRIT / coll / f"{cid}_critical.json").read_text(encoding="utf-8"))
        assert ed["apparatus_status"] == bce.apparatus_status(coll, cid), (coll, cid)
    if "abhidhamma/kathavatthu" in status:
        kv = json.loads((CRIT / "abhidhamma" / "kathavatthu_critical.json").read_text(encoding="utf-8"))
        assert kv["apparatus_status"] == status["abhidhamma/kathavatthu"]["status"]
    stats = json.loads((COLL / "_stats.json").read_text())
    assert stats["apparatus_status"] == status


def test_every_entry_cites_volume_and_page(collations):
    """Each entry cites a PTS volume (or single-volume book) and page; at most 1%
    of a collection's entries fall on page 1 of a volume (before 2.6 the SN and
    AN units cited their volume's first page for entries before the unit's first
    page break: 16% of SN entries)."""
    import re
    pat = re.compile(r"^[A-ZĀ-Ṭ][^\s\d]*(?: [ivxlIVX]+)? \d+$")
    by = {}
    for f in collations:
        coll = f.parent.name
        d = json.loads(f.read_text(encoding="utf-8"))
        n = p1 = 0
        for e in d["apparatus"]:
            n += 1
            assert e.get("page") and pat.match(e["page"]), (coll, d["id"], e["n"], e.get("page"))
            p1 += e["page"].endswith(" 1")
        a, b = by.get(coll, (0, 0))
        by[coll] = (a + n, b + p1)
    for coll, (n, p1) in by.items():
        assert p1 <= 0.01 * n, (coll, p1, n)


def test_stats_categories_equal_recount_of_critical(collations):
    """_stats.json (scope all) counts each entry under the category stored in
    data/critical (one definition: the most significant non-peyyāla category)."""
    from collections import Counter
    if not CRIT.exists():
        pytest.skip("no critical output")
    stats = json.loads((COLL / "_stats.json").read_text())
    excluded = {(x["collection"], x["id"]) for x in stats["excluded_texts"]}
    count = Counter()
    for f in collations:
        coll, cid = f.parent.name, f.name.replace("_collation.json", "")
        if (coll, cid) in excluded:
            continue
        ed = json.loads((CRIT / coll / f"{cid}_critical.json").read_text(encoding="utf-8"))
        for e in ed["apparatus"]:
            if e.get("heading"):
                continue
            if any(not r.get("base") and not r.get("heading") and not r.get("boundary_slip")
                   and any(w != "pts" for w in r["wits"]) for r in e["readings"]):
                count[e["category"]] += 1
    got = {k: v for k, v in stats["scopes"]["all"]["ALL"]["entries_by_category"].items() if v}
    assert dict(count) == got


def test_per_witness_stats_equal_recount_of_critical(collations):
    """readings_by_witness and tokens_by_witness in _stats.json (scope all)
    equal a recount from data/critical in which a witness listed in a
    reading's expansion_wits counts as peyyāla and one in slip_wits is not
    counted (the duplicate-reading merge keeps per-witness status, R3-1)."""
    from collections import Counter, defaultdict
    if not CRIT.exists():
        pytest.skip("no critical output")
    stats = json.loads((COLL / "_stats.json").read_text())
    excluded = {(x["collection"], x["id"]) for x in stats["excluded_texts"]}
    rbw, tbw = defaultdict(Counter), defaultdict(Counter)
    for f in collations:
        coll, cid = f.parent.name, f.name.replace("_collation.json", "")
        if (coll, cid) in excluded:
            continue
        ed = json.loads((CRIT / coll / f"{cid}_critical.json").read_text(encoding="utf-8"))
        for e in ed["apparatus"]:
            if e.get("heading"):
                continue
            for r in e["readings"]:
                if r.get("boundary_slip") or r.get("heading"):
                    continue
                for w in r["wits"]:
                    if w == "pts" or w in r.get("slip_wits", ()):
                        continue
                    if r.get("base"):
                        rbw[w]["agrees_with_base"] += 1
                        continue
                    cat = "peyyala" if w in r.get("expansion_wits", ()) else r["category"]
                    rbw[w][cat] += 1
                    if cat == "omission":
                        tbw[w]["omitted_base_tokens"] += e["pts"][1] - e["pts"][0]
                    elif cat == "addition":
                        tbw[w]["added_tokens"] += len(r["text"].split())
    al = stats["scopes"]["all"]["ALL"]
    assert {w: dict(c) for w, c in rbw.items()} == al["readings_by_witness"]
    assert {w: dict(c) for w, c in tbw.items()} == al["tokens_by_witness"]


def test_merged_readings_keep_witness_status(collations):
    """expansion_wits and slip_wits are subsets of the reading's witnesses,
    disjoint, never the base; a reading whose witnesses all slipped is
    boundary_slip, not slip_wits."""
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["apparatus"]:
            for r in e["readings"]:
                exp, sl = set(r.get("expansion_wits", ())), set(r.get("slip_wits", ()))
                if not (exp or sl):
                    continue
                assert not r.get("base") and not (exp & sl), (d["id"], e["n"])
                assert (exp | sl) <= set(r["wits"]) and sl != set(r["wits"]), (d["id"], e["n"])
                assert not (exp and r["category"] == "peyyala"), (d["id"], e["n"])


def test_no_page_dominates_a_long_text(collations):
    """A text spanning at least 100 PTS pages has no page cited by more than 5%
    of its entries (a stuck page sequence: 2.7.4 Jātaka 'Ja iv 440' had 62%).
    Natural peaks reach about 3% (pages dense with variants, Jātakas with few
    SuttaCentral page references). The Paṭṭhāna is excluded: the PTS has no
    text for its later divisions, whose entries all fall at Dukap 353
    (documented; the book is provisional)."""
    from collections import Counter
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["id"] == "patthana":
            continue
        pages = Counter(e.get("page") for e in d["apparatus"])
        if len(pages) < 100:
            continue
        page, n = pages.most_common(1)[0]
        assert n <= 0.05 * len(d["apparatus"]), (d["id"], page, n, len(d["apparatus"]))


def test_dn_pages_do_not_go_backwards(collations):
    import re
    for f in collations:
        if f.parent.name != "dn":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        nums = [int(re.search(r"(\d+)$", e["page"]).group(1)) for e in d["apparatus"] if e.get("page")]
        assert all(b >= a for a, b in zip(nums, nums[1:])), d["id"]


def test_no_page_break_hyphen_survives_gretil_cleaning():
    """No word divided by a page break is left as two halves (the first half
    would be read as a truncated, i.e. abbreviated, word)."""
    import re
    import sys
    sys.path.insert(0, str(ROOT.parent / "src"))
    import collate_nikaya as cn
    files = sorted((ROOT / "gretil-parsed").rglob("*.json"))
    if not files:
        pytest.skip("no GRETIL data")
    bad = []
    for f in files:
        try:
            t = json.loads(f.read_text(encoding="utf-8")).get("text", "")
        except (ValueError, AttributeError):
            continue
        clean = cn.clean_gretil_text(t)
        bad += re.findall(r"[^\W\d_]+-\s*\x00PB", clean)
    assert not bad, bad[:5]


def test_apparatus_schema_invariants(collations):
    """Across every collation and critical file: one base reading containing Ee;
    reading texts unique within an entry; witnesses of an entry disjoint and
    complete; categories from the allowed set; spans inside the word counts."""
    allowed = CATS | {None}
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        wits = set(d["witnesses"])
        wc = d["word_counts"]
        for e in d["apparatus"]:
            texts = [r["text"] for r in e["readings"]]
            assert len(texts) == len(set(texts)), (d["id"], e["n"], texts)
            bases = [r for r in e["readings"] if r.get("base")]
            assert len(bases) == 1 and "pts" in bases[0]["wits"], (d["id"], e["n"])
            seen = [w for r in e["readings"] for w in r["wits"]]
            assert len(seen) == len(set(seen)) and set(seen) == wits, (d["id"], e["n"], seen)
            assert e.get("category") in allowed and set(e.get("categories", [])) <= CATS, (d["id"], e["n"])
            for r in e["readings"]:
                assert r.get("base") or r.get("category") in CATS, (d["id"], e["n"], r)
            lo, hi = e["pts"]
            assert 0 <= lo <= hi <= wc["pts"], (d["id"], e["n"])
            for w, (a, b) in e.get("loc", {}).items():
                assert 0 <= a <= b <= wc[w], (d["id"], e["n"], w)


def test_base_gap_entries_zero_width_and_in_patthana(collations):
    """base_gap marks only zero-width entries, and the Paṭṭhāna (whose later
    divisions Ee does not print) has them."""
    seen = False
    for f in collations:
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["apparatus"]:
            if e.get("base_gap"):
                assert e["pts"][0] == e["pts"][1], (d["id"], e["n"])
                seen = seen or d["id"].startswith("patthana")
    assert seen


def test_no_bare_label_token_in_ce_kathavatthu():
    """Round 11 item 2: the Ce Kathāvatthu's speaker/step labels (sa, pa, anu,
    pā, paṭi, ṭha, pu, …) are removed in either case, chained or mid-line. The
    labels that are never Pāli words alone must be gone; 'sa' and 'anu'
    (BJT typos such as 'sa hevaṃ' for 'na hevaṃ') at most a handful."""
    import re, sys
    sys.path.insert(0, str(ROOT.parent / "src"))
    import collate_nikaya as cn, collation_core as core
    job = next(j for j in cn.collection_jobs("abhidhamma") if j[0] == "kathavatthu")
    data = cn.load_text_data_abhidhamma(*job[2])
    if "bjt" not in data:
        pytest.skip("no Ce Kathāvatthu")
    t = core.tokenize_witness(data["bjt"]["text"], "bjt")
    words = [re.sub(r"[^\w]", "", s).lower() for s in t.surface]
    never = {"pā", "paṭi", "ṭha", "pu", "sapu", "paṭu", "ṭiññā", "niga"}
    assert [w for w in words if w in never] == []
    assert sum(w in ("sa", "anu") for w in words) <= 5
