"""Shared helpers for the DPD-example lemma gold set (gold-dpd/).

Nothing here reads or imports lemmatizer code; the corpus is only read as data.
"""
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # gold-dpd/
CACHE = ROOT / "cache"
V1_CORPUS = Path.home() / "pali-canon/data/lemmatized"
DPD_DB = Path.home() / "pali-canon/data/dpd/dpd.db"

VOWELS = "aāiīuūeo"
PALI_LETTERS = set("aāiīuūeokgṅcjñṭḍṇtdnpbmyrlvshḷṃ")
NASAL_BEFORE_NONVOWEL = re.compile(r"[ṃṅñṇnm](?=[^aāiīuūeo]|$)")
HOMONYM = re.compile(r"\s+\d+(\.\d+)?$")


def nfc(s):
    return unicodedata.normalize("NFC", s or "")


def letters(w):
    """Lower-case Pāli letters only (drops apostrophes, hyphens, punctuation)."""
    w = nfc(w).lower().replace("ṁ", "ṃ").replace("ŋ", "ṃ")
    return "".join(ch for ch in w if ch in PALI_LETTERS)


def key(w):
    """Matching key: letters only, any nasal before a non-vowel or at word end
    collapsed to 'M' (ṃ/ṅ/ñ/n/m spelling differs between CST and SC)."""
    return NASAL_BEFORE_NONVOWEL.sub("M", letters(w))


def clean_lemma(lemma_1):
    return HOMONYM.sub("", lemma_1 or "").strip()


# --------------------------------------------------------------------------
# DPD source abbreviation -> corpus group(s)
# --------------------------------------------------------------------------
# A group is a list of corpus files (relative to the corpus dir).
SOURCE_GROUPS = {
    "DN": ["dn/*"], "MN": ["mn/*"], "SN": ["sn/*"], "AN": ["an/*"],
    "VIN": ["vinaya/*"],            # incl. "VIN PAT ..." (Pātimokkha)
    "BHI": ["vinaya/*"],            # "BHI VIN..." Bhikkhunīvibhaṅga
    "SNP": ["kn/snp.json"], "TH": ["kn/thag.json"], "THI": ["kn/thig.json"],
    "DHP": ["kn/dhp.json"], "JA": ["kn/ja.json"], "UD": ["kn/ud.json"],
    "ITI": ["kn/iti.json"], "APA": ["kn/tha-ap.json"], "API": ["kn/thi-ap.json"],
    "VV": ["kn/vv.json"], "PV": ["kn/pv.json"], "KHP": ["kn/kp.json"],
    "BV": ["kn/bv.json"], "CP": ["kn/cp.json"],
    "NIDD": ["kn/mnd.json", "kn/cnd.json"],
    "MIL": ["kn/mil.json"], "PM": ["kn/ps.json"], "NP": ["kn/ne.json"],
    "PTP": ["kn/pe.json"],
    "KV": ["abhidhamma/kathavatthu.json"], "VIBH": ["abhidhamma/vibhanga.json"],
    "DhS": ["abhidhamma/dhammasangani.json"], "DHS": ["abhidhamma/dhammasangani.json"],
    "PP": ["abhidhamma/puggalapannatti.json"],
}
SOURCE_NAMES = {
    "DN": "Dīghanikāya", "MN": "Majjhimanikāya", "SN": "Saṃyuttanikāya",
    "AN": "Aṅguttaranikāya", "VIN": "Vinaya", "BHI": "Vinaya (Bhikkhunīvibhaṅga)",
    "SNP": "Suttanipāta", "TH": "Theragāthā", "THI": "Therīgāthā", "DHP": "Dhammapada",
    "JA": "Jātaka (verses)", "UD": "Udāna", "ITI": "Itivuttaka", "APA": "Therāpadāna",
    "API": "Therī-apadāna", "VV": "Vimānavatthu", "PV": "Petavatthu",
    "KHP": "Khuddakapāṭha", "BV": "Buddhavaṃsa", "CP": "Cariyāpiṭaka",
    "NIDD": "Niddesa", "MIL": "Milindapañha", "PM": "Paṭisambhidāmagga",
    "NP": "Nettippakaraṇa", "PTP": "Peṭakopadesa", "KV": "Kathāvatthu",
    "VIBH": "Vibhaṅga", "DhS": "Dhammasaṅgaṇī", "DHS": "Dhammasaṅgaṇī",
    "PP": "Puggalapaññatti",
}
# Abbreviations that are not canonical texts in the corpus (with reason).
UNMAPPABLE = {
    "": "no source given",
    "kacc": "Kaccāyana grammar", "b": "Bālāvatāra grammar", "padar": "Padarūpasiddhi grammar",
    "saddan": "Saddanīti grammar", "PRS": "grammar (taddhita examples; Payogasiddhi?)",
    "AP": "Abhidhānappadīpikā (lexicon)", "VISM": "Visuddhimagga (not in corpus)",
    "buddhavandana": "devotional text", "Trad": "traditional verse",
    "ADhM": "post-canonical Abhidhamma text", "PAT": "Pātimokkha preliminaries (pubbakicca)",
    "KVA": "Kathāvatthu commentary",
}
COLLECTION_OF = {  # for reporting
    "DN": "DN", "MN": "MN", "SN": "SN", "AN": "AN", "VIN": "Vinaya", "BHI": "Vinaya",
    "KV": "Abhidhamma", "VIBH": "Abhidhamma", "DhS": "Abhidhamma", "DHS": "Abhidhamma",
    "PP": "Abhidhamma",
}


def source_prefix(source):
    s = (source or "").strip()
    m = re.match(r"([A-Za-z]+)", s)
    return m.group(1) if m else ""


def classify_source(source):
    """-> (prefix, status, info). status: 'canon' | 'commentary' | 'unmappable'."""
    p = source_prefix(source)
    if p in SOURCE_GROUPS:
        return p, "canon", SOURCE_GROUPS[p]
    if p in UNMAPPABLE:
        return p, "unmappable", UNMAPPABLE[p]
    # aṭṭhakathā (…a), ṭīkā (…t), nissaya/anuṭīkā (…nt)
    for suf, what in (("nt", "anuṭīkā"), ("a", "aṭṭhakathā"), ("t", "ṭīkā")):
        base = p[: -len(suf)]
        if p.endswith(suf) and (base in SOURCE_GROUPS or base in ("VINa", "ADh", "DPH", "VA", "VIN", "VISM", "KHP", "KP", "AP", "DhS", "THI")
                                 or base.upper() in SOURCE_GROUPS):
            return p, "commentary", f"{what} on {base}"
    return p, "unmappable", "unrecognized abbreviation"


def collection_of(prefix):
    return COLLECTION_OF.get(prefix, "KN" if prefix in SOURCE_GROUPS else "other")


def cited_unit(source):
    """Best-guess SC unit id prefix for a citation (tie-break only)."""
    s = (source or "").strip()
    m = re.match(r"(DN|MN)(\d+)", s)
    if m:
        return f"{m.group(1).lower()}{m.group(2)}"
    m = re.match(r"(SN|AN)(\d+)\.(\d+)", s)
    if m:
        return f"{m.group(1).lower()}{m.group(2)}.{m.group(3)}"
    return None


# --------------------------------------------------------------------------
# Corpus reading
# --------------------------------------------------------------------------
def iter_units(obj, path_ids=()):
    """Yield (unit_id, segments) from any nesting (segments / suttas / items)."""
    if isinstance(obj, dict):
        if "segments" in obj:
            yield obj.get("id"), obj["segments"]
        for k, v in obj.items():
            if k != "segments" and isinstance(v, (dict, list)):
                yield from iter_units(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from iter_units(v)


def corpus_files(corpus_dir, patterns):
    out = []
    for p in patterns:
        out.extend(sorted(Path(corpus_dir).glob(p)))
    return [f for f in out if f.suffix == ".json" and not f.name.startswith("_")]


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]
