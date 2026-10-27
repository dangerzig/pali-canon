#!/usr/bin/env python3
"""
Export a conservative list of words genuinely missing from DPD.

Replaces export_unknown_words_tsv.py for submissions to DPD. Unlike that
script it makes NO guesses: no suggested lemmas, meanings, POS or categories.
A word our lemmatizer could not resolve is classified by what DPD itself says
about it, and only words that DPD does not know at all AND that occur in the
Chaṭṭha Saṅgāyana text (the text DPD is built against) go on the list to send:

  send            no DPD lookup row; attested in CST mūla
  send_negation   as 'send', but a Paṭṭhāna double-negation compound (nano-,
                  nana-, nane-, ...), listed separately: these are a matter for
                  the deconstructor rather than new headwords
  sc_only         no DPD lookup row; not in CST (SuttaCentral-only reading)
  dpd_variant     DPD records the form as a variant reading (known, kept apart)
  dpd_spelling    DPD records the form as a misspelling
  dpd_other       DPD has a row (root form, grammar entry, ...) but no analysis

Outputs (work/dpd-submission-<release>/):
  dpd_missing_words.tsv   the 'send' list, most frequent first
  dpd_missing_negation_compounds.tsv   the 'send_negation' list
  all_unresolved.tsv      every unresolved word with its status (for us)
  summary.json            counts per status and collection
"""

import csv
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from export_unknown_words_tsv import COLLECTIONS, LEMMATIZED_DIR, process_file
from lemmatize_canon import DPD_DB, PALI_TOKEN_PATTERN

DATA_DIR = Path(__file__).parent.parent / "data"
VRI_RAW_DIR = DATA_DIR / "vri-raw"
WORK_DIR = Path(__file__).parent.parent / "work"
NIKAYAS = ('dn', 'mn', 'sn', 'an')
NEGATION_PREFIXES = ('nano', 'nana', 'nane', 'naa', 'nanā', 'naā')

# CST file stem -> book name (from each file's own title line)
CST_BOOKS = {
    'vin01m': 'Pārājika', 'vin02m1': 'Pācittiya', 'vin02m2': 'Mahāvagga',
    'vin02m3': 'Cūḷavagga', 'vin02m4': 'Parivāra',
    's0101m': 'DN i', 's0102m': 'DN ii', 's0103m': 'DN iii',
    's0201m': 'MN i', 's0202m': 'MN ii', 's0203m': 'MN iii',
    's0301m': 'SN i', 's0302m': 'SN ii', 's0303m': 'SN iii', 's0304m': 'SN iv',
    's0305m': 'SN v',
    's0401m': 'AN 1', 's0402m1': 'AN 2', 's0402m2': 'AN 3', 's0402m3': 'AN 4',
    's0403m1': 'AN 5', 's0403m2': 'AN 6', 's0403m3': 'AN 7', 's0404m1': 'AN 8',
    's0404m2': 'AN 9', 's0404m3': 'AN 10', 's0404m4': 'AN 11',
    's0501m': 'Khuddakapāṭha', 's0502m': 'Dhammapada', 's0503m': 'Udāna',
    's0504m': 'Itivuttaka', 's0505m': 'Suttanipāta', 's0506m': 'Vimānavatthu',
    's0507m': 'Petavatthu', 's0508m': 'Theragāthā', 's0509m': 'Therīgāthā',
    's0510m1': 'Apadāna i', 's0510m2': 'Apadāna ii', 's0511m': 'Buddhavaṃsa',
    's0512m': 'Cariyāpiṭaka', 's0513m': 'Jātaka i', 's0514m': 'Jātaka ii',
    's0515m': 'Mahāniddesa', 's0516m': 'Cūḷaniddesa',
    's0517m': 'Paṭisambhidāmagga', 's0519m': 'Nettippakaraṇa',
    'abh01m': 'Dhammasaṅgaṇī', 'abh02m': 'Vibhaṅga', 'abh03m1': 'Dhātukathā',
    'abh03m2': 'Puggalapaññatti', 'abh03m3': 'Kathāvatthu',
    'abh03m4': 'Yamaka i', 'abh03m5': 'Yamaka ii', 'abh03m6': 'Yamaka iii',
    'abh03m7': 'Paṭṭhāna i', 'abh03m8': 'Paṭṭhāna ii', 'abh03m9': 'Paṭṭhāna iii',
    'abh03m10': 'Paṭṭhāna iv', 'abh03m11': 'Paṭṭhāna v',
    'e0101n': 'Visuddhimagga i', 'e0102n': 'Visuddhimagga ii',
}


def cst_word_files() -> dict[str, Counter]:
    """Map each word in the CST mūla texts to a Counter of file stems."""
    words: dict[str, Counter] = defaultdict(Counter)
    for path in sorted(VRI_RAW_DIR.glob("*.mul.txt")):
        stem = path.name.removesuffix(".mul.txt")
        text = path.read_text(encoding="utf-8").lower().replace("ṁ", "ṃ")
        for tok in PALI_TOKEN_PATTERN.split(text):
            if tok:
                words[tok][stem] += 1
    return words


def dpd_status(conn: sqlite3.Connection, word: str) -> str:
    row = conn.execute(
        "SELECT headwords, deconstructor, variant, spelling FROM lookup "
        "WHERE lookup_key = ?", (word,)).fetchone()
    if row is None:
        return "absent"
    headwords, deconstructor, variant, spelling = row
    if headwords or deconstructor:
        return "dpd_analysed"  # resolvable; our lemmatizer should have got it
    if spelling:
        return "dpd_spelling"
    if variant:
        return "dpd_variant"
    return "dpd_other"


def main() -> None:
    conn = sqlite3.connect(DPD_DB)
    release = conn.execute(
        "SELECT value FROM db_info WHERE key = 'dpd_release_version'").fetchone()[0]
    out_dir = WORK_DIR / f"dpd-submission-{release}"
    out_dir.mkdir(parents=True, exist_ok=True)

    unknown = defaultdict(lambda: {
        'total_count': 0,
        'collection_counts': defaultdict(int),
        'text_refs': set(),
        'full_refs': [],
        'context': '',
    })
    for coll in COLLECTIONS:
        for fpath in sorted((LEMMATIZED_DIR / coll).glob("*.json")):
            if not fpath.name.startswith('_'):
                process_file(fpath, coll, unknown)

    cst = cst_word_files()
    rows = []
    for word, info in unknown.items():
        status = dpd_status(conn, word)
        cst_files = cst.get(word, Counter())
        if status == "absent":
            status = "send" if cst_files else "sc_only"
        if (status == "send" and word.startswith(NEGATION_PREFIXES)
                and set(cst_files) <= {f for f in CST_BOOKS if f.startswith('abh')}):
            status = "send_negation"
        counts = info['collection_counts']
        rows.append({
            'word': word,
            'status': status,
            'cst_count': sum(cst_files.values()),
            'cst_books': '; '.join(f"{CST_BOOKS.get(f, f)} ({n})"
                                   for f, n in cst_files.most_common()),
            'sc_count': info['total_count'],
            **{f'{c}_count': counts[c] for c in COLLECTIONS},
            'sc_refs': ';'.join(info['full_refs'][:20]),
            'sample_context': info['context'],
        })
    rows.sort(key=lambda r: (-r['cst_count'], -r['sc_count'], r['word']))

    fields = list(rows[0].keys())
    with open(out_dir / "all_unresolved.tsv", 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter='\t')
        w.writeheader()
        w.writerows(rows)

    send_fields = [k for k in fields if k != 'status'] + ['dpd_feedback']
    send = [r for r in rows if r['status'] == 'send']
    for name, status in (("dpd_missing_words.tsv", "send"),
                         ("dpd_missing_negation_compounds.tsv", "send_negation")):
        with open(out_dir / name, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=send_fields, delimiter='\t',
                               extrasaction='ignore')
            w.writeheader()
            for r in rows:
                if r['status'] == status:
                    w.writerow({**r, 'dpd_feedback': ''})

    by_status = Counter(r['status'] for r in rows)
    summary = {
        'dpd_release': release,
        'unresolved_types': len(rows),
        'unresolved_tokens': sum(r['sc_count'] for r in rows),
        'by_status': dict(by_status),
        'send_by_collection': {
            c: sum(1 for r in send if r[f'{c}_count']) for c in COLLECTIONS},
        'send_in_four_nikayas': [r['word'] for r in send
                                 if any(r[f'{c}_count'] for c in NIKAYAS)],
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nWrote {out_dir}")


if __name__ == "__main__":
    main()
