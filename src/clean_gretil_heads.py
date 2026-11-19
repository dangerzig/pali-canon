#!/usr/bin/env python3
"""Strip PTS running heads and GRETIL boilerplate from data/gretil-parsed.

The GRETIL digitization of the PTS editions reproduces each printed page's
running head (e.g. "D. i. 1. 7] OF PRAISE AND BLAME. 3",
"10 PAṆIHITA-VAGGA. [I. v. 8.", "2 SUTTAVIBHAṄGA. [I. 1. 2-3.") directly
after the page marker "[page NNN]". The parsers kept these heads in the
running text, where the collator turned them into tokens (the, praise,
blame, suttavibhaṅga ...) that align to nothing or to the wrong word.

This step, run after the parse_gretil*.py parsers, rewrites each
gretil-parsed JSON file in place:

  * running heads are removed. The heads are read from the GRETIL source
    files themselves (the italic line after each "[page N]" marker), so
    only strings that the source marks as a running head are removed, and
    only where they occur right after a page marker or as a line of their
    own;
  * GRETIL's editorial notice "[... content straddling page break has been
    moved to the page above ...]", the stray markup characters of the MN
    and SN sources (\\x0e#, \\x0e%, \\x0e\\, \\x07, \\x14), GRETIL's SN
    reference markers ("SN_4,35(1).1 (1)") and English structural
    headings ("BOOK I", "SECTION I", "CHAPTER I") are removed;
  * the GRETIL title/copyright preamble before the first page marker is
    moved out of 'text' into 'source_notice';
  * page markers "[page N]" stay in the text (the collator strips them)
    and are also listed in 'page_breaks' ({'page', 'offset'}), with the
    removed heads in 'running_heads' ({'page', 'head'}).

The step is idempotent (a file already cleaned has 'heads_cleaned': true
and is skipped unless --force).

Usage: python src/clean_gretil_heads.py [--force] [collection ...]
"""
import argparse
import html
import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
SOURCE_DIR = DATA_DIR / "gretil-pts"
PARSED_DIR = DATA_DIR / "gretil-parsed"

PAGE = re.compile(r'\[page\s+(\d+)\]')
SN_REF = re.compile(r'\bSN_\d+[\d\.,()]*(?:\s*\(\d+\))?')
EN_HEADING = re.compile(r'\b(?:BOOK|SECTION|CHAPTER|PART)\s+[IVXLC]+\b')
STRADDLE = re.compile(r'\[\.\.\. content straddling page break has been moved to the page above \.\.\.\]')
MARKUP = re.compile(r'\x0e[#%\\]?|^[ \t]*[#%\\][ \t]*$', re.MULTILINE)

# A head line in the sources: "[page N]" (bold or between #-markup), then
# the head either in <i>...</i> or between %-markup (MN files).
HEAD_I = re.compile(r'\[page\s+(\d+)\](?:</b>)?\s*(?:<br>\s*)+<i>(.*?)</i>', re.I | re.S)
HEAD_PCT = re.compile(r'\[page\s+(\d+)\]\x0e#\s*(?:<br>)?\s*%\s*\n(.*?)\x0e%', re.I | re.S)


def norm(s: str) -> str:
    s = html.unescape(re.sub(r'<[^>]+>', ' ', s))
    s = s.replace('\xa0', ' ').replace('\x0e', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def is_head_like(h: str) -> bool:
    """Accept only strings that cannot be ordinary Pāli prose: they carry a
    page/section number, an upper-case title, or a reference bracket."""
    if not h or len(h) > 120:
        return False
    if re.search(r'\d', h) or re.search(r'[A-ZĀĪŪṬḌṆṄÑṂḶ]{3,}', h) or re.search(r'[\[\]]', h):
        return True
    return False




def load_heads() -> dict:
    """{page number: set of normalized heads printed on a page with that number}"""
    heads = {}
    for f in sorted(SOURCE_DIR.rglob('*.htm*')):
        t = f.read_text(encoding='utf-8', errors='ignore')
        for rx in (HEAD_I, HEAD_PCT):
            for m in rx.finditer(t):
                h = norm(m.group(2))
                if is_head_like(h):
                    heads.setdefault(int(m.group(1)), set()).add(h)
    return heads


def match_head(text: str, pos: int, candidates) -> int:
    """If one of the candidate heads starts at text[pos] (whitespace-
    insensitive), return the end position of the longest one, else -1."""
    best = -1
    for h in candidates:
        i = pos
        ok = True
        for wi, w in enumerate(h.split(' ')):
            if wi:
                ws = re.match(r'\s+', text[i:i + 50])
                if not ws:
                    ok = False
                    break
                i += ws.end()
            if not text.startswith(w, i):
                ok = False
                break
            i += len(w)
        if ok and (i == len(text) or text[i].isspace()) and i > best:
            best = i
    return best


def clean_text(text: str, heads: dict, all_heads: set) -> tuple:
    """Return (text, removed_heads, notice)."""
    text = MARKUP.sub('', text)
    text = STRADDLE.sub('', text)
    # stray markup of the MN/SN sources once their line breaks are gone
    text = re.sub(r'[\x00-\x08\x0b-\x1f]', ' ', text)
    text = re.sub(r'(?<!\S)[#%\\](?!\S)', '', text)
    # GRETIL's SN reference markers ("SN_4,35(1).1 (1)") and English
    # structural headings ("BOOK I", "SECTION I", "CHAPTER I")
    text = SN_REF.sub('', text)
    text = EN_HEADING.sub('', text)

    notice = ''
    first = PAGE.search(text)
    if first and re.search(r'GRETIL|Copyright|Input by', text[:first.start()]):
        notice = text[:first.start()].strip()
        text = text[first.start():]

    removed = []
    out, k = [], 0
    # (a) a head right after a page marker
    for m in PAGE.finditer(text):
        j = m.end()
        ws = re.match(r'\s*', text[j:j + 200]).end()
        end = match_head(text, j + ws, heads.get(int(m.group(1)), ()))
        if end > 0:
            out.append(text[k:j + ws])
            removed.append({'page': int(m.group(1)), 'head': text[j + ws:end]})
            k = end
    out.append(text[k:])
    text = ''.join(out)

    # (b) a head standing on a line of its own (the DN files keep heads as
    # lines without page markers)
    lines = []
    for line in text.split('\n'):
        n = re.sub(r'\s+', ' ', line).strip()
        if n and n in all_heads:
            removed.append({'page': None, 'head': n})
            continue
        lines.append(line)
    text = '\n'.join(lines)

    text = re.sub(r'[ \t]{2,}', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip(), removed, notice


def clean_file(path: Path, heads, all_heads, force=False) -> dict | None:
    d = json.loads(path.read_text(encoding='utf-8'))
    if 'text' not in d or (d.get('heads_cleaned') and not force):
        return None
    before = d['text']
    text, removed, notice = clean_text(before, heads, all_heads)
    d['text'] = text
    if notice:
        d['source_notice'] = notice
    d['running_heads'] = removed
    d['page_breaks'] = [{'page': int(m.group(1)), 'offset': m.start()} for m in PAGE.finditer(text)]
    d['heads_cleaned'] = True
    if 'word_count' in d:
        d['word_count'] = len(re.findall(r'[a-zāīūṭḍṇṅñṃḷ]+', text, re.I))
    path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'file': str(path.relative_to(DATA_DIR)), 'heads': len(removed),
            'notice': bool(notice), 'chars_removed': len(before) - len(text)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true')
    ap.add_argument('colls', nargs='*')
    a = ap.parse_args()
    heads = load_heads()
    all_heads = set().union(*heads.values()) if heads else set()
    print(f'{len(all_heads):,} distinct running heads in the GRETIL sources')
    tot_h = tot_f = 0
    for coll in (a.colls or sorted(p.name for p in PARSED_DIR.iterdir() if p.is_dir())):
        n_h = n_f = 0
        for f in sorted((PARSED_DIR / coll).glob('*.json')):
            if f.name.startswith('_'):
                continue
            r = clean_file(f, heads, all_heads, a.force)
            if r:
                n_f += 1
                n_h += r['heads']
        print(f'  {coll}: {n_f} files, {n_h:,} heads removed')
        tot_h += n_h
        tot_f += n_f
    print(f'TOTAL: {tot_f} files, {tot_h:,} heads removed')


if __name__ == '__main__':
    main()
