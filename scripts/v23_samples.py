#!/usr/bin/env python3
"""Changes for the v2.3 fixes (the negation-split fix and the quote fix).

Compares the v2.2-with-fixes corpus (extract `git archive f2b5b33a4
data/lemmatized` into work/lemmatizer_v2/v22r_data/) with data/lemmatized and
sorts every changed token into
  split   its sandhi split or components changed (the negation-split fix, _hides_negation)
  quote   a free word in ī/ū before ti/iti whose lemma changed (the quote fix)
  other   anything else (expected 0)
Writes work/lemmatizer_v2/v23_all.tsv (every change) and, for each
GROUP:N:SEED argument, a random sample work/lemmatizer_v2/v23_GROUP.tsv.
Usage: python3 scripts/v23_samples.py split:20:SEED quote:20:SEED
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

OLD = Path('work/lemmatizer_v2/v22r_data/data/lemmatized')
NEW = Path('data/lemmatized')
QUOTE = ('ti', 'tī', 'iti')


def segs(d):
    yield from d.get('segments', [])
    for k in ('suttas', 'items'):
        for it in d.get(k, []):
            yield from it.get('segments', [])


def show(t):
    if t.get('sandhi'):
        return '+'.join(t['sandhi']) + ' ' + json.dumps(
            [c.get('lemma') for c in t.get('components') or []], ensure_ascii=False)
    return f"{t.get('lemma')}/{t.get('pos')}"


groups = {'split': [], 'quote': [], 'other': []}
for f in sorted(NEW.rglob('*.json')):
    if f.name.startswith('_'):
        continue
    for a, b in zip(segs(json.loads((OLD / f.relative_to(NEW)).read_text())),
                    segs(json.loads(f.read_text()))):
        ts = b['tokens']
        for i, (x, y) in enumerate(zip(a['tokens'], ts)):
            if x == y:
                continue
            w = y['word']
            ctx = (' '.join(t['word'] for t in ts[max(0, i - 7):i]) + ' [' + w + '] '
                   + ' '.join(t['word'] for t in ts[i + 1:i + 6]))
            item = (b['id'], w, ctx, show(x), show(y))
            nxt = ts[i + 1]['word'] if i + 1 < len(ts) else None
            if x.get('sandhi') != y.get('sandhi') or x.get('components') != y.get('components'):
                groups['split'].append(item)
            elif not y.get('sandhi') and w[-1:] in 'īū' and nxt in QUOTE:
                groups['quote'].append(item)
            else:
                groups['other'].append(item)

with open('work/lemmatizer_v2/v23_all.tsv', 'w') as o:
    for g, items in groups.items():
        for it in items:
            o.write('\t'.join((g,) + it) + '\n')
for g, items in groups.items():
    types = Counter(it[1] for it in items)
    print(f'{g}: {len(items)} tokens, {len(types)} types', types.most_common(12))
for spec in sys.argv[1:]:
    g, n, seed = spec.split(':')
    items = groups[g]
    with open(f'work/lemmatizer_v2/v23_{g}.tsv', 'w') as o:
        o.write(f'# {g}: {len(items)} tokens; sample {n}, seed {seed}\n')
        for k, it in enumerate(random.Random(int(seed)).sample(items, min(int(n), len(items))), 1):
            o.write('\t'.join(map(str, (k,) + it)) + '\n')
