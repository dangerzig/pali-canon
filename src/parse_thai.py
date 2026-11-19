#!/usr/bin/env python3
"""
Parse the Thai Royal Edition (Syām Raṭṭha) from E-Tipitaka SQLite database.

Extracts Pāli text in Thai script, transliterates to Roman script,
and saves as JSON files matching our standard parsed format.

Source: E-Tipitaka pali.sqlite (45-volume Syām Raṭṭha edition)
"""

import json
import re
import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
THAI_DB = DATA_DIR / "thai-raw" / "pali.sqlite"
OUTPUT_DIR = DATA_DIR / "thai-parsed"

# ============================================================
# Thai → Roman Pāli Transliteration
# ============================================================

# Consonants: each Thai character maps to one Roman consonant/cluster
THAI_CONSONANTS = {
    '\u0E01': 'k',    # ก
    '\u0E02': 'kh',   # ข
    '\u0E04': 'g',    # ค
    '\u0E06': 'gh',   # ฆ
    '\u0E07': 'ṅ',    # ง
    '\u0E08': 'c',    # จ
    '\u0E09': 'ch',   # ฉ
    '\u0E0A': 'j',    # ช
    '\u0E0C': 'jh',   # ฌ
    '\u0E0D': 'ñ',    # ญ
    '\u0E0F': 'ṭ',    # ฏ
    '\u0E10': 'ṭh',   # ฐ
    '\u0E11': 'ḍ',    # ฑ
    '\u0E12': 'ḍh',   # ฒ
    '\u0E13': 'ṇ',    # ณ
    '\u0E15': 't',    # ต
    '\u0E16': 'th',   # ถ
    '\u0E17': 'd',    # ท
    '\u0E18': 'dh',   # ธ
    '\u0E19': 'n',    # น
    '\u0E1B': 'p',    # ป
    '\u0E1C': 'ph',   # ผ
    '\u0E1E': 'b',    # พ
    '\u0E20': 'bh',   # ภ
    '\u0E21': 'm',    # ม
    '\u0E22': 'y',    # ย
    '\u0E23': 'r',    # ร
    '\u0E25': 'l',    # ล
    '\u0E2C': 'ḷ',    # ฬ
    '\u0E27': 'v',    # ว
    '\u0E2A': 's',    # ส
    '\u0E2B': 'h',    # ห
}

VOWEL_CARRIER = '\u0E2D'  # อ — used at word-initial for vowels

# Dependent vowel signs (combining, appear after consonant in Unicode stream)
VOWEL_SIGNS_AFTER = {
    '\u0E32': 'ā',    # า
    '\u0E34': 'i',    # ิ
    '\u0E35': 'ī',    # ี
    '\u0E38': 'u',    # ุ
    '\u0E39': 'ū',    # ู
}

# Vowel signs that appear BEFORE the consonant in Thai script
VOWEL_SIGNS_BEFORE = {
    '\u0E40': 'e',    # เ
    '\u0E42': 'o',    # โ
}

PHINTHU = '\u0E3A'    # ◌ฺ — virama, suppresses inherent 'a'
NIKKHAHIT = '\u0E4D'  # ◌ํ — niggahīta/anusvāra → ṃ

# Combined iṃ ligature
SARA_UE = '\u0E36'    # ึ — represents iṃ in Pāli context

# Tone marks (not used in Pāli, strip if found)
TONE_MARKS = {'\u0E48', '\u0E49', '\u0E4A', '\u0E4B'}

# Thanthakhat (silent marker, strip)
THANTHAKHAT = '\u0E4C'  # ์

# Thai digits
THAI_DIGITS = {
    '๐': '0', '๑': '1', '๒': '2', '๓': '3', '๔': '4',
    '๕': '5', '๖': '6', '๗': '7', '๘': '8', '๙': '9',
}

# PUA normalization (font-specific glyphs)
PUA_MAP = {
    '\uF70F': '\u0E0D',  # → ญ
    '\uF700': '\u0E10',  # → ฐ
}

# All characters we recognize
ALL_CONSONANTS = set(THAI_CONSONANTS.keys()) | {VOWEL_CARRIER}
ALL_VOWEL_SIGNS = set(VOWEL_SIGNS_AFTER.keys()) | set(VOWEL_SIGNS_BEFORE.keys())


def normalize_thai(text):
    """Pre-process Thai text before transliteration."""
    # Replace PUA characters
    for pua, standard in PUA_MAP.items():
        text = text.replace(pua, standard)
    # Normalize ฎ → ฏ (common typo)
    text = text.replace('\u0E0E', '\u0E0F')
    # Decompose sara ue (ึ) → sara i + nikkhahit (ิ + ํ)
    text = text.replace(SARA_UE, '\u0E34\u0E4D')
    # Strip tone marks
    for tm in TONE_MARKS:
        text = text.replace(tm, '')
    # Strip thanthakhat
    text = text.replace(THANTHAKHAT, '')
    return text


def transliterate_thai_to_roman(text):
    """Transliterate Thai-script Pāli to Roman script with diacritics."""
    text = normalize_thai(text)
    result = []
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]

        # Pre-positioned vowel (เ, โ): written before the whole syllable onset
        # in Thai script, but pronounced (and romanized) after it. When the
        # onset is a consonant cluster, the cluster is written C1 + phinthu
        # + C2 (+ phinthu + C3 ...), and the vowel follows the LAST consonant:
        #   เทฺว = d-v-e -> "dve" (not "deva"), ตุเมฺห = tu-m-h-e -> "tumhe".
        if ch in VOWEL_SIGNS_BEFORE:
            vowel = VOWEL_SIGNS_BEFORE[ch]
            i += 1
            # Next should be a consonant (or vowel carrier)
            if i < n and (text[i] in ALL_CONSONANTS):
                cons_char = text[i]
                if cons_char == VOWEL_CARRIER:
                    # เอ = e, โอ = o (just the vowel)
                    result.append(vowel)
                    i += 1
                else:
                    onset = THAI_CONSONANTS[cons_char]
                    i += 1
                    # Consume the rest of the cluster: each phinthu means the
                    # preceding consonant has no vowel and another follows.
                    while (i + 1 < n and text[i] == PHINTHU
                           and text[i + 1] in THAI_CONSONANTS):
                        onset += THAI_CONSONANTS[text[i + 1]]
                        i += 2
                    if i < n and text[i] == PHINTHU:
                        # Stray final phinthu (no following consonant):
                        # drop it; the vowel still follows the onset.
                        i += 1
                    result.append(onset + vowel)
                    # Niggahīta after a pre-posed vowel (rare: e.g. "teṃ")
                    if i < n and text[i] == NIKKHAHIT:
                        result.append('ṃ')
                        i += 1
            else:
                result.append(vowel)
            continue

        # Vowel carrier (อ)
        if ch == VOWEL_CARRIER:
            i += 1
            # Check what follows
            if i < n and text[i] in VOWEL_SIGNS_AFTER:
                result.append(VOWEL_SIGNS_AFTER[text[i]])
                i += 1
                # Check for nikkhahit after vowel
                if i < n and text[i] == NIKKHAHIT:
                    result.append('ṃ')
                    i += 1
            elif i < n and text[i] == NIKKHAHIT:
                result.append('aṃ')
                i += 1
            else:
                result.append('a')
            continue

        # Regular consonant
        if ch in THAI_CONSONANTS:
            cons = THAI_CONSONANTS[ch]
            i += 1

            # Check what follows the consonant
            if i < n and text[i] == PHINTHU:
                # Virama: consonant has no inherent vowel
                result.append(cons)
                i += 1
            elif i < n and text[i] in VOWEL_SIGNS_AFTER:
                vowel = VOWEL_SIGNS_AFTER[text[i]]
                result.append(cons + vowel)
                i += 1
                # Check for nikkhahit after vowel sign
                if i < n and text[i] == NIKKHAHIT:
                    result.append('ṃ')
                    i += 1
            elif i < n and text[i] == NIKKHAHIT:
                # Consonant + nikkhahit: inherent 'a' + ṃ
                result.append(cons + 'aṃ')
                i += 1
            else:
                # Consonant with inherent 'a'
                result.append(cons + 'a')
            continue

        # Thai digits
        if ch in THAI_DIGITS:
            result.append(THAI_DIGITS[ch])
            i += 1
            continue

        # Thai punctuation
        if ch == '\u0E2F':  # ฯ paiyannoi
            result.append('.')
            i += 1
            continue
        if ch == '\u0E5A':  # ๚ angkhankhu
            result.append('.')
            i += 1
            continue
        if ch == '\u0E5B':  # ๛ khomut
            i += 1
            continue

        # Pass through spaces, newlines, ASCII, punctuation as-is
        result.append(ch)
        i += 1

    return ''.join(result)


def tokenize_pali(text):
    """Count Pāli words in romanized text."""
    return re.findall(r'[a-zāīūṭḍṇṅñṃḷ]+', text.lower())


# ============================================================
# Volume → Text Mapping (45-volume Royal Thai scheme)
#
# The Royal Thai (Syām Raṭṭha) edition uses a 45-volume layout
# that differs from both the PTS and CST/VRI numbering:
#   Vols  1-8:  Vinaya (8 volumes)
#   Vols  9-11: DN (3 volumes)
#   Vols 12-14: MN (3 volumes)
#   Vols 15-19: SN (5 volumes)
#   Vols 20-24: AN (5 volumes, some nipātas combined)
#   Vols 25-33: KN (9 volumes, some texts combined)
#   Vols 34-45: Abhidhamma (12 volumes)
# ============================================================

# Vinaya: volumes 1-8
# The Thai edition divides the Suttavibhaṅga as Mahāvibhaṅga (vols 1-2) and
# Bhikkhunīvibhaṅga (vol 3); PTS divides it at the start of the Pācittiya
# (Vin III = Pārājika to Nissaggiya, Vin IV = Pācittiya to the end of the
# Bhikkhunīvibhaṅga). split_thai.split_vinaya() cuts the two Thai books into
# suttavibhanga1.json / suttavibhanga2.json in the PTS division.
VINAYA_VOLUMES = {
    'mahavibhanga': [1, 2],      # Mahāvibhaṅga pts 1-2
    'bhikkhunivibhanga': [3],    # Bhikkhunīvibhaṅga
    'mahavagga': [4, 5],        # Mahāvagga pts 1-2
    'cullavagga': [6, 7],       # Cūḷavagga pts 1-2
    'parivara': [8],            # Parivāra
}

# DN: volumes 9-11
DN_VOLUMES = {
    'dn_vol1': [9],    # Sīlakkhandhavagga
    'dn_vol2': [10],   # Mahāvagga
    'dn_vol3': [11],   # Pāthikavagga
}

# MN: volumes 12-14
MN_VOLUMES = {
    'mn_vol1': [12],   # Mūlapaṇṇāsa
    'mn_vol2': [13],   # Majjhimapaṇṇāsa
    'mn_vol3': [14],   # Uparipaṇṇāsa
}

# SN: volumes 15-19
SN_VOLUMES = {
    'sn_vol1': [15],   # Sagāthāvagga
    'sn_vol2': [16],   # Nidānavagga
    'sn_vol3': [17],   # Khandhavagga
    'sn_vol4': [18],   # Saḷāyatanavagga
    'sn_vol5': [19],   # Mahāvagga
}

# AN: volumes 20-24 (some nipātas combined into single volumes)
AN_VOLUMES = {
    'an_vol1': [20],   # Eka+Duka+Tikanipāta
    'an_vol2': [21],   # Catukkanipāta
    'an_vol3': [22],   # Pañcaka+Chakkanipāta
    'an_vol4': [23],   # Sattaka+Aṭṭhaka+Navakanipāta
    'an_vol5': [24],   # Dasaka+Ekādasakanipāta
}

# KN: volumes 25-33 (some texts combined)
KN_VOLUMES = {
    'kn_minor': [25],        # Khuddakapāṭha + Dhp + Ud + Iti + Snp
    'kn_verse': [26],        # Vimānavatthu + Pv + Thag + Thig
    'ja': [27, 28],          # Jātaka pts 1-2
    'mnd': [29],             # Mahāniddesa
    'cnd': [30],             # Cūḷaniddesa
    'ps': [31],              # Paṭisambhidāmagga
    'ap': [32, 33],          # Apadāna pts 1-2 (+ Bv + Cp in vol 33)
}

# Abhidhamma: volumes 34-45
ABHIDHAMMA_VOLUMES = {
    'dhammasangani': [34],             # Dhammasaṅgaṇī
    'vibhanga': [35],                  # Vibhaṅga
    'dhatukatha_puggalapannatti': [36], # Dhātukathā + Puggalapaññatti
    'kathavatthu': [37],               # Kathāvatthu
    'yamaka': [38, 39],                # Yamaka pts 1-2
    'patthana': [40, 41, 42, 43, 44, 45],  # Paṭṭhāna pts 1-6
}


# ============================================================
# Edition footnotes
#
# Each page of the e-text ends with the edition's own footnotes, on lines
# starting with '#' (in a few Abhidhamma pages '@'), e.g.
#   #๑ สี. อุชุวิปจฺจนีกวาทา ฯ ๒ อนุพทฺธาติปิ ปาโฐ ฯ
# A note may continue on a following '#' line, and may cover a range of
# references ("๑-๒", "๔-๕"). In the running text each note is referenced by
# a bare Thai numeral (numbering restarts on every page), either standing
# alone ("อนุพนฺธา ๒ โหนฺติ") or glued to a word ("๑มหลฺลเก", "เวทนํ๔").
# Bracketed numerals "[๑]" are paragraph numbers and "(๑)" rule numbers;
# both stay in the text.
#
# Before 2026-11 the note lines were joined into the running text, so the
# notes' variant readings were collated as if they were the Thai text.
# They are now removed from 'text' and kept in a separate 'notes' list.
# ============================================================

NOTE_LINE = re.compile(r'^\s*[#@]')
# Arabic digits occur ~150 times in the e-text where ๘ etc. were keyed as 8.
THAI_NUM = '[๐-๙0-9]+'
# A footnote reference: a Thai numeral (or range) outside brackets/parens.
# Bracketed/parenthesised groups are matched first so they are skipped.
FOOTNOTE_REF = re.compile(
    r'(?P<br>(?P<lead>^[ \t]*|(?<=\n)[ \t]*)?\[(?P<bnum>' + THAI_NUM + r')\])'
    r'|\[[^\]\n]*\]|\([^)\n]*\)'
    r'|(?P<ref>' + THAI_NUM + r'(?:\s*[-,]\s*' + THAI_NUM + r')*-?)(?!\s*\.)',
    re.MULTILINE,
)
# Splits a page's note block into (number, note text) pairs.
NOTE_NUMBER = re.compile(r'(?:^|(?<=\s))(' + THAI_NUM + r'(?:\s*[-,]\s*' + THAI_NUM + r')*)\.?\s')
REF_OPEN, REF_CLOSE = '', ''   # private-use sentinels


def thai_num_to_int_list(num: str) -> list:
    """'๔-๕' -> [4, 5]; '๑' -> [1]; '๗-' -> [7]."""
    if ',' in num:
        return [n for p in num.split(',') for n in thai_num_to_int_list(p)]
    parts = [p for p in re.split(r'\s*-\s*', num.strip()) if p]
    ints = [int(''.join(THAI_DIGITS.get(c, c) for c in p)) for p in parts]
    if len(ints) == 2 and ints[1] >= ints[0]:
        return list(range(ints[0], ints[1] + 1))
    return ints


def split_page(content: str) -> tuple:
    """Split one e-text page into (body, list of (numbers, Thai note text)).

    Also joins words hyphenated across a line break ("ปหูต-\\nธนธญฺญา"):
    in this print edition a line-final hyphen only marks the break.
    """
    body_lines, note_lines = [], []
    for line in content.split('\n'):
        if NOTE_LINE.match(line):
            note_lines.append(line.strip()[1:].strip())
        else:
            body_lines.append(line)
    body = '\n'.join(body_lines)
    body = re.sub(r'(?<=[ก-๏])-[ \t]*\n\s*(?=[ก-๏])', '', body)

    notes = []
    block = ' ' + ' '.join(note_lines) + ' '
    if block.strip():
        # Note numbers run 1, 2, 3 ... on each page; a numeral that does not
        # continue the sequence is part of the note text (e.g. a cross
        # reference "อภิ. ปุ. ๑๒๗" = Abhi. Pu. 127).
        starts = []
        last = None
        for m in NOTE_NUMBER.finditer(block):
            nums = thai_num_to_int_list(m.group(1))
            if not nums:
                continue
            if last is None or nums[0] == last + 1:
                starts.append((m.start(1), m.end(), nums))
                last = nums[-1]
        lead = block[:starts[0][0]].strip() if starts else block.strip()
        if lead:
            notes.append(([], lead))
        for k, (s0, e0, nums) in enumerate(starts):
            end = starts[k + 1][0] if k + 1 < len(starts) else len(block)
            notes.append((nums, block[e0:end].strip()))
    return body, notes


def mark_footnote_refs(body: str, note_nums=()) -> str:
    """Replace footnote reference numerals by sentinel-wrapped Arabic numbers.

    A bracketed numeral "[๑]" is normally a paragraph number, but some
    volumes (e.g. AN vol. 23) also write footnote references in brackets in
    mid-line ("สกฺการกาโม จ [๑]"). A bracketed single numeral counts as a
    reference only if it is not at the start of a line and its number is one
    of this page's note numbers. Parenthesised numerals "(๑)" (Vinaya rule
    numbers) are never references.
    """
    note_nums = set(note_nums)

    def repl(m):
        if m.group('br') is not None:
            n = thai_num_to_int_list(m.group('bnum'))
            if m.group('lead') is None and n and n[0] in note_nums:
                return ' ' + REF_OPEN + str(n[0]) + REF_CLOSE
            return m.group(0)
        if m.group('ref') is None:
            return m.group(0)
        nums = thai_num_to_int_list(m.group('ref'))
        return REF_OPEN + '-'.join(str(n) for n in nums) + REF_CLOSE
    return FOOTNOTE_REF.sub(repl, body)


def extract_text_from_volumes(db_path, volumes):
    """Extract and transliterate text from specified volumes.

    Returns (thai_text, roman_text, notes). 'notes' lists the edition's own
    footnotes: {'volume', 'page', 'num', 'text' (romanized), 'thai',
    'offset' (character offset in roman_text of the reference, or None),
    'anchor' (the word the reference follows)}.
    """
    conn = sqlite3.connect(db_path)
    all_thai = []
    acc = ''      # roman text built so far
    notes = []

    try:
        for vol in volumes:
            vol_str = f'{vol:02d}'
            cursor = conn.execute(
                "SELECT page, content FROM main WHERE volume = ? ORDER BY CAST(page AS INTEGER)",
                (vol_str,)
            )
            rows = cursor.fetchall()
            if not rows:
                print(f"WARNING: No data found for volume {vol_str}")
            for page, content in rows:
                if not content:
                    continue
                body, page_notes = split_page(content)
                body = mark_footnote_refs(
                    body, {n for nums, _ in page_notes for n in nums})
                # Clean formatting artifacts
                body = body.replace('\t', ' ')
                body = re.sub(r'\s+', ' ', body).strip()
                if not body:
                    continue
                all_thai.append(body)
                roman = transliterate_thai_to_roman(body)

                # Resolve reference sentinels into offsets. Body whitespace
                # is already collapsed, so after removing a reference the
                # two neighbouring pieces are joined by exactly one space.
                refs = {}
                out = ''
                for j, piece in enumerate(re.split(
                        '(' + REF_OPEN + r'[0-9\-]+' + REF_CLOSE + ')', roman)):
                    if j % 2 == 0:
                        piece = piece.strip(' ') if out else piece.rstrip(' ')
                        if piece:
                            if out and not out.endswith(' '):
                                out += ' '
                            out += piece
                        continue
                    out = out.rstrip(' ')
                    words = re.findall(r'[^\s\.]+', out[-60:])
                    for n in piece[1:-1].split('-'):
                        if n:
                            refs.setdefault(int(n), (len(out), words[-1] if words else ''))
                roman = out.strip()

                if not acc:
                    base = 0
                elif acc.endswith('-'):
                    # word hyphenated across a page break
                    acc = acc[:-1]
                    base = len(acc)
                else:
                    acc += ' '
                    base = len(acc)
                acc += roman

                for nums, thai_note in page_notes:
                    if not nums and notes:
                        # continuation of the previous page's last note
                        notes[-1]['thai'] += ' ' + thai_note
                        notes[-1]['text'] = transliterate_thai_to_roman(
                            notes[-1]['thai']).strip()
                        continue
                    first = nums[0] if nums else None
                    off, anchor = refs.get(first, (None, None))
                    notes.append({
                        'volume': int(vol),
                        'page': int(page),
                        'num': nums,
                        'text': transliterate_thai_to_roman(thai_note).strip(),
                        'thai': thai_note,
                        'offset': (base + off) if off is not None else None,
                        'anchor': anchor,
                    })
    finally:
        conn.close()

    thai_text = ' '.join(all_thai)
    return thai_text, acc, notes


def process_collection(name, volume_map, db_path, output_dir):
    """Process a collection (vinaya, dn, etc.) and save JSON files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    total_words = 0
    results = {}

    for text_name, volumes in volume_map.items():
        print(f"  {text_name} (vol {volumes})...", end=' ', flush=True)

        thai_text, roman_text, notes = extract_text_from_volumes(db_path, volumes)
        words = tokenize_pali(roman_text)
        word_count = len(words)
        total_words += word_count

        output = {
            'source': 'thai',
            'edition': 'Syām Raṭṭha (Royal Thai Edition)',
            'text_id': text_name,
            'volumes': volumes,
            'text': roman_text,
            'word_count': word_count,
            # The edition's own footnotes (variant readings etc.), kept out
            # of 'text'; 'offset' indexes into 'text'.
            'notes': notes,
        }

        output_file = output_dir / f"{text_name}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output, f, ensure_ascii=False)

        results[text_name] = word_count
        print(f"{word_count:,} words")

    return results, total_words


def main():
    if not THAI_DB.exists():
        print(f"Database not found: {THAI_DB}")
        print("Copy pali.sqlite from E-Tipitaka to data/thai-raw/pali.sqlite")
        return

    print("=" * 60)
    print("Parsing Thai Royal Edition (Syām Raṭṭha)")
    print("=" * 60)
    print()

    grand_total = 0

    # Vinaya
    print("VINAYA PIṬAKA")
    vinaya_dir = OUTPUT_DIR / "vinaya"
    results, total = process_collection("vinaya", VINAYA_VOLUMES, THAI_DB, vinaya_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    # DN
    print("DĪGHA NIKĀYA")
    dn_dir = OUTPUT_DIR / "dn"
    results, total = process_collection("dn", DN_VOLUMES, THAI_DB, dn_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    # MN
    print("MAJJHIMA NIKĀYA")
    mn_dir = OUTPUT_DIR / "mn"
    results, total = process_collection("mn", MN_VOLUMES, THAI_DB, mn_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    # SN
    print("SAṂYUTTA NIKĀYA")
    sn_dir = OUTPUT_DIR / "sn"
    results, total = process_collection("sn", SN_VOLUMES, THAI_DB, sn_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    # AN
    print("AṄGUTTARA NIKĀYA")
    an_dir = OUTPUT_DIR / "an"
    results, total = process_collection("an", AN_VOLUMES, THAI_DB, an_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    # KN
    print("KHUDDAKA NIKĀYA")
    kn_dir = OUTPUT_DIR / "kn"
    results, total = process_collection("kn", KN_VOLUMES, THAI_DB, kn_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    # Abhidhamma
    print("ABHIDHAMMA PIṬAKA")
    abh_dir = OUTPUT_DIR / "abhidhamma"
    results, total = process_collection("abhidhamma", ABHIDHAMMA_VOLUMES, THAI_DB, abh_dir)
    print(f"  Total: {total:,} words\n")
    grand_total += total

    print("=" * 60)
    print(f"GRAND TOTAL: {grand_total:,} words")
    print("=" * 60)


if __name__ == '__main__':
    main()
