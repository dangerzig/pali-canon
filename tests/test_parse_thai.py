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
