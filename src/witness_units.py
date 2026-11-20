"""Load witness texts for DN, MN, SN and AN units through the concordance.

The concordance (data/concordance/<coll>.json, built by
src/build_concordance.py) maps each unit (a SuttaCentral sutta id such as
sn12.38 or an1.1-10, numbered as in the PTS edition) to a character span
in every witness's volume or book files, PTS (GRETIL) included. This module
returns the same dictionaries as the loaders in src/collate_nikaya.py
(load_sutta_data / load_sutta_data_sn / load_sutta_data_an), so the
collator can switch to it with a one-line change:

    from witness_units import load_unit
    data = load_unit('an', 'an4.10')      # instead of load_sutta_data_an(...)

    from witness_units import unit_ids
    for uid in unit_ids('sn'): ...        # instead of get_sn_sutta_ids()

Each returned witness entry has 'text' (peyyāla notation made uniform by
src/peyyala.py, then cleaned the way the collator's own clean_*_text
functions clean that witness), 'raw_text', 'spans' (the concordance spans,
for provenance) and 'score' (trigram overlap with the SC unit: share of SC
trigrams found in the witness unit, share of the witness unit's trigrams
found in SC). The SC entry also has 'segments'. A witness that lacks the
unit (concordance status 'absent') is not in the dictionary.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

import peyyala

DATA_DIR = Path(__file__).parent.parent / "data"

WITNESS_KEYS = ('gretil', 'vri', 'bjt', 'thai')


@lru_cache(maxsize=None)
def concordance(coll: str) -> dict:
    return json.loads((DATA_DIR / 'concordance' / f'{coll}.json').read_text(encoding='utf-8'))


@lru_cache(maxsize=64)
def _file_text(rel: str) -> str:
    return json.loads((DATA_DIR / rel).read_text(encoding='utf-8')).get('text', '')


def span_text(spans: list) -> str:
    return ' '.join(_file_text(f)[s:e] for f, s, e in spans)


@lru_cache(maxsize=None)
def _sc_index(coll: str) -> dict:
    d = DATA_DIR / 'canonical' / coll
    out = {}
    for f in d.glob(f'{coll}*.json'):
        if not re.fullmatch(rf'{coll}\d+\.json', f.name):
            continue
        j = json.loads(f.read_text(encoding='utf-8'))
        if 'suttas' in j:
            for s in j['suttas']:
                out[s['id']] = s['segments']
        else:
            out[j['id']] = j['segments']
    return out


def unit_ids(coll: str) -> list:
    return list(concordance(coll)['units'].keys())


def _cleaners():
    import collate_nikaya as cn
    return {'gretil': cn.clean_gretil_text, 'vri': cn.clean_vri_text,
            'bjt': cn.clean_bjt_text, 'thai': cn.clean_thai_text,
            'sc': cn.clean_sc_segments}


def load_unit(coll: str, unit_id: str) -> dict:
    """Collator-format data for one unit: {'gretil': {...}, 'sc': {...}, ...}."""
    rec = concordance(coll)['units'].get(unit_id)
    if rec is None:
        return {}
    clean = _cleaners()
    data = {}
    for w in WITNESS_KEYS:
        r = rec.get(w)
        if not r or not r.get('spans'):
            continue
        raw = span_text(r['spans'])
        data[w] = {'text': clean[w](peyyala.mark(raw, w)), 'raw_text': raw, 'spans': r['spans'],
                   'score': r.get('score')}
    segs = _sc_index(coll).get(unit_id)
    if segs:
        data['sc'] = {'segments': segs, 'text': peyyala.mark(clean['sc'](segs), 'sc')}
    return data
