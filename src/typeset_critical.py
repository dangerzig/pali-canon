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


def _anchors_for_edition(edition: dict, with_categories: bool) -> list:
    """Apparatus anchors on the Mahāsaṅgīti (SC) token stream of one edition.

    Returns sorted, non-overlapping [lo, hi, [notes]] in SC token indices. An
    entry where SC has no text (others add, or SC omits) is anchored on the
    preceding SC token.
    """
    from pali.apparatus import note_for_witness_text
    raw = []
    for e in edition.get('apparatus', []):
        loc = e.get('loc', {}).get('sc')
        if loc is None:
            continue
        lo, hi = loc
        if hi > lo:
            raw.append([lo, hi, e, None])
        elif lo > 0:
            raw.append([lo - 1, lo, e, 'post'])
    raw.sort(key=lambda a: (a[0], a[1]))
    merged = []
    for lo, hi, e, mode in raw:
        if merged and lo < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
            merged[-1][2].append((e, mode))
        else:
            merged.append([lo, hi, [(e, mode)]])
    return merged


def _ee_page_note(page: str) -> str:
    """Marginal Ee page reference, e.g. 'D i 3' set as D~\\textsc{i}~3."""
    parts = page.split()
    if len(parts) == 3 and parts[1].isalpha():
        return '\\ledsidenote{%s~\\textsc{%s}~%s}' % tuple(escape_latex(p) for p in parts)
    return '\\ledsidenote{%s}' % escape_latex(page)


def _segment_latex(pali: str, tok_base: int, anchors: list, verse: bool,
                   with_categories: bool, include_variants: bool = True,
                   refs: Optional[dict] = None) -> str:
    """LaTeX for one SC segment with \\edtext apparatus notes on anchored tokens.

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

    toks = tokenize_witness(pali, 'sc', offsets=True)
    n = len(toks)
    out, pos = [], 0
    for lo, hi, notes in anchors:
        a, b = lo - tok_base, hi - tok_base
        if b <= 0 or a >= n:
            continue
        a, b = max(a, 0), min(b, n)
        c0, c1 = toks.offsets[a][0], toks.offsets[b - 1][1]
        if c0 < pos:
            continue
        lemma_text = pali[c0:c1]
        page_note = ''
        if refs is not None:
            page = next((e.get('page') for e, _ in notes if e.get('page')), None)
            if page and page != refs.get('page'):
                refs['page'] = page
                page_note = _ee_page_note(page)
        if not include_variants:
            if page_note:
                out.append(plain(pali[pos:c0]))
                out.append(page_note + escape_latex(lemma_text))
                pos = c1
            continue
        texts = []
        for e, mode in notes:
            note = note_for_witness_text(e, 'sc', with_category=with_categories,
                                         preceding=lemma_text if mode == 'post' else '',
                                         lemma_text=None if mode == 'post' else lemma_text,
                                         include_lemma=False)
            if note:
                texts.append(note)
        if not texts:
            if page_note:
                out.append(plain(pali[pos:c0]))
                out.append(page_note + escape_latex(lemma_text))
                pos = c1
            continue
        out.append(plain(pali[pos:c0]))
        out.append(page_note + '\\edtext{%s}{\\Afootnote{%s}}' % (escape_latex(lemma_text),
                                                       escape_latex(' | '.join(texts))))
        pos = c1
    out.append(plain(pali[pos:]))
    res = ''.join(out)
    if verse:
        res = re.sub(r'(\\\\\s*(\\vin\s*)?)+$', '', res.rstrip())
    return res


def generate_sutta_latex(collection: str, sutta_id: str,
                         include_lemmas: bool = False,
                         include_variants: bool = True,
                         with_categories: bool = False,
                         include_refs: bool = True,
                         data_dir: Optional[Path] = None) -> str:
    """Generate LaTeX for a single sutta or text, printing the Mahāsaṅgīti (SC)
    text with the five-witness apparatus (schema v2, data/critical/) as
    reledmac A-series notes: lemma = the printed M reading, then the other
    readings with sigla (Ee Be Ce Se), "om." for an omission, "post X add." for
    material M lacks. With include_refs, Ee (PTS) page references are set in the
    margin (see _segment_latex)."""
    from pali.apparatus import load_critical

    data_dir = Path(data_dir) if data_dir else DATA_DIR
    data = resolve_unit(collection, sutta_id, data_dir)
    lemmatized = load_lemmatized(collection, sutta_id, data_dir) if include_lemmas else None  # noqa: F841
    refs = {} if include_refs else None

    lines = []

    title = data.get('title_pali', data.get('name_pali', sutta_id.upper()))
    title_eng = data.get('title_eng', data.get('name_eng', ''))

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

    for segments, unit_id in units:
        edition = (load_critical(data_dir, collection, _crit_id(unit_id))
                   if include_variants or include_refs else None)
        anchors = _anchors_for_edition(edition, with_categories) if edition else []
        tok_base = 0
        for seg in segments:
            seg_id = seg.get('id', '')
            pali = seg.get('pali', '')
            if not pali:
                continue
            if ':0.' in seg_id:
                if not pali.startswith(('Khuddaka', 'Dīgha', 'Majjhima')):
                    lines.append(f'\\section*{{{escape_latex(pali)}}}')
                continue
            if is_sc_heading(seg_id):  # SC section heading (not collated)
                lines.append(f'\\subsection*{{{escape_latex(pali)}}}')
                continue
            verse_mode = is_verse(pali)
            # Verse is set inside numbered paragraphs (reledmac notes require
            # \\pstart...\\pend) with line breaks, not in a list-based verse env.
            formatted = _segment_latex(pali, tok_base, anchors, verse_mode, with_categories,
                                       include_variants=include_variants, refs=refs)
            tok_base += len(__import__('collation_core').tokenize_witness(pali, 'sc'))
            if verse_mode:
                # numbered paragraph (reledmac notes need one), verse line breaks inside
                lines.append('\\pstart')
                lines.append(formatted)
                lines.append('\\pend')
                lines.append('')
            else:
                lines.append('\\pstart')
                lines.append(formatted)
                lines.append('\\pend')
                lines.append('')

    return '\n'.join(lines)


def generate_document(collection: str, sutta_ids: list,
                      title: str = None,
                      include_lemmas: bool = False,
                      include_variants: bool = True,
                      with_categories: bool = False,
                      include_refs: bool = True,
                      data_dir: Optional[Path] = None,
                      strict: bool = False) -> str:
    """Generate complete LaTeX document for one or more suttas."""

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
