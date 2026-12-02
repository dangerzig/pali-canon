#!/usr/bin/env python3
"""Build a verified unit concordance for DN, MN, SN and AN.

Problem. Each edition divides and numbers suttas differently (BJT and VRI
write out peyyāla and number the expanded suttas; the Thai edition is only
available as volume text; the PTS AN volumes number suttas within vaggas or
with Roman numerals), and the earlier splitters guessed unit boundaries
from titles and numbers. Many witness files were paired with the wrong PTS
sutta (found in the alignment evaluation).

Method. The unit inventory is SuttaCentral's sutta list (canonical/*):
ids such as sn12.38 or an1.1-10, which follow the PTS numbering for these
collections and carry PTS page references. Every witness, the PTS (GRETIL)
text included, is cut into the same units by content, not by numbering:

1. Each edition's volume or book files are turned into one token stream
   per collection (tokens folded for comparison: lower case, vowel length,
   nasals and doubled consonants ignored), remembering each token's file
   and character offsets. PTS page markers, bracketed references and
   numbers are not tokens.
2. The SC stream and the witness stream are aligned by anchors: word
   4-grams that occur exactly once in each stream. The longest
   order-preserving chain of anchors is kept (longest increasing
   subsequence), and the gaps between anchors are refined recursively with
   4-grams unique within the gap (as in patience diff).
3. Each SC unit start is projected onto the witness stream through the
   anchor chain and then placed exactly by a local alignment
   (difflib.SequenceMatcher on folded tokens) of a window around it.
4. The witness unit is the character span from its start to the next
   unit's start (split at file boundaries).

Output: data/concordance/<coll>.json
  {"collection", "witnesses", "method",
   "units": {unit_id: {"pts": SC's PTS reference,
                       "<witness>": {"spans": [[file, start, end], ...],
                                     "tokens": n, "anchor_density": f}}}}
plus data/concordance/<coll>.tsv (human-readable: unit, witness, first
words). Load units with src/witness_units.py. Verify with
scripts/check_witness_mapping.py --units.

Usage: python src/build_concordance.py [dn mn sn an]
"""
import bisect
import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
OUT_DIR = DATA_DIR / "concordance"

WORD = re.compile(r'[a-zāīūṭḍṇṅñṃṁḷ]+', re.I)
# Spans that are not text: PTS page markers and bracketed references,
# BJT/Thai bracketed paragraph numbers, GRETIL {variant} braces content is
# kept (it is a reading).
NON_TEXT = re.compile(r'\[page\s+\d+\]|\[[^\]\n]{0,40}\]')

FOLD = str.maketrans('āīūṭḍṇṅñṃṁḷ', 'aiutdnnnnnl')

K = 4


def fold(w: str) -> str:
    w = unicodedata.normalize('NFC', w.lower()).translate(FOLD).replace('m', 'n')
    return re.sub(r'(.)\1+', r'\1', w)


# ---------------------------------------------------------------- sources

def _vol_files(sub: str, coll: str, pattern: str):
    d = DATA_DIR / sub / coll
    files = sorted(d.glob(pattern), key=lambda p: [int(x) if x.isdigit() else x
                                                 for x in re.split(r'(\d+)', p.name)])
    return [f for f in files if not f.name.startswith('_')]


def witness_files(witness: str, coll: str) -> list:
    if witness == 'gretil':
        return _vol_files('gretil-parsed', coll, f'{coll}_vol*.json')
    if witness == 'bjt':
        return _vol_files('bjt-parsed', coll, f'{coll}_vol*.json')
    if witness == 'thai':
        return _vol_files('thai-parsed', coll, f'{coll}_vol*.json')
    if witness == 'vri':
        return _vol_files('vri-parsed', coll, 's0*.mul.json')
    raise ValueError(witness)


class Stream:
    """Tokens of a list of files, with (file index, start, end) offsets."""

    def __init__(self, files: list, texts: list):
        self.files = files
        self.keys, self.fidx, self.start, self.end = [], [], [], []
        for fi, text in enumerate(texts):
            masked = NON_TEXT.sub(lambda m: ' ' * len(m.group(0)), text)
            for m in WORD.finditer(masked):
                self.keys.append(fold(m.group(0)))
                self.fidx.append(fi)
                self.start.append(m.start())
                self.end.append(m.end())
        self.lengths = [len(t) for t in texts]

    def __len__(self):
        return len(self.keys)


def load_witness_stream(witness: str, coll: str) -> Stream:
    files = witness_files(witness, coll)
    texts = [json.loads(f.read_text(encoding='utf-8')).get('text', '') for f in files]
    return Stream([str(f.relative_to(DATA_DIR)) for f in files], texts)


def sc_units(coll: str) -> list:
    """[(unit_id, pts_ref, [segments])] in canonical order."""
    d = DATA_DIR / 'canonical' / coll
    out = []
    if coll in ('dn', 'mn'):
        n = 34 if coll == 'dn' else 152
        for i in range(1, n + 1):
            j = json.loads((d / f'{coll}{i}.json').read_text(encoding='utf-8'))
            out.append((j['id'], j.get('pts', ''), j['segments']))
        return out
    files = sorted((f for f in d.glob(f'{coll}*.json') if re.fullmatch(rf'{coll}\d+\.json', f.name)),
                   key=lambda p: int(re.findall(r'\d+', p.name)[0]))
    for f in files:
        j = json.loads(f.read_text(encoding='utf-8'))
        for s in j['suttas']:
            out.append((s['id'], s.get('pts', j.get('pts', '')), s['segments']))
    return out


def sc_text(segments: list) -> str:
    """Same text the collator uses for SC (title segments ':0.' dropped)."""
    return ' '.join(s.get('pali', '') for s in segments
                    if s.get('pali') and ':0.' not in s.get('id', ''))


# ---------------------------------------------------------------- anchors

def _lis(pairs):
    """Longest chain of (i, j) increasing in both (pairs sorted by i)."""
    tails, tails_idx, prev = [], [], [None] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect.bisect_left(tails, j)
        if p == len(tails):
            tails.append(j)
            tails_idx.append(k)
        else:
            tails[p] = j
            tails_idx[p] = k
        prev[k] = tails_idx[p - 1] if p else None
    out, k = [], tails_idx[-1] if tails_idx else None
    while k is not None:
        out.append(pairs[k])
        k = prev[k]
    return out[::-1]


def _unique_grams(keys, lo, hi, k):
    seen = {}
    for i in range(lo, hi - k + 1):
        g = tuple(keys[i:i + k])
        seen[g] = -1 if g in seen else i
    return {g: i for g, i in seen.items() if i >= 0}


def anchor_chain(a, b, alo=0, ahi=None, blo=0, bhi=None, depth=0):
    """Order-preserving anchors (i in a, j in b) between a[alo:ahi] and b[blo:bhi]."""
    ahi = len(a) if ahi is None else ahi
    bhi = len(b) if bhi is None else bhi
    if ahi - alo < K or bhi - blo < K or depth > 6:
        return []
    ua = _unique_grams(a, alo, ahi, K)
    ub = _unique_grams(b, blo, bhi, K)
    pairs = sorted((i, ub[g]) for g, i in ua.items() if g in ub)
    chain = _lis(pairs)
    if not chain:
        return []
    # recurse into the gaps
    out = []
    bounds = [(alo - K, blo - K)] + chain + [(ahi, bhi)]
    for (i0, j0), (i1, j1) in zip(bounds, bounds[1:]):
        if (i0, j0) != (alo - K, blo - K):
            out.append((i0, j0))
        if i1 - (i0 + K) > 40 and j1 - (j0 + K) > 40:
            out.extend(anchor_chain(a, b, i0 + K, i1, j0 + K, j1, depth + 1))
    return out


class Projector:
    def __init__(self, chain, na, nb):
        self.ai = [i for i, _ in chain]
        self.bj = [j for _, j in chain]
        self.na, self.nb = na, nb

    def __call__(self, p: int) -> int:
        k = bisect.bisect_right(self.ai, p) - 1
        if k >= 0 and self.ai[k] == p:
            return self.bj[k]
        i0, j0 = (self.ai[k], self.bj[k]) if k >= 0 else (0, 0)
        i1, j1 = (self.ai[k + 1], self.bj[k + 1]) if k + 1 < len(self.ai) else (self.na, self.nb)
        if i1 == i0:
            return j0
        return int(round(j0 + (p - i0) * (j1 - j0) / (i1 - i0)))


def refine(a, b, p, proj: 'Projector', cap=400):
    """Exact position in b of a[p]: local alignment of the stretch between
    the anchors that surround p (so the match cannot jump into another
    sutta with the same opening formula)."""
    k = bisect.bisect_right(proj.ai, p) - 1
    if k >= 0 and proj.ai[k] <= p < proj.ai[k] + K:
        # p lies inside an anchor 4-gram, which matches exactly
        return proj.bj[k] + (p - proj.ai[k]), 'exact'
    i0, j0 = (proj.ai[k] + K, proj.bj[k] + K) if k >= 0 else (0, 0)
    i1, j1 = (proj.ai[k + 1], proj.bj[k + 1]) if k + 1 < len(proj.ai) else (len(a), len(b))
    q = proj(p)
    a0, a1 = max(i0, p - cap), min(i1, p + cap)
    b0, b1 = max(j0, q - 2 * cap), min(j1, q + 2 * cap)
    if a1 <= a0 or b1 <= b0:
        return min(max(q, j0), j1), 'projected'
    sm = SequenceMatcher(None, a[a0:a1], b[b0:b1], autojunk=False)
    blocks = [blk for blk in sm.get_matching_blocks() if blk.size]
    rel = p - a0
    for blk in blocks:
        if blk.a <= rel < blk.a + blk.size:
            return b0 + blk.b + (rel - blk.a), 'exact'
    after = [blk for blk in blocks if blk.a > rel]
    before = [blk for blk in blocks if blk.a + blk.size <= rel]
    if after and before:
        nb, pb = after[0], before[-1]
        gap_b0 = b0 + pb.b + pb.size
        gap_b1 = b0 + nb.b
        cand = gap_b1 - (nb.a - rel)
        return max(gap_b0, min(gap_b1, cand)), 'gap'
    if after:
        return max(b0, b0 + after[0].b - (after[0].a - rel)), 'edge'
    if before:
        pb = before[-1]
        return min(b1, b0 + pb.b + pb.size + (rel - pb.a - pb.size)), 'edge'
    return min(max(q, j0), j1), 'projected'


# ---------------------------------------------------------------- build

def build(coll: str, witnesses=('gretil', 'vri', 'bjt', 'thai')) -> dict:
    units = sc_units(coll)
    sc_texts = [sc_text(segs) for _, _, segs in units]
    sc = Stream([u for u, _, _ in units], sc_texts)
    unit_start = []
    for ui in range(len(units)):
        unit_start.append(sc.fidx.index(ui) if ui in sc.fidx else None)
    # faster first-token lookup
    first = {}
    for t, fi in enumerate(sc.fidx):
        first.setdefault(fi, t)
    unit_start = [first.get(ui) for ui in range(len(units))]

    result = {'collection': coll, 'unit_source': 'SuttaCentral canonical/' + coll,
              'method': 'unique-4-gram anchors + LIS (recursive), local SequenceMatcher refinement; '
                        'see src/build_concordance.py',
              'witnesses': {}, 'units': {u: {'pts': pts} for u, pts, _ in units}}
    for w in witnesses:
        files = witness_files(w, coll)
        if not files:
            continue
        ws = load_witness_stream(w, coll)
        chain = anchor_chain(sc.keys, ws.keys)
        proj = Projector(chain, len(sc), len(ws))
        result['witnesses'][w] = {'files': ws.files, 'tokens': len(ws),
                                  'anchors': len(chain)}
        starts = []
        how = []
        score = {}
        for ui, t in enumerate(unit_start):
            if t is None:
                starts.append(None)
                how.append(None)
                continue
            b, h = refine(sc.keys, ws.keys, t, proj)
            starts.append(b)
            how.append(h)
        # enforce monotonic starts
        last = 0
        for ui, b in enumerate(starts):
            if b is None:
                continue
            if b < last:
                starts[ui] = last
                how[ui] = (how[ui] or '') + '+clamped'
            last = starts[ui]
        # Verify each unit against the SC unit; a unit the witness lacks
        # (e.g. SN 12.67-68 are missing from GRETIL's SN II, MN 92 and 98
        # are only referred to in PTS MN) gets an empty span, and the few
        # tokens the projection gave it go back to the neighbour they match.
        present = [ui for ui, b in enumerate(starts) if b is not None]
        ends = {}
        for n, ui in enumerate(present):
            ends[ui] = starts[present[n + 1]] if n + 1 < len(present) else len(ws)
        sc_end = {}
        for n, ui in enumerate(present):
            sc_end[ui] = unit_start[present[n + 1]] if n + 1 < len(present) else len(sc)

        def tri(keys):
            return {tuple(keys[i:i + 3]) for i in range(len(keys) - 2)}

        absent = set()
        for n, ui in enumerate(present):
            sk = sc.keys[unit_start[ui]:sc_end[ui]]
            wk = ws.keys[starts[ui]:ends[ui]]
            s3, w3 = tri(sk), tri(wk)
            inter = len(s3 & w3)
            cov_sc = inter / len(s3) if s3 else 0.0
            cov_w = inter / len(w3) if w3 else 0.0
            score[ui] = (round(cov_sc, 3), round(cov_w, 3))
            if (cov_sc < 0.15 and cov_w < 0.15
                    and (len(wk) < 30 or len(wk) < 0.5 * len(sk))):
                absent.add(ui)
        for n, ui in enumerate(present):
            if ui not in absent:
                continue
            wk3 = tri(ws.keys[starts[ui]:ends[ui]])
            prev = next((present[m] for m in range(n - 1, -1, -1) if present[m] not in absent), None)
            nxt = next((present[m] for m in range(n + 1, len(present)) if present[m] not in absent), None)
            sim_prev = len(wk3 & tri(sc.keys[unit_start[prev]:sc_end[prev]])) if prev is not None else -1
            sim_next = len(wk3 & tri(sc.keys[unit_start[nxt]:sc_end[nxt]])) if nxt is not None else -1
            if nxt is not None and sim_next > sim_prev:
                starts[nxt] = starts[ui]        # tokens belong to the next unit's head
            # otherwise they stay with the previous unit (its end is the
            # next kept unit's start, recomputed below)
        # recompute ends from the (possibly moved) starts of present units
        kept = [ui for ui in present if ui not in absent]
        for n, ui in enumerate(kept):
            ends[ui] = starts[kept[n + 1]] if n + 1 < len(kept) else len(ws)

        anchors_i = [i for i, _ in chain]
        for ui, t in enumerate(unit_start):
            if t is None:   # SC has only a title here (e.g. an4.106 '()')
                result['units'][units[ui][0]][w] = {'spans': [], 'tokens': 0,
                                                    'status': 'no_sc_text'}
        for ui in present:
            uid = units[ui][0]
            t0, t1 = unit_start[ui], sc_end[ui]
            na = bisect.bisect_left(anchors_i, t1) - bisect.bisect_left(anchors_i, t0)
            if ui in absent:
                result['units'][uid][w] = {'spans': [], 'tokens': 0, 'status': 'absent',
                                           'score': score[ui]}
                continue
            b0, b1 = starts[ui], ends[ui]
            result['units'][uid][w] = {
                'spans': spans_for(ws, b0, b1),
                'tokens': b1 - b0,
                'anchor_density': round(na / max(1, t1 - t0), 3),
                'start': how[ui],
                'score': score[ui],
            }
        result['witnesses'][w]['absent_units'] = sorted(units[ui][0] for ui in absent)
    return result


def spans_for(ws: Stream, b0: int, b1: int) -> list:
    """Character spans [file, start, end] covering tokens b0..b1-1, plus the
    non-token text up to the next unit's first token."""
    if b0 >= len(ws) or b1 <= b0:
        return []
    out = []
    t = b0
    while t < b1:
        fi = ws.fidx[t]
        # last token of this run in the same file
        u = t
        while u + 1 < b1 and ws.fidx[u + 1] == fi:
            u += 1
        start = ws.start[t]
        if u + 1 < len(ws) and ws.fidx[u + 1] == fi:
            end = ws.start[u + 1]
        else:
            end = ws.lengths[fi]
        out.append([ws.files[fi], start, end])
        t = u + 1
    return out


def write_tsv(res: dict, path: Path):
    from witness_units import span_text
    lines = ['unit\tpts\twitness\ttokens\tstart\tfirst_words']
    for uid, rec in res['units'].items():
        for w in res['witnesses']:
            r = rec.get(w)
            if not r or not r['spans']:
                lines.append(f'{uid}\t{rec.get("pts", "")}\t{w}\t0\t\t')
                continue
            txt = span_text(r['spans'])
            fw = ' '.join(WORD.findall(NON_TEXT.sub(' ', txt))[:10])
            lines.append(f'{uid}\t{rec.get("pts", "")}\t{w}\t{r["tokens"]}\t{r["start"]}\t{fw}')
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    colls = sys.argv[1:] or ['dn', 'mn', 'sn', 'an']
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for coll in colls:
        res = build(coll)
        (OUT_DIR / f'{coll}.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
        write_tsv(res, OUT_DIR / f'{coll}.tsv')
        print(coll, len(res['units']), 'units;',
              ', '.join(f"{w}: {v['anchors']:,} anchors / {v['tokens']:,} tokens"
                        for w, v in res['witnesses'].items()), flush=True)


if __name__ == '__main__':
    main()
