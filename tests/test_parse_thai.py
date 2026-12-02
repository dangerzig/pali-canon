"""Unit tests for the Thai-script Pāli romanizer (src/parse_thai.py).

Fast tier: no corpus or DPD needed. Examples are real words from the
Syām Raṭṭha e-text (data/thai-raw/pali.sqlite).
"""
import pytest

from parse_thai import transliterate_thai_to_roman as tr


@pytest.mark.parametrize("thai, roman", [
    # Pre-posed vowel before a phinthu cluster: vowel follows the WHOLE cluster
    ("ตุเมฺหหิ", "tumhehi"),        # DN 1 (was "tumehahi")
    ("ตุเมฺห", "tumhe"),             # (was "tumeha")
    ("เทฺว", "dve"),                 # (was "deva")
    ("เตฺวว", "tveva"),
    ("นิโคฺรธ", "nigrodha"),
    ("เสฺนห", "sneha"),
    ("มูโฬฺห", "mūḷho"),
    ("เขฺวส", "khvesa"),             # khvesa (kho + esa)
    ("พฺราหฺมโณ", "brāhmaṇo"),
    # Pre-posed vowel before a single consonant (unchanged behaviour)
    ("โหติ", "hoti"),
    ("เมตฺตา", "mettā"),
    ("ภิกฺขุสํเฆน", "bhikkhusaṃghena"),
    ("อนฺเตวาสินา", "antevāsinā"),
    ("ปญฺจมตฺเตหิ", "pañcamattehi"),
    # Vowel carrier
    ("เอวมฺเม", "evamme"),
    ("เอกํ", "ekaṃ"),
    ("โอกาสํ", "okāsaṃ"),
    ("อตฺเถว", "attheva"),
    # Niggahīta and sara ue
    ("สทฺธึ", "saddhiṃ"),
    ("สุตํ", "sutaṃ"),
])
def test_word(thai, roman):
    assert tr(thai) == roman


def test_phrase_dn1():
    # DN 1.5 (Se vol 9 p. 1-2): "tatra ce tumhe assatha"
    assert tr("ตตฺร เจ ตุเมฺห อสฺสถ") == "tatra ce tumhe assatha"


def test_no_bug_pattern_left():
    """No C + e/o + C + a sequence should arise from a phinthu cluster."""
    for w in ["เทฺว", "เมฺห", "เตฺว", "เณฺห", "โฬฺห", "โคฺร", "เญฺห", "โณฺห", "เสฺว", "เสฺน"]:
        out = tr(w)
        assert out[-1] in "eo", (w, out)
        assert "a" not in out, (w, out)


# ---------------------------------------------------------------------------
# Edition footnotes are kept out of the running text (fix 2026-11)
# ---------------------------------------------------------------------------
import json
import re
from pathlib import Path

import parse_thai as pt

# Real page: Syām Raṭṭha vol. 9 (DN I) p. 1, last lines + note line.
PAGE_DN1 = (
    "ภาสติ  ฯ อิติห เต อุโภ อาจริยนฺเตวาสี อญฺญมญฺญสฺส อุชุวิปจฺจนิกวาทา ๑\n"
    "ภควนฺตํ   ปิฏฺฐิโต   ปิฏฺฐิโต   อนุพนฺธา   ๒   โหนฺติ   ภิกฺขุสํฆญฺจ  ฯ\n"
    "#๑ สี. อุชุวิปจฺจนีกวาทา ฯ ๒ อนุพทฺธาติปิ ปาโฐ ฯ\n"
)


def test_split_page_separates_notes():
    body, notes = pt.split_page(PAGE_DN1)
    assert "#" not in body and "อนุพทฺธาติปิ" not in body
    assert [n for n, _ in notes] == [[1], [2]]
    assert pt.transliterate_thai_to_roman(notes[1][1]) == "anubaddhātipi pāṭho ฯ".replace("ฯ", ".")


def test_note_numbers_must_be_sequential():
    # "อภิ. ปุ. ๑๒๗" is a cross-reference (Abhi. Pu. 127), not note 127
    _, notes = pt.split_page("x\n#๑ อภิ. ปุ. ๑๒๗\n")
    assert notes == [([1], "อภิ. ปุ. ๑๒๗")]
    _, notes = pt.split_page("x\n#๑ ยุ. ม. ญาตี ฯ ๒-๓ ยุ. ม. ญาตี ฯ ๔-๕ ตีสุปิ\n#ปาฐทฺวยํ\n")
    assert [n for n, _ in notes] == [[1], [2, 3], [4, 5]]
    assert notes[2][1].endswith("ปาฐทฺวยํ")


def test_refs_marked_but_paragraph_numbers_kept():
    body = "\t[๑]   เอวมฺเม จ [๑]\nวาทา ๒ โหนฺติ ๓มหลฺลเก เวทนํ๔ (๑) ปาจิตฺติยํ"
    out = pt.mark_footnote_refs(body, {1, 2, 3, 4})
    assert out.startswith("\t[๑]")          # paragraph number kept
    assert "[๑]\n" not in out                # mid-line bracketed ref marked
    for n in "234":
        assert pt.REF_OPEN + n + pt.REF_CLOSE in out
    assert "(๑) ปาจิตฺติยํ" in out            # rule number kept


def test_line_break_hyphen_joined():
    body, _ = pt.split_page("ปหูต-\nธนธญฺญา")
    assert pt.transliterate_thai_to_roman(body) == "pahūtadhanadhaññā"


THAI_DN1 = Path(__file__).parent.parent / "data" / "thai-parsed" / "dn" / "dn_vol1.json"


@pytest.mark.corpus
@pytest.mark.skipif(not THAI_DN1.exists(), reason="Thai parsed data absent")
def test_dn_vol1_notes_out_of_text():
    d = json.loads(THAI_DN1.read_text())
    assert "anubaddhātipi" not in d["text"]
    assert "tumhehi" in d["text"] and "tumehahi" not in d["text"]
    notes = {n["text"]: n for n in d["notes"]}
    n = notes["anubaddhātipi pāṭho ."]
    assert n["anchor"] == "anubandhā"
    assert d["text"][n["offset"] - len("anubandhā"):n["offset"]] == "anubandhā"
