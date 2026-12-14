#!/usr/bin/env python3
"""
Generate beautifully typeset critical editions in LaTeX.

This is a standalone CLI script for generating LaTeX output.
For programmatic access, use the Canon API with export methods:
    from pali import Canon
    canon = Canon("data")
    canon.export_latex("dn1", "output.tex")

Features:
- Proper Pāli diacritics with fontspec
- Critical apparatus with variant readings
- PTS page references in margins
- Paragraph and verse formatting
- Chapter/vagga structure
- Lemmatization annotations (optional)

Output formats:
- Single sutta/text
- Full nikāya volume
- Custom selection

Uses the reledmac package for critical edition features.
"""

import json
import re
import argparse
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
DATA_DIR = Path(__file__).parent.parent / "data"
OUTPUT_DIR = DATA_DIR / "typeset"

# LaTeX preamble for critical editions
LATEX_PREAMBLE = r'''%!TEX program = xelatex
\documentclass[11pt,twoside,openright]{book}

% Fonts with Pāli diacritics
\usepackage{fontspec}
\setmainfont{Linux Libertine}
\setsansfont{Linux Libertine}

% Critical edition package
\usepackage[series={A},noend,noeledsec,nofamiliar,noledgroup]{reledmac}

% Long compounds: allow looser lines rather than overfull ones
\emergencystretch=3em

% Page layout
\usepackage[
  paperwidth=6in,
  paperheight=9in,
  inner=0.75in,
  outer=0.5in,
  top=0.75in,
  bottom=0.75in
]{geometry}

% Headers and footers
\usepackage{fancyhdr}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[LE]{\small\leftmark}
\fancyhead[RO]{\small\rightmark}
\fancyfoot[C]{\thepage}
\renewcommand{\headrulewidth}{0.4pt}

% Chapter and section formatting
\usepackage{titlesec}
\titleformat{\chapter}[display]
  {\normalfont\huge\bfseries\centering}
  {\chaptertitlename\ \thechapter}{20pt}{\Huge}
\titleformat{\section}
  {\normalfont\Large\bfseries}{}{0pt}{}

% Verse environment
\usepackage{verse}
\setlength{\stanzaskip}{0.75\baselineskip}

% PTS references in margins
\usepackage{marginnote}
\renewcommand*{\marginfont}{\footnotesize\itshape}

% Hyperlinks (optional, for PDF navigation)
\usepackage{hyperref}
\hypersetup{
  colorlinks=true,
  linkcolor=black,
  urlcolor=blue,
  pdftitle={Pāli Canon Critical Edition},
  pdfauthor={Digital Critical Edition Project}
}

% Pāli-specific commands
\newcommand{\pali}[1]{\textit{#1}}
\newcommand{\pts}[1]{\marginnote{[#1]}}
\newcommand{\suttaref}[1]{\textsf{#1}}

% Critical apparatus commands
\newcommand{\variant}[3]{%
  \edtext{#1}{\Afootnote{#2 \textit{#3}}}%
}

'''

LATEX_POSTAMBLE = r'''
\endnumbering
\end{document}'''

# Nikāya names
NIKAYA_NAMES = {
    'dn': ('Dīgha Nikāya', 'Long Discourses'),
    'mn': ('Majjhima Nikāya', 'Middle Length Discourses'),
    'sn': ('Saṃyutta Nikāya', 'Connected Discourses'),
    'an': ('Aṅguttara Nikāya', 'Numerical Discourses'),
    'kn': ('Khuddaka Nikāya', 'Minor Collection'),
}

# KN text names
KN_NAMES = {
    'kp': 'Khuddakapāṭha',
    'dhp': 'Dhammapada',
    'ud': 'Udāna',
    'iti': 'Itivuttaka',
    'snp': 'Suttanipāta',
    'vv': 'Vimānavatthu',
    'pv': 'Petavatthu',
    'thag': 'Theragāthā',
    'thig': 'Therīgāthā',
    'ja': 'Jātaka',
    'mnd': 'Mahāniddesa',
    'cnd': 'Cūḷaniddesa',
    'ps': 'Paṭisambhidāmagga',
    'tha-ap': 'Therāpadāna',
    'thi-ap': 'Therīapadāna',
    'bv': 'Buddhavaṃsa',
    'cp': 'Cariyāpiṭaka',
    'ne': 'Netti',
    'pe': 'Peṭakopadesa',
    'mil': 'Milindapañha',
}


def escape_latex(text: str) -> str:
    """Escape special LaTeX characters."""
    replacements = [
        ('\\', r'\textbackslash{}'),
        ('&', r'\&'),
        ('%', r'\%'),
        ('$', r'\$'),
        ('#', r'\#'),
        ('_', r'\_'),
        ('{', r'\{'),
        ('}', r'\}'),
        ('~', r'\textasciitilde{}'),
        ('^', r'\textasciicircum{}'),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def format_pali_text(text: str) -> str:
    """Format Pāli text for LaTeX output."""
    # Already in Unicode, just escape LaTeX specials
    return escape_latex(text)


def is_verse(text: str) -> bool:
    """Detect if text appears to be verse (contains metrical markers)."""
    # Verse typically has punctuation like commas and semicolons for pāda breaks
    # and is shorter with more punctuation density
    if not text:
        return False
    punct_count = text.count(',') + text.count(';')
    word_count = len(text.split())
    if word_count > 0 and punct_count / word_count > 0.15:
        return True
    return False


def format_verse(text: str) -> str:
    """Format verse text with proper line breaks."""
    # Split on semicolons (pāda breaks) and commas (half-pāda)
    text = text.replace(';', '\\\\\n')
    text = text.replace(',', ',\\\\\n\\vin ')
    return text


def extract_pts_ref(segment_id: str) -> Optional[str]:
    """Extract PTS reference from segment ID if available.

    Note: This function is not yet implemented. PTS page references would
    require a separate mapping file correlating SC segment IDs to PTS
    pagination (e.g., "dn1:1.1" -> "D i 1"). For now, returns None.

    When implemented, this would enable marginal PTS references in the
    LaTeX output for scholars using the PTS edition.

    Args:
        segment_id: SuttaCentral segment ID (e.g., "dn1:1.1")

    Returns:
        PTS reference string (e.g., "D i 1") or None if not available
    """
    # SC segment IDs sometimes encode PTS refs
    # e.g., dn1:1.1 might correspond to D i 1
    # Future: load mapping from data/pts_segment_mapping.json
    return None


def load_sutta(collection: str, sutta_id: str, data_dir: Optional[Path] = None) -> dict:
    """Load a sutta from canonical files."""
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    fpath = data_dir / f"canonical/{collection}/{sutta_id}.json"
    if not fpath.exists():
        # Try without number suffix
        for f in (data_dir / f"canonical/{collection}").glob(f"{sutta_id}*.json"):
            fpath = f
            break

    if not fpath.exists():
        raise FileNotFoundError(f"Sutta not found: {collection}/{sutta_id}")

    return json.loads(fpath.read_text())


def resolve_unit(collection: str, sutta_id: str, data_dir: Optional[Path] = None) -> dict:
    """Canonical data for a text id: a file of its own (dn1, mn1, dhp, mahavagga,
    sn1) or a sutta inside a group file (sn1.1 in sn1.json, an4.1 in an4.json).

    The apparatus is collated by unit (a DN/MN/SN sutta, an AN sutta or range such
    as an1.1-10, a KN, Vinaya, or Abhidhamma book), so only those ids can be printed
    with their apparatus.
    """
    try:
        return load_sutta(collection, sutta_id, data_dir)
    except FileNotFoundError:
        pass
    group = sutta_id.split('.')[0]
    try:
        data = load_sutta(collection, group, data_dir)
    except FileNotFoundError:
        raise FileNotFoundError(f"Sutta not found: {collection}/{sutta_id}")
    for sutta in data.get('suttas', []):
        if sutta.get('id') == sutta_id:
            return {'id': sutta_id, 'segments': sutta.get('segments', []),
                    'title_pali': sutta.get('title_pali') or sutta.get('name_pali') or sutta_id,
                    'title_eng': sutta.get('title_eng') or sutta.get('name_eng', '')}
    units = [x.get('id') for x in data.get('suttas', data.get('items', []))]
    raise FileNotFoundError(f"{sutta_id} is not a collation unit; units in {group}: "
                            f"{', '.join(units[:5])}{', ...' if len(units) > 5 else ''}")


def load_lemmatized(collection: str, sutta_id: str, data_dir: Optional[Path] = None) -> Optional[dict]:
    """Load lemmatized version if available."""
    fpath = (Path(data_dir) if data_dir else DATA_DIR) / f"lemmatized/{collection}/{sutta_id}.json"
    if fpath.exists():
        return json.loads(fpath.read_text())
    return None


def is_sc_heading(seg_id: str) -> bool:
    from collate_nikaya import is_sc_heading as _h
    return _h(seg_id)


def _crit_id(sutta_id: str) -> str:
    return sutta_id.replace('.', '_')


_COLLATOR_LOCK = __import__('threading').Lock()


def _collator_order(collection: str, unit_id: str, data_dir: Optional[Path]) -> Optional[dict]:
    """{segment id: position} in the order the collator joined a Vinaya or
    Abhidhamma book (its own loaders and _reorder_sc: natural section order,
    or, for the Suttavibhanga, the order of the VRI text); None for other
    collections, which are collated in file order. The loaders read the module
    path collate_nikaya.DATA_DIR, so it is set to the export's data directory
    under a lock and restored."""
    if collection not in ('vinaya', 'abhidhamma'):
        return None
    import collate_nikaya as cn
    table = cn.VINAYA_TEXTS if collection == 'vinaya' else cn.ABHIDHAMMA_TEXTS
    cfg = next((c for c in table if c[0] == unit_id), None)
    if cfg is None:
        return None
    load = cn.load_text_data_vinaya if collection == 'vinaya' else cn.load_text_data_abhidhamma
    with _COLLATOR_LOCK:
        saved = cn.DATA_DIR
        if data_dir is not None:
            cn.DATA_DIR = Path(data_dir)
        try:
            data = cn._reorder_sc(load(*cfg))
        finally:
            cn.DATA_DIR = saved
    order = {seg.get('id'): i for i, seg in enumerate((data.get('sc') or {}).get('segments', []))}
    return order or None


def _in_order(segments: list, order: Optional[dict]) -> list:
    if not order:
        return segments
    return sorted(segments, key=lambda seg: order.get(seg.get('id'), float('inf')))


def _heading_index(data_dir: Path) -> frozenset:
    """SC segments marked as headings or uddana in the HTML templates, from
    the export's own data directory (data/sc-markup/heading_segments.json)."""
    f = Path(data_dir) / 'sc-markup' / 'heading_segments.json'
    return frozenset(json.loads(f.read_text())['segments']) if f.exists() else frozenset()


def _placements(segments: list, edition: dict, order: Optional[dict] = None,
                headings: frozenset = frozenset(), data_dir: Optional[Path] = None) -> tuple:
    """Where each apparatus entry goes: {segment id: [[a, b, entry, mode], ...]}
    in segment-local token indices, the number of entries left out, and a
    reason when the whole apparatus had to be left out.

    The entries record positions in the collator's joined M token stream
    (loc['sc']). That stream is rebuilt here as the collator built it (the
    collator's segment order, the same text cleaning, peyyala marking, and,
    where joined and segment-wise tokenizations differ, the same realignment),
    so each position maps to a segment and a word. A reading that runs on into
    the next segment is anchored on its part in the first (its note prints the
    full reading); one that begins on a heading and continues into the text is
    anchored on its first words of text. An entry where M has no text (mode
    'post') is anchored on the M word before the gap.

    Every written reading is checked against the anchored words. If more than
    a few fail, the collation order could not be rebuilt (for instance, a
    source the collator ordered by is missing), positions cannot be trusted,
    and no note is placed."""
    import difflib
    import collate_nikaya as cn
    import peyyala
    from collation_core import tokenize_witness
    seq = _in_order(segments, order)
    jkeys = list(tokenize_witness(peyyala.mark(cn.clean_sc_segments(seq), 'sc'), 'sc').keys)
    ids = cn.sc_token_segments(seq)
    if len(ids) != len(jkeys):
        # realign_sc_segments reads the collator's heading index (module state):
        # use it under the lock and leave the module as it was
        # (it reads the collator's heading index, a module cache: lend it the
        # export's own index, leaving the collator's data directory alone)
        with _COLLATOR_LOCK:
            saved = cn._HEADING_SEGS
            if data_dir is not None:
                cn._HEADING_SEGS = _heading_index(data_dir)
            try:
                ids, _ = cn.realign_sc_segments(seq, jkeys)
            finally:
                cn._HEADING_SEGS = saved
    globals_by_seg = {}
    for g, sid in enumerate(ids):
        globals_by_seg.setdefault(sid, []).append(g)
    local, seg_keys = {}, {}
    for seg in segments:
        sid = seg.get('id', '')
        gl = globals_by_seg.get(sid)
        if not gl:
            continue
        skeys = list(tokenize_witness(_strip_tags(seg.get('pali', '') or ''), 'sc').keys)
        seg_keys[sid] = skeys
        jk = [jkeys[g] for g in gl]
        if jk == skeys:
            for i, g in enumerate(gl):
                local[g] = (sid, i)
            continue
        m = {}
        for a0, b0, size in difflib.SequenceMatcher(a=jk, b=skeys, autojunk=False).get_matching_blocks():
            for d in range(size):
                m[a0 + d] = b0 + d
        last = 0
        for i, g in enumerate(gl):
            last = m.get(i, last)
            local[g] = (sid, min(last, max(len(skeys) - 1, 0)))
    out, dropped, checked, failed, seg_wrong, n_seg = {}, 0, 0, 0, 0, 0
    entries = edition.get('apparatus', [])
    for e in entries:
        loc = e.get('loc', {}).get('sc')
        if loc is None:
            continue
        lo, hi = loc
        # the collator recorded each entry's segment: the rebuilt stream must agree
        rec = e.get('sc_seg')
        if rec:
            here = {local.get(g, (None,))[0] for g in ((lo,) if hi > lo else (lo - 1, lo))}
            n_seg += 1
            if rec not in here:
                seg_wrong += 1
                dropped += 1
                continue
        if hi > lo:
            # begins on a heading that is printed as such: start at the text
            start = lo
            while start < hi and local.get(start, (None,))[0] in headings:
                start += 1
            if start == hi:
                start = lo
            if start not in local:
                dropped += 1
                continue
            sid, a = local[start]
            n = 1
            while start + n < hi and local.get(start + n, (None,))[0] == sid:
                n += 1
            m = next((r for r in e.get('readings', []) if 'sc' in r.get('wits', [])), None)
            want = tuple(tokenize_witness(m['text'], 'sc').keys) if m and m.get('text') else ()
            off = start - lo
            if want:
                checked += 1
                if tuple(seg_keys[sid][a:a + n]) != want[off:off + n]:
                    failed += 1
                    dropped += 1
                    continue
            out.setdefault(sid, []).append([a, a + n, e, None])
        else:
            if lo - 1 not in local:
                dropped += 1
                continue
            sid, a = local[lo - 1]
            out.setdefault(sid, []).append([a, a + 1, e, 'post'])
    if seg_wrong > max(3, n_seg // 1000):
        return {}, len(entries), (f"{seg_wrong} of {n_seg} entries fall in a different segment from the one "
                                  "the collation recorded, so the collation order could not be rebuilt")
    if failed > max(5, checked // 200):
        return {}, len(entries), (f"{failed} of {checked} readings did not match the M text at their "
                                  "recorded places, so the collation order could not be rebuilt")
    return out, dropped, None


def _ee_page_note(page: str) -> str:
    """Marginal Ee page reference, e.g. 'D i 3' set as D~\\textsc{i}~3."""
    parts = page.split()
    if len(parts) == 3 and parts[1].isalpha():
        return '\\ledsidenote{%s~\\textsc{%s}~%s}' % tuple(escape_latex(p) for p in parts)
    return '\\ledsidenote{%s}' % escape_latex(page)


def _segment_latex(pali: str, placed: list, verse: bool,
                   with_categories: bool, include_variants: bool = True,
                   refs: Optional[dict] = None) -> str:
    """LaTeX for one SC segment with \\edtext apparatus notes.

    `placed` lists [a, b, entry, mode] in this segment's token indices (see
    _placements). Overlapping anchors are merged into one \\edtext; a note whose
    M reading is not the printed anchor text (a reading that runs on into the
    next segment, or one of several merged readings) names its own lemma.

    If ``refs`` is a dict (state across segments), the Ee page of each apparatus
    entry is tracked and a marginal page reference is set at the first entry of
    each new Ee page. The reference therefore marks the first recorded variant on
    that page, not the exact page break; Ee pages with no entry get no note.
    """
    from collation_core import tokenize_witness
    from pali.apparatus import note_for_witness_text

    def plain(t):
        t = escape_latex(t)
        return format_verse(t) if verse else t

    def keys(t):
        return tuple(tokenize_witness(t or '', 'sc').keys)

    toks = tokenize_witness(pali, 'sc', offsets=True)
    n = len(toks)
    anchors = []
    for a, b, e, mode in sorted(placed, key=lambda x: (x[0], x[1])):
        a, b = max(0, min(a, n - 1)), max(1, min(b, n))
        if anchors and a < anchors[-1][1]:
            anchors[-1][1] = max(anchors[-1][1], b)
            anchors[-1][2].append((e, mode, a, b))
        else:
            anchors.append([a, b, [(e, mode, a, b)]])
    out, pos = [], 0
    for a, b, notes in anchors:
        c0, c1 = toks.offsets[a][0], toks.offsets[b - 1][1]
        if c0 < pos:
            continue
        lemma_text = pali[c0:c1]
        page_note = ''
        if refs is not None:
            # each Ee page first met in this anchor gets its reference, in order
            for e, *_ in notes:
                page = e.get('page')
                if page and page != refs.get('page'):
                    refs['page'] = page
                    page_note += _ee_page_note(page)
        if not include_variants:
            if page_note:
                out.append(plain(pali[pos:c0]))
                out.append(page_note + escape_latex(lemma_text))
                pos = c1
            continue
        def body(e, mode, na, own=None):
            if mode == 'post':
                word = pali[toks.offsets[na][0]:toks.offsets[na][1]]
                return note_for_witness_text(e, 'sc', with_category=with_categories,
                                             preceding=word, include_lemma=False)
            return note_for_witness_text(e, 'sc', with_category=with_categories,
                                         lemma_text=own, include_lemma=False)

        def own_lemma(e):
            m = next((r for r in e.get('readings', []) if 'sc' in r.get('wits', [])), None)
            return m['text'] if m and m.get('text') else lemma_text

        # an addition whose word is narrower than the merged anchor gets its own
        # (nested) \edtext on that word, so its lemma and line are its own
        # if another entry's full reading replaces the anchor's lemma, an
        # addition on the same word gets its own nested note too
        overridden = any(mode != 'post' and keys(own_lemma(e)) != keys(lemma_text)
                         for e, mode, _, _ in notes)
        nested, outer = {}, []
        for e, mode, na, nb in notes:
            if mode == 'post' and ((na, nb) != (a, b) or overridden):
                t = body(e, mode, na)
                if t:
                    nested.setdefault(na, []).append(t)
            else:
                outer.append((e, mode, na, nb))
        inner, p = [], c0
        for na in sorted(nested):
            w0, w1 = toks.offsets[na]
            inner.append(escape_latex(pali[p:w0]))
            inner.append('\\edtext{%s}{\\Afootnote{%s}}' % (escape_latex(pali[w0:w1]),
                                                       escape_latex(' | '.join(nested[na]))))
            p = w1
        inner.append(escape_latex(pali[p:c1]))
        inner = ''.join(inner)
        texts, shown = [], None
        for e, mode, na, nb in outer:
            own = own_lemma(e) if mode != 'post' else lemma_text
            t = body(e, mode, na, own)
            if not t:
                continue
            if shown is None:
                shown = own
            elif mode != 'post' and keys(own) != keys(shown):
                t = f"{own} ] {t}"
            texts.append(t)
        if not texts and not nested:
            if page_note:
                out.append(plain(pali[pos:c0]))
                out.append(page_note + escape_latex(lemma_text))
                pos = c1
            continue
        out.append(plain(pali[pos:c0]))
        if texts:
            lem = ('\\lemma{%s}' % escape_latex(shown)) if keys(shown) != keys(lemma_text) else ''
            out.append(page_note + '\\edtext{%s}{%s\\Afootnote{%s}}' % (inner, lem, escape_latex(' | '.join(texts))))
        else:
            out.append(page_note + inner)
        pos = c1
    out.append(plain(pali[pos:]))
    res = ''.join(out)
    if verse:
        res = re.sub(r'(\\\\\s*(\\vin\s*)?)+$', '', res.rstrip())
    return res


class _ScMarkup:
    """SuttaCentral's HTML template for each segment ('<p>{}', "<span
    class='verse-line'>{}</span>", '<h2>{}</h2>', ...), read from bilara-data's
    html/pli/ms files. A file is named after the text it holds ('dn1'), or
    after a range of texts ('dhp1-20', 'an1.1-10'), so a segment's file is
    found by its text id or by the range containing it. template() returns
    None where no markup is available."""

    _instances = {}

    @classmethod
    def shared(cls, data_dir: Path) -> "_ScMarkup":
        """One instance per data directory, so the file index is built once."""
        key = str(Path(data_dir).resolve())
        if key not in cls._instances:
            cls._instances[key] = cls(data_dir)
        return cls._instances[key]

    def __init__(self, data_dir: Path):
        self.root = Path(data_dir).resolve() / 'bilara-data' / 'html' / 'pli' / 'ms'
        self._paths = None
        self._ranges = None
        self._by_key = None
        self._files = {}

    def _index(self):
        self._paths = ({p.name[:-len('_html.json')]: p for p in self.root.rglob('*_html.json')}
                       if self.root.is_dir() else {})
        self._ranges = []
        for name, p in self._paths.items():
            m = re.fullmatch(r'(.*?)(\d+)-(\d+)', name)
            if m:
                self._ranges.append((m.group(1), int(m.group(2)), int(m.group(3)), p))

    def _path_for(self, text_id: str):
        if self._paths is None:
            self._index()
        if text_id in self._paths:
            return self._paths[text_id]
        m = re.fullmatch(r'(.*?)(\d+)', text_id)
        if m:
            stem, num = m.group(1), int(m.group(2))
            for base, lo, hi, p in self._ranges:
                if base == stem and lo <= num <= hi:
                    return p
        return None

    def _load(self, p: Path) -> dict:
        if p not in self._files:
            self._files[p] = json.loads(p.read_text(encoding='utf-8'))
        return self._files[p]

    def template(self, seg_id: str) -> Optional[str]:
        if ':' not in seg_id:
            return None
        text_id = seg_id.split(':', 1)[0]
        p = self._path_for(text_id)
        if p is not None and seg_id in self._load(p):
            return self._files[p][seg_id]
        # ranges nest (sn12.104-114 inside sn12.93-213): fall back to an index
        # of every segment's file, built once on the first miss
        if self._by_key is None:
            self._by_key = {}
            if self._paths is None:
                self._index()
            for q in self._paths.values():
                for k in self._load(q):
                    self._by_key.setdefault(k, q)
        q = self._by_key.get(seg_id)
        return self._files[q].get(seg_id) if q is not None else None


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]{1,40}>", "", text)


def generate_sutta_latex(collection: str, sutta_id: str,
                         include_lemmas: bool = False,
                         include_variants: bool = True,
                         with_categories: bool = False,
                         include_refs: bool = True,
                         data_dir: Optional[Path] = None,
                         segment_range: Optional[tuple] = None) -> str:
    """Generate LaTeX for a single sutta or text, printing the Mahāsaṅgīti (SC)
    text with the five-witness apparatus (schema v2, data/critical/) as
    reledmac A-series notes: lemma = the printed M reading, then the other
    readings with sigla (Ee Be Ce Se), "om." for an omission, "post X add." for
    material M lacks. With include_refs, Ee (PTS) page references are set in the
    margin (see _segment_latex). With segment_range=(first_id, last_id), only
    that run of segments is printed, under a section heading naming it; the
    apparatus and page references are those of the full text."""
    from pali.apparatus import load_critical

    data_dir = Path(data_dir) if data_dir else DATA_DIR
    data = resolve_unit(collection, sutta_id, data_dir)
    lemmatized = load_lemmatized(collection, sutta_id, data_dir) if include_lemmas else None  # noqa: F841
    refs = {} if include_refs else None

    lines = []

    title = data.get('title_pali', data.get('name_pali', sutta_id.upper()))
    title_eng = data.get('title_eng', data.get('name_eng', ''))

    if segment_range is not None and len(segment_range) != 2:
        raise ValueError("segment_range must be (first_id, last_id)")
    if segment_range:
        first, last = segment_range
        same_unit = first.split(':')[0] == last.split(':')[0]
        end = last.split(':')[-1] if same_unit else last
        lines.append(f'\\section*{{{escape_latex(title)} {escape_latex(first)}--{escape_latex(end)}}}')
    else:
        lines.append(f'\\chapter{{{escape_latex(title)}}}')
        if title_eng:
            lines.append(f'\\begin{{center}}\\textit{{{escape_latex(title_eng)}}}\\end{{center}}')
    lines.append('')

    # Units: (segments, critical edition or None). One unit per collated text.
    units = []
    if 'segments' in data:
        units.append((data['segments'], sutta_id))
    elif 'suttas' in data:
        for sutta in data['suttas']:
            units.append((sutta.get('segments', []), sutta.get('id', '')))
    elif 'items' in data:
        segs = []
        for item in data['items']:
            segs.extend(item.get('segments', []))
        units.append((segs, sutta_id))

    markup = _ScMarkup.shared(data_dir)
    headings = _heading_index(data_dir)
    # Each unit: (segments to print, collation unit id, all segments of that
    # collation unit). The Yamaka is printed in two volumes but collated as one
    # book, so its apparatus is placed on both volumes together.
    full = {}
    if collection == 'abhidhamma' and sutta_id in ('yamaka1', 'yamaka2') and (include_variants or include_refs):
        both = [x for v in ('yamaka1', 'yamaka2') for x in resolve_unit(collection, v, data_dir).get('segments', [])]
        units = [(segs, 'yamaka') for segs, _ in units]
        full['yamaka'] = both
    orders = {uid: _collator_order(collection, 'yamaka' if uid in ('yamaka1', 'yamaka2') else uid, data_dir)
              for _, uid in units}
    # print a book in the order it was collated (vb1, vb2, ... rather than the
    # file's lexical order vb10, vb11, ..., vb1)
    units = [(_in_order(segs, orders[uid]), uid) for segs, uid in units]
    if segment_range:
        all_ids = [seg.get('id', '') for segs, _ in units for seg in segs]
        for sid in segment_range:
            if sid not in all_ids:
                raise ValueError(f"segment {sid} is not in {sutta_id}")
        if all_ids.index(segment_range[0]) > all_ids.index(segment_range[1]):
            raise ValueError(f"segment range {segment_range} is reversed")
    printing = segment_range is None
    n_pstart = 0
    stats = {}
    for segments, unit_id in units:
        if printing is None:
            break  # the requested passage has ended: load no further editions
        if segment_range and not printing and segment_range[0] not in {x.get('id') for x in segments}:
            continue  # the passage starts in a later unit
        edition = (load_critical(data_dir, collection, _crit_id(unit_id))
                   if include_variants or include_refs else None)
        unit_segs = full.get(unit_id, segments)
        placed, dropped, reason = {}, 0, None
        if edition:
            printed_headings = frozenset() if not include_variants else frozenset(
                x.get('id', '') for x in unit_segs
                if is_sc_heading(x.get('id', '')) or x.get('id', '') in headings
                or re.search(r'<h[1-6]', markup.template(x.get('id', '')) or ''))
            placed, dropped, reason = _placements(unit_segs, edition, orders[unit_id],
                                                  printed_headings, data_dir)
        stats['dropped'] = stats.get('dropped', 0) + dropped
        if reason:
            import logging
            logging.getLogger(__name__).warning("%s: apparatus left out: %s", unit_id, reason)
        in_par = False

        def close_par():
            nonlocal in_par
            if in_par:
                lines.append('\\pend')
                lines.append('')
                in_par = False

        for seg in segments:
            seg_id = seg.get('id', '')
            # the text as the collator tokenizes it: inline HTML (<b>...</b>) removed
            pali = _strip_tags(seg.get('pali', '') or '')
            if printing is None:
                break
            if segment_range and seg_id == segment_range[0]:
                printing = True
            last_one = bool(segment_range) and seg_id == segment_range[1]
            if not pali:
                if last_one:
                    printing = None
                continue
            if not printing:
                continue
            if last_one:
                printing = None  # print this one, then stop
            if ':0.' in seg_id:
                close_par()
                if not pali.startswith(('Khuddaka', 'Dīgha', 'Majjhima')):
                    lines.append(f'\\section*{{{escape_latex(pali)}}}')
                continue
            # Paragraphs, verse lines, and headings follow SuttaCentral's own
            # HTML markup for the segment; without markup, a segment is its own
            # paragraph.
            tpl = markup.template(seg_id)
            heading = re.search(r'<h([1-6])', tpl or '')
            if heading or is_sc_heading(seg_id) or seg_id in headings:
                close_par()
                level = int(heading.group(1)) if heading else 2
                cmd = '\\subsection*' if level <= 2 else '\\subsubsection*'
                lines.append(f'{cmd}{{{escape_latex(pali)}}}')
                continue
            starts = tpl is None or bool(re.search(r'<(p|li)[\s>]', tpl))
            ends = tpl is None or bool(re.search(r'</(p|li)>', tpl))
            if starts:
                close_par()
            if not in_par:
                lines.append('\\pstart')
                in_par = True
                n_pstart += 1
            formatted = _segment_latex(pali, placed.get(seg_id, []), False, with_categories,
                                       include_variants=include_variants, refs=refs)
            if tpl and ('verse-line' in tpl or '<br' in tpl) and not ends:
                formatted += ' \\\\'
            lines.append(formatted)
            if ends:
                close_par()
        close_par()

    if segment_range and n_pstart == 0:
        raise ValueError(f"segment range {segment_range} contains no text to print (only headings)")
    if stats.get('dropped'):
        import logging
        logging.getLogger(__name__).warning("%s: %d apparatus entries could not be placed on their M reading and were left out",
                                            sutta_id, stats['dropped'])

    return '\n'.join(lines)


def generate_document(collection: str, sutta_ids: list,
                      title: str = None,
                      include_lemmas: bool = False,
                      include_variants: bool = True,
                      with_categories: bool = False,
                      include_refs: bool = True,
                      data_dir: Optional[Path] = None,
                      strict: bool = False,
                      segment_range: Optional[tuple] = None) -> str:
    """Generate complete LaTeX document for one or more suttas. With
    segment_range=(first_id, last_id) (one sutta only), the document holds just
    that passage, with no title page."""
    if segment_range is not None and len(segment_range) != 2:
        raise ValueError("segment_range must be (first_id, last_id)")
    if segment_range and len(sutta_ids) != 1:
        raise ValueError("segment_range needs exactly one sutta")

    if title is None:
        if len(sutta_ids) == 1:
            title = f"{collection.upper()} {sutta_ids[0]}"
        else:
            nikaya_pali, nikaya_eng = NIKAYA_NAMES.get(collection, (collection.upper(), ''))
            title = nikaya_pali

    # Build document
    doc_lines = [LATEX_PREAMBLE]

    # Title page
    doc_lines.append(r'\begin{document}')
    if segment_range:
        doc_lines.append(r'\beginnumbering')
        doc_lines.append(generate_sutta_latex(collection, sutta_ids[0], include_lemmas,
                                              include_variants=include_variants,
                                              with_categories=with_categories,
                                              include_refs=include_refs,
                                              data_dir=data_dir,
                                              segment_range=segment_range))
        doc_lines.append(LATEX_POSTAMBLE)
        return '\n'.join(doc_lines)
    doc_lines.append(r'\begin{titlepage}')
    doc_lines.append(r'\centering')
    doc_lines.append(r'\vspace*{2in}')
    doc_lines.append(f'{{\\Huge\\bfseries {escape_latex(title)}}}')
    doc_lines.append(r'\vspace{0.5in}')
    doc_lines.append(r'{\Large Critical Edition}')
    doc_lines.append(r'\vfill')
    doc_lines.append(r'{\large Mahāsaṅgīti text (M) with the readings of Ee, Be, Ce, and Se}')
    doc_lines.append(r'\vspace{0.25in}')
    doc_lines.append(f'{{\\small Generated: {datetime.now().strftime("%Y-%m-%d")}}}')
    doc_lines.append(r'\end{titlepage}')
    doc_lines.append(r'\beginnumbering')
    doc_lines.append('')

    # Table of contents for multi-sutta documents
    if len(sutta_ids) > 1:
        doc_lines.append(r'\tableofcontents')
        doc_lines.append(r'\newpage')

    # Generate each sutta
    for sutta_id in sutta_ids:
        try:
            sutta_latex = generate_sutta_latex(collection, sutta_id, include_lemmas,
                                               include_variants=include_variants,
                                               with_categories=with_categories,
                                               include_refs=include_refs,
                                               data_dir=data_dir)
            doc_lines.append(sutta_latex)
            doc_lines.append(r'\newpage')
        except FileNotFoundError as e:
            if strict:
                raise
            print(f"Warning: {e}")

    doc_lines.append(LATEX_POSTAMBLE)

    return '\n'.join(doc_lines)


def main():
    parser = argparse.ArgumentParser(
        description='Generate LaTeX critical edition of Pāli texts'
    )
    parser.add_argument('collection', help='Collection (dn, mn, sn, an, kn)')
    parser.add_argument('suttas', nargs='+', help='Sutta ID(s) (e.g., dn1 mn1 mn2)')
    parser.add_argument('--output', '-o', help='Output file path')
    parser.add_argument('--title', '-t', help='Custom document title')
    parser.add_argument('--lemmas', action='store_true', help='Include lemmatization')
    parser.add_argument('--compile', action='store_true', help='Compile to PDF')
    parser.add_argument('--no-apparatus', action='store_true', help='Omit the critical apparatus')
    parser.add_argument('--no-refs', action='store_true', help='Omit the marginal Ee page references')
    parser.add_argument('--categories', action='store_true',
                        help='Tag apparatus readings with their category (orth., div., morph., ...)')

    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Generate LaTeX
    latex = generate_document(
        args.collection,
        args.suttas,
        title=args.title,
        include_lemmas=args.lemmas,
        include_variants=not args.no_apparatus,
        with_categories=args.categories,
        include_refs=not args.no_refs,
    )

    # Determine output path
    if args.output:
        output_path = Path(args.output)
    else:
        if len(args.suttas) == 1:
            output_path = OUTPUT_DIR / f"{args.collection}_{args.suttas[0]}.tex"
        else:
            output_path = OUTPUT_DIR / f"{args.collection}_selection.tex"

    # Write LaTeX
    output_path.write_text(latex, encoding='utf-8')
    print(f"LaTeX written to: {output_path}")

    # Optionally compile
    if args.compile:
        import subprocess
        print("Compiling with XeLaTeX...")
        result = subprocess.run(
            ['xelatex', '-interaction=nonstopmode', output_path.name],
            cwd=output_path.parent,
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            pdf_path = output_path.with_suffix('.pdf')
            print(f"PDF generated: {pdf_path}")
        else:
            print("Compilation failed:")
            print(result.stderr[-500:] if len(result.stderr) > 500 else result.stderr)


if __name__ == "__main__":
    main()
