#!/usr/bin/env python3
"""Samples for the v2.2 follow-up fixes (docs/lemmatizer_v2_report.md).

Compares the frozen v2.2 corpus (extract `git archive 2eb82571c data/lemmatized`
into work/lemmatizer_v2/v22_data/, as src/lemmatizer_v22_report.py --review
does) with data/lemmatized, and draws random samples per group:
sati_new, sati_untouched, quote, te_new, te_all, te_untouched, vati,
assam_comp. Usage: python3 scripts/v22_samples.py GROUP:N:SEED ...
(writes work/lemmatizer_v2/v22_GROUP.tsv).
"""
import json, random, sys
from pathlib import Path
old=Path('work/lemmatizer_v2/v22_data/data/lemmatized'); new=Path('data/lemmatized')
def segs(d):
    yield from d.get('segments',[])
    for k in ('suttas','items'):
        for it in d.get(k,[]): yield from it.get('segments',[])
groups={'sati_new':[], 'sati_untouched':[], 'te_new':[], 'te_all':[], 'te_untouched':[], 'quote':[], 'vati':[], 'assam_comp':[]}
for f in sorted(new.rglob('*.json')):
    if f.name.startswith('_'): continue
    for a,b in zip(segs(json.loads((old/f.relative_to(new)).read_text())), segs(json.loads(f.read_text()))):
        ts=b['tokens']
        for i,(x,y) in enumerate(zip(a['tokens'],ts)):
            ctx=' '.join(t['word'] for t in ts[max(0,i-7):i])+' ['+y['word']+'] '+' '.join(t['word'] for t in ts[i+1:i+6])
            w=y['word']; item=(b['id'],ctx, str(x.get('lemma') or x.get('sandhi')), str(y.get('lemma') or y.get('sandhi')))
            if w=='sati':
                if y.get('lemma')=='santa' and x.get('lemma')!='santa': groups['sati_new'].append(item)
                if y.get('lemma')=='sati': groups['sati_untouched'].append(item)
            if w=='te':
                if y.get('lemma')=='tvaṃ' and x.get('lemma')!='tvaṃ': groups['te_new'].append(item)
                if y.get('lemma')=='tvaṃ': groups['te_all'].append(item)
                if y.get('lemma')=='ta': groups['te_untouched'].append(item)
            if x.get('lemma')!=y.get('lemma') and not y.get('sandhi') and w[-1:] in 'īū' and i+1<len(ts) and ts[i+1]['word'] in ('ti','tī','iti'):
                groups['quote'].append(item)
            if w=='vāti' and y.get('lemma')=='vāti': groups['vati'].append(item)
            if 'assaṃ' in (y.get('sandhi') or []): groups['assam_comp'].append(item+(json.dumps([c.get('lemma') for c in y['components']],ensure_ascii=False),))
for spec in sys.argv[1:]:
    g,n,seed=spec.split(':'); n=int(n); seed=int(seed)
    with open(f'work/lemmatizer_v2/v22_{g}.tsv','w') as o:
        o.write(f'# {g}: {len(groups[g])} tokens; sample {n}, seed {seed}\n')
        for k,it in enumerate(random.Random(seed).sample(groups[g],min(n,len(groups[g]))),1): o.write('\t'.join(map(str,(k,)+it))+'\n')
