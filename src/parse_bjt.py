#!/usr/bin/env python3
"""
Parse BJT (Buddha Jayanti Tripitaka) SLTP editions.

Reads HTML files downloaded from Access to Insight's SLTP collection
(Sutta Pitaka) and agamarama.com (Vinaya, Abhidhamma) and outputs
cleaned JSON files matching the GRETIL parsed format.

Covers:
- Vinaya Pitaka: 5 volumes (Suttavibhanga I/II, Mahavagga, Cullavagga, Parivara)
- Sutta Pitaka: DN (3 vols), MN (3 vols), SN (5 vols), AN (5 vols)
- Khuddaka Nikaya: 23 texts (single and multi-volume)
- Abhidhamma Pitaka: 9 texts (Dhs, Vibh, Dhatuk, Kv I/II, Yam I/II, Patth I/II)
"""

import re
import json
import sys
import html as html_module
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
BJT_DIR = DATA_DIR / "bjt-raw"
OUTPUT_DIR = DATA_DIR / "bjt-parsed"

# Manuscript abbreviation keywords found in BJT footnotes.
# These identify variant readings from different manuscript traditions.
MS_KEYWORDS = [
    # Myanmar/Burmese manuscripts
    'machasaṃ', 'machasa', 'ma cha sa', 'ma cha saṃ', 'machasan',
    # Sinhalese manuscripts
    'sīmu', 'si mu', 'sī mu', 'sitri', 'sitira', 'sītira',
    'sī.', ', sī ', ', si.', ', si ',
    # Thai manuscripts
    ', the.', ', the ', 'syā',
    # Editions
    '[pts]', '[p t s', '[pts.', '[i.]', '[i]', '[ii.]', '[ii]',
    # General terms
    'katthaci', 'katthavi', 'kesuci', 'kesuvi', 'kesūci',
    'bahusu', 'bahūsu',
    'sabbattha',
    'bausasa', 'bau.', 'lau.',
    # Manuscript/textual notes
    'potthakesu', 'potthake',
    'aṭṭhakathā',
    'na dissati', 'na dissanti',
]

# KN single-file texts: bjt_prefix -> (output_name, display_title)
KN_SINGLE = {
    'Khp': ('khuddakapatha', 'Khuddakapāṭha'),
    'Dhp': ('dhammapada', 'Dhammapada'),
    'Ud':  ('udana', 'Udāna'),
    'It':  ('itivuttaka', 'Itivuttaka'),
    'Sn':  ('suttanipata', 'Suttanipāta'),
    'Vv':  ('vimanavatthu', 'Vimānavatthu'),
    'Pv':  ('petavatthu', 'Petavatthu'),
    'Th':  ('theragatha', 'Theragāthā'),
    'Thi': ('therigatha', 'Therīgāthā'),
    'Bv':  ('buddhavamsa', 'Buddhavaṃsa'),
    'Cp':  ('cariyapitaka', 'Cariyāpiṭaka'),
}


# ==================== Text Cleaning Pipeline ====================

def extract_content_chunk(html_content: str) -> str:
    """Extract text between COPYRIGHTED_TEXT_CHUNK markers."""
    start_marker = 'COPYRIGHTED_TEXT_CHUNK'
    end_marker = 'END OF COPYRIGHTED TEXT CHUNK'

    start_idx = html_content.find(start_marker)
    if start_idx == -1:
        return html_content  # fallback: use entire content

    # Move past the closing > of the start tag
    start_idx = html_content.find('>', start_idx)
    if start_idx == -1:
        return html_content
    start_idx += 1

    end_idx = html_content.find(end_marker)
    if end_idx == -1:
        end_idx = len(html_content)
    else:
        # Back up to the <!-- before the end marker
        end_idx = html_content.rfind('<', 0, end_idx)

    return html_content[start_idx:end_idx]


def strip_html(text: str) -> str:
    """Decode HTML entities and strip tags, converting <br> to newlines."""
    text = html_module.unescape(text)
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    return text


def remove_formatting_codes(text: str) -> str:
    """Remove BJT-specific formatting codes like [\\q NNN/], [\\x NNN/], etc."""
    text = re.sub(r'\[\\[a-z]\s+[^\]]*?\]', '', text)
    return text


def remove_page_markers(text: str) -> str:
    """Remove all [PTS ...] and [BJT ...] bracketed markers."""
    # Catch-all for PTS/BJT markers (page, volume, edition refs, etc.)
    text = re.sub(r'\[(?:PTS|BJT)\s*[^\]]*\]', '', text)
    return text


def is_footnote_line(line: str) -> bool:
    """Determine if a line is a footnote rather than sutta text.

    Footnotes start with N. and contain manuscript abbreviation keywords.
    Dash separator lines are also classified as footnotes.
    Sanskrit parallel verses (in Dhammapada) are detected by ś/ṣ characters.
    """
    stripped = line.strip()
    if not stripped:
        return False

    # Dash separator lines (e.g., "- - - - - - - - -" or "----------")
    dashes = stripped.replace(' ', '').replace('\t', '')
    if dashes and all(c == '-' for c in dashes) and len(dashes) >= 5:
        return True

    # Asterisk lines (editorial notes, separators)
    if stripped == '* * *':
        return True
    if stripped.startswith('*(') or stripped.startswith('*.'):
        return True

    # Sanskrit parallel verses (Dhammapada): contain ś or ṣ
    if 'ś' in stripped or 'ṣ' in stripped:
        return True
    # Sanskrit source references
    if 'ūlasarvāstivādi' in stripped.lower():
        return True

    # Lines starting with N. or N- (footnote pattern, with or without space)
    if not re.match(r'^\d+[\.\-]', stripped):
        return False

    lower = stripped.lower()

    # Check for manuscript abbreviation keywords
    if any(kw in lower for kw in MS_KEYWORDS):
        return True

    # Multi-footnote lines: "1.reading. 2.reading" (with or without spaces)
    if re.search(r'\d+[\.\-]\s?[A-ZĀ-Ž].*\d+[\.\-]\s?[A-ZĀ-Ž]', stripped):
        if len(stripped) < 300:
            return True

    return False


def remove_inline_footnote_refs(text: str) -> str:
    """Remove trailing footnote reference digits from Pali words.

    E.g., 'anubaddhā1' -> 'anubaddhā', 'ubbilāvino2' -> 'ubbilāvino'
    Does NOT affect section numbers like '1. Evaṃ me sutaṃ'.
    """
    # Match a Pali letter followed by digits at a word boundary
    text = re.sub(
        r'([a-zāīūṭḍṇṅñṃḷ])\d+(?=[\s\.,;:\?\!\-\n\'\"\)]|$)',
        r'\1',
        text,
        flags=re.IGNORECASE,
    )
    return text


def remove_inline_footnotes(text: str, keep=None) -> str:
    """Remove footnote fragments embedded within text lines.

    Catches patterns like:
    - "Suttaṃ, machasaṃ." (variant title note)
    - "1.Anācārī, machasaṃ. 2.Ṭheto,syā." (numbered inline footnotes)
    """
    # MS abbreviation alternation for regex
    ms_alt = (
        r'machasaṃ|machasa|ma cha saṃ|ma cha sa|'
        r'sīmu|si mu|sī mu|sitri|sitira|sītira|'
        r'katthaci|kesuci|kesuvi|bahūsu|bahusu|sabbattha|'
        r'syā|bausasa|bau\.|aṭṭhakathā'
    )

    def drop(m):
        if keep:
            keep(m.group(0), m.start())
        return ''

    # Remove numbered inline footnote clusters: "N.word,ms. N.word,ms."
    text = re.sub(
        r'\d+\.[\w\u0080-\u024F\u1E00-\u1EFF]+\s*[,\.]\s*'
        r'(?:' + ms_alt + r')\s*\.?\s*',
        drop, text, flags=re.IGNORECASE,
    )
    # Remove standalone ", ms_abbreviation." after words
    text = re.sub(
        r',\s*(?:' + ms_alt + r')\s*\.',
        '.', text, flags=re.IGNORECASE,
    )
    return text


def remove_variant_apparatus(text: str) -> str:
    """Remove multi-edition variant reading entries (found in AN_I).

    AN_I contains inline variant entries like:
      N [BJTS] = word [ChS]= word [PTS] = word [Thai] = word [Kambodian] =
    These are interspersed with actual sutta text and need to be
    removed while preserving the sutta text around them.
    """
    if '[BJTS]' not in text:
        return text

    # Remove variant entry lines: "N [BJTS] = word [ChS]= word ..."
    # These start with a number and contain edition markers
    text = re.sub(
        r'\d+\s*\[BJTS\]\s*=\s*[^\n]*',
        '', text,
    )
    # Remove any remaining edition markers
    text = re.sub(r'\[BJTS\]', '', text)
    text = re.sub(r'\[ChS\]\s*=?\s*\w*', '', text)
    text = re.sub(r'\[Thai\]\s*=?\s*\w*', '', text)
    text = re.sub(r'\[Kambodian\]\s*=?\s*\w*', '', text)
    text = re.sub(r'\[MS\]\s*\.?\s*\w*', '', text)
    # Remove + and - markers used for additions/deletions
    text = re.sub(r'\s*\+\s*', ' ', text)
    return text


# ==================== Edition footnotes ====================
#
# The SLTP/BJT e-text prints the edition's own footnotes (mostly variant
# readings with sigla: machasaṃ = Chaṭṭha Saṅgāyana, syā = Thai, sīmu =
# Sinhalese MSS, [pts] ...) as lines at the foot of each BJT page, and
# refers to them with digits glued to a word ("anubaddhā1") or, rarely,
# standing alone. Until 2026-11 the footnote lines were deleted and the
# inline fragments dropped. They are now kept in a 'notes' list beside
# 'text' (BJT page, note number, note text, offset of the reference in
# 'text', and the word it follows) so they can later feed the apparatus as
# the edition's own variant notes.
#
# Implementation: BJT page markers and footnote references are replaced by
# single private-use characters while cleaning (so that every other cleaning
# step behaves exactly as before), and resolved at the end.

PAGE_BASE = 0x100000    # chr(PAGE_BASE + n) marks the start of BJT page n
REF_BASE = 0xF0000      # chr(REF_BASE + i) marks footnote reference no. i
PAGE_CHAR = re.compile('[\U00100000-\U0010FFFD]')
REF_CHAR = re.compile('[\U000F0000-\U000FFFFD]')
SEPARATOR_LINE = re.compile(r'^\s*(?:-\s*){5,}$')


def _page_index(text: str):
    """Return a function pos -> BJT page in force at pos."""
    import bisect
    marks = [(m.start(), ord(m.group(0)) - PAGE_BASE)
             for m in PAGE_CHAR.finditer(text)]
    starts = [p for p, _ in marks]

    def page_at(pos: int) -> int:
        i = bisect.bisect_right(starts, pos) - 1
        return marks[i][1] if i >= 0 else 0
    return page_at


def split_note_block(block: str) -> list:
    """'1. Hirībalaṃ machasaṃ, syā 2. Viriyabalaṃ machasaṃ' ->
    [(1, 'Hirībalaṃ machasaṃ, syā'), (2, 'Viriyabalaṃ machasaṃ')].

    Note numbers run 1, 2, 3 ... within a page; a number that does not
    continue the sequence is part of the note text. A block that does not
    start with a number is returned as (None, block)."""
    starts, last = [], None
    for m in re.finditer(r'(?:^|(?<=[\s\.,;]))(\d+)\s*[\.\-]?\s*(?=\S)', block):
        n = int(m.group(1))
        if last is None or n == last + 1:
            starts.append((m.start(1), m.end(), n))
            last = n
    out = []
    lead = block[:starts[0][0]].strip() if starts else block.strip()
    if lead:
        out.append((None, lead))
    for k, (s0, e0, n) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(block)
        out.append((n, block[e0:end].strip()))
    return out


def clean_bjt_text_with_notes(html_content: str) -> tuple:
    """Master cleaning function: HTML -> (clean Pāli text, notes)."""
    # Step 1: Extract content chunk
    text = extract_content_chunk(html_content)

    # Step 2-3: Decode entities and strip HTML
    text = strip_html(text)

    # Step 4: Remove variant apparatus (AN_I has a huge one)
    text = remove_variant_apparatus(text)

    # Step 5: Remove formatting codes
    text = remove_formatting_codes(text)

    # Step 6: Remove page/volume markers (BJT page markers become sentinels)
    text = re.sub(
        r'\[BJT\s*Page[^\]\d]*(\d+)[^\]]*\]',
        lambda m: chr(PAGE_BASE + int(m.group(1))), text)
    text = remove_page_markers(text)

    # Step 7: Remove footnote lines, keeping them as notes
    raw_notes = []   # (page, line)
    page = 0
    kept = []
    after_sep = False
    for line in text.split('\n'):
        for m in PAGE_CHAR.finditer(line):
            page = ord(m.group(0)) - PAGE_BASE
            after_sep = False
        bare = PAGE_CHAR.sub('', line)
        if is_footnote_line(bare) or is_numbered_note_line(bare) \
                or (after_sep and looks_like_note(bare)):
            if SEPARATOR_LINE.match(bare):
                after_sep = True
            elif bare.strip():
                raw_notes.append((page, bare.strip()))
            # keep the page sentinel(s) of a removed line
            if PAGE_CHAR.search(line):
                kept.append(''.join(PAGE_CHAR.findall(line)))
            continue
        kept.append(line)
    text = '\n'.join(kept)

    # Step 8: Remove inline footnote fragments within text (kept as notes)
    page_at = _page_index(text)

    def keep_fragment(frag, pos):
        raw_notes.append((page_at(pos), frag.strip()))
    text = remove_inline_footnotes(text, keep_fragment)

    # Step 9: Inline footnote reference numbers -> reference sentinels
    refs = []   # (page, number)
    page_at = _page_index(text)

    def ref_repl(m):
        refs.append((page_at(m.start()), int(m.group(2))))
        return m.group(1) + chr(REF_BASE + len(refs) - 1)
    text = re.sub(
        r'([a-zāīūṭḍṇṅñṃḷ])(\d+)(?=[\s\.,;:\?\!\-\n\'\"\)]|$)',
        ref_repl, text, flags=re.IGNORECASE)
    text = PAGE_CHAR.sub('', text)

    # Step 10: Normalize whitespace
    text = text.replace('\u00a0', ' ')  # &nbsp; -> space
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'^\s+$', '', text, flags=re.MULTILINE)
    text = text.strip()

    # Resolve reference sentinels into offsets in the final text
    ref_at = {}
    out = []
    pos = 0
    k = 0
    for m in REF_CHAR.finditer(text):
        out.append(text[k:m.start()])
        pos += m.start() - k
        k = m.end()
        page_, num = refs[ord(m.group(0)) - REF_BASE]
        prev = ''.join(out)[-60:]
        words = re.findall(r'[^\s\.,;:]+', prev)
        ref_at.setdefault((page_, num), (pos, words[-1] if words else ''))
    out.append(text[k:])
    text = ''.join(out)

    notes = []
    for page_, line in raw_notes:
        for num, note in split_note_block(line):
            if num is None and notes and notes[-1]['page'] == page_:
                notes[-1]['text'] += ' ' + note
                continue
            off, anchor = ref_at.get((page_, num), (None, None))
            notes.append({'page': page_, 'num': num, 'text': note,
                          'offset': off, 'anchor': anchor})
    return text, notes


def looks_like_note(line: str) -> bool:
    """A line after a dash separator that is a note, not running text.

    Separators also divide running text (Yamaka, Kathāvatthu, SN, AN), and
    numbered running text ("1. Evammesutaṃ ...", "6. Puggalavaggo") can
    follow one, so a line after a separator is a note only if it is an
    editorial remark ('*', "[Ed.]", "[Note]" ...) or names a witness."""
    stripped = line.strip()
    if not stripped:
        return False
    if re.match(r'^(?:\*|\[(?:Ed|Note|Reading|From|Nld))', stripped):
        return True
    lower = stripped.lower()
    return any(kw in lower for kw in MS_KEYWORDS)


def is_numbered_note_line(line: str) -> bool:
    """Footnote lines that is_footnote_line() misses: numbered without a
    period ("1 Hirīmā  machasaṃ 2 vīriyabalaṃ  machasaṃ") or with the
    number glued to the reading ("2tikandakīvane  sīmu")."""
    stripped = line.strip()
    if not re.match(r'^\d+\s*\S', stripped) or re.match(r'^\d+\.\s', stripped):
        return False
    lower = stripped.lower()
    return any(kw in lower for kw in MS_KEYWORDS) and len(stripped) < 300


def clean_bjt_text(html_content: str) -> str:
    """Master cleaning function: HTML -> clean Pali text (notes dropped)."""
    return clean_bjt_text_with_notes(html_content)[0]


# ==================== File Parsing ====================

def parse_file(filepath: Path, collection: str, name: str) -> dict | None:
    """Parse a single BJT HTML file and return cleaned data."""
    if not filepath.exists():
        return None

    html_content = filepath.read_text(encoding='utf-8', errors='ignore')
    text, notes = clean_bjt_text_with_notes(html_content)

    return {
        'collection': collection,
        'name': name,
        'source_file': filepath.name,
        'text': text,
        'word_count': len(re.findall(r'[a-zāīūṭḍṇṅñṃḷ]+', text, re.IGNORECASE)),
        # The edition's own footnotes, kept out of 'text' ('offset' indexes
        # into 'text'; 'page' is the BJT page).
        'notes': notes,
    }


# ==================== Nikaya Parsers ====================

ROMAN_NUMERALS = [
    ('I', 1), ('II', 2), ('III', 3), ('IV', 4), ('V', 5), ('VI', 6),
]


def parse_volumes(code: str, label: str, num_volumes: int) -> dict:
    """Parse a multi-volume nikaya (DN, MN, SN, or AN)."""
    print(f"\n{code.upper()} ({label}):")
    output_dir = OUTPUT_DIR / code
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total_words = 0

    for roman, vol_num in ROMAN_NUMERALS[:num_volumes]:
        filepath = BJT_DIR / f"{code.upper()}_{roman}_utf8.html"
        data = parse_file(filepath, code, f'vol{vol_num}')
        if data:
            data['volume'] = vol_num
            output_file = output_dir / f"{code}_vol{vol_num}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  Vol {vol_num}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']
        else:
            print(f"  Vol {vol_num}: FILE NOT FOUND")

    summary = {
        'nikaya': code.upper(),
        'source': 'BJT',
        'volumes': len(results),
        'total_words': total_words,
    }
    with open(output_dir / "_summary.json", 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"  Total: {total_words:,} words")
    return summary


def parse_kn() -> dict:
    """Parse Khuddaka Nikaya texts."""
    print("\n" + "=" * 60)
    print("KHUDDAKA NIKAYA")
    print("=" * 60)

    output_dir = OUTPUT_DIR / "kn"
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total_words = 0

    # Single-file texts
    for prefix, (output_name, title) in KN_SINGLE.items():
        filepath = BJT_DIR / f"{prefix}_utf8.html"
        data = parse_file(filepath, 'kn', output_name)
        if data:
            data['title'] = title
            output_file = output_dir / f"{output_name}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']
        else:
            print(f"  {title}: FILE NOT FOUND")

    # Jataka (6 volumes)
    for roman, vol_num in ROMAN_NUMERALS[:6]:
        filepath = BJT_DIR / f"J_{roman}_utf8.html"
        title = f'Jātaka Vol {vol_num}'
        data = parse_file(filepath, 'kn', f'jataka{vol_num}')
        if data:
            data['title'] = title
            output_file = output_dir / f"jataka{vol_num}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']

    # Niddesa: Nidd_I -> mahaniddesa, Nidd_II -> cullaniddesa
    for roman, name, title in [('I', 'mahaniddesa', 'Mahāniddesa'),
                                ('II', 'cullaniddesa', 'Cūḷaniddesa')]:
        filepath = BJT_DIR / f"Nidd_{roman}_utf8.html"
        data = parse_file(filepath, 'kn', name)
        if data:
            data['title'] = title
            output_file = output_dir / f"{name}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']

    # Patisambhidamagga (2 volumes)
    for roman, vol_num in [('I', 1), ('II', 2)]:
        filepath = BJT_DIR / f"Patis_{roman}_utf8.html"
        title = f'Paṭisambhidāmagga Vol {vol_num}'
        data = parse_file(filepath, 'kn', f'patisambhidamagga{vol_num}')
        if data:
            data['title'] = title
            output_file = output_dir / f"patisambhidamagga{vol_num}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']

    # Apadana (2 volumes)
    for roman, vol_num in [('I', 1), ('II', 2)]:
        filepath = BJT_DIR / f"Ap_{roman}_utf8.html"
        title = f'Apadāna Vol {vol_num}'
        data = parse_file(filepath, 'kn', f'apadana{vol_num}')
        if data:
            data['title'] = title
            output_file = output_dir / f"apadana{vol_num}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']

    summary = {
        'nikaya': 'Khuddaka',
        'source': 'BJT',
        'texts': len(results),
        'total_words': total_words,
    }
    with open(output_dir / "_summary.json", 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"  TOTAL: {total_words:,} words")
    return summary


# ==================== Vinaya Parser ====================

# BJT Vinaya volumes -> GRETIL text names.
# The SLTP files are numbered by PTS Vinaya volume (their first marker is
# "[PTS Vol V - n]"): PTS Vin I = Mahāvagga, II = Cullavagga,
# III = Suttavibhaṅga I (Pārājika), IV = Suttavibhaṅga II (Pācittiya),
# V = Parivāra. Until 2026-11 they were mapped as if numbered by book order
# (I = Pārājika ...), so every BJT Vinaya file held the wrong book. Each
# entry also gives the book title printed at the head of the file, which
# parse_vinaya() checks.
VINAYA_VOLUMES = [
    ('I', 'mahavagga', 'Mahāvagga', 'mahāvaggapāḷi'),
    ('II', 'cullavagga', 'Cūḷavagga', 'cullavaggapāḷi'),
    ('III', 'suttavibhanga1', 'Suttavibhaṅga I (Pārājika)', 'pārājikapāḷi'),
    ('IV', 'suttavibhanga2', 'Suttavibhaṅga II (Pācittiya)', 'pācittiyapāḷi'),
    ('V', 'parivara', 'Parivāra', 'parivārapāḷi'),
]


def check_book_title(text: str, expected: str, filename: str) -> None:
    """Raise if the opening of a BJT file does not name the expected book."""
    head = text[:600].lower()
    if expected not in head:
        raise ValueError(
            f"{filename}: expected book title '{expected}' near the start, "
            f"found: {text[:200]!r}")


def parse_vinaya() -> dict:
    """Parse Vinaya Pitaka BJT files."""
    print("\n" + "=" * 60)
    print("VINAYA PITAKA")
    print("=" * 60)

    output_dir = OUTPUT_DIR / "vinaya"
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total_words = 0

    for roman, name, title, head in VINAYA_VOLUMES:
        filepath = BJT_DIR / f"vinaya/Vin_{roman}_utf8.html"
        data = parse_file(filepath, 'vinaya', name)
        if data:
            check_book_title(data['text'], head, filepath.name)
            data['title'] = title
            output_file = output_dir / f"{name}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']
        else:
            print(f"  {title}: FILE NOT FOUND")

    summary = {
        'pitaka': 'Vinaya',
        'source': 'BJT',
        'texts': len(results),
        'total_words': total_words,
    }
    with open(output_dir / "_summary.json", 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"  TOTAL: {total_words:,} words")
    return summary


# ==================== Abhidhamma Parser ====================

# BJT Abhidhamma files -> GRETIL text names
ABHIDHAMMA_FILES = [
    ('Dhs', 'dhammasangani', 'Dhammasaṅgaṇī'),
    ('Vibh', 'vibhanga', 'Vibhaṅga'),
    ('Dhatuk', 'dhatukatha', 'Dhātukathā'),
    ('Kv_I', 'kathavatthu1', 'Kathāvatthu I'),
    ('Kv_II', 'kathavatthu2', 'Kathāvatthu II'),
    ('Yam_I', 'yamaka1', 'Yamaka I'),
    ('Yam_II', 'yamaka2', 'Yamaka II'),
    ('Patth_I', 'patthana1', 'Paṭṭhāna I'),
    ('Patth_II', 'patthana2', 'Paṭṭhāna II'),
]


def parse_abhidhamma() -> dict:
    """Parse Abhidhamma Pitaka BJT files."""
    print("\n" + "=" * 60)
    print("ABHIDHAMMA PITAKA")
    print("=" * 60)

    output_dir = OUTPUT_DIR / "abhidhamma"
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total_words = 0

    for bjt_name, output_name, title in ABHIDHAMMA_FILES:
        filepath = BJT_DIR / f"abhidhamma/{bjt_name}_utf8.html"
        data = parse_file(filepath, 'abhidhamma', output_name)
        if data:
            data['title'] = title
            output_file = output_dir / f"{output_name}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {title}: {data['word_count']:,} words")
            results.append(data)
            total_words += data['word_count']
        else:
            print(f"  {title}: FILE NOT FOUND")

    summary = {
        'pitaka': 'Abhidhamma',
        'source': 'BJT',
        'texts': len(results),
        'total_words': total_words,
    }
    with open(output_dir / "_summary.json", 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"  TOTAL: {total_words:,} words")
    return summary


# ==================== Main ====================

def main():
    print("=" * 60)
    print("PARSING BJT (BUDDHA JAYANTI TIPITAKA)")
    print("=" * 60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    results = {}

    # Determine which piṭakas to parse
    targets = set(sys.argv[1:]) if len(sys.argv) > 1 else {'vinaya', 'sutta', 'abhidhamma'}

    # Vinaya Pitaka
    if 'vinaya' in targets:
        results['vinaya'] = parse_vinaya()

    # Sutta Pitaka
    if 'sutta' in targets:
        print("\n" + "=" * 60)
        print("SUTTA PITAKA")
        print("=" * 60)

        results['dn'] = parse_volumes('dn', 'Dīgha Nikāya', 3)
        results['mn'] = parse_volumes('mn', 'Majjhima Nikāya', 3)
        results['sn'] = parse_volumes('sn', 'Saṃyutta Nikāya', 5)
        results['an'] = parse_volumes('an', 'Aṅguttara Nikāya', 5)
        results['kn'] = parse_kn()

    # Abhidhamma Pitaka
    if 'abhidhamma' in targets:
        results['abhidhamma'] = parse_abhidhamma()

    # Calculate totals
    total_words = sum(r.get('total_words', 0) for r in results.values())

    print("\n" + "=" * 60)
    print("BJT PARSING SUMMARY")
    print("=" * 60)
    for key, r in results.items():
        label = key.upper()
        print(f"  {label:15s}: {r.get('total_words', 0):>10,} words")
    print(f"{'─' * 35}")
    print(f"  TOTAL: {total_words:>8,} words")

    return results


if __name__ == "__main__":
    main()
