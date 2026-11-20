#!/usr/bin/env python3
"""Content check: is each witness file the same text as the PTS unit it is
collated against?

For every collation unit (sutta or book) and every witness (SC, VRI, BJT,
Thai) this loads the texts exactly as the collator does (the loader
functions of src/collate_nikaya.py, or of src/witness_units.py for the
SN/AN concordance with --units) and compares the witness with the PTS
(GRETIL) text by two order-free measures that are cheap enough for whole
books:

  cov3   share of the PTS unit's word trigrams (after light normalization:
         lowercase, ṁ/ŋ->ṃ, vowel length and nasal/gemination folded) that
         also occur in the witness unit.
  rare   Jaccard overlap of the two units' sets of "rare" words (words
         occurring in at most 3 units of that collection's PTS text).

Two editions of the same sutta typically give cov3 0.45-0.9 and rare
0.3-0.8; a different sutta gives cov3 < 0.2 (formulaic AN/SN suttas can
reach 0.3) and rare < 0.1. A unit is flagged MISMATCH when cov3 < 0.25
and rare < 0.15, WEAK when cov3 < 0.3 or rare < 0.3 (verse texts, whose
editions differ more in spelling, typically give cov3 0.35-0.45).

  rcov3  the reverse share: witness trigrams found in the PTS unit (low if
         the PTS unit is truncated or the witness carries extra text, e.g.
         written-out peyyāla).

Outputs (--out DIR): mapping_check.json (per unit) and mapping_check.md
(per collection x witness summary). Checkpointed per collection.

Usage:
  python scripts/check_witness_mapping.py --out OUTDIR [--units] [coll ...]
"""
import argparse
import collections
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

WIT = ['sc', 'vri', 'bjt', 'thai']
COLLS = ['dn', 'mn', 'sn', 'an', 'kn', 'vinaya', 'abhidhamma']
WORD = re.compile(r'[a-zāīūṭḍṇṅñṃḷ]+')


def fold(tok: str) -> str:
    t = tok.replace('ṁ', 'ṃ').replace('ŋ', 'ṃ')
    t = t.translate(str.maketrans('āīūṭḍṇṅñṃḷ', 'aiutdnnnml'))
    t = re.sub(r'(.)\1', r'\1', t)          # gemination
    return t


def tokens(text: str) -> list:
    text = unicodedata.normalize('NFC', text.lower()).replace('-', '')
    return [fold(w) for w in WORD.findall(text)]


def trigrams(toks):
    return {(toks[i], toks[i + 1], toks[i + 2]) for i in range(len(toks) - 2)}


def units(coll, cn, wu):
    """Yield (unit_id, data dict) using the collator's (or witness_units') loaders."""
    if wu is not None and coll in ('dn', 'mn', 'sn', 'an'):
        for uid in wu.unit_ids(coll):
            yield uid, wu.load_unit(coll, uid)
    elif coll in ('dn', 'mn'):
        for n in range(1, (34 if coll == 'dn' else 152) + 1):
            yield f'{coll}{n}', cn.load_sutta_data(coll, n)
    elif coll in ('sn', 'an'):
        if wu is not None:
            for uid in wu.unit_ids(coll):
                yield uid, wu.load_unit(coll, uid)
        else:
            ids = cn.get_sn_sutta_ids() if coll == 'sn' else cn.get_an_sutta_ids()
            for uid in ids:
                yield uid, (cn.load_sutta_data_sn(uid) if coll == 'sn'
                            else cn.load_sutta_data_an(uid))
    elif coll == 'kn':
        for t in cn.KN_TEXTS:
            if t[1] is None:
                continue
            yield t[0], cn.load_text_data_kn(*t)
    elif coll == 'vinaya':
        for t in cn.VINAYA_TEXTS:
            yield t[0], cn.load_text_data_vinaya(*t)
    elif coll == 'abhidhamma':
        for t in cn.ABHIDHAMMA_TEXTS:
            yield t[0], cn.load_text_data_abhidhamma(*t)


def flag_of(r):
    cov, rare = r['cov3'], r['rare']
    if cov < 0.25 and (rare is None or rare < 0.15):
        return 'MISMATCH'
    if cov < 0.3 or (rare is not None and rare < 0.3):
        return 'WEAK'
    return 'ok'


def check_collection(coll, cn, wu):
    loaded = []
    for uid, data in units(coll, cn, wu):
        g = data.get('gretil', {}).get('text') if data else None
        if not g:
            continue
        loaded.append((uid, tokens(g), {w: tokens(data[w]['text'])
                                         for w in WIT if data.get(w, {}).get('text')}))
    df = collections.Counter()
    for _, g, _ in loaded:
        df.update(set(g))
    rare_vocab = {w for w, c in df.items() if c <= 3 and len(w) >= 5}
    out = {}
    for uid, g, wits in loaded:
        g3 = trigrams(g)
        grare = set(g) & rare_vocab
        rec = {'pts_tokens': len(g)}
        for w in WIT:
            if w not in wits:
                rec[w] = None
                continue
            x = wits[w]
            x3 = trigrams(x)
            cov = len(g3 & x3) / len(g3) if g3 else 0.0
            xr = set(x) & rare_vocab
            rare = len(grare & xr) / len(grare | xr) if (grare | xr) else None
            rcov = len(g3 & x3) / len(x3) if x3 else 0.0
            rec[w] = {'cov3': round(cov, 3), 'rcov3': round(rcov, 3),
                      'rare': None if rare is None else round(rare, 3),
                      'tokens': len(x)}
            rec[w]['flag'] = flag_of(rec[w])
        out[uid] = rec
    return out


def summarize(results):
    L = ['| collection | witness | units | MISMATCH units | PTS tokens in MISMATCH units | WEAK units | absent | median cov3 |',
         '|---|---|---|---|---|---|---|---|']
    for coll in COLLS:
        res = results.get(coll)
        if not res:
            continue
        tot_tok = sum(r['pts_tokens'] for r in res.values()) or 1
        for w in WIT:
            vals = [(u, r) for u, r in res.items() if r.get(w)]
            absent = sum(1 for r in res.values() if r.get(w) is None)
            mm = [(u, r) for u, r in vals if flag_of(r[w]) == 'MISMATCH']
            weak = sum(1 for _, r in vals if flag_of(r[w]) == 'WEAK')
            covs = sorted(r[w]['cov3'] for _, r in vals)
            med = covs[len(covs) // 2] if covs else float('nan')
            mmtok = sum(r['pts_tokens'] for _, r in mm)
            L.append(f'| {coll} | {w} | {len(vals):,} | {len(mm):,} | {mmtok:,} ({100 * mmtok / tot_tok:.1f}%) | {weak:,} | {absent:,} | {med:.2f} |')
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--units', action='store_true', help='use src/witness_units.py (concordance) for DN/MN/SN/AN')
    ap.add_argument('--data', help='override DATA_DIR')
    ap.add_argument('--redo', action='store_true', help='recompute listed collections')
    ap.add_argument('--summary-only', action='store_true')
    ap.add_argument('colls', nargs='*')
    a = ap.parse_args()
    import collate_nikaya as cn
    if a.data:
        cn.DATA_DIR = Path(a.data)
    wu = None
    if a.units:
        import witness_units as wu
        if a.data:
            wu.DATA_DIR = Path(a.data)
    outdir = Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    jf = outdir / 'mapping_check.json'
    results = json.loads(jf.read_text()) if jf.exists() else {}
    for coll in ([] if a.summary_only else (a.colls or COLLS)):
        if coll in results and not a.redo:
            print(coll, 'done (checkpoint)')
            continue
        results[coll] = check_collection(coll, cn, wu)
        jf.write_text(json.dumps(results, ensure_ascii=False, indent=0))
        print(coll, len(results[coll]), 'units', flush=True)
    md = ['# Witness-to-PTS content check (scripts/check_witness_mapping.py)', '',
          f'Loader: {"witness_units (concordance)" if a.units else "collate_nikaya"}; data: {a.data or "repo data/"}', '',
          summarize(results), '']
    for coll in COLLS:
        for w in WIT:
            bad = [u for u, r in results.get(coll, {}).items() if r.get(w) and flag_of(r[w]) == 'MISMATCH']
            if bad:
                md.append(f'- {coll}|{w} MISMATCH ({len(bad)}): ' + ', '.join(bad[:15]) + (' ...' if len(bad) > 15 else ''))
    (outdir / 'mapping_check.md').write_text('\n'.join(md) + '\n')


if __name__ == '__main__':
    main()
