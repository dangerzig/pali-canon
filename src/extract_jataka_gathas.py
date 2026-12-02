#!/usr/bin/env python3
"""Separate the canonical Jātaka verses from the commentary in the PTS text.

The PTS Jātaka (Fausböll, "The Jātaka together with its commentary",
6 vols, digitized by GRETIL as jatak1pu.htm ... jatak6pu.htm) prints the
canonical verses (gāthā) embedded in the Jātakaṭṭhavaṇṇanā: the story of
the present, the story of the past, word commentary, and the Nidānakathā.
Only the verses are canonical; the other witnesses (SC, VRI, BJT, Thai) of
the Jātaka contain the verses only. Collating the full PTS text against
them paired 670,643 PTS tokens (62% of all KN tokens) with a text a tenth
of that size.

GRETIL marks every canonical verse: it is wrapped in <span class="blue">
and opens with a reference "Ja_IV,1.1(=301).1:" (nipāta, vagga, jātaka,
running jātaka number, verse) and closes with "|| Ja_IV:1 ||" (nipāta,
running verse number). A verse that runs over a page break continues in a
second blue span after the page marker and running head. Verses of the
Nidānakathā (introduction, commentary) are set in bold, not blue, with a
"JaNi_n" reference, and are excluded.

This script writes, for each volume n:
  gretil-parsed/kn/jataka{n}.json  'text' = the verses only, in order, one
      verse per line; 'verses' = [{'ref', 'jataka', 'nipata', 'verse_no',
      'offset', 'page'}]; the commentary is not in this file.
  gretil-parsed/kn-atthakatha/jataka{n}.json  the full PTS text (verses +
      commentary) as parsed before, for reference; not read by the
      collator.

Run after parse_gretil_complete.py and clean_gretil_heads.py.
"""
import html
import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
SRC = DATA_DIR / "gretil-pts"
KN = DATA_DIR / "gretil-parsed" / "kn"
ATT = DATA_DIR / "gretil-parsed" / "kn-atthakatha"

BLUE = re.compile(r'<span class="blue">(.*?)</span>', re.S)
PAGE = re.compile(r'\[page\s+(\d+)\]')
OPEN_REF = re.compile(r'(Ja(?:Ni)?_[IVXL]+[,\.][\d\.]*\(=\d+\)\.\d+|JaNi_\d+)\s*:\s*')
CLOSE_REF = re.compile(r'\|\|\s*(Ja(?:Ni)?_[IVXL]+:\d+|JaNi_\d+)\s*\|\|')
JA_REF = re.compile(r'Ja_([IVXL]+)[,\.](?:(\d+)\.)?(\d+)\(=(\d+)\)\.(\d+)')


def plain(s: str) -> str:
    s = html.unescape(re.sub(r'<br\s*/?>', ' ', s, flags=re.I))
    s = re.sub(r'<[^>]+>', ' ', s).replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def extract(volume: int) -> dict:
    return extract_from_html((SRC / f'jatak{volume}pu.htm').read_text(encoding='utf-8', errors='ignore'))


def extract_from_html(t: str) -> dict:
    # page number in force at each position
    pages = [(m.start(), int(m.group(1))) for m in PAGE.finditer(t)]

    def page_at(pos):
        p = None
        for s, n in pages:
            if s > pos:
                break
            p = n
        return p

    verses = []          # list of dicts with 'parts'
    current = None
    for m in BLUE.finditer(t):
        body = m.group(1)
        om = OPEN_REF.search(body)
        if om:
            ref = om.group(1)
            current = {'ref': ref, 'parts': [], 'page': page_at(m.start()),
                       'canonical': ref.startswith('Ja_')}
            verses.append(current)
            body = body[om.end():]
        elif current is None:
            continue   # stray blue span before any verse
        cm = CLOSE_REF.search(body)
        if cm:
            current['end_ref'] = cm.group(1)
            body = body[:cm.start()]
        current['parts'].append(plain(body))
        if cm:
            current = None

    lines, meta = [], []
    pos = 0
    for v in verses:
        if not v['canonical']:
            continue
        text = ' '.join(p for p in v['parts'] if p)
        r = JA_REF.match(v['ref'])
        meta.append({'ref': v['ref'], 'end_ref': v.get('end_ref'),
                     'nipata': r.group(1) if r else None,
                     'jataka': int(r.group(4)) if r else None,
                     'verse_no': int(r.group(5)) if r else None,
                     'page': v['page'], 'offset': pos})
        lines.append(text)
        pos += len(text) + 1
    # Nidānakathā verses are set in bold with a JaNi_n reference, not blue
    n_nidana = len(set(re.findall(r'JaNi_(\d+):', t)))
    return {'text': '\n'.join(lines), 'verses': meta, 'n_nidanakatha_verses': n_nidana}


def main():
    ATT.mkdir(parents=True, exist_ok=True)
    tot = 0
    for n in range(1, 7):
        f = KN / f'jataka{n}.json'
        d = json.loads(f.read_text(encoding='utf-8'))
        if not d.get('gathas_only'):
            # keep the full text (verses + commentary) for reference
            (ATT / f'jataka{n}.json').write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
        ex = extract(n)
        full_words = len(re.findall(r'[a-zāīūṭḍṇṅñṃḷ]+', json.loads(
            (ATT / f'jataka{n}.json').read_text(encoding='utf-8'))['text'], re.I))
        out = {k: d[k] for k in ('collection', 'name', 'source_file', 'title', 'source_notice') if k in d}
        out.update({
            'text': ex['text'],
            'word_count': len(re.findall(r'[a-zāīūṭḍṇṅñṃḷ]+', ex['text'], re.I)),
            'gathas_only': True,
            'note': ('Canonical verses only (GRETIL <span class="blue"> Ja_ verses); the '
                     'commentary and the Nidānakathā verses are in '
                     'gretil-parsed/kn-atthakatha/. See src/extract_jataka_gathas.py.'),
            'verses': ex['verses'],
            'words_with_commentary': full_words,
        })
        f.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
        tot += out['word_count']
        print(f'jataka{n}: {len(ex["verses"]):,} verses, {out["word_count"]:,} words '
              f'(was {full_words:,} with commentary; {ex["n_nidanakatha_verses"]} Nidānakathā verses excluded)')
    print(f'TOTAL verse words: {tot:,}')


if __name__ == '__main__':
    main()
