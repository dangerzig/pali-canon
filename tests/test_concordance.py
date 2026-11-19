"""Unit concordance for DN, MN, SN, AN (src/build_concordance.py, fix 2026-11)."""
import json
import re
from pathlib import Path

import pytest

import build_concordance as bc

# ------------------------------------------------------------------ algorithm


def test_lis_keeps_longest_order_preserving_chain():
    pairs = [(0, 0), (1, 5), (2, 1), (3, 2), (4, 3)]
    assert bc._lis(pairs) == [(0, 0), (2, 1), (3, 2), (4, 3)]


def _words(s):
    return [bc.fold(w) for w in s.split()]


def test_projection_and_refinement_place_unit_starts():
    # three "suttas" with the same opening formula; the witness spells
    # differently and has extra (written-out) text in the middle one
    u1 = "evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati kati chinde kati jahe kati cuttari bhāvaye"
    u2 = "evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jāgarataṃ suttā pañca suttesu jāgarā"
    u3 = "evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati appaṭividitā dhammā yesaṃ paravādesu nīyare"
    w1 = u1.replace("ṃ", "ṁ")
    w2 = u2 + " pañcahi sukhaṃ phusati pañcahi rajaṃ"
    w3 = u3
    a = _words(u1) + _words(u2) + _words(u3)
    b = _words(w1) + _words(w2) + _words(w3)
    chain = bc.anchor_chain(a, b)
    proj = bc.Projector(chain, len(a), len(b))
    s2 = len(_words(u1))
    s3 = s2 + len(_words(u2))
    assert bc.refine(a, b, s2, proj)[0] == len(_words(w1))
    assert bc.refine(a, b, s3, proj)[0] == len(_words(w1)) + len(_words(w2))


def test_fold_ignores_spelling_conventions():
    assert bc.fold("Saṅghaṃ") == bc.fold("saṃghaṃ") == bc.fold("saṁghaṁ")
    assert bc.fold("bhikkhū") == bc.fold("bhikhu")


# ------------------------------------------------------------------ data

CONC = Path(__file__).parent.parent / "data" / "concordance"
needs = pytest.mark.skipif(not (CONC / "an.json").exists(), reason="concordance absent")


@pytest.mark.corpus
@needs
@pytest.mark.parametrize("coll", ["dn", "mn", "sn", "an"])
def test_every_unit_has_a_pts_span_or_is_marked_absent(coll):
    d = json.loads((CONC / f"{coll}.json").read_text())
    for uid, rec in d["units"].items():
        g = rec.get("gretil")
        assert g is not None, uid
        assert g["spans"] or g.get("status") in ("absent", "no_sc_text"), uid


@pytest.mark.corpus
@needs
@pytest.mark.parametrize("coll, uid, witness, opening", [
    # BJT "DN 15" used to be a verse fragment of DN 20
    ("dn", "dn15", "bjt", "evaṃ me sutaṃ ekaṃ samayaṃ bhagavā kurūsu viharati"),
    # GRETIL an1_1 used to start at vagga II; VRI an4_1 was a mettā sutta (AN 8.1)
    ("an", "an8.1", "vri", "evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ"),
    # GRETIL sn12.37 used to hold PTS SN 12.38 (Cetanā)
    ("sn", "sn12.38", "gretil", "sāvatthi"),
    ("sn", "sn12.38", "thai", "sāvatthiyaṃ"),
])
def test_known_mismappings_fixed(coll, uid, witness, opening):
    import witness_units as wu
    data = wu.load_unit(coll, uid)
    words = re.findall(r"[a-zāīūṭḍṇṅñṃḷ]+", data[witness]["raw_text"].lower())
    head = " ".join(words[:12])
    assert " ".join(opening.split()[:3]) in head or opening.split()[0] in head, head
    sc, x = data["sc"]["text"].lower(), data[witness]["text"].lower()
    s3 = {tuple(sc.split()[i:i + 3]) for i in range(len(sc.split()) - 2)}
    x3 = {tuple(x.split()[i:i + 3]) for i in range(len(x.split()) - 2)}
    assert s3 and len(s3 & x3) / len(s3) > 0.2


@pytest.mark.corpus
@needs
def test_known_absences():
    d = json.loads((CONC / "mn.json").read_text())
    # PTS MN prints MN 92 and 98 only as references to the Suttanipāta
    assert set(d["witnesses"]["gretil"]["absent_units"]) == {"mn92", "mn98"}
    s = json.loads((CONC / "sn.json").read_text())
    # SN 12.67 (Naḷakalāpī) is missing from GRETIL's digitization of S ii
    assert "sn12.67" in s["witnesses"]["gretil"]["absent_units"]
