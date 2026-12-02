"""PTS running heads and GRETIL boilerplate are stripped from gretil-parsed
(src/clean_gretil_heads.py, fix 2026-11)."""
import clean_gretil_heads as ch

HEADS = {3: {"D. i. 1. 7] OF PRAISE AND BLAME. 3"},
         10: {"10 PAṆIHITA-VAGGA. [I. v. 8."},
         2: {"2 I. MŪLAPAṆṆĀSAṂ."}}
ALL = set().union(*HEADS.values())


def test_head_after_page_marker_removed_marker_kept():
    t = "kammaññañ cā ti. [page 010] 10 PAṆIHITA-VAGGA. [I. v. 8. 8. Nāhaṃ bhikkhave"
    out, removed, _ = ch.clean_text(t, HEADS, ALL)
    assert "PAṆIHITA" not in out and "[page 010]" in out
    assert out.endswith("[page 010] 8. Nāhaṃ bhikkhave")
    assert removed == [{"page": 10, "head": "10 PAṆIHITA-VAGGA. [I. v. 8."}]


def test_head_on_own_line_removed():
    t = "bhāseyyuṃ,\n\nD. i. 1. 7] OF PRAISE AND BLAME. 3\n\n tatra tumhehi"
    out, removed, _ = ch.clean_text(t, HEADS, ALL)
    assert "PRAISE" not in out and "bhāseyyuṃ," in out and "tatra tumhehi" in out
    assert removed[0]["page"] is None


def test_head_only_removed_where_it_is_a_head():
    # the same string in running prose (not after a marker, not alone on a
    # line) is left alone
    t = "x 10 PAṆIHITA-VAGGA. [I. v. 8. y"
    out, removed, _ = ch.clean_text(t, HEADS, ALL)
    assert out == t and not removed


def test_mn_markup_sn_refs_notice_and_straddle():
    t = ("NOTICE This file is (C) Copyright the Pali Text Society [GRETIL] "
         "[page 002] % 2 I. MŪLAPAṆṆĀSAṂ. \\ [... content straddling page break has been "
         "moved to the page above ...] Bhūte \x07 BOOK I SAḶĀYATANA \x14 SN_4,35(1).1 (1) Aniccaṃ")
    out, removed, notice = ch.clean_text(t, HEADS, ALL)
    assert notice.startswith("NOTICE") and "Copyright" not in out
    assert "MŪLAPAṆṆĀSAṂ" not in out and "straddling" not in out
    assert "SN_" not in out and "BOOK" not in out and "\\" not in out and "%" not in out
    assert "Bhūte" in out and "SAḶĀYATANA" in out and "Aniccaṃ" in out


def test_is_head_like_rejects_plain_pali():
    assert not ch.is_head_like("evaṃ me sutaṃ")
    assert ch.is_head_like("Saṃyutta-Nikāya. 81")
