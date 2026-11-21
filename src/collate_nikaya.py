#!/usr/bin/env python3
"""
Collate the five witnesses of any nikāya or piṭaka.

Usage:
    python collate_nikaya.py dn [mn sn an kn vinaya abhidhamma | all]
        [--force] [--only ID ...] [--workers N] [--out DIR]

Witnesses (internal key, siglum): PTS/GRETIL (pts, Ee; the base text),
Mahāsaṅgīti via SuttaCentral (sc, M), VRI CST (vri, Be), Buddha Jayanti (bjt, Ce),
Thai Syāmaraṭṭha (thai, Se).

This module loads and cleans each witness's text for a text unit (sutta or
book) and hands the token streams to ``collation_core``, which aligns them,
builds variation units, and classifies every reading descriptively
(orthographic, word_division, morphological, lexical, omission, addition,
peyyala; DPD attestation as a separate annotation). See
docs/collation_method.md. Earlier releases (difflib pivot alignment, an
"error"/"normalization" category, a 1,000-entry cap per list) are superseded.

Environment: PALI_DATA_DIR overrides the input data directory (e.g. a mirror
with regenerated Thai files); output defaults to <data>/collation.
Long runs are checkpointed: one output file per text, existing outputs with
the current algorithm version are skipped unless --force.
"""

import argparse
import unicodedata
import functools
import json
import os
import re
import sys
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collation_core as core  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PALI_DATA_DIR", REPO_DIR / "data"))
DPD_DIR = DATA_DIR / "dpd"
DPD_DB = DPD_DIR / "dpd.db"

# Map loader keys to collation_core witness keys.
LOADER_TO_WITNESS = {"gretil": "pts", "sc": "sc", "vri": "vri", "bjt": "bjt", "thai": "thai"}

# Nikaya configurations: (nikaya_code, num_suttas_or_structure)
# For DN/MN: num_suttas is an integer
# For SN/AN: structure is a dict mapping saṃyutta/nipāta to sutta counts
NIKAYAS = {
    'dn': ('dn', 34),
    'mn': ('mn', 152),
    'sn': ('sn', 'samyutta'),  # Special handling for saṃyutta structure
    'an': ('an', 'nipata'),    # Special handling for nipāta structure
    'kn': ('kn', 'khuddaka'),  # Special handling for Khuddaka texts
    'vinaya': ('vinaya', 'vinaya'),  # Vinaya Piṭaka
    'abhidhamma': ('abhidhamma', 'abhidhamma'),  # Abhidhamma Piṭaka
}

# KN text mappings: (SC abbrev, GRETIL name, VRI CST code, BJT name, Thai name)
# VRI CST code is None if not available in VRI
# BJT/Thai name is None if not available
KN_TEXTS = [
    ('kp', 'khuddakapatha', 's0501m.mul', 'khuddakapatha', 'kp'),
    ('dhp', 'dhammapada', 's0502m.mul', 'dhammapada', 'dhp'),
    ('ud', 'udana', 's0503m.mul', 'udana', 'ud'),
    ('iti', 'itivuttaka', 's0504m.mul', 'itivuttaka', 'iti'),
    ('snp', 'suttanipata', 's0505m.mul', 'suttanipata', 'snp'),
    ('vv', 'vimanavatthu', 's0506m.mul', 'vimanavatthu', 'vv'),
    ('pv', 'petavatthu', 's0507m.mul', 'petavatthu', 'pv'),
    ('thag', 'theragatha', 's0508m.mul', 'theragatha', 'thag'),
    ('thig', 'therigatha', 's0509m.mul', 'therigatha', 'thig'),
    # VRI and BJT split the Apadāna into volumes that do not follow the
    # Thera/Therī division (VRI s0510m2 and BJT apadana2 carry the last
    # Thera-apadāna vaggas too), so both books are loaded and split at the
    # Therī-apadāna heading (split_apadana).
    ('tha-ap', 'apadana', ['s0510m1.mul', 's0510m2.mul'], 'apadana', 'tha-ap'),  # Thera-apadāna
    ('thi-ap', 'apadana', ['s0510m1.mul', 's0510m2.mul'], 'apadana', 'thi-ap'),  # Therī-apadāna
    ('bv', 'buddhavamsa', 's0511m.mul', 'buddhavamsa', 'bv'),
    ('cp', 'cariyapitaka', 's0512m.mul', 'cariyapitaka', 'cp'),
    ('ja', 'jataka', ['s0513m.mul', 's0514m.mul'], 'jataka', 'ja'),  # VRI Jātaka has two books  # Jātaka vol 1 (GRETIL has jataka1-6, BJT has jataka1-6)
    ('mnd', 'mahaniddesa', 's0515m.mul', 'mahaniddesa', 'mnd'),
    ('cnd', 'cullaniddesa', 's0516m.mul', 'cullaniddesa', 'cnd'),
    ('ps', 'patisambhidamagga', 's0517m.mul', 'patisambhidamagga', 'ps'),  # GRETIL/BJT have 1-2
    # Not in VRI:
    ('ne', None, None, None, None),  # Netti - not in GRETIL, VRI, BJT, or Thai
    ('pe', None, None, None, None),  # Peṭakopadesa - not in GRETIL, VRI, BJT, or Thai
    ('mil', None, None, None, None),  # Milindapañha - not in GRETIL, VRI, BJT, or Thai
]

# Vinaya text mappings: (name, GRETIL name, VRI codes, SC name, BJT name, Thai name)
# VRI CST codes: vin01m.mul = Pārājika (Suttavibhaṅga 1)
#                vin02m1.mul = Pācittiya (Suttavibhaṅga 2)
#                vin02m2.mul = Mahāvagga
#                vin02m3.mul = Cūḷavagga
#                vin02m4.mul = Parivāra
VINAYA_TEXTS = [
    ('suttavibhanga1', 'suttavibhanga1', ['vin01m.mul'], 'suttavibhanga1', 'suttavibhanga1', 'suttavibhanga1'),
    ('suttavibhanga2', 'suttavibhanga2', ['vin02m1.mul'], 'suttavibhanga2', 'suttavibhanga2', 'suttavibhanga2'),
    ('mahavagga', 'mahavagga', ['vin02m2.mul'], 'mahavagga', 'mahavagga', 'mahavagga'),
    ('cullavagga', 'cullavagga', ['vin02m3.mul'], 'cullavagga', 'cullavagga', 'cullavagga'),
    ('parivara', 'parivara', ['vin02m4.mul'], 'parivara', 'parivara', 'parivara'),
]

# Abhidhamma text mappings: (name, GRETIL name, VRI codes, SC name, BJT name, Thai name)
# VRI codes: abh01m.mul = Dhammasaṅgaṇī, abh02m.mul = Vibhaṅga
#            abh03m1 = Dhātukathā, abh03m2 = Puggalapaññatti
#            abh03m3 = Kathāvatthu, abh03m4-6 = Yamaka, abh03m7-11 = Paṭṭhāna
ABHIDHAMMA_TEXTS = [
    # (name, gretil_name, vri_codes, sc_name, bjt_name, thai_name)
    # gretil_name: if no exact .json match, globs {name}*.json and combines
    # sc_name/bjt_name/thai_name: str for single file, list for multiple files, None if unavailable
    ('dhammasangani', 'dhammasangani', ['abh01m.mul'], 'dhammasangani', 'dhammasangani', 'dhammasangani'),
    ('vibhanga', 'vibhanga', ['abh02m.mul'], 'vibhanga', 'vibhanga', 'vibhanga'),
    ('dhatukatha', 'dhatukatha', ['abh03m1.mul'], 'dhatukatha', 'dhatukatha', 'dhatukatha'),
    ('puggalapannatti', 'puggalapannatti', ['abh03m2.mul'], 'puggalapannatti', 'puggalapannatti', 'puggalapannatti'),
    ('kathavatthu', 'kathavatthu', ['abh03m3.mul'], 'kathavatthu', ['kathavatthu1', 'kathavatthu2'], 'kathavatthu'),
    # Yamaka: combined (split points differ across witnesses — GRETIL/BJT at 7/8, SC at 5/6, VRI 3 vols)
    ('yamaka', 'yamaka', ['abh03m4.mul', 'abh03m5.mul', 'abh03m6.mul'], 'yamaka', ['yamaka1', 'yamaka2'], 'yamaka'),
    # Patthana: combined (GRETIL has 4 files: patthana1-3 + patthana_duka)
    ('patthana', 'patthana', ['abh03m7.mul', 'abh03m8.mul', 'abh03m9.mul', 'abh03m10.mul', 'abh03m11.mul'], 'patthana', ['patthana1', 'patthana2'], 'patthana'),
]

# Cache for SC JSON files (avoids re-reading per sutta)
_sc_file_cache = {}


# ==================== DPD (neutral attestation annotation) ====================

_dpd = None


def get_dpd() -> "core.DpdAnnotator":
    """DPD v0.4 lookup (data/dpd/dpd.db). Fails closed: raises if the DB is absent,
    so no apparatus is ever written with a missing attestation annotation."""
    global _dpd
    if _dpd is None:
        _dpd = core.DpdAnnotator(DPD_DB)
        core.HEADWORDS = dpd_headwords
        core.SPLITS = dpd_splits
    return _dpd


_hw_conn = None


@functools.lru_cache(maxsize=1 << 18)
def dpd_splits(key: str) -> tuple:
    """DPD's sandhi analyses of a form (lookup.deconstructor), as tuples of
    parts: 'mayampi' -> (('mayaṃ', 'api'),)."""
    global _hw_conn
    if _hw_conn is None:
        import sqlite3
        _hw_conn = sqlite3.connect(f"file:{DPD_DB}?mode=ro", uri=True, check_same_thread=False)
    row = _hw_conn.execute("SELECT deconstructor FROM lookup WHERE lookup_key = ?", (key,)).fetchone()
    if not row or not row[0] or row[0] == "[]":
        return ()
    try:
        items = json.loads(row[0])
    except ValueError:
        return ()
    return tuple(tuple(x.strip() for x in it.split("+")) for it in items if isinstance(it, str))


@functools.lru_cache(maxsize=1 << 18)
def dpd_headwords(key: str):
    """DPD headword ids of an inflected form (lookup.headwords), or None."""
    global _hw_conn
    if _hw_conn is None:
        import sqlite3
        _hw_conn = sqlite3.connect(f"file:{DPD_DB}?mode=ro", uri=True, check_same_thread=False)
    row = _hw_conn.execute("SELECT headwords FROM lookup WHERE lookup_key = ?", (key,)).fetchone()
    if not row or not row[0] or row[0] == "[]":
        return None
    try:
        ids = json.loads(row[0])
    except ValueError:
        return None
    return frozenset(ids) or None


@functools.lru_cache(maxsize=1)
def get_dpd_validation_source() -> str:
    """The DPD database used for attestation and morphology, by release
    version and SHA-256 (not a machine-local path)."""
    import hashlib
    import sqlite3
    version = None
    try:
        conn = sqlite3.connect(f"file:{DPD_DB}?mode=ro", uri=True)
        row = conn.execute("SELECT value FROM db_info WHERE key IN "
                           "('dpd_release_version','release_version') LIMIT 1").fetchone()
        version = row[0] if row else None
        conn.close()
    except Exception:
        pass
    h = hashlib.sha256()
    with open(DPD_DB, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return f"DPD {version or 'unknown version'} (dpd.db sha256 {h.hexdigest()})"


def is_valid_word(word: str) -> bool:
    """True if the word is a DPD form (any attestation)."""
    return get_dpd()(core.encoding_key(word)) is not None


# ==================== Witness cleaning ====================

_UC = "A-ZĀĪŪṬḌṆṄÑṂṀḶ"
# A running-head word: all capitals (with hyphens, braces, apostrophes), or a roman numeral.
_HEAD_WORD = rf"(?:[{_UC}{{}}][{_UC}{{}}\-'’.]+[.,]?|[IVXL]+\.|&)"
# [page NNN], then the printed page number, the running head, and a bracketed
# section reference such as "[I. 1. 2-2. 2." or "[D. i. 4".
_PAGE_RE = re.compile(
    rf"\[page\s+(\d+)\]\s*(?:\d+\s+)?(?:{_HEAD_WORD}\s+)*"
    rf"(?:\[(?:[IVXLivxl]+|[A-Z][a-z]{{0,3}}\.?)[\divxlIVXL.,\s\-]*(?=\s))?")
# DN/MN style running-head lines, e.g. "D. i. 1. 7] OF PRAISE AND BLAME. 3" (recto)
# and "30 {BRAHMAJĀLA} SUTTA. [D. i. 2. 34" (verso).
_RECTO_RE = re.compile(rf"^\s*[DMSA]\.\s*[ivx]+\.\s*[\d.\s]*\]\s*[^\n]*?(\d+)\s*$", re.MULTILINE)
_VERSO_RE = re.compile(rf"^\s*(\d+)\s+[^\n]*\[[DMSA]\.\s*[ivx]+\.[\d.\s]*$", re.MULTILINE)
_STRADDLE_RE = re.compile(r"\[\.\.\. content straddling page break[^\]]*\]")


# PTS editorial abbreviations: "(as in last corresponding answer, ...)", "(as above ...)",
# "Text as in xxxiii. xvi ante", and spaced dots ". . ." standing for omitted repetition.
_PTS_ABBREV_RE = re.compile(
    r"\((?:as|Text as in|etc|repeat|read as|and so on)\b[^)]{0,300}\)"
    r"|\[?\bText as in\b[^\n]{0,60}?\bante\b(?:[,\s]*\d*\])?\.?"
    r"|(?:\.\s){2,}\.")

# PTS editorial apparatus that is not text (removed; see clean_gretil_text):
# GRETIL verse/text references (Sn_IV,1.1(=766):, ApTha_1,1.1, Vv_IV,7[=45].15-18,
# Dhp_3, Bv_I.5, Ja_IV:1), cross-reference notes in parentheses ((Cfr. Dhp. vv.328-30),
# (= vv. 6-7 above), (cf. ...)), numbered list markers ((i), (ii)), and section
# numerals ((I--IV), I., IV.).
_PTS_REF_RE = re.compile(
    r"(?<![\w])[A-ZĀĪŪ][A-Za-zāīūṭḍṇṅñṃḷ]{0,9}_[^\s/|]*(?:\s\.\d[\d.,]*)?"
    r"|\((?:Cfr|cf|Cf|=|see|See|vide|Comp|The|This|N\.\s?B|Note|Read)\b[^)]{0,300}\)"
    r"|\((?:[ivxlc]+|\d+|[a-z]|[IVXLC]+(?:\s*-+\s*[IVXLC]+)?)(?:\s*,\s*(?:[a-z]|\d+|[ivxlc]+))*\)"
    r"|(?<![\w'’-])(?=[IVXLCDM])M{0,4}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\s?\.?-*(?![\w'’])"
    r"|(?<![\w'’-])(?=[ivxlc]{2})c{0,3}(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})(?:\.|(?=\s*[)\]]))(?![\w'’-])")
# Paṭṭhāna count tables: "H 3 K 3 Āh 3 Avg 3", "Na-Ās 9", "No-Nat 1": the cells
# abbreviate the computed combinations (marked as abbreviation).
_PTS_TABLE_RE = re.compile(
    r"(?:(?<![\w'’-])(?:N[ao]-)?[A-ZĀĪŪ][a-zāīūṭḍṇṅñṃḷ]{0,3}\s+\d+\b[\s,]*)+")
_L_PTS = "A-Za-zāīūṭḍṇṅñṃḷĀĪŪṬḌṆṄÑṂḶ"
# Real Pāli words of one or two letters (never treated as abbreviations).
SHORT_WORDS = frozenset("ca na vā pi hi te me so no ti ce sā yo tu ve mā ko va vo ye yā tā "
                        "ma ha ta tvaṃ taṃ yaṃ kaṃ maṃ naṃ aho he re bho nu su ve".split())
# PTS word abbreviations: "c. u." (cittassa upakkileso), "ā. u. dh.", "Y. kāma.",
# "āp. saṃc. sukkav. pañc.": a one- or two-letter non-word, or a word ending in a
# consonant other than ṃ (Pāli words end in a vowel or ṃ), followed by a full stop.
_PTS_WORD_ABBREV_RE = re.compile(
    rf"(?<![{_L_PTS}'’-])([{_L_PTS}]{{1,2}}|[{_L_PTS}]{{1,8}}[kgcjṭḍtdpbṅñṇyrlḷvsh])\.(?=[\s,;:)\-]|$)")
# Truncated words ending in a hyphen before a space ("a- a- maggam",
# "nivāpabhojanā- pe --"): abbreviations of the rest of the word or phrase.
_PTS_TRUNC_RE = re.compile(rf"(?<![{_L_PTS}])([{_L_PTS}]+)-(?=\s)")


# Remaining stubs: a token of at most three letters ending in a consonant other
# than m/n/ṃ (Pāli words end in a vowel or a nasal) that is NOT followed by a
# vowel-initial word (then it would be an elision written without apostrophe,
# e.g. "tv eva", "Kathañ c Ānanda", which are kept).
_PTS_STUB_RE = re.compile(
    rf"(?<![{_L_PTS}'’-])[{_L_PTS}]{{0,2}}[kgcjṭḍtdpbṅñṇyrlḷvshKGCJTDPBYRLVSH]"
    rf"(?![{_L_PTS}'’-])(?=\s+[^\saāiīuūeoAĀIĪUŪEO'’\x00]|\s*$)")


# English editorial prose inside the PTS text (e.g. Paṭṭhāna: "The cases where
# samanantarapaccayo obtains are the same as in 4."): a clause with three or more
# English function words is removed. No Pāli clause contains three of these.
_EN_WORDS = frozenset("the of and is are in as to with for this that where which same rest "
                      "calls be by at from on see cases above below remark obtains there "
                      "here these those it its an or not text sutta under following".split())
_CLAUSE_RE = re.compile(r"[^.;:?!()\[\]\n]+")


def _strip_english(text: str) -> str:
    def repl(m):
        words = re.findall(rf"[{_L_PTS}]+", m.group(0))   # whole words (diacritics included)
        en = sum(1 for w in words if w.lower() in _EN_WORDS)
        if en >= 3 and en >= 0.25 * len(words) and len(words) <= 80:
            return " "
        return m.group(0)
    return _CLAUSE_RE.sub(repl, text)


def _abbrev_word(m):
    w = m.group(1)
    if w.lower() in SHORT_WORDS:
        return m.group(0)
    return " …pe… "


def _trunc(m):
    w = m.group(1)
    return " …pe… " if len(w) <= 2 else f"{w} …pe… "


def _sentinel(label) -> str:
    return f" \x00PB{label}\x00 "


def _strip_repeated_heads(text: str) -> str:
    """Remove a running head that is not in capitals (e.g. 'Dhammapada') when the
    same 1-3 words follow at least a fifth (and >= 3) of the page markers."""
    pbs = list(core.PAGE_SENTINEL_RE.finditer(text))
    if len(pbs) < 3:
        return text
    from collections import Counter
    cands = Counter()
    for m in pbs:
        words = text[m.end():m.end() + 80].split()[:3]
        for k in (3, 2, 1):
            if len(words) >= k and words[0][:1].isupper():
                cands[" ".join(words[:k])] += 1
    heads = [h for h, c in cands.items() if c >= max(3, len(pbs) // 5)]
    if not heads:
        return text
    heads.sort(key=len, reverse=True)
    pat = re.compile(r"(\x00PB[^\x00]*\x00\s*)(?:" + "|".join(re.escape(h) for h in heads) + r")(?=\s)")
    return pat.sub(r"\1", text)


# The PTS Yamaka and Paṭṭhāna abbreviate almost every repeated word ("Y. kāma.
# anuseti, t. vici.", "itthind …", "aññātāvind"): in these books a word followed by
# a full stop and a lower-case word, and any word ending in a consonant other than
# m/n/ṃ that is not an elision before a vowel, is an abbreviation.
DENSE_ABBREVIATION_BOOKS = ("yamaka", "patthana")
_DENSE_STOP_RE = re.compile(rf"(?<![{_L_PTS}'’-])([a-zāīūṭḍṇṅñṃḷ]{{1,5}}|[A-ZĀĪŪ])\.(?=\s+[a-zāīūṭḍṇṅñṃḷ…]|\s*…)")
_DENSE_FULL_WORDS = frozenset("hoti atthi natthi ca pi ti vā na no so sā taṃ yaṃ te ye me tattha ettha "
                              "eva iti kho pana idha puna ekaṃ dve tīṇi nava cha satta pañca dasa".split())
_DENSE_STUB_RE = re.compile(
    rf"(?<![{_L_PTS}'’-])[{_L_PTS}]*[kgcjṭḍtdpbṅñṇyrlḷvsh](?![{_L_PTS}'’-])\.?"
    rf"(?=\s+[^\saāiīuūeoAĀIĪUŪEO'’\x00]|\s*$|\s*…)")


def dense_abbreviations(text: str) -> str:
    text = _DENSE_STOP_RE.sub(lambda m: m.group(0) if m.group(1) in _DENSE_FULL_WORDS else " …pe… ", text)
    return _DENSE_STUB_RE.sub(" …pe… ", text)


# English words of the PTS editors' notes (never Pāli words as written here)
_EN_NOTE_WORD = (r"(?:above|instead|repeat|repeated|repeating|repetitions?|substitute|substituting|"
                 r"same|see|comp|continue|continued|preceding|foregoing|following|follows?|similar|"
                 r"identical|answer|opposite|omitting|mutatis|mutandis|viz|etc|except|exception|"
                 r"questions?|categories|catagories|varying|paragraph|paragarph|the|of|and|as|read|"
                 r"reading|with|is|here|cases?|line|vol|chap|ch|pp|exactly|exacky|now|times|over|"
                 r"verses?|down|from|to|for|in|this|that|only|twice|thrice|full|text|given)")
_EN_NOTE_RE = re.compile(r"(?<![^\W\d_'’])" + _EN_NOTE_WORD + r"(?![^\W\d_'’])", re.IGNORECASE)
_PTS_GROUP_RE = re.compile(r"\([^()\n]{1,400}\)|\[[^\[\]\n]{1,400}\]")
# instructions whose opening bracket is lost: "repeat from Vol. I p.167 1.31 to p.173 1.6;
# for bhikkhave substitute rājakumāra)" (MN 85)
_PTS_REPEAT_RE = re.compile(r"\brepeat\s+from\b[^)\]\n]{0,240}[)\]]", re.IGNORECASE)
_PTS_SUBST_RE = re.compile(r"(?:\bfor\s+)?\S+\s+substitut\w*\s+\S+?(?=[\s)\].;,]|$)", re.IGNORECASE)


def strip_pts_instructions(text: str):
    """Remove the PTS editors' English notes from the text: a parenthesized or
    bracketed group containing an English word ('(= ch. 2-5. Instead of
    tajjaniyakammaṃ read niyassakammaṃ)', '(as above)', '[Similar Suttas
    follow of]', '(Answer as opposite, substituting akusala-.)'), a
    'repeat from … p. … to p. …' instruction, and 'X substitute Y'. Each stands
    for text the edition abbreviates, so it becomes the peyyāla marker. The
    Pāli words inside such a note (the words to substitute) are part of the
    instruction, not of the text."""
    def group(m):
        return " …pe… " if _EN_NOTE_RE.search(m.group(0)) else m.group(0)
    text = _PTS_GROUP_RE.sub(group, text)
    text = _PTS_REPEAT_RE.sub(" …pe… ", text)
    text = _PTS_SUBST_RE.sub(" …pe… ", text)
    return text


# PTS volume of each GRETIL file of the Vinaya, Abhidhamma, and Khuddaka texts
# (page sentinels carry it: 'Vin iii 23', 'Ja ii 293'); the DN-AN units take
# theirs from the concordance. Tikapaṭṭhāna and Apadāna are paginated
# continuously across their parts.
PTS_VOLUME = {
    "suttavibhanga1": "Vin iii", "suttavibhanga2": "Vin iv", "mahavagga": "Vin i",
    "cullavagga": "Vin ii", "parivara": "Vin v",
    "dhammasangani": "Dhs", "vibhanga": "Vibh", "dhatukatha": "Dhātuk", "puggalapannatti": "Pp",
    "kathavatthu": "Kv", "yamaka1": "Yam i", "yamaka2": "Yam ii", "patthana1": "Tikap",
    "patthana2": "Tikap", "patthana3": "Tikap", "patthana_duka": "Dukap",
    "khuddakapatha": "Khp", "dhammapada": "Dhp", "udana": "Ud", "itivuttaka": "It",
    "suttanipata": "Sn", "vimanavatthu": "Vv", "petavatthu": "Pv", "theragatha": "Th",
    "therigatha": "Thī", "apadana": "Ap", "buddhavamsa": "Bv", "cariyapitaka": "Cp",
    "jataka1": "Ja i", "jataka2": "Ja ii", "jataka3": "Ja iii", "jataka4": "Ja iv",
    "jataka5": "Ja v", "jataka6": "Ja vi", "mahaniddesa": "Nidd I", "cullaniddesa": "Nidd II",
    "patisambhidamagga1": "Paṭis i", "patisambhidamagga2": "Paṭis ii",
}


# Texts whose GRETIL edition lacks page markers (the Jātaka verses) or lacks
# them where the text starts: entries without a page take the PTS page of their
# SuttaCentral segment (data/sc-markup/pts_refs.json); (book, cite volume?)
SC_PAGE_FALLBACK = {"ja": ("Ja", True), "tha-ap": ("Ap", False), "thi-ap": ("Ap", False)}
_PTS_REFS = None


def fill_pages_from_sc(apparatus: list, segments: list, text_id: str) -> int:
    """Give entries without a page the PTS page in force at their SC segment
    (the last 'pts-vp-pli' reference at or before it); marks page_source."""
    global _PTS_REFS
    if _PTS_REFS is None:
        f = DATA_DIR / "sc-markup" / "pts_refs.json"
        _PTS_REFS = json.loads(f.read_text())["refs"] if f.exists() else {}
    book, with_vol = SC_PAGE_FALLBACK[text_id]
    # before the first reference: the first page referenced in the text
    cur = next((_PTS_REFS[seg.get("id", "")] for seg in segments if seg.get("id", "") in _PTS_REFS), None)
    at = {}
    for seg in segments:
        sid = seg.get("id", "")
        if sid in _PTS_REFS:
            cur = _PTS_REFS[sid]
        if cur:
            at[sid] = cur
    n = 0
    for e in apparatus:
        if e.get("sc_seg") not in at:
            continue
        vol, page = at[e["sc_seg"]]
        ref = (vol if with_vol else 0, page)
        # the SC reference wins when the GRETIL page sequence has stopped or
        # lags behind (the GRETIL Jātaka verses carry no breaks after Ja iv 440)
        if e.get("page") is None or _page_tuple(e["page"], with_vol) < ref:
            e["page"] = f"{book} {roman(vol)} {page}" if with_vol else f"{book} {page}"
            e["page_source"] = "sc_reference"
            n += 1
    return n


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}


def _page_tuple(label: str, with_vol: bool):
    """('Ja iv 440', True) -> (4, 440); ('Ap 515', False) -> (0, 515)."""
    parts = label.split()
    try:
        page = int(parts[-1])
    except (ValueError, IndexError):
        return (0, 0)
    vol = _ROMAN.get(parts[-2].lower(), 0) if with_vol and len(parts) >= 3 else 0
    return (vol, page)


def label_pages(text: str, gretil_stem: str) -> str:
    """Prefix the page sentinels of one GRETIL file with its PTS volume."""
    vol = PTS_VOLUME.get(gretil_stem)
    if not vol:
        return text
    return core.PAGE_SENTINEL_RE.sub(lambda m: _sentinel(f"{vol} {m.group(1)}")
                                     if not m.group(1).startswith(vol) else m.group(0), text)


# the hyphen may stand apart from the first half ('nīvaraṇasam - [page 252]
# payuttā'), but not be part of a dash ('--')
_PB_HYPHEN_RE = re.compile(r"([^\W\d_]+)[ \t]?(?<!-)-(?!-)[ \t]*((?:\s*\x00PB[^\x00]*\x00\s*)+)([^\W\d_])")


def _pb_sentence_break(first: str, second: str) -> bool:
    """A capitalised second half after a page break begins a new sentence when
    both halves are words the DPD knows and the joined form is not (SN 36.8
    'hoti- [page] Kathaṃ'); 'saha- Jāto' (sahajāto) and 'Nīvaraṇasampa- Yutte'
    are one word. Without the DPD the halves are joined."""
    if not second[:1].isupper():
        return False
    try:
        known = lambda w: bool(dpd_headwords(w)) or bool(dpd_splits(w))
        a, b = first.lower(), second.lower().rstrip("'’-")
        return known(a) and known(b) and not known(a + b)
    except Exception:
        return False


def join_page_break_hyphens(text: str) -> str:
    """A word divided by a page break ('pathamā- [page 104] bhisambuddho') is
    one word: the halves are joined (with the hyphen, which the tokenizer
    joins, so a compound divided at its member boundary stays one token) and
    the page sentinel moves after it, so the word keeps the page it starts
    on and no half is taken for a truncated (abbreviated) word."""
    out, pos = [], 0
    for m in _PB_HYPHEN_RE.finditer(text):
        # find the end of the second half
        j = m.end(3)
        while j < len(text) and (text[j].isalpha() or text[j] in "'’-" or unicodedata.combining(text[j])):
            j += 1
        if _pb_sentence_break(m.group(1), text[m.start(3):j]):
            continue
        out.append(text[pos:m.start()])
        out.append(m.group(1) + "-" + text[m.start(3):j] + " " + m.group(2).strip() + " ")
        pos = j
    out.append(text[pos:])
    return "".join(out)


def clean_gretil_text(text: str) -> str:
    """Clean a GRETIL (PTS) text.

    PTS page breaks become page sentinels (metadata for the following token,
    never tokens; see collation_core.tokenize_witness); running heads, printed
    page numbers, bracketed section references, the GRETIL header, and section
    numbers are removed. Hyphens inside words are kept (the tokenizer joins
    them); the apostrophe of elision is kept (recorded as word division).
    """
    m = re.search(r"gretil\.htm\S*", text[:6000])
    if m:
        rest = text[m.end():]
        pb = rest.find("[page")
        text = rest[pb:] if 0 <= pb < 400 else rest
    text = _STRADDLE_RE.sub(" ", text)
    text = _PAGE_RE.sub(lambda m: _sentinel(int(m.group(1))), text)
    text = _RECTO_RE.sub(lambda m: _sentinel(int(m.group(1))), text)
    text = _VERSO_RE.sub(lambda m: _sentinel(int(m.group(1))), text)
    text = _strip_repeated_heads(text)
    text = join_page_break_hyphens(text)
    text = strip_pts_instructions(text)
    # the PTS Apadāna colophon abbreviation 'a-ti' (imā gāthāyo abhāsitthāti)
    text = re.sub(r"(?<![^\W\d_-])a-ti(?![^\W\d_-])", " …pe… ", text)
    # the PTS marker fused to the quotative: 'loko tipe' = 'loko ti pe'
    text = re.sub(r"(?<![^\W\d_])([^\W\d_]*?)tipe(?![^\W\d_])", r"\1ti …pe… ", text)
    # PTS editorial abbreviations stand for repeated text: mark them as peyyāla
    text = _PTS_ABBREV_RE.sub(" …pe… ", text)
    text = _PTS_REF_RE.sub(" ", text)
    text = _strip_english(text)
    # English editorial words left standing alone: 'X reading Y' / 'read Y' are
    # substitution instructions for an abbreviated repeat (peyyāla); the others
    # ('the', 'of', 'also', 'see', ...) are remnants of notes. None is a Pāli word.
    text = re.sub(r"(?<![^\W\d_])(?:[Rr]eading|[Rr]ead)(?![^\W\d_])", " …pe… ", text)
    text = re.sub(r"(?<![^\W\d_'’-])(?:[Tt]he|of|[Aa]lso|see|for|and|omits?|adds?)(?![^\W\d_'’-])", " ", text)
    # note words left after the notes themselves were cut (strip_pts_instructions):
    # instructions stand for abbreviated text, the rest are dropped
    text = re.sub(r"(?<![^\W\d_'’-])(?:[Aa]bove|[Ii]nstead|[Oo]mitting|[Aa]nswer|[Oo]pposite|[Cc]ontinue|"
                  r"[Ff]ollows?|[Ss]imilar(?:ly)?|[Pp]receding|[Ff]oregoing|[Ss]ubstituting|[Rr]epeated|"
                  r"[Ss]ame)(?![^\W\d_'’-])", " …pe… ", text)
    text = re.sub(r"(?<![^\W\d_'’-])(?:as|to|in|with|chap|ch|line|verses|categories|paragraph)(?![^\W\d_'’.-])", " ", text)
    text = _PTS_TABLE_RE.sub(" …pe… ", text)
    text = _PTS_WORD_ABBREV_RE.sub(_abbrev_word, text)
    text = _PTS_TRUNC_RE.sub(_trunc, text)
    text = _PTS_STUB_RE.sub(" …pe… ", text)
    text = re.sub(r"(?<![\w'’-])pa(?![\w'’-])", " …pe… ", text)   # bare 'pa' = peyyāla
    text = re.sub(r"\d+\.\d+\.", " ", text)
    text = re.sub(r"^\s*\d+\.\s*$", " ", text, flags=re.MULTILINE)
    text = re.sub(r"\[[DMSA]\.\s*[ivx]+\.\s*\d+(?:\.\s*\d+)?", " ", text)
    text = text.replace("*", "")
    return text


def roman(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    vals = [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


# A line that is only a title: one to three words, the last ending in a title
# word (Pañcamasikkhāpadaṃ, Kaṇṭakīsuttaṃ, Pacchājātapaccayādi, Upāsakavaggo,
# Dhammakathā, ... niṭṭhitaṃ). Titles are not collated (M's own titles are
# excluded the same way), so a witness's title is never paired with text.
_TITLE_SUFFIX = (r"(?:sikkhāpadaṃ|vaggo|vaggā|suttaṃ|suttāni|suttanto|kathā|kaṇḍaṃ|vāro|vārā|"
                 r"niṭṭhitaṃ|niṭṭhito|niṭṭhitā|samattaṃ|samatto|samattā|paccayādi|ādi|uddeso|"
                 r"niddeso|bhāṇavāro|peyyālo|nipāto|saṃyuttaṃ|paṇṇāsako|jātakaṃ|apadānaṃ|"
                 r"dukaṃ|tikaṃ|catukkaṃ|ṭhapanā)")
_TITLE_LINE_RE = re.compile(r"(?m)^[ \t]*[\d.()\s-]*((?:[^\s\d]+[ \t]+){0,2}[^\s\d]*" + _TITLE_SUFFIX +
                            r")[ \t]*[.,;:)\]-]*[ \t]*$")


def strip_title_lines(text: str) -> str:
    """Remove title-only lines (see _TITLE_LINE_RE)."""
    return _TITLE_LINE_RE.sub(" ", text)


def clean_vri_text(text: str) -> str:
    """Remove VRI-specific markers."""
    text = strip_title_lines(text)
    text = re.sub(r'^\d+\s+\.', '', text, flags=re.MULTILINE)
    text = re.sub(r'^.*suttaṃ\s*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    # editorial question labels of the Yamaka and similar: (Ka) (Kha) (Ga) (Gha) (Ṅa)
    text = re.sub(r'\((?:Ka|Kha|Ga|Gha|Ṅa|Ca|Cha)\)', ' ', text)
    return text


def clean_bjt_text(text: str, kathavatthu: bool = False) -> str:
    """Remove BJT-specific markers (section/sutta numbers). The speaker and
    section labels of the Kathāvatthu are removed only for the Kathāvatthu
    (kathavatthu=True): elsewhere 'Sa' is the pronoun and 'Anuyogo' a noun."""
    text = strip_title_lines(text)
    # Sinhala page labels typed into the text: "Piṭuva: 22", "Piṭu aṃka:112"
    text = _BJT_PAGE_LABEL_RE.sub(" ", text)
    # speaker labels in parentheses: "(Devatā:)", "(Bhagavā:)"
    text = re.sub(r"\(\s*[^\s()]{2,20}\s*:\s*\)", " ", text)
    # transcribers' notes in English ("[Page 24 of BJT is Missing]", "[Two and
    # half pages missing 2.]", "[Para missing 3.]", "[a. PTS Page 258]") and the
    # filler typed over missing pages ("kakakaka…", "aaaaaa")
    text = re.sub(r'\[[^\]\n]*\b(?:[Mm]issing|[Pp]ages?|[Pp]ara|[Ss]ection|[Vv]erse|[Ww]rong|PTS|PTA|BJT|jtb)\b[^\]\n]*\]',
                  ' ', text)
    text = re.sub(r'(?<![^\W\d_])(?:ka){3,}(?![^\W\d_])|(?<![^\W\d_])a{4,}(?![^\W\d_])', ' ', text)
    text = re.sub(r'^\s*\d+\.\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\d+\.[ ]+\d+\.[ ]+\d+(?:\.[ ]+\d+)?\.?\s*$', '', text, flags=re.MULTILINE)
    if kathavatthu:
        text = _clean_kathavatthu_labels(text)
    # stray single Latin letters (Kv "ārakā'ti a attheva"): no Pāli word is one letter
    text = re.sub(r"(?<![\w'’-])[A-Za-z](?![\w'’-])", " ", text)
    # "-pe-" glued to the next word ("-pevedanāya", "-pe-aññatra", "pajānanā-pe-amoho")
    text = re.sub(r'-\s*pe\s*-?(?=[^\W\d_])', ' …pe… ', text)
    return text


def _clean_kathavatthu_labels(text: str) -> str:
    """The Ce Kathāvatthu's speaker and section labels and source citations."""
    # section labels after the speaker: "Pa. Anuyogo:", "Sa. Paṭikammaṃ:"
    text = re.sub(r"(?m)^\s*(?:\d+\.\s*)?(?:Sa|Pa)\.?\s*[A-ZĀĪŪṬḌṆÑṄ][^\s:]{1,20}:", " ", text)
    # speaker labels: "Sa." (sakavādī), "Pa." (paravādī)
    text = re.sub(r'(?m)^\s*(?:Sa|Pa)\.\s+', ' ', text)
    # source citations: "[A.] Suttanipāta - nāḷakasutta", "[B]"
    text = re.sub(r'(?m)^\s*\[[A-F]\.?\]\s*[^\n]*\s-\s[^\n]*$', ' ', text)
    text = re.sub(r'\[[A-F]\.?\]', ' ', text)
    _L = r'(?:Sa|Pa|Paṭi|Paṭiññā|Ṭiññā|Paṭu|Pu|Sapu|Anu|Anuyogo|Pā|Ni|Niga|Ṭha|Vi)'
    _B, _E = r'(?<![\w\'’-])', r'(?![\w\'’-])'
    # round 11: labels in either case, chained with a stop, colon, comma,
    # apostrophe or a space, also mid-line after a sentence: 'Sa anu:',
    # 'Anu, pā:', 'Pa.Paṭi\'', 'Anu: pā:', '… passati sa. Anu:'. A chain is a
    # label when it ends in a colon, or when it has two or more labels.
    _SEP = r"(?:[.:,'’]\s*|\s+)"
    _L2 = r"(?:" + _L + r"|[AĀBC])"     # single-letter labels only inside a chain ('anu. Ā:')
    # the abbreviation glued to a label: '-pesa.Anu:'
    text = re.sub(r"(?i)-pe(?=" + _L + r"[.:])", '-pe- ', text)
    text = re.sub(r"(?i)" + _B + _L + r"(?:" + _SEP + _L2 + r")*\s*:+(?=\s|$|[^\w\s])", ' ', text)
    text = re.sub(r"(?i)" + _B + _L + r"(?:" + _SEP + _L2 + r")+[.:,'’]*" + _E, ' ', text)
    # citation tails: '- pu.', 'a.Ni.', and a numbered heading's '- pa. A.'
    text = re.sub(r"(?i)\s-\s*pu\.(?=\s|$)|" + _B + r"a\.\s*ni\." + _E, ' ', text)
    text = re.sub(r"(?im)\s-\s*pa\.?(?:\s+[aāb]\.?)?[ \t]*$", ' ', text)
    # labels that are never words on their own ('… anāsavanti Paṭi na hevaṃ …')
    text = re.sub(r"(?i)" + _B + r"(?:Paṭi|Pā|Ṭha|Pu|Sapu|Paṭu|Ṭiññā|Niga)[.:,'’-]*" + _E, ' ', text)
    # single-letter labels ("Anu. Ā:", "Sa. A:", "Paṭi. Ā.") only with their stop or colon
    text = re.sub(r'(?<![\w\'’-])[AĀBC][.:](?=\s)', ' ', text)
    # labels standing alone, also chained: 'Sa.Paṭiññā:', 'Pa.Anu:', 'Anu.Ṭha:'
    text = re.sub(r'(?<![\w\'’-])' + _L + r'(?:[.:]+' + _L + r')*[.:]*(?![\w\'’-])(?=\s)', ' ', text)
    text = re.sub(r'(?m)(?:^|(?<=\s))(?:Pu|Anu|Paṭiññā|Paṭikkhepo|Ṭhapanā|Pāpanā|Ropanā|Upanayana|'
                  r'Niggaho|Nigamana|[A-ZĀ][a-zāīūṭḍṇṅñṃḷ]*paṭikammaṃ)(?:-\d+)?\s*[:.](?=\s)', ' ', text)
    return text


_BJT_PAGE_LABEL_RE = re.compile(r"(?<![^\W\d_])Piṭu(?:va|\s*aṃka)?\s*:?\s*\d*(?![^\W\d_])")
_THAI_TATA_RE = re.compile(r"(?<![^\W\d_])([^\W\d_]{2,})tata(?![^\W\d_])")


def _fix_thai_tata(m) -> str:
    """Se's transcoding renders word-final -tuṃ as -tata (gantata, dātata,
    tikkhattata): restored to -tuṃ unless the DPD knows the -tata form
    (vitata, ātata, santata)."""
    w = m.group(0)
    if DPD_DB.exists() and dpd_headwords(w.lower()):
        return w
    return m.group(1) + "tuṃ"


def clean_thai_text(text: str) -> str:
    """Remove Thai Royal Edition-specific markers."""
    # transcoding: -tata for -tuṃ; a stray 'h' after the full stop ('.h', '.pe.h')
    text = _THAI_TATA_RE.sub(_fix_thai_tata, text)
    text = re.sub(r"(?<=\.)h(?![^\W\d_])", " ", text)
    # Strip bracketed page numbers [N]
    text = re.sub(r'\[\d+\]', '', text)
    # Strip editorial variant annotations (#sī., #ma., #yu., #a., etc.)
    text = re.sub(r'#\w+\.', '', text)
    # Strip underscore separators
    text = text.replace('___', '')
    return text


def is_sc_heading(seg_id: str) -> bool:
    """SuttaCentral editorial headings: ids ':0.x' (text titles) and ids whose
    last component is 0 (section headings such as dn1:1.0 '1. Paribbājakakathā').
    They are SC's own titles, not text of the Mahāsaṅgīti, and are not collated."""
    if ':0.' in seg_id:
        return True
    tail = seg_id.split(':', 1)[1] if ':' in seg_id else ''
    return tail == '0' or tail.endswith('.0')


def sc_pali(seg: dict) -> str:
    """A segment's Pāli without the HTML markup some SC texts carry (<b>Kiṃ sīlan</b>ti)."""
    return re.sub(r"<[^>]{1,40}>", "", seg.get('pali', '') or '')


def clean_sc_segments(segments: list) -> str:
    """Extract and clean SC text from segments (headings excluded)."""
    text_parts = []
    for seg in segments:
        seg_id = seg.get('id', '')
        if is_sc_heading(seg_id):
            continue
        pali = sc_pali(seg)
        if pali:
            text_parts.append(pali)
    return ' '.join(text_parts)


def load_text_data_kn(sc_abbrev: str, gretil_name: str, vri_code: str,
                      bjt_name: str = None, thai_name: str = None) -> dict:
    """Load KN text data from all available sources.

    Args:
        sc_abbrev: SC abbreviation like "dhp", "snp"
        gretil_name: GRETIL name like "dhammapada", "suttanipata"
        vri_code: VRI CST code like "s0502m.mul" or None if not available
        bjt_name: BJT file name like "dhammapada" or None if not available
        thai_name: Thai file name like "dhp" or None if not available
    """
    data = {}

    gretil_dir = DATA_DIR / "gretil-parsed/kn"
    vri_dir = DATA_DIR / "vri-parsed/kn"
    sc_dir = DATA_DIR / "canonical/kn"
    bjt_dir = DATA_DIR / "bjt-parsed/kn"
    thai_dir = DATA_DIR / "thai-parsed/kn"

    # GRETIL
    if gretil_name:
        # Handle multi-file texts (jataka1-6, patisambhidamagga1-2)
        gretil_files = list(gretil_dir.glob(f"{gretil_name}*.json"))
        if gretil_files:
            combined_text = []
            for gf in sorted(gretil_files):
                if gf.name == '_summary.json':
                    continue
                gretil = json.loads(gf.read_text())
                raw_text = gretil.get('text', '')
                combined_text.append(label_pages(clean_gretil_text(raw_text), gf.stem))
            if combined_text:
                full_text = ' '.join(combined_text)

                # Special handling for Apadāna: split into Thera and Therī sections
                # GRETIL apadana.json contains both sections; split at "THERĪAPADĀNA ATHA"
                # (hyphen removed by clean_gretil_text)
                if gretil_name == 'apadana':
                    theri_marker = re.search(r'THERĪ-?APADĀNA\s+ATHA', full_text, re.IGNORECASE)
                    if theri_marker:
                        if sc_abbrev == 'tha-ap':
                            # Thera-Apadāna: use text before Therī section
                            full_text = full_text[:theri_marker.start()].strip()
                        elif sc_abbrev == 'thi-ap':
                            # Therī-Apadāna: use text from Therī section onward
                            full_text = full_text[theri_marker.start():].strip()
                    else:
                        warnings.warn(
                            f"Apadāna split marker 'THERĪAPADĀNA ATHA' not found in GRETIL text. "
                            f"Using combined text for {sc_abbrev}. Collation may be degraded.",
                            UserWarning
                        )

                data['gretil'] = {
                    'text': full_text,
                    'files': [f.name for f in gretil_files]
                }

    # VRI (a code or a list of codes, concatenated in order)
    if vri_code:
        codes = [vri_code] if isinstance(vri_code, str) else list(vri_code)
        texts = []
        for code in codes:
            vri_file = vri_dir / f"{code}.json"
            if vri_file.exists():
                texts.append(json.loads(vri_file.read_text()).get('text', ''))
        if texts:
            raw_text = ' '.join(texts)
            data['vri'] = {
                'text': clean_vri_text(raw_text),
                'raw_text': raw_text,
            }

    # SC
    sc_file = sc_dir / f"{sc_abbrev}.json"
    if sc_file.exists():
        sc = json.loads(sc_file.read_text())
        # SC KN files can have different structures
        segments = []
        if 'segments' in sc:
            segments = sc.get('segments', [])
        elif 'items' in sc:
            # Dhammapada, etc. use 'items' for vaggas
            for item in sc.get('items', []):
                segments.extend(item.get('segments', []))
        elif 'texts' in sc:
            # Some KN files nest texts
            for text in sc.get('texts', []):
                segments.extend(text.get('segments', []))
        elif 'suttas' in sc:
            # Like AN/SN nested structure
            for sutta in sc.get('suttas', []):
                segments.extend(sutta.get('segments', []))
        elif 'vaggas' in sc:
            # Vagga structure
            for vagga in sc.get('vaggas', []):
                segments.extend(vagga.get('segments', []))
        data['sc'] = {
            'segments': segments,
            'text': clean_sc_segments(segments)
        }

    # BJT
    if bjt_name:
        # Handle multi-file texts (jataka1-6, patisambhidamagga1-2)
        bjt_files = list(bjt_dir.glob(f"{bjt_name}*.json"))
        bjt_files = [f for f in bjt_files if f.name != '_summary.json']
        if bjt_files:
            combined_text = []
            for bf in sorted(bjt_files):
                bjt = json.loads(bf.read_text())
                raw_text = bjt.get('text', '')
                combined_text.append(clean_bjt_text(raw_text))
            if combined_text:
                data['bjt'] = {
                    'text': ' '.join(combined_text),
                    'files': [f.name for f in sorted(bjt_files)]
                }

    # Thai
    if thai_name:
        thai_file = thai_dir / f"{thai_name}.json"
        if thai_file.exists():
            thai = json.loads(thai_file.read_text())
            raw_text = thai.get('text', '')
            data['thai'] = {
                'text': clean_thai_text(raw_text),
                'raw_text': raw_text,
            }

    if sc_abbrev in ('tha-ap', 'thi-ap'):
        for w in ('vri', 'bjt'):
            if w in data:
                data[w]['text'] = split_apadana(data[w]['text'], sc_abbrev)
                data[w].pop('raw_text', None)
    return data


_THERI_APADANA_RE = re.compile(r'Ther[īi]\s*apad[āa]na\s*pāḷi', re.IGNORECASE)


def split_apadana(text: str, part: str) -> str:
    """Thera-apadāna (part 'tha-ap') or Therī-apadāna ('thi-ap') from a text
    holding the whole Apadāna, split at the Therī-apadāna heading (VRI
    'Therīapadānapāḷi', BJT 'Therī apadāna pāḷi'). The text is returned whole,
    with a warning, if the heading is missing."""
    m = _THERI_APADANA_RE.search(text)
    if not m:
        warnings.warn(f"Therī-apadāna heading not found; {part} uses the whole Apadāna", UserWarning)
        return text
    return text[:m.start()].strip() if part == 'tha-ap' else text[m.start():].strip()


def _load_sc_canonical(collection: str, sc_name) -> dict | None:
    """SC (Mahāsaṅgīti) text from data/canonical/<coll>/ with its segments, for
    texts the loaders otherwise read from sc-parsed (Vinaya, Abhidhamma). The
    segments give SuttaCentral locators and let headings be excluded.
    sc_name: a file stem, a list of stems, or a stem prefix (yamaka -> yamaka1, yamaka2)."""
    base = DATA_DIR / "canonical" / collection
    names = [sc_name] if isinstance(sc_name, str) else list(sc_name or [])
    files = []
    for nm in names:
        f = base / f"{nm}.json"
        if f.exists():
            files.append(f)
        else:
            files.extend(sorted(x for x in base.glob(f"{nm}*.json") if not x.name.startswith("_")))
    segs = []
    for f in files:
        segs.extend(json.loads(f.read_text()).get("segments", []))
    if not segs:
        return None
    return {"segments": segs, "text": clean_sc_segments(segs)}


def order_sc_by_reference(segments: list, ref_text: str, k: int = 6) -> tuple:
    """Put SuttaCentral text units (segment-id prefixes such as vb10, kv1.10,
    pli-tv-bu-vb-pc12) into the order of a reference witness.

    The SC Vinaya and Abhidhamma book files list their text units in lexical id
    order (vb10..vb18, vb1..vb9; kv1.10 before kv1.1; Suttavibhaṅga rule classes
    alphabetically), not in book order. Each unit is located in the reference
    text (VRI, which transmits the same recension) by the first of its word
    k-grams that occurs exactly once there; units are sorted by that position,
    and units not found keep their relative order at the end. Segment order
    within a unit is unchanged. Returns (segments, report)."""
    from collections import Counter, OrderedDict
    groups = OrderedDict()
    for seg in segments:
        groups.setdefault(seg.get("id", "").split(":")[0], []).append(seg)
    ref = core.tokenize_witness(ref_text, "vri").keys
    grams = Counter(tuple(ref[i:i + k]) for i in range(len(ref) - k + 1))
    first = {}
    for i in range(len(ref) - k + 1):
        g = tuple(ref[i:i + k])
        if grams[g] == 1:
            first[g] = i
    placed, unplaced = [], []
    for n, (prefix, segs) in enumerate(groups.items()):
        keys = core.tokenize_witness(clean_sc_segments(segs), "sc").keys
        pos = None
        for i in range(0, max(0, len(keys) - k + 1)):
            g = tuple(keys[i:i + k])
            if g in first:
                pos = first[g] - i
                break
        (placed if pos is not None else unplaced).append((pos if pos is not None else 0, n, prefix, segs))
    placed.sort(key=lambda x: (x[0], x[1]))
    order = placed + unplaced
    out = [seg for _, _, _, segs in order for seg in segs]
    moved = sum(1 for a, b in zip([p for _, _, p, _ in order], groups.keys()) if a != b)
    return out, {"units": len(groups), "reordered_positions": moved,
                 "not_found_in_reference": [p for _, _, p, _ in unplaced]}


def _natural_key(prefix: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", prefix)]


def _reorder_sc(data: dict) -> dict:
    """Book order for the SC units of a Vinaya or Abhidhamma book: natural id order
    (vb1 .. vb18; kv1.1 .. kv1.10), which is SuttaCentral's numbering of the book;
    for the Suttavibhaṅga, whose ids name rule classes (pj, ss, ay, np, pc, pd, sk,
    as), the order of the VRI text (order_sc_by_reference)."""
    sc = data.get("sc")
    if not (sc and sc.get("segments")):
        return data
    segs = sc["segments"]
    if any("-vb-" in seg.get("id", "") for seg in segs) and data.get("vri", {}).get("text"):
        segs, rep = order_sc_by_reference(segs, data["vri"]["text"])
        rep["method"] = "content (VRI)"
    else:
        from collections import OrderedDict
        groups = OrderedDict()
        for seg in segs:
            groups.setdefault(seg.get("id", "").split(":")[0], []).append(seg)
        keys = sorted(groups, key=_natural_key)
        segs = [x for k in keys for x in groups[k]]
        rep = {"method": "natural id order", "units": len(keys)}
    data["sc"] = {"segments": segs, "text": clean_sc_segments(segs), "order_report": rep}
    return data


def load_text_data_vinaya(name: str, gretil_name: str, vri_codes: list,
                         sc_name: str = None, bjt_name: str = None,
                         thai_name: str = None) -> dict:
    """Load Vinaya text data from all available sources."""
    data = {}

    gretil_dir = DATA_DIR / "gretil-parsed/vinaya"
    vri_dir = DATA_DIR / "vri-parsed/vinaya"
    sc_dir = DATA_DIR / "sc-parsed/vinaya"
    bjt_dir = DATA_DIR / "bjt-parsed/vinaya"
    thai_dir = DATA_DIR / "thai-parsed/vinaya"

    # GRETIL
    if gretil_name:
        gretil_file = gretil_dir / f"{gretil_name}.json"
        if gretil_file.exists():
            gretil = json.loads(gretil_file.read_text())
            raw_text = gretil.get('text', '')
            data['gretil'] = {
                'text': label_pages(clean_gretil_text(raw_text), gretil_name),
                'raw_text': raw_text,
                'volume': gretil.get('volume'),
            }

    # VRI (may be multiple files to concatenate)
    if vri_codes:
        vri_texts = []
        for vc in vri_codes:
            vri_file = vri_dir / f"{vc}.json"
            if vri_file.exists():
                vri = json.loads(vri_file.read_text())
                vri_texts.append(vri.get('text', ''))
        if vri_texts:
            raw_text = ' '.join(vri_texts)
            data['vri'] = {
                'text': clean_vri_text(raw_text),
                'raw_text': raw_text,
            }

    # SC: canonical segments if available, else the sc-parsed text
    sc_canon = _load_sc_canonical("vinaya", sc_name) if sc_name else None
    if sc_canon:
        data['sc'] = sc_canon
    elif sc_name:
        sc_file = sc_dir / f"{sc_name}.json"
        if sc_file.exists():
            sc = json.loads(sc_file.read_text())
            raw_text = sc.get('text', '')
            data['sc'] = {
                'text': raw_text.strip(),
                'raw_text': raw_text,
            }

    # BJT (may be a single name or list of names)
    bjt_names = [bjt_name] if isinstance(bjt_name, str) else (bjt_name or [])
    if bjt_names:
        bjt_texts = []
        for bn in bjt_names:
            bjt_file = bjt_dir / f"{bn}.json"
            if bjt_file.exists():
                bjt = json.loads(bjt_file.read_text())
                bjt_texts.append(bjt.get('text', ''))
        if bjt_texts:
            raw_text = ' '.join(bjt_texts)
            data['bjt'] = {
                'text': clean_bjt_text(raw_text),
                'raw_text': raw_text,
            }

    # Thai
    if thai_name:
        thai_file = thai_dir / f"{thai_name}.json"
        if thai_file.exists():
            thai = json.loads(thai_file.read_text())
            raw_text = thai.get('text', '')
            data['thai'] = {
                'text': clean_thai_text(raw_text),
                'raw_text': raw_text,
            }

    return data


def load_text_data_abhidhamma(name: str, gretil_name: str, vri_codes: list,
                              sc_name: str = None, bjt_name=None,
                              thai_name=None) -> dict:
    """Load Abhidhamma text data from all available sources."""
    data = {}

    gretil_dir = DATA_DIR / "gretil-parsed/abhidhamma"
    vri_dir = DATA_DIR / "vri-parsed/abhidhamma"
    sc_dir = DATA_DIR / "sc-parsed/abhidhamma"
    bjt_dir = DATA_DIR / "bjt-parsed/abhidhamma"
    thai_dir = DATA_DIR / "thai-parsed/abhidhamma"

    # GRETIL - handle multi-file texts (yamaka1-2, patthana1-3)
    if gretil_name:
        gretil_file = gretil_dir / f"{gretil_name}.json"
        if gretil_file.exists():
            gretil = json.loads(gretil_file.read_text())
            raw_text = gretil.get('text', '')
            data['gretil'] = {
                'text': label_pages(dense_abbreviations(clean_gretil_text(raw_text))
                                    if name in DENSE_ABBREVIATION_BOOKS else clean_gretil_text(raw_text),
                                    gretil_name),
                'raw_text': raw_text,
                'volume': gretil.get('volume'),
            }
        else:
            # Try glob for multi-file texts
            gretil_files = sorted(f for f in gretil_dir.glob(f"{gretil_name}*.json")
                                  if f.name != '_summary.json')
            if gretil_files:
                combined_text = []
                for gf in gretil_files:
                    g = json.loads(gf.read_text())
                    c = clean_gretil_text(g.get('text', ''))
                    c = dense_abbreviations(c) if name in DENSE_ABBREVIATION_BOOKS else c
                    combined_text.append(label_pages(c, gf.stem))
                data['gretil'] = {
                    'text': ' '.join(combined_text),
                    'files': [f.name for f in gretil_files]
                }

    # VRI (may be multiple files)
    if vri_codes:
        vri_texts = []
        for vc in vri_codes:
            vri_file = vri_dir / f"{vc}.json"
            if vri_file.exists():
                vri = json.loads(vri_file.read_text())
                vri_texts.append(vri.get('text', ''))
        if vri_texts:
            raw_text = ' '.join(vri_texts)
            data['vri'] = {
                'text': clean_vri_text(raw_text),
                'raw_text': raw_text,
            }

    # SC: canonical segments if available, else sc-parsed (single file or multi-file via glob)
    sc_canon = _load_sc_canonical("abhidhamma", sc_name) if sc_name else None
    if sc_canon:
        data['sc'] = sc_canon
    elif sc_name:
        sc_names = [sc_name] if isinstance(sc_name, str) else sc_name
        sc_file = sc_dir / f"{sc_names[0]}.json"
        if len(sc_names) == 1 and sc_file.exists():
            sc = json.loads(sc_file.read_text())
            raw_text = sc.get('text', '')
            data['sc'] = {
                'text': raw_text.strip(),
                'raw_text': raw_text,
            }
        else:
            # Try glob for multi-file texts (e.g. yamaka -> yamaka1.json, yamaka2.json)
            sc_texts = []
            if len(sc_names) > 1:
                # Explicit list of filenames
                for sn in sc_names:
                    sf = sc_dir / f"{sn}.json"
                    if sf.exists():
                        s = json.loads(sf.read_text())
                        sc_texts.append(s.get('text', '').strip())
            else:
                sc_files = sorted(
                    f for f in sc_dir.glob(f"{sc_names[0]}*.json")
                    if f.name != '_summary.json')
                for sf in sc_files:
                    s = json.loads(sf.read_text())
                    sc_texts.append(s.get('text', '').strip())
            if sc_texts:
                raw_text = ' '.join(sc_texts)
                data['sc'] = {'text': raw_text, 'raw_text': raw_text}

    # BJT (may be single name or list)
    bjt_names = [bjt_name] if isinstance(bjt_name, str) else (bjt_name or [])
    if bjt_names:
        bjt_texts = []
        for bn in bjt_names:
            bjt_file = bjt_dir / f"{bn}.json"
            if bjt_file.exists():
                bjt = json.loads(bjt_file.read_text())
                bjt_texts.append(bjt.get('text', ''))
        if bjt_texts:
            raw_text = ' '.join(bjt_texts)
            data['bjt'] = {
                'text': clean_bjt_text(raw_text, kathavatthu=(name == 'kathavatthu')),
                'raw_text': raw_text,
            }

    # Thai
    if thai_name:
        thai_file = thai_dir / f"{thai_name}.json"
        if thai_file.exists():
            thai = json.loads(thai_file.read_text())
            raw_text = thai.get('text', '')
            data['thai'] = {
                'text': clean_thai_text(raw_text),
                'raw_text': raw_text,
            }

    return data




# ==================== Collation of one text ====================

def realign_sc_segments(segments: list, joined_keys: list):
    """(segment id per joined SC token, (heading mask, title gaps)) when the
    segment-wise tokenization does not match the joined text token for token:
    the per-segment keys are matched to the joined keys (difflib), unmatched
    joined tokens take the segment of the token before them."""
    import difflib
    hs = heading_segments()
    seg_keys, seg_ids, order = [], [], {}
    excluded = []
    for k, seg in enumerate(segments):
        sid = seg.get("id", "")
        order[sid] = k
        if is_sc_heading(sid):
            excluded.append(k)
            continue
        if not seg.get("pali"):
            continue
        for key in core.tokenize_witness(sc_pali(seg), "sc").keys:
            seg_keys.append(key)
            seg_ids.append(sid)
    out = [None] * len(joined_keys)
    sm = difflib.SequenceMatcher(a=seg_keys, b=joined_keys, autojunk=False)
    for a0, b0, size in sm.get_matching_blocks():
        for d in range(size):
            out[b0 + d] = seg_ids[a0 + d]
    last = seg_ids[0] if seg_ids else ""
    for i, sid in enumerate(out):
        if sid is None:
            out[i] = last
        else:
            last = sid
    mask = [sid in hs for sid in out]
    gaps = set()
    prev = -1
    for i, sid in enumerate(out):
        cur = order.get(sid, prev)
        if any(prev < x < cur for x in excluded):
            gaps.add(i)
        prev = max(prev, cur)
    if any(x > prev for x in excluded):
        gaps.add(len(out))
    gaps.add(len(out))
    return out, (mask, gaps)


def sc_token_segments(segments: list):
    """SC segment id of every SC token (same tokenization as the joined text)."""
    ids = []
    for seg in segments:
        sid = seg.get("id", "")
        if is_sc_heading(sid) or not seg.get("pali"):
            continue
        ids.extend([sid] * len(core.tokenize_witness(sc_pali(seg), "sc")))
    return ids


_HEADING_SEGS = None


def heading_segments() -> frozenset:
    """SC segment ids marked as headings or uddāna in the bilara-data HTML
    templates (data/sc-markup/heading_segments.json, written by
    scripts/extract_sc_heading_segments.py); empty if the file is missing."""
    global _HEADING_SEGS
    if _HEADING_SEGS is None:
        f = DATA_DIR / "sc-markup" / "heading_segments.json"
        _HEADING_SEGS = frozenset(json.loads(f.read_text())["segments"]) if f.exists() else frozenset()
    return _HEADING_SEGS


def sc_heading_markers(segments: list):
    """(mask, gaps) for the SC token stream of sc_token_segments: mask[i] is
    True when token i lies in a heading or uddāna segment by the HTML markup;
    gaps holds the token positions where an SC title segment that is not
    collated (is_sc_heading) stood, i.e. where the other witnesses' version of
    that title is aligned against nothing in M."""
    hs = heading_segments()
    mask, gaps = [], set()
    for seg in segments:
        sid = seg.get("id", "")
        if is_sc_heading(sid):
            gaps.add(len(mask))
            continue
        if not seg.get("pali"):
            continue
        mask.extend([sid in hs] * len(core.tokenize_witness(sc_pali(seg), "sc")))
    # the end of the unit: what the other witnesses have after M's last word is
    # the next text's title leaking in at the unit boundary (an10.215 Ce
    # 'Saṃsappaniyapariyāyasuttaṃ')
    gaps.add(len(mask))
    return mask, gaps


# ==================== Concordance units (DN, MN, SN, AN) ====================

UNIT_COLLECTIONS = ("dn", "mn", "sn", "an")
NEIGHBOUR_WORDS = 80   # long boundary differences reach about 30 words
# Texts collated but left out of corpus statistics, with the reason.
EXCLUDED_FROM_STATS = {
    ("kn", "cnd"): "GRETIL PTS Cullaniddesa has Part I only (the Suttanipāta verses); "
                   "Part II is not in the digitization",
}


def _witness_units():
    """src/witness_units.py (data branch) reading from this module's DATA_DIR."""
    import witness_units as wu
    if wu.DATA_DIR != DATA_DIR:
        wu.DATA_DIR = DATA_DIR
        wu.concordance.cache_clear()
        wu._file_text.cache_clear()
        wu._sc_index.cache_clear()
    return wu


def unit_ids(collection: str) -> list:
    """Unit ids (SuttaCentral sutta ids, PTS numbering) from data/concordance/<coll>.json."""
    return _witness_units().unit_ids(collection)


def load_unit(collection: str, unit_id: str) -> dict:
    """Witness texts of one unit through the content-verified concordance."""
    return _witness_units().load_unit(collection, unit_id)


def _unit_page_start(collection: str, unit_id: str):
    """('A ii ', 156): the volume from the concordance's PTS reference ('A ii
    1–241', the range of the GRETIL volume file) and the page in force where
    the unit begins in that file (the last page marker before the unit's
    span), so that entries before the unit's first page break do not all cite
    the volume's first page."""
    wu = _witness_units()
    rec = wu.concordance(collection)["units"].get(unit_id, {})
    m = re.match(r"([A-Z][a-z]*)\s+([ivxl]+)\s+(\d+)", rec.get("pts") or "")
    if not m:
        return ("", None)
    prefix, page = f"{m.group(1)} {m.group(2)} ", m.group(3)
    spans = (rec.get("gretil") or {}).get("spans") or []
    if spans:
        # the span in the volume file the concordance names (DN 14's first span
        # is the end of the D i file; its text starts in the D ii file)
        vol_n = _ROMAN.get(m.group(2))
        chosen = next((sp for sp in spans if vol_n and re.search(rf"_vol{vol_n}\.json$", sp[0])), spans[0])
        f, s0 = chosen[0], chosen[1]
        full = wu._file_text(f)
        head = full[:s0]
        best = -1
        for rx in (_PAGE_RE, _RECTO_RE, _VERSO_RE):
            for pm in rx.finditer(head):
                if pm.start() > best:
                    best, page = pm.start(), str(int(pm.group(1)))
        # the page marker before the unit can belong to the previous volume
        # (DN 14 opens D ii, but the file's preceding marker is D i 253): if the
        # next marker after the unit start is lower, the unit begins on the
        # page before that one
        nxt = None
        for rx in (_PAGE_RE,):
            m2 = rx.search(full, s0)
            if m2:
                nxt = int(m2.group(1))
        if nxt is not None and nxt < int(page):
            page = str(max(1, nxt - 1))
    return (prefix, page)


def _neighbour_keys(collection: str, unit_id: str) -> dict:
    """{witness: (last words of the previous unit, first words of the next unit)}."""
    ids = unit_ids(collection)
    try:
        i = ids.index(unit_id)
    except ValueError:
        return {}
    out = {}
    for j, slot in ((i - 1, 0), (i + 1, 1)):
        if not 0 <= j < len(ids):
            continue
        data = _marked(load_unit(collection, ids[j]))
        for k, v in data.items():
            if k not in LOADER_TO_WITNESS:
                continue
            w = LOADER_TO_WITNESS[k]
            keys = core.tokenize_witness(v.get("text", ""), w).keys
            pair = out.setdefault(w, [(), ()])
            pair[slot] = tuple(keys[-NEIGHBOUR_WORDS:]) if slot == 0 else tuple(keys[:NEIGHBOUR_WORDS])
    return {w: tuple(p) for w, p in out.items()}


def collate_unit(collection: str, unit_id: str) -> dict:
    """Collate one DN/MN/SN/AN unit loaded through the concordance."""
    data = load_unit(collection, unit_id)
    if not data:
        return {"error": f"unit {unit_id} not in concordance"}
    if "gretil" not in data:
        return {"error": "PTS (GRETIL) text absent for this unit (concordance)"}
    prefix, first_page = _unit_page_start(collection, unit_id)
    if first_page is not None:
        data["gretil"] = dict(data["gretil"], text=_sentinel(first_page) + data["gretil"]["text"])
    res = collate_loaded(unit_id.replace(".", "_"), collection, data, page_prefix=prefix,
                         neighbours=_neighbour_keys(collection, unit_id),
                         next_title=_next_unit_title(collection, unit_id))
    if "error" not in res:
        res["unit"] = unit_id
        res["concordance_scores"] = {LOADER_TO_WITNESS[k]: v.get("score") for k, v in data.items()
                                     if k in LOADER_TO_WITNESS and v.get("score") is not None}
    return res


# ==================== Collation of one text ====================

def _marked(data: dict) -> dict:
    """Uniform peyyāla notation in every witness (src/peyyala.py, idempotent)."""
    import peyyala
    out = {}
    for k, v in data.items():
        if k in LOADER_TO_WITNESS and isinstance(v, dict) and v.get("text"):
            t = peyyala.mark(v["text"], k)
            if k in ("vri", "bjt", "thai"):
                t = mark_nidana(t)
            v = dict(v, text=t)
        out[k] = v
    return out


# Places named in nidāna formulas. 'Sāvatthi nidānaṃ' / 'Sāvatthinidānaṃ'
# stands for the written-out opening (Tena samayena … Sāvatthiyaṃ viharati …).
_NIDANA_PLACES = (r"(?:sāvatthi|sāvatthī|sāvatthiyaṃ|rājagaha|rājagahe|rājagahaṃ|vesāli|vesāliyaṃ|"
                  r"kapilavatthu|kosambi|kosambiyaṃ|bārāṇasi|bārāṇasiyaṃ|campā|campāyaṃ|ālavi|āḷavi|"
                  r"sāketa|sākete|kammāsadhamma|nāḷandā|pāṭaliputta|kusinārā|uruvelā|gayā)")
_NIDANA_RE = re.compile(r"(?<![^\W\d_])(" + _NIDANA_PLACES + r")[\s-]*nidānaṃ(?![^\W\d_])", re.IGNORECASE)


def mark_nidana(text: str) -> str:
    """The stock abbreviation of the opening, 'Sāvatthi nidānaṃ', in Be, Ce,
    and Se: the place name stays, 'nidānaṃ' becomes the peyyāla marker."""
    return _NIDANA_RE.sub(lambda m: m.group(1) + " …pe… ", text)


def _next_unit_title(collection: str, unit_id: str):
    """M's title of the next unit (its last uncollated title segment), or None."""
    ids = unit_ids(collection)
    try:
        i = ids.index(unit_id)
    except ValueError:
        return None
    if i + 1 >= len(ids):
        return None
    segs = _witness_units()._sc_index(collection).get(ids[i + 1]) or []
    titles = [sc_pali(sg) for sg in segs if is_sc_heading(sg.get("id", "")) and sc_pali(sg)]
    return titles[-1] if titles else None


def collate_loaded(text_id: str, collection: str, data: dict, page_prefix: str = "",
                   neighbours: dict = None, hub: str = None, next_title: str = None) -> dict:
    """Collate the loaded witness texts of one unit."""
    data = _marked(data)
    present = {LOADER_TO_WITNESS[k]: v for k, v in data.items() if k in LOADER_TO_WITNESS}
    if "pts" not in present:
        return {"error": "Missing PTS (GRETIL) source"}
    if len(present) < 2:
        return {"error": "No witness besides PTS"}
    toks = {w: core.tokenize_witness(v.get("text", ""), w) for w, v in present.items()}
    toks = {w: t for w, t in toks.items() if len(t) or w == "pts"}
    if len(toks) < 2:
        return {"error": "No witness besides PTS has text"}
    sc_segments = None
    sc_realigned = False
    sc_heading = None
    if "sc" in present and present["sc"].get("segments") and "sc" in toks:
        sc_segments = sc_token_segments(present["sc"]["segments"])
        if len(sc_segments) == len(toks["sc"]):
            sc_heading = sc_heading_markers(present["sc"]["segments"])
        else:
            # the segment-wise and the joined tokenization differ (a word split
            # or joined across a segment boundary): map the segment ids onto the
            # joined tokens instead of dropping the map (DN 7)
            sc_segments, sc_heading = realign_sc_segments(present["sc"]["segments"], toks["sc"].keys)
            sc_realigned = True
    res = core.collate_tokens(toks, base="pts", dpd=get_dpd(), sc_segments=sc_segments,
                              page_prefix=page_prefix, neighbours=neighbours, hub=hub,
                              sc_heading=sc_heading,
                              dense_abbreviation=text_id in DENSE_ABBREVIATION_BOOKS,
                              next_title=(core.tokenize_witness(next_title, "sc").keys
                                          if next_title else None))
    if sc_segments is not None and text_id in SC_PAGE_FALLBACK:
        fill_pages_from_sc(res["apparatus"], present["sc"]["segments"], text_id)
    out = {
        "schema": "collation/2",
        "algorithm_version": core.ALGORITHM_VERSION,
        "sc_segments_realigned": sc_realigned,
        "id": text_id,
        "collection": collection,
        "base": "pts",
        "witnesses": res["witnesses"],
        "sigla": {w: core.SIGLA[w] for w in res["witnesses"]},
        "word_counts": {w: len(toks[w]) for w in res["witnesses"]},
        "pts_page_breaks": len(toks["pts"].page_breaks),
        "alignment": res["alignment"],
        "alignment_hub": hub,
        "suspect_witnesses": core.suspect_witnesses(res["alignment"]),
        "stats": res["stats"],
        "boundary_slips": res["boundary_slips"],
        "apparatus": res["apparatus"],
    }
    if (collection, text_id) in EXCLUDED_FROM_STATS:
        out["excluded_from_stats"] = EXCLUDED_FROM_STATS[(collection, text_id)]
    return out


def collate_text_kn(sc_abbrev, gretil_name, vri_code, bjt_name=None, thai_name=None) -> dict:
    if gretil_name is None:
        return {"error": "Missing PTS (GRETIL) source"}
    data = load_text_data_kn(sc_abbrev, gretil_name, vri_code, bjt_name=bjt_name, thai_name=thai_name)
    return collate_loaded(sc_abbrev, "kn", data)


def collate_text_vinaya(name, gretil_name, vri_codes, sc_name=None, bjt_name=None, thai_name=None) -> dict:
    data = _reorder_sc(load_text_data_vinaya(name, gretil_name, vri_codes, sc_name, bjt_name, thai_name))
    return collate_loaded(name, "vinaya", data)


def collate_text_abhidhamma(name, gretil_name, vri_codes, sc_name=None, bjt_name=None, thai_name=None) -> dict:
    data = _reorder_sc(load_text_data_abhidhamma(name, gretil_name, vri_codes, sc_name, bjt_name, thai_name))
    # M is the hub: Be, Ce, Se are aligned with M (same written-out structure)
    return collate_loaded(name, "abhidhamma", data, hub="sc")


# ==================== Running whole collections ====================

COLLECTIONS = ("dn", "mn", "sn", "an", "kn", "vinaya", "abhidhamma")


def collection_jobs(collection: str) -> list:
    """[(text_id, function, args)] for every unit of a collection."""
    if collection in UNIT_COLLECTIONS:
        return [(u.replace(".", "_"), collate_unit, (collection, u)) for u in unit_ids(collection)]
    if collection == "kn":
        return [(t[0], collate_text_kn, t) for t in KN_TEXTS if t[1] is not None]
    if collection == "vinaya":
        return [(t[0], collate_text_vinaya, t) for t in VINAYA_TEXTS]
    if collection == "abhidhamma":
        return [(t[0], collate_text_abhidhamma, t) for t in ABHIDHAMMA_TEXTS]
    raise ValueError(collection)


def dump_collation(obj: dict, path: Path) -> None:
    """Write JSON with one apparatus entry per line; atomic (tmp + rename)."""
    obj = dict(obj)
    app = obj.pop("apparatus", None)
    head = json.dumps(obj, ensure_ascii=False, indent=1)
    if app is not None:
        body = ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in app)
        head = head.rstrip()[:-1].rstrip() + (',\n "apparatus": [\n' + body + "\n ]\n}\n")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(head, encoding="utf-8")
    os.replace(tmp, path)


def _out_name(collection: str, text_id: str) -> str:
    return f"{text_id}_collation.json"


def _is_current(path: Path) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(400)
        return f'"algorithm_version": "{core.ALGORITHM_VERSION}"' in head
    except OSError:
        return False


def _run_job(job):
    text_id, fn, args, out_path = job
    t0 = time.time()
    try:
        res = fn(*args)
    except Exception as e:  # keep going; record the failure
        return text_id, {"error": f"exception: {e!r}"}, time.time() - t0
    if "error" not in res:
        dump_collation(res, out_path)
        res = {"stats": res["stats"], "witnesses": res["witnesses"],
               "alignment": {w: {"identical_rate": d["identical_rate"]} for w, d in res["alignment"].items()}}
    return text_id, res, time.time() - t0


def run_collection(collection: str, out_dir: Path = None, force: bool = False,
                   only=None, workers: int = 1) -> dict:
    """Collate every unit of a collection (checkpointed) and write the summary."""
    out_dir = Path(out_dir or DATA_DIR / "collation") / collection
    out_dir.mkdir(parents=True, exist_ok=True)
    get_dpd()  # load before forking
    jobs, skipped_current = [], []
    for text_id, fn, args in collection_jobs(collection):
        if only and text_id not in only:
            continue
        out_path = out_dir / _out_name(collection, text_id)
        if not force and _is_current(out_path):
            skipped_current.append(text_id)
            continue
        jobs.append((text_id, fn, args, out_path))
    print(f"{collection}: {len(jobs)} to collate, {len(skipped_current)} already current", flush=True)
    errors = {}
    paths = {j[0]: j[3] for j in jobs}
    if workers > 1 and len(jobs) > 1:
        import multiprocessing as mp
        ctx = mp.get_context("fork")
        with ctx.Pool(workers) as pool:
            for text_id, res, dt in pool.imap_unordered(_run_job, jobs, chunksize=1):
                _report(collection, text_id, res, dt, errors)
    else:
        for job in jobs:
            text_id, res, dt = _run_job(job)
            _report(collection, text_id, res, dt, errors)
    # a text that failed in this run must not keep an older output file: it
    # would hide the failure (the summary lists only texts without a file)
    for text_id in errors:
        p = paths.get(text_id)
        if p is not None and p.exists():
            p.unlink()
            errors[text_id] = f"{errors[text_id]} (stale output from an earlier run removed)"
    return write_collection_summary(collection, out_dir, errors)


def _report(collection, text_id, res, dt, errors):
    if "error" in res:
        errors[text_id] = res["error"]
        print(f"  {collection} {text_id}: SKIPPED ({res['error']})", flush=True)
    else:
        s = res["stats"]
        print(f"  {collection} {text_id}: {s['entries']} entries, {s['base_tokens']} PTS tokens, "
              f"witnesses {','.join(res['witnesses'])} ({dt:.1f}s)", flush=True)


def write_collection_summary(collection: str, out_dir: Path, errors: dict = None) -> dict:
    """Aggregate the per-text collation files of a collection."""
    from collections import Counter
    texts, by_cat, by_w, skipped = [], Counter(), {}, dict(errors or {})
    prev = out_dir / "_collation_summary.json"
    if prev.exists():
        try:
            old = json.loads(prev.read_text())
            for k, v in old.get("skipped", {}).items():
                skipped.setdefault(k, v)
        except (ValueError, OSError):
            pass
    for f in sorted(out_dir.glob("*_collation.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("schema") != "collation/2":
            continue
        skipped.pop(d["id"], None)
        st = d["stats"]
        texts.append({"id": d["id"], "witnesses": d["witnesses"], "base_tokens": st["base_tokens"],
                      "entries": st["entries"],
                      "identical_rate": {w: a["identical_rate"] for w, a in d["alignment"].items()}})
        by_cat.update(st["entries_by_category"])
        for w, c in st["readings_by_witness"].items():
            by_w.setdefault(w, Counter()).update(c)
    summary = {
        "schema": "collation-summary/2",
        "algorithm_version": core.ALGORITHM_VERSION,
        "collection": collection,
        "base": "pts",
        "sigla": core.SIGLA,
        "dpd_source": get_dpd_validation_source(),
        "texts_collated": len(texts),
        "texts_skipped": skipped,
        "entries_by_category": dict(by_cat),
        "readings_by_witness": {w: dict(c) for w, c in by_w.items()},
        "texts": texts,
    }
    summary["skipped"] = skipped
    (out_dir / "_collation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{collection}: {len(texts)} texts collated, {len(skipped)} skipped; "
          f"entries {sum(by_cat.values()):,}", flush=True)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("collections", nargs="+", help=f"{', '.join(COLLECTIONS)} or all")
    ap.add_argument("--force", action="store_true", help="recollate texts already current")
    ap.add_argument("--only", nargs="*", help="only these text ids (e.g. dn1 sn1_1)")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--out", type=Path, default=None, help="output root (default <data>/collation)")
    args = ap.parse_args(argv)
    colls = list(COLLECTIONS) if args.collections == ["all"] else [c.lower() for c in args.collections]
    for c in colls:
        if c not in COLLECTIONS:
            ap.error(f"unknown collection {c}")
    for c in colls:
        run_collection(c, args.out, force=args.force, only=args.only, workers=args.workers)


if __name__ == "__main__":
    main()
