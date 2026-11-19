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
    ('tha-ap', 'apadana', 's0510m1.mul', 'apadana1', 'tha-ap'),  # Thera-apadāna (part 1)
    ('thi-ap', 'apadana', 's0510m2.mul', 'apadana2', 'thi-ap'),  # Therī-apadāna (part 2), same GRETIL file
    ('bv', 'buddhavamsa', 's0511m.mul', 'buddhavamsa', 'bv'),
    ('cp', 'cariyapitaka', 's0512m.mul', 'cariyapitaka', 'cp'),
    ('ja', 'jataka', 's0513m.mul', 'jataka', 'ja'),  # Jātaka vol 1 (GRETIL has jataka1-6, BJT has jataka1-6)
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
    ('patthana', 'patthana', ['abh03m7.mul', 'abh03m8.mul', 'abh03m10.mul', 'abh03m11.mul'], 'patthana', ['patthana1', 'patthana2'], 'patthana'),
]

# Cache for SC JSON files (avoids re-reading per sutta)
_sc_file_cache = {}
# cache: nikaya -> {gretil_id: {bjt_files: [...]}}
_bjt_mappings = {}


# ==================== DPD (neutral attestation annotation) ====================

_dpd = None


def get_dpd() -> "core.DpdAnnotator":
    """DPD v0.4 lookup (data/dpd/dpd.db). Fails closed: raises if the DB is absent,
    so no apparatus is ever written with a missing attestation annotation."""
    global _dpd
    if _dpd is None:
        _dpd = core.DpdAnnotator(DPD_DB)
    return _dpd


def get_dpd_validation_source() -> str:
    """Path of the DPD database used for attestation (provenance)."""
    return str(DPD_DB)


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
    r"\((?:as in|as above|Text as in|etc|repeat|read as)\b[^)]{0,300}\)"
    r"|\bText as in\b[^\n]{0,60}?\bante\b\.?"
    r"|(?:\.\s){2,}\.")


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
    # PTS editorial abbreviations stand for repeated text: mark them as peyyāla
    text = _PTS_ABBREV_RE.sub(" …pe… ", text)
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


def clean_vri_text(text: str) -> str:
    """Remove VRI-specific markers."""
    text = re.sub(r'^\d+\s+\.', '', text, flags=re.MULTILINE)
    text = re.sub(r'^.*suttaṃ\s*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    return text


def clean_bjt_text(text: str) -> str:
    """Remove BJT-specific markers (section/sutta numbers)."""
    text = re.sub(r'^\s*\d+\.\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\d+\.[ ]+\d+\.[ ]+\d+(?:\.[ ]+\d+)?\.?\s*$', '', text, flags=re.MULTILINE)
    return text


def clean_thai_text(text: str) -> str:
    """Remove Thai Royal Edition-specific markers."""
    # Strip bracketed page numbers [N]
    text = re.sub(r'\[\d+\]', '', text)
    # Strip editorial variant annotations (#sī., #ma., #yu., #a., etc.)
    text = re.sub(r'#\w+\.', '', text)
    # Strip underscore separators
    text = text.replace('___', '')
    return text


def load_bjt_mapping(nikaya: str) -> dict:
    """Load GRETIL→BJT sutta mapping for SN or AN.

    Returns dict: gretil_sutta_id → {'bjt_files': [...], 'confidence': float}
    """
    if nikaya not in _bjt_mappings:
        mapping_file = DATA_DIR / f"alignment/{nikaya}_bjt_mapping.json"
        if mapping_file.exists():
            data = json.loads(mapping_file.read_text())
            _bjt_mappings[nikaya] = data.get('mappings', {})
        else:
            _bjt_mappings[nikaya] = {}
    return _bjt_mappings[nikaya]


def load_bjt_via_mapping(nikaya: str, sutta_id: str) -> dict | None:
    """Load BJT text for a GRETIL sutta using the alignment mapping.

    Returns {'text': cleaned_text, 'raw_text': raw_text} or None.
    """
    mapping = load_bjt_mapping(nikaya)
    entry = mapping.get(sutta_id)
    if not entry:
        return None

    bjt_dir = DATA_DIR / f"bjt-parsed/{nikaya}"
    bjt_texts = []
    for bf in entry.get('bjt_files', []):
        bjt_file = bjt_dir / f"{bf}.json"
        if bjt_file.exists():
            bjt = json.loads(bjt_file.read_text())
            bjt_texts.append(bjt.get('text', ''))

    if bjt_texts:
        combined = ' '.join(bjt_texts)
        return {
            'text': clean_bjt_text(combined),
            'raw_text': combined,
        }
    return None


def is_sc_heading(seg_id: str) -> bool:
    """SuttaCentral editorial headings: ids ':0.x' (text titles) and ids whose
    last component is 0 (section headings such as dn1:1.0 '1. Paribbājakakathā').
    They are SC's own titles, not text of the Mahāsaṅgīti, and are not collated."""
    if ':0.' in seg_id:
        return True
    tail = seg_id.split(':', 1)[1] if ':' in seg_id else ''
    return tail == '0' or tail.endswith('.0')


def clean_sc_segments(segments: list) -> str:
    """Extract and clean SC text from segments (headings excluded)."""
    text_parts = []
    for seg in segments:
        seg_id = seg.get('id', '')
        if is_sc_heading(seg_id):
            continue
        pali = seg.get('pali', '')
        if pali:
            text_parts.append(pali)
    return ' '.join(text_parts)


def get_an_sutta_ids() -> list:
    """Get all AN sutta IDs from the GRETIL parsed data.

    Uses GRETIL as the primary source since VRI only covers nipātas 1-4.
    """
    gretil_dir = DATA_DIR / "gretil-parsed/an"
    summary_file = gretil_dir / "_summary.json"

    if not summary_file.exists():
        return []

    summary = json.loads(summary_file.read_text())
    nipata_counts = summary.get('nipata_counts', {})

    sutta_ids = []
    for nipata, count in sorted(nipata_counts.items(), key=lambda x: int(x[0])):
        for sutta in range(1, count + 1):
            sutta_ids.append(f"an{nipata}.{sutta}")

    return sutta_ids


def load_sutta_data_an(sutta_id: str) -> dict:
    """Load AN sutta data from all available sources.

    Args:
        sutta_id: Full sutta ID like "an1.1", "an4.23"

    Note: VRI only has nipātas 1-4. For nipātas 5-11, only GRETIL and SC
    are available. BJT has per-sutta files but may have more entries than GRETIL
    due to expanded peyyāla.
    """
    data = {}

    # Parse sutta ID
    match = re.match(r'an(\d+)\.(\d+)', sutta_id)
    if not match:
        return data

    nipata = int(match.group(1))
    sutta_num = int(match.group(2))

    gretil_dir = DATA_DIR / "gretil-parsed/an"
    vri_dir = DATA_DIR / "vri-parsed/an"
    sc_dir = DATA_DIR / "canonical/an"
    bjt_dir = DATA_DIR / "bjt-parsed/an"
    thai_dir = DATA_DIR / "thai-parsed/an"

    # GRETIL - file named like an1_1.json
    gretil_file = gretil_dir / f"an{nipata}_{sutta_num}.json"
    if gretil_file.exists():
        gretil = json.loads(gretil_file.read_text())
        raw_text = gretil.get('text', '')
        data['gretil'] = {
            'text': clean_gretil_text(raw_text),
            'raw_text': raw_text,
            'volume': gretil.get('volume'),
        }

    # VRI - file named like an1_1.json (only nipātas 1-4)
    if nipata <= 4:
        vri_file = vri_dir / f"an{nipata}_{sutta_num}.json"
        if vri_file.exists():
            vri = json.loads(vri_file.read_text())
            raw_text = vri.get('text', '')
            data['vri'] = {
                'text': clean_vri_text(raw_text),
                'raw_text': raw_text,
            }

    # BJT - use alignment mapping (BJT has more files due to peyyāla expansion)
    bjt_data = load_bjt_via_mapping('an', sutta_id)
    if bjt_data:
        data['bjt'] = bjt_data

    # Thai - file named like an1_1.json
    thai_file = thai_dir / f"an{nipata}_{sutta_num}.json"
    if thai_file.exists():
        thai = json.loads(thai_file.read_text())
        raw_text = thai.get('text', '')
        data['thai'] = {
            'text': clean_thai_text(raw_text),
            'raw_text': raw_text,
        }

    # SC - file named like an{nipata}.json, suttas nested within
    # SC AN uses range IDs like "an1.1-10" while GRETIL uses individual IDs
    sc_file = sc_dir / f"an{nipata}.json"
    if sc_file.exists():
        sc_key = str(sc_file)
        if sc_key not in _sc_file_cache:
            _sc_file_cache[sc_key] = json.loads(sc_file.read_text())
        sc_data = _sc_file_cache[sc_key]
        # Find the sutta - could be exact match or within a range
        for sutta in sc_data.get('suttas', []):
            sc_id = sutta.get('id', '')
            # Check for exact match first
            if sc_id == sutta_id:
                segments = sutta.get('segments', [])
                data['sc'] = {
                    'segments': segments,
                    'text': clean_sc_segments(segments)
                }
                break
            # Check if sutta_id falls within a range (e.g., "an1.1-10")
            range_match = re.match(rf'an{nipata}\.(\d+)-(\d+)', sc_id)
            if range_match:
                range_start = int(range_match.group(1))
                range_end = int(range_match.group(2))
                if range_start <= sutta_num <= range_end:
                    # This sutta is part of a range - extract relevant segments
                    segments = sutta.get('segments', [])
                    # Filter segments for this specific sutta
                    sutta_segments = []
                    for seg in segments:
                        seg_id = seg.get('id', '')
                        # Check if segment belongs to this sutta
                        # Segment IDs look like "an1.1:1.1" or "an1.5:0.1"
                        seg_match = re.match(rf'an{nipata}\.(\d+):', seg_id)
                        if seg_match:
                            seg_sutta = int(seg_match.group(1))
                            if seg_sutta == sutta_num:
                                sutta_segments.append(seg)
                    if sutta_segments:
                        data['sc'] = {
                            'segments': sutta_segments,
                            'text': clean_sc_segments(sutta_segments)
                        }
                    break

    return data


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
                combined_text.append(clean_gretil_text(raw_text))
            if combined_text:
                full_text = ' '.join(combined_text)

                # Special handling for Apadāna: split into Thera and Therī sections
                # GRETIL apadana.json contains both sections; split at "THERĪAPADĀNA ATHA"
                # (hyphen removed by clean_gretil_text)
                if gretil_name == 'apadana':
                    theri_marker = re.search(r'THERĪAPADĀNA\s+ATHA', full_text, re.IGNORECASE)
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

    # VRI
    if vri_code:
        vri_file = vri_dir / f"{vri_code}.json"
        if vri_file.exists():
            vri = json.loads(vri_file.read_text())
            raw_text = vri.get('text', '')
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

    return data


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
                'text': clean_gretil_text(raw_text),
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
                'text': clean_gretil_text(raw_text),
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
                    combined_text.append(clean_gretil_text(g.get('text', '')))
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


def get_sn_sutta_ids() -> list:
    """Get all SN sutta IDs from the VRI parsed data."""
    vri_dir = DATA_DIR / "vri-parsed/sn"
    summary_file = vri_dir / "_summary.json"

    if not summary_file.exists():
        return []

    summary = json.loads(summary_file.read_text())
    samyutta_counts = summary.get('samyutta_counts', {})

    sutta_ids = []
    for samyutta, count in sorted(samyutta_counts.items(), key=lambda x: int(x[0])):
        for sutta in range(1, count + 1):
            sutta_ids.append(f"sn{samyutta}.{sutta}")

    return sutta_ids


def load_sutta_data_sn(sutta_id: str) -> dict:
    """Load SN sutta data from all available sources.

    Args:
        sutta_id: Full sutta ID like "sn1.1", "sn12.23"
    """
    data = {}

    # Parse sutta ID
    match = re.match(r'sn(\d+)\.(\d+)', sutta_id)
    if not match:
        return data

    samyutta = int(match.group(1))
    sutta_num = int(match.group(2))

    gretil_dir = DATA_DIR / "gretil-parsed/sn"
    vri_dir = DATA_DIR / "vri-parsed/sn"
    sc_dir = DATA_DIR / "canonical/sn"
    bjt_dir = DATA_DIR / "bjt-parsed/sn"
    thai_dir = DATA_DIR / "thai-parsed/sn"

    # GRETIL - file named like sn1_1.json
    gretil_file = gretil_dir / f"sn{samyutta}_{sutta_num}.json"
    if gretil_file.exists():
        gretil = json.loads(gretil_file.read_text())
        raw_text = gretil.get('text', '')
        data['gretil'] = {
            'text': clean_gretil_text(raw_text),
            'raw_text': raw_text,
            'volume': gretil.get('volume'),
        }

    # VRI - file named like sn1_1.json
    vri_file = vri_dir / f"sn{samyutta}_{sutta_num}.json"
    if vri_file.exists():
        vri = json.loads(vri_file.read_text())
        raw_text = vri.get('text', '')
        data['vri'] = {
            'text': clean_vri_text(raw_text),
            'raw_text': raw_text,
        }

    # BJT - use alignment mapping (BJT file numbering differs from GRETIL)
    bjt_data = load_bjt_via_mapping('sn', sutta_id)
    if bjt_data:
        data['bjt'] = bjt_data

    # Thai - file named like sn1_1.json
    thai_file = thai_dir / f"sn{samyutta}_{sutta_num}.json"
    if thai_file.exists():
        thai = json.loads(thai_file.read_text())
        raw_text = thai.get('text', '')
        data['thai'] = {
            'text': clean_thai_text(raw_text),
            'raw_text': raw_text,
        }

    # SC - file named like sn{samyutta}.json, suttas nested within
    sc_file = sc_dir / f"sn{samyutta}.json"
    if sc_file.exists():
        sc_key = str(sc_file)
        if sc_key not in _sc_file_cache:
            _sc_file_cache[sc_key] = json.loads(sc_file.read_text())
        sc_data = _sc_file_cache[sc_key]
        # Find the specific sutta by ID
        for sutta in sc_data.get('suttas', []):
            if sutta.get('id') == sutta_id:
                segments = sutta.get('segments', [])
                data['sc'] = {
                    'segments': segments,
                    'text': clean_sc_segments(segments)
                }
                break

    return data


def load_sutta_data(nikaya: str, sutta_num: int) -> dict:
    """Load sutta data from all available sources."""
    data = {}

    gretil_dir = DATA_DIR / f"gretil-parsed/{nikaya}"
    vri_dir = DATA_DIR / f"vri-parsed/{nikaya}"
    sc_dir = DATA_DIR / f"canonical/{nikaya}"
    bjt_dir = DATA_DIR / f"bjt-parsed/{nikaya}"
    thai_dir = DATA_DIR / f"thai-parsed/{nikaya}"

    # GRETIL
    gretil_file = gretil_dir / f"{nikaya}{sutta_num}.json"
    if gretil_file.exists():
        gretil = json.loads(gretil_file.read_text())
        raw_text = gretil.get('text', '')
        data['gretil'] = {
            'text': clean_gretil_text(raw_text),
            'raw_text': raw_text,
            'volume': gretil.get('volume'),
        }

    # VRI
    vri_file = vri_dir / f"{nikaya}{sutta_num}.json"
    if vri_file.exists():
        vri = json.loads(vri_file.read_text())
        raw_text = vri.get('text', '')
        data['vri'] = {
            'text': clean_vri_text(raw_text),
            'raw_text': raw_text,
        }

    # BJT
    bjt_file = bjt_dir / f"{nikaya}{sutta_num}.json"
    if bjt_file.exists():
        bjt = json.loads(bjt_file.read_text())
        raw_text = bjt.get('text', '')
        data['bjt'] = {
            'text': clean_bjt_text(raw_text),
            'raw_text': raw_text,
        }

    # Thai
    thai_file = thai_dir / f"{nikaya}{sutta_num}.json"
    if thai_file.exists():
        thai = json.loads(thai_file.read_text())
        raw_text = thai.get('text', '')
        data['thai'] = {
            'text': clean_thai_text(raw_text),
            'raw_text': raw_text,
        }

    # SC
    sc_file = sc_dir / f"{nikaya}{sutta_num}.json"
    if sc_file.exists():
        sc = json.loads(sc_file.read_text())
        segments = sc.get('segments', [])
        data['sc'] = {
            'segments': segments,
            'text': clean_sc_segments(segments)
        }

    return data


# ==================== Concordance (optional, from the data branch) ====================

_concordances = {}


def load_concordance(collection: str) -> dict:
    """Optional witness-to-PTS concordance: data/alignment/<coll>_concordance.json.

    Format: {"mappings": {"<pts text id>": {"sc": [...], "vri": [...],
    "bjt": [...], "thai": [...]}}}. For vri/bjt/thai the values are file stems
    in that witness's parsed directory for the collection (texts concatenated
    in the given order); for sc they are SuttaCentral text ids. An empty list
    means "this witness has no text for this unit". Witnesses not listed keep
    the default file selection. If the file is absent, nothing changes.
    """
    if collection not in _concordances:
        f = DATA_DIR / "alignment" / f"{collection}_concordance.json"
        _concordances[collection] = json.loads(f.read_text()).get("mappings", {}) if f.exists() else {}
    return _concordances[collection]


_PARSED_DIRS = {"vri": "vri-parsed", "bjt": "bjt-parsed", "thai": "thai-parsed"}
_CLEANERS = {"vri": lambda t: clean_vri_text(t), "bjt": lambda t: clean_bjt_text(t),
             "thai": lambda t: clean_thai_text(t)}


def _sc_segments_by_id(collection: str, sc_id: str):
    base = DATA_DIR / "canonical" / collection
    m = re.match(r"([a-z]+)(\d+)", sc_id)
    cands = [base / f"{sc_id}.json"]
    if m and collection in ("sn", "an"):
        cands.append(base / f"{m.group(1)}{m.group(2)}.json")
    for f in cands:
        if not f.exists():
            continue
        key = str(f)
        if key not in _sc_file_cache:
            _sc_file_cache[key] = json.loads(f.read_text())
        d = _sc_file_cache[key]
        if "segments" in d and f.stem == sc_id:
            return d["segments"]
        for s in d.get("suttas", []):
            if s.get("id") == sc_id:
                return s.get("segments", [])
    return None


def apply_concordance(collection: str, text_id: str, data: dict) -> dict:
    """Override witness file selection with the concordance, if one is present."""
    entry = load_concordance(collection).get(text_id)
    if not entry:
        return data
    for w, files in entry.items():
        if w in _PARSED_DIRS:
            texts = []
            for stem in files:
                f = DATA_DIR / _PARSED_DIRS[w] / collection / f"{stem}.json"
                if f.exists():
                    texts.append(json.loads(f.read_text()).get("text", ""))
            if texts:
                raw = " ".join(texts)
                data[w] = {"text": _CLEANERS[w](raw), "raw_text": raw, "files": list(files)}
            else:
                data.pop(w, None)
        elif w == "sc":
            segs = []
            for sid in files:
                segs.extend(_sc_segments_by_id(collection, sid) or [])
            if segs:
                data["sc"] = {"segments": segs, "text": clean_sc_segments(segs), "ids": list(files)}
            else:
                data.pop("sc", None)
    return data


# ==================== Collation of one text ====================

def sc_token_segments(segments: list):
    """SC segment id of every SC token (same tokenization as the joined text)."""
    ids = []
    for seg in segments:
        sid = seg.get("id", "")
        if is_sc_heading(sid) or not seg.get("pali"):
            continue
        ids.extend([sid] * len(core.tokenize_witness(seg["pali"], "sc")))
    return ids


PAGE_COLLECTION = {"dn": "D", "mn": "M", "sn": "S", "an": "A"}


def collate_loaded(text_id: str, collection: str, data: dict) -> dict:
    """Collate the loaded witness texts of one unit."""
    data = apply_concordance(collection, text_id, data)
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
    if "sc" in present and present["sc"].get("segments"):
        sc_segments = sc_token_segments(present["sc"]["segments"])
        if len(sc_segments) != len(toks.get("sc", [])):
            sc_segments = None
    prefix = ""
    vol = present["pts"].get("volume")
    if collection in PAGE_COLLECTION and vol:
        prefix = f"{PAGE_COLLECTION[collection]} {roman(vol)} "
    res = core.collate_tokens(toks, base="pts", dpd=get_dpd(), sc_segments=sc_segments,
                              page_prefix=prefix)
    return {
        "schema": "collation/2",
        "algorithm_version": core.ALGORITHM_VERSION,
        "id": text_id,
        "collection": collection,
        "base": "pts",
        "witnesses": res["witnesses"],
        "sigla": {w: core.SIGLA[w] for w in res["witnesses"]},
        "word_counts": {w: len(toks[w]) for w in res["witnesses"]},
        "pts_page_breaks": len(toks["pts"].page_breaks),
        "alignment": res["alignment"],
        "stats": res["stats"],
        "apparatus": res["apparatus"],
    }


# Compatibility entry points (same signatures as before; no cap parameter).

def collate_sutta(nikaya: str, sutta_num: int) -> dict:
    return collate_loaded(f"{nikaya}{sutta_num}", nikaya, load_sutta_data(nikaya, sutta_num))


def collate_sutta_sn(sutta_id: str) -> dict:
    return collate_loaded(sutta_id.replace(".", "_"), "sn", load_sutta_data_sn(sutta_id))


def collate_sutta_an(sutta_id: str) -> dict:
    return collate_loaded(sutta_id.replace(".", "_"), "an", load_sutta_data_an(sutta_id))


def collate_text_kn(sc_abbrev, gretil_name, vri_code, bjt_name=None, thai_name=None) -> dict:
    if gretil_name is None:
        return {"error": "Missing PTS (GRETIL) source"}
    data = load_text_data_kn(sc_abbrev, gretil_name, vri_code, bjt_name=bjt_name, thai_name=thai_name)
    return collate_loaded(sc_abbrev, "kn", data)


def collate_text_vinaya(name, gretil_name, vri_codes, sc_name=None, bjt_name=None, thai_name=None) -> dict:
    data = load_text_data_vinaya(name, gretil_name, vri_codes, sc_name, bjt_name, thai_name)
    return collate_loaded(name, "vinaya", data)


def collate_text_abhidhamma(name, gretil_name, vri_codes, sc_name=None, bjt_name=None, thai_name=None) -> dict:
    data = load_text_data_abhidhamma(name, gretil_name, vri_codes, sc_name, bjt_name, thai_name)
    return collate_loaded(name, "abhidhamma", data)


# ==================== Running whole collections ====================

COLLECTIONS = ("dn", "mn", "sn", "an", "kn", "vinaya", "abhidhamma")


def collection_jobs(collection: str) -> list:
    """[(text_id, function, args)] for every unit of a collection."""
    if collection in ("dn", "mn"):
        return [(f"{collection}{i}", collate_sutta, (collection, i))
                for i in range(1, NIKAYAS[collection][1] + 1)]
    if collection == "sn":
        return [(s.replace(".", "_"), collate_sutta_sn, (s,)) for s in get_sn_sutta_ids()]
    if collection == "an":
        return [(s.replace(".", "_"), collate_sutta_an, (s,)) for s in get_an_sutta_ids()]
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
