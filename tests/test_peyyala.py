"""Peyyāla notations are marked uniformly, never expanded (fix 2026-11)."""
import re

import peyyala as py

W = re.compile(r'[a-zāīūṭḍṇṅñṃḷ]+')


def toks(s):
    return W.findall(s.lower())


def test_gretil_forms():
    s = ("piṇḍapātahetu vā . . . senāsanahetu vā; Acchariyaṃ . . . pe (3) . . . anubaddhā; "
         "sīlena --pe-- paññāya; vedanā || la || saññā; rūpaṃ --la-- vedanā")
    out = py.mark(s, 'gretil')
    assert toks(out).count('pe') == 5 and 'la' not in toks(out)
    assert out.count('…pe…') == 5


def test_bjt_thai_vri_sc_forms():
    assert toks(py.mark("sīlena -pe- paññāya - pe - x pe y", 'bjt')).count('pe') == 3
    assert py.mark("pemaṃ -pemaṃ", 'bjt') == "pemaṃ -pemaṃ"          # not a mark
    assert toks(py.mark("sīlena .pe. paññāya ... pe ... x .la. y", 'thai')).count('pe') == 3
    assert py.mark("sīlena …pe… paññāya", 'vri') == "sīlena …pe… paññāya"
    assert py.mark("sīlena …pe… paññāya", 'sc') == "sīlena …pe… paññāya"


def test_never_expands_and_keeps_words():
    s = "Evaṃ me sutaṃ . . . pe . . . viharati"
    out = py.mark(s, 'gretil')
    assert toks(out) == ['evaṃ', 'me', 'sutaṃ', 'pe', 'viharati']
    assert py.is_peyyala('pe') and not py.is_peyyala('peta')
