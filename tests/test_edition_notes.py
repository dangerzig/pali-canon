"""Edition footnotes are kept out of the BJT running text (fix 2026-11)."""
import json
from pathlib import Path

import pytest

import edition_notes
import parse_bjt as pb

# Shape of the SLTP/BJT e-text (DN I, BJT pp. 2-4), after HTML stripping.
SAMPLE = """<!-- COPYRIGHTED_TEXT_CHUNK -->
[BJT Page 002] [\\x   2/]
Itiha te ubho ācariyantevāsī aññamaññassa ujuvipaccanīkavādā bhagavantaṃ piṭṭhito piṭṭhito anubaddhā1 honti bhikkhusaṅghaṃ ca.
Idha bhikkhave bhikkhu assaddho hoti, ahiriko hoti, visāradova2 upasaṅkamati.
 - - - - - - - - - - - - - - - - -
1. Anubandhā, ma cha saṃ.
1 Hirīmā  machasaṃ 2 Visārado  machasaṃ
[BJT Page 004] [\\x   4/]
Atha kho sambahulānaṃ bhikkhūnaṃ rattiyā.
<!-- END OF COPYRIGHTED TEXT CHUNK -->"""


def test_bjt_notes_separated_and_anchored():
    text, notes = pb.clean_bjt_text_with_notes(SAMPLE)
    assert "machasaṃ" not in text and "ma cha saṃ" not in text
    assert "anubaddhā honti" in text and "anubaddhā1" not in text
    byn = {(n["page"], n["num"]): n for n in notes}
    n1 = byn[(2, 1)]
    assert n1["anchor"] == "anubaddhā"
    assert text[n1["offset"] - len("anubaddhā"):n1["offset"]] == "anubaddhā"
    assert byn[(2, 2)]["anchor"] == "visāradova"
    # the old cleaner gives the same running text minus the leaked note line
    assert pb.clean_bjt_text(SAMPLE) == text


def test_split_note_block_sequential():
    assert pb.split_note_block("1. Hirībalaṃ machasaṃ, syā 2. Viriyabalaṃ machasaṃ") == [
        (1, "Hirībalaṃ machasaṃ, syā"), (2, "Viriyabalaṃ machasaṃ")]
    # a number that does not continue the sequence stays in the note text
    assert pb.split_note_block("1. Pātesi 5 sīmu 2. Rosattaṃ machasaṃ") == [
        (1, "Pātesi 5 sīmu"), (2, "Rosattaṃ machasaṃ")]


def test_notes_for_slice_rebases_offsets():
    edition_notes.reset()
    vol = "aaa bbb ccc ddd"
    edition_notes.register_volume(vol, [{"offset": 7, "text": "n1"},
                                        {"offset": 15, "text": "n2"},
                                        {"offset": None, "text": "n3"}])
    got = edition_notes.notes_for_slice("  ccc ddd ")
    assert [(n["text"], n["offset"]) for n in got] == [("n2", 7)]
    edition_notes.reset()


BJT_DN1 = Path(__file__).parent.parent / "data" / "bjt-parsed" / "dn" / "dn_vol1.json"


@pytest.mark.corpus
@pytest.mark.skipif(not BJT_DN1.exists(), reason="BJT parsed data absent")
def test_bjt_dn_vol1_has_notes():
    d = json.loads(BJT_DN1.read_text())
    assert d["notes"], "BJT volume should carry the edition's footnotes"
    assert "machasaṃ" not in d["text"]
    anchored = [n for n in d["notes"] if n["offset"] is not None]
    assert len(anchored) / len(d["notes"]) > 0.8


# ---------------------------------------------------------------------------
# BJT Vinaya files hold the book their name says (fix 2026-11)
# ---------------------------------------------------------------------------
BJT_VIN = Path(__file__).parent.parent / "data" / "bjt-parsed" / "vinaya"


def test_bjt_vinaya_volume_table():
    names = {name: head for _, name, _, head in pb.VINAYA_VOLUMES}
    assert names == {
        "mahavagga": "mahāvaggapāḷi", "cullavagga": "cullavaggapāḷi",
        "suttavibhanga1": "pārājikapāḷi", "suttavibhanga2": "pācittiyapāḷi",
        "parivara": "parivārapāḷi"}
    # SLTP files are numbered by PTS Vinaya volume (I = Mahāvagga)
    assert pb.VINAYA_VOLUMES[0][:2] == ("I", "mahavagga")
    with pytest.raises(ValueError):
        pb.check_book_title("Vinayapiṭake Mahāvaggapāḷiyā", "pārājikapāḷi", "x")


@pytest.mark.corpus
@pytest.mark.skipif(not BJT_VIN.exists(), reason="BJT parsed data absent")
@pytest.mark.parametrize("name, head", [
    ("mahavagga", "mahāvaggapāḷi"), ("cullavagga", "cullavaggapāḷi"),
    ("suttavibhanga1", "pārājikapāḷi"), ("suttavibhanga2", "pācittiyapāḷi"),
    ("parivara", "parivārapāḷi")])
def test_bjt_vinaya_file_opens_with_its_book(name, head):
    text = json.loads((BJT_VIN / f"{name}.json").read_text())["text"]
    assert head in text[:300].lower()
