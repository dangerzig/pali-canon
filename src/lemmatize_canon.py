#!/usr/bin/env python3
"""
Lemmatize the entire Pāli Canon using the Digital Pali Dictionary.

Processes all canonical files and creates lemmatized versions with:
- Word-level tokenization
- Lemma (dictionary headword)
- Part of speech
- Verbal root (where applicable)
- Sandhi decomposition for compound words
"""

import argparse
import csv
import json
import re
import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Optional

DATA_DIR = Path(__file__).parent.parent / "data"
CANONICAL_DIR = DATA_DIR / "canonical"
LEMMATIZED_DIR = DATA_DIR / "lemmatized"
DPD_DB = DATA_DIR / "dpd/dpd.db"
SANDHI_RULES_FILE = DATA_DIR / "dpd/sandhi_rules.tsv"
DPPN_FILE = DATA_DIR / "dppn/proper_names.json"

# Import custom lemmas for words not in DPD
try:
    from pali.custom_lemmas import get_custom_lemma
except ImportError:
    # Fallback for running script directly
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from custom_lemmas import get_custom_lemma

# Common enclitics/particles that join via sandhi
SANDHI_PARTICLES = {
    'ca': {'lemma': 'ca', 'pos': 'ind'},      # and
    'pi': {'lemma': 'api', 'pos': 'ind'},     # also, even
    'pī': {'lemma': 'api', 'pos': 'ind'},     # also (lengthened)
    'va': {'lemma': 'va', 'pos': 'ind'},      # or, like
    'vā': {'lemma': 'vā', 'pos': 'ind'},      # or
    # The quotative clitic has one lemma, iti, wherever it occurs (free-
    # standing ti, DPD's host + iti deconstructions, and these particle
    # splits). Lemmatizer v1 recorded 'ti' here.
    'ti': {'lemma': 'iti', 'pos': 'ind'},     # quotation marker
    'tī': {'lemma': 'iti', 'pos': 'ind'},     # quotation (lengthened)
    'tu': {'lemma': 'tu', 'pos': 'ind'},      # but
    'tū': {'lemma': 'tu', 'pos': 'ind'},      # but (lengthened)
}

# Short pronoun variants (with -n/-m instead of -ṃ)
SHORT_PRONOUN_VARIANTS = {
    'm': {'lemma': 'ahaṃ', 'pos': 'pron'},         # accusative of ahaṃ (single letter)
    'man': {'lemma': 'ahaṃ', 'pos': 'pron'},       # accusative of ahaṃ
    'maṃ': {'lemma': 'ahaṃ', 'pos': 'pron'},       # accusative of ahaṃ
    'tan': {'lemma': 'so', 'pos': 'pron'},         # accusative neuter of so
    'taṃ': {'lemma': 'so', 'pos': 'pron'},         # accusative neuter of so
    'yan': {'lemma': 'ya', 'pos': 'pron'},         # accusative neuter of ya
    'yaṃ': {'lemma': 'ya', 'pos': 'pron'},         # accusative neuter of ya
    'kin': {'lemma': 'kiṃ', 'pos': 'pron'},        # accusative of kiṃ
    'kiṃ': {'lemma': 'kiṃ', 'pos': 'pron'},        # accusative of kiṃ
}

# Sandhi patterns ending in -ñcā (word + ṃ + ca with lengthening)
# e.g., abhisamparāyañcā = abhisamparāyaṃ + ca
SANDHI_NCA_PATTERN = re.compile(r'^(.+)ñcā$')

# Pre-compiled regex patterns for tokenization and normalization
HTML_TAG_PATTERN = re.compile(r'<[^>]+>')
PALI_TOKEN_PATTERN = re.compile(r'[^a-zA-ZāīūṭḍṇṅñṃḷĀĪŪṬḌṆṄÑṂḶ]+')
LEMMA_VERSION_PATTERN = re.compile(r'\s+\d+(\.\d+)?$')

# English words that appear in SuttaCentral placeholder segments
# These should be skipped during lemmatization (marked as 'eng')
ENGLISH_WORDS = {
    'on', 'display', 'title', 'of', 'section', 'only',  # "On Display: Title of Section Only"
}

# Metrical lengthening: long vowel → short vowel
METRICAL_NORMALIZATIONS = {
    'ā': 'a',
    'ī': 'i',
    'ū': 'u',
}

# Short vowel → its long counterpart (forward sandhi of the quotative clitic).
# Only short vowels are looked up here (the long-vowel branch in
# _iti_surface_forms does not lengthen), so no long-vowel keys are needed.
VOWEL_LENGTHEN = {'a': 'ā', 'i': 'ī', 'u': 'ū'}

# DPD part-of-speech tags for FINITE verbs. A finite verb is a complete word,
# not host + clitic, so DPD's "host + iti" deconstruction of one (jānāti ->
# jānaṃ + iti) is spurious. Also used to pick the verb reading of a homograph
# whose first-listed headword is a non-verb (jānāti listed under adj `ja`).
FINITE_VERB_POS = {"pr", "aor", "fut", "imp", "opt", "cond", "perf", "imperf"}

# Pronoun patterns that fuse with verbs
# Pattern: (prefix_to_remove, replacement_for_word, pronoun_info)
# First person verb ending normalizations (metrical lengthening)
VERB_ENDING_NORMALIZATIONS = [
    ('āmā', 'āma'),   # 1st person plural -āmā → -āma
    ('āmī', 'āmi'),   # 1st person singular -āmī → -āmi
    ('essāmī', 'essāmi'),  # future 1sg
    ('issāmī', 'issāmi'),  # future 1sg
    ('essāmā', 'essāma'),  # future 1pl
    ('issāmā', 'issāma'),  # future 1pl
]

# Minimum word length to attempt compound splitting
# Shorter words are unlikely to be decomposable compounds
MIN_COMPOUND_LENGTH = 15
MIN_COMPOUND_PART_LEN = 4

# Known compound decompositions (jhāna compounds, etc.)
KNOWN_COMPOUNDS = {
    'paṭhamajhāna': ['paṭhama', 'jhāna'],
    'dutiyajhāna': ['dutiya', 'jhāna'],
    'tatiyajhāna': ['tatiya', 'jhāna'],
    'catutthajhāna': ['catuttha', 'jhāna'],
}

# Title/chapter patterns (vagga, vatthu endings are proper nouns)
TITLE_PATTERNS = [
    (re.compile(r'vaggo$'), 'vagga'),      # chapter title (masculine nominative)
    (re.compile(r'vagga$'), 'vagga'),      # chapter title (stem)
    (re.compile(r'vatthu$'), 'vatthu'),    # story title
]

# Apadāna title patterns: [name]thera/therī + apadāna
APADANA_PATTERN = re.compile(r'^(.+?)(thera|therī|therassa|therassā)(apadāna|apadānaṃ)$')

# Causative/intensive verb patterns for metrical variants
# These verbs have -ay-/-e- causative infix before -itvā/-etvā
CAUSATIVE_ABSOLUTIVE_PATTERNS = [
    # -ayitvā → look up base with -eti (causative)
    (re.compile(r'(.+)ayitvā$'), r'\1eti'),
    # -etvā → look up base with -eti
    (re.compile(r'(.+)etvā$'), r'\1eti'),
    # -āpetvā → look up base with -āpeti (causative)
    (re.compile(r'(.+)āpetvā$'), r'\1āpeti'),
]

# Common case endings that might appear at the end of compounds
CASE_ENDINGS = ['assa', 'ānaṃ', 'ena', 'āya', 'ssa', 'aṃ', 'ehi', 'āsu', 'esu', 'ā']


# =============================================================================
# Lemmatizer v2: choosing among DPD readings
# =============================================================================
#
# v1 took DPD's first-listed headword for a form. v2 builds the full set of
# readings and chooses among them with four rules, each switchable for
# blast-radius measurement (docs/lemmatizer_v2_report.md):
#
#   "forms"     Rule 1. A DPD *form headword* (stem starting "!", grammar such
#               as "masc, voc pl of bhikkhu") is an inflected form of another
#               lemma, not a lemma. Its reading resolves to the headword it is
#               a form of (bhikkhave -> bhikkhu, bhagavato -> bhagavant).
#   "free"      Rule 2. Readings that cannot stand as a free word (grammar
#               "in comps"; pos letter, prefix, suffix, root, conjugational
#               sign, verbal ending) are demoted for free-standing tokens. They
#               stay available when nothing else is (and are never demoted for
#               sandhi/compound components).
#   "priors"    Rule 3. Among the remaining readings, choose the lemma with
#               the highest corpus-estimated prior (EM over the whole canon,
#               see estimate_lemma_priors), weighted for citation spellings
#               (CITATION_WEIGHT), moving away from DPD's first reading only
#               by PRIOR_MARGIN; ties go to DPD's order. The prior table is
#               data/lemmatizer/lemma_priors_v2.json (--estimate-priors).
#   "overrides" A short, documented list (READING_OVERRIDES) for forms whose
#               DPD readings counts cannot settle.
#
# Lemmatizer(rules=frozenset()) reproduces v1 exactly.

LEMMATIZER_VERSION = "2.5"
V2_RULES = frozenset({"forms", "free", "priors", "overrides"})
# Lemmatizer v2.1 (code review of 20 Nov 2026, fixes B1-B6). Each fix
# is a rule so its effect can be measured; Lemmatizer(rules=V2_RULES) still
# reproduces v2 (given v2's prior table) and rules=frozenset() reproduces v1.
#   "splits"          B1: a whole-word DPD headword spelled like the form
#                     beats a deconstruction; among several deconstructions,
#                     prefer one the sandhi rules reconstruct, then the one
#                     whose weakest part has the most prior mass (margin 2).
#   "function_words"  B2: overrides for no (particle) and va.
#   "comp_overrides"  B3: READING_OVERRIDES apply to components too.
#   "comp_free"       B4: letters, verbal endings, conjugational signs,
#                     roots, and suffixes are demoted inside components.
#   "copula"          B5: fused -asmi/-amhi/-osmi/-omhi is the copula atthi.
#   "low"             B6: a free token whose only readings are non-free tries
#                     its metrical base (cā -> ca ind).
V21_FIXES = frozenset({"splits", "function_words", "comp_overrides", "comp_free",
                       "copula", "low"})
V21_RULES = V2_RULES | V21_FIXES
# Lemmatizer v2.2 (six residual errors found after an evaluation of v2.1).
#   "context"        token-level rules after type-level lemmatization (see
#                    Lemmatizer._apply_context_rules): sati as the locative
#                    absolute of atthi; te as the 2nd person pronoun.
#   "v22_overrides"  assaṃ -> atthi (optative 1st sg "I would be").
#   "splits2"        choosing among DPD's splits compares every candidate
#                    with DPD's first (not greedily), prefers the candidate
#                    sharing most parts with it, and counts na + X rebuilt as
#                    anX (X vowel-initial) as a reconstruction (anajjavo =
#                    na + ajjava).
V22_FIXES = frozenset({"context", "v22_overrides", "splits2"})
V22_RULES = V21_RULES | V22_FIXES
# v2.3 (a second code review) changed code behind the v2.2 rules; it adds no rule.
# Lemmatizer(rules=V23_RULES) with the v2.3 prior table (git show
# d95d9e81d:data/lemmatizer/lemma_priors_v2.json) reproduces v2.3.
V23_RULES = V22_RULES
# Lemmatizer v2.4 (fixes from an error analysis).
#   "variants"   spelling-variant headwords (thīnamiddha/thinamiddha,
#                saṃkilesa/saṅkilesa) are one lemma: the canonical spelling
#                of their group in data/lemmatizer/lemma_variant_groups.json
#                (scripts/build_lemma_variant_groups.py; see
#                variant_pair_reason), for free tokens, components, and so
#                for the EM candidate sets and the prior table.
#   "names"      right after a form of āyasmant, right before nāma, or
#                right before a singular title noun (tisso bhikkhu), a DPD
#                proper-name reading ("name of ...") is preferred.
#   "agent"      -tā before a singular form of hoti is the agent noun in
#                -tar (bhāsitā hoti -> bhāsitar), where DPD offers one.
#   "verbforms"  ehi is the imperative of eti (override); an -ehi form
#                before tvaṃ or a singular vocative is the imperative; a
#                split part in -nti before iti is the 3rd plural verb.
#   "assu"       bare assu/assū: assu "tear" next to bodily fluids or
#                weeping, otherwise the optative of atthi.
#   "nana"       readings DPD marks "prefix" (na 4) are not free words
#                (nānaṃ -> nāna "different"); nanahetu = na + na + hetu.
V24_FIXES = frozenset({"variants", "names", "agent", "verbforms", "assu", "nana"})
V24_RULES = V23_RULES | V24_FIXES
# Lemmatizer v2.5 (fixes from a code review of v2.4). V25_RULES is the
# default; Lemmatizer(rules=V24_RULES) with the v2.4 prior table (git show
# 59d4ae2c9:data/lemmatizer/lemma_priors_v2.json) reproduces v2.4.
#   "respell"           replaces "variants". The readings, the EM candidate
#                       sets, the prior table, and every choice (type level
#                       and context rules) are made on DPD's own spellings,
#                       exactly as without variant groups; only then is the
#                       chosen lemma of each free token and component respelled
#                       to its group's canonical spelling (Lemmatizer.
#                       _respell_tokens). A respelling cannot move any other
#                       choice, and each change it makes stays inside one
#                       group. A lemma and pos are respelled only if every DPD
#                       headword with that lemma and pos is in the same group
#                       (otherwise the reading does not say which homonym it is).
#   "variant_identity"  the groups for "respell" also pass the identity guard
#                       of variant_pair_reason (identity=True): equal compound
#                       constituents, and a shared gloss word that is not
#                       generic ("various kinds of ..."). Without it, "respell"
#                       uses the v2.4 table.
#   "names_agree"       the names rule checks agreement: the name reading's
#                       gender must be one the surface form has, and fit a
#                       feminine or masculine noun that follows; "X nāma"
#                       needs nāma right after X and is not a name when X is
#                       explained (repeated) in the same or the next segment
#                       (the Vinaya's word commentary: "visāṇaṃ nāma ... yaṃ
#                       kiñci visāṇaṃ"); a title does not reach across a new
#                       subject; and the imperative jīva in "ciraṃ jīva" is a
#                       verb.
#   "agent_subject"     the agent rule needs a masculine person as subject: a
#                       feminine or neuter subject of hoti in the clause, or an
#                       agent in the instrumental plural before the -tā form
#                       ("aññehi manussehi ñātā hoti"), makes it the participle.
#   "imperative_noun"   an -ehi form before a vocative is the imperative only
#                       if it is not also the instrumental/ablative plural of a
#                       noun DPD offers for it ("kāmehi, bho gotama"). Every such
#                       form in the canon has a noun reading, so in effect only
#                       -ehi before tvaṃ is the imperative (the vocative part
#                       of the v2.4 rule is dropped: no general test kept it
#                       precise; see _imperative_is_noun).
#   "assu_context"      the tear clues of the assu rule are also looked for in
#                       the neighbouring segments (lists of body parts and
#                       fluids given one item per segment), and adjectives of
#                       heat or staining (uṇha, samala) next to assu are clues.
V25_FIXES = frozenset({"respell", "variant_identity", "names_agree", "agent_subject",
                       "imperative_noun", "assu_context"})
V25_RULES = (V24_RULES - {"variants"}) | V25_FIXES
ALL_RULES = V25_RULES | V24_RULES
# v2.3 negation evidence: DPD marks of a negative compound: a construction that starts with
# the prefix na ("na > a + hetu + ka", "na + ..."), and meanings that negate.
NEG_CONSTRUCTION = re.compile(r'\s*na\s*[>+]')
NEG_MEANING = re.compile(r'\s*(not|without|lacking|free from|no|neither|never|absence|'
                         r'devoid)\b|\s*(un|non-?)\w', re.I)
# Root of the copula atthi (B5), as DPD gives it for atthi 1.1.
COPULA_ROOT = "√as 1"  # _root_of() spelling of DPD root key "√as 1"
# B1 exceptions: forms that are DPD headwords but in this corpus are mostly
# the split (filled in from concordance checks; see the v2.1 report).
KEEP_SPLIT: dict[str, str] = {
    # Each entry: the DPD evidence, then a concordance check (corpus contexts
    # of the type, read by hand; not the held-out set). 414 tokens in all.
    "vāti": "DPD lists vāti 2.1 (sandhi, 'or + quote') beside the verb; 18 of "
            "20 random tokens are vā + iti (sallapeyya vāti, sotāpannassa "
            "vāti). 214 tokens.",
    "kodha": "DPD lists kodha 2.1 (sandhi, 'who here'); all 13 tokens are ko + "
             "idha (kodha santusito loke, kodha tarati aṇṇavaṃ).",
    "yodha": "DPD lists yodha 2.1 (sandhi, 'whoever here'); all 8 sampled of 32 "
             "tokens are yo + idha (yodha kāme accatari saṅgaṃ).",
    "mañca": "DPD's lookup lists ahaṃ (maṃ) first and deconstructs maṃ + ca; "
             "mañca 'bed' does not occur as a bare stem in the 8 sampled of 16 "
             "tokens (tañca mañca, parisaṃ mañca toseti).",
    "kañca": "DPD deconstructs kaṃ + ca and lists ka first; the 1 token is "
             "kañca pana sāvakā ('and whom').",
    "neso": "DPD's own grammar for neso is 'masc nom sg of neta', and neta is "
            "'from na eta': DPD analyses the form as na + eso. The split keeps "
            "the negation, which the pronoun neta hides. 87 tokens.",
    "nesā": "As for neso (DPD: 'fem nom sg of neta'). 35 tokens.",
    "nete": "As for neso (DPD: 'masc nom & acc pl of na eta'). 14 tokens.",
    "chāpi": "DPD's headword chāpi (fem) has no meaning_1, only meaning_2 "
             "'young of an animal; chick'; DPD deconstructs cha + api 'six "
             "also', which fits both tokens.",
}
# DPD compounds that are phrases rather than words: compound verbs ("comp vb",
# pāsādamāruyha, dukkhamanveti) and adverbial phrase compounds ("ind ...
# comp", yaṃatthāya). Their split is the analysis. Ordinary compounds such as
# the numeral asīti ("card, fem sg, comp") stay whole words.
def is_phrase_compound(pos: Optional[str], grammar: Optional[str]) -> bool:
    grammar = grammar or ''
    return bool(re.search(r'\bcomp vb\b', grammar)
                or (pos == 'ind' and re.search(r'\bcomp\b', grammar)))
# B1: a later split replaces DPD's first only if its weakest part's lemma has
# at least PRIOR_MARGIN x max(first's weakest, MIN_SPLIT_MASS) tokens of prior
# mass, so splits are not switched on a handful of tokens (gamissāmā).
MIN_SPLIT_MASS = 100.0
# v2.2 context rules: DPD analysis pos values ignored, finite tenses, and the
# relative pronoun forms that make te a correlative ("ye ... te").
CONTEXT_JUNK_POS = frozenset({"letter", "ve", "root", "cs", "prefix", "suffix"})
CONTEXT_FINITE = frozenset({"pr", "imp", "opt", "aor", "fut", "cond", "imperf", "perf"})
CONTEXT_RELATIVES = frozenset({"ye", "yā", "yāni"})
# Common words of address that DPD analyses as indeclinables (āvuso) or also
# as other cases (bhante: also loc of bhanta; bho: also nom of bhavant).
ADDRESS_WORDS = frozenset({"āvuso", "bhante", "bho", "ambho", "mārisa", "bhadante",
                           "samma", "amma", "tāta"})
# The quotative clitic as the tokenizer leaves it after a closing quote.
QUOTATIVE_WORDS = frozenset({"ti", "tī", "iti"})
# v2.2: parts next to which a split-off assaṃ is the optative "I would be".
ASSAM_NEIGHBOURS = frozenset({"ahaṃ", "ca", "pana", "vata", "nu", "kho", "hi", "ce", "ve",
                              "kira", "tu", "su", "ssu", "iti"})
# Neighbours that do not decide either way (assampi: horse too).
ASSAM_NEUTRAL = frozenset({"pi", "api", "eva", "va"})
# Enclitic particles skipped when looking for the locative before sati
# ("jātiyā kho sati", "kimhi nu kho sati").
CONTEXT_ENCLITICS = frozenset({"kho", "nu", "pana", "hi", "ca", "pi", "api", "tu", "kira", "ve"})
# v2.4 "names": a word right after a form of āyasmant, right before nāma, or
# right before a singular form of one of these nouns ("tisso bhikkhu",
# "vajirāya bhikkhuniyā", "hemavato yakkho") takes a DPD proper-name reading.
NAME_TITLE_LEMMAS = frozenset({"āyasmant"})
NAME_HONORIFIC_LEMMAS = frozenset({
    "bhikkhu", "bhikkhunī", "thera", "therī", "brāhmaṇa", "paribbājaka", "gahapati",
    "upāsaka", "upāsikā", "devaputta", "yakkha", "kumāra", "rāja", "isi", "sāmaṇera",
    "sāmaṇerī", "devatā", "devī", "licchavi", "nāgarāja"})
NAME_MARKERS = frozenset({"nāma", "nāmā"})
# Current readings a name never replaces: function words and verbs; before an
# honorific noun also adjectives and participles, which modify it ("sīlavā
# bhikkhu", "saddhā upāsikā").
NAME_BLOCKED_POS = frozenset({"ind", "pron", "sandhi", "idiom"}) | FINITE_VERB_POS | {"imp", "opt", "cond"}
NAME_BLOCKED_BEFORE_NOUN = frozenset({"adj", "pp", "prp", "ptp", "ordin"})
# Before nāma, participles are the Vinaya's "X nāma Y" definitions
# ("ukkaṭṭhaṃ nāma nāmaṃ", "the superior name"), not names.
NAME_BLOCKED_BEFORE_NAMA = frozenset({"pp", "prp", "ptp"})
NAME_MEANING = re.compile(r'\bname of\b', re.I)
# v2.5 "names_agree": genders of DPD analyses, and the lemma of nāma (which is
# not the referent noun in "nandiyo nāma nāmena").
GENDERS = frozenset({"masc", "fem", "nt"})
NAME_MARKER_LEMMAS = frozenset({"nāma"})
# v2.4 "agent": singular forms of hoti/bhavati (and the optative siyā) after
# which a -tā form is the agent noun in -tar ("bhāsitā hoti", "kattā hoti",
# "katthitā siyā"). Plural honti/bhavanti take the participle ("rakkhitā
# honti", "ñātā honti"), so they are not listed.
AGENT_COPULAS = frozenset({"hoti", "hotu", "ahosi", "ahu", "ahū", "hohiti", "hessati",
                           "hehiti", "homi", "hosi", "bhavati", "bhavatu", "bhaveyya",
                           "siyā", "hotī"})
# v2.4 "verbforms": -ehi imperatives before a vocative or tvaṃ ("āgamehi tvaṃ
# mahānāma", "pasādehi kokālika"), skipping these words.
IMPERATIVE_SKIP = frozenset({"tāva", "dāni", "me"})
IMPERATIVE_ENDING = re.compile(r'eh[iī]$')
# v2.4 "assu": neighbours (lemmas) that make bare assu the noun "tear": bodily
# fluids and parts listed with it, and words of weeping.
ASSU_TEAR_LEMMAS = frozenset({
    "meda", "vasa", "vasā", "lohita", "seda", "kheḷa", "siṅghāṇikā", "lasikā", "mutta",
    "pubba", "pitta", "semha", "thañña", "rudhira", "karīsa", "asuci", "rodati", "rodanta",
    "roditvā", "kandati", "kandanta", "paggharita", "paggharati", "assumukha"})
# Word forms that are the noun itself: the plural assūni, and assumukha
# "tearful". (assū before ti is the lengthened optative: "dummanā assū ti".)
ASSU_TEAR_WORDS = ("assūni", "assumukh")
# v2.5 "assu_context": more clues for the noun: adjectives of heat or staining
# said of tears ("assu ... samalaṃ uṇhaṃ"), and milk, listed with them.
ASSU_CONTEXT_LEMMAS = frozenset({"uṇha", "samala", "khīra"})
ASSU_WINDOW = 3
# v2.4 "nana": DPD grammar marking a grammatical-prefix entry (na 4 "masc,
# prefix": the negative prefix as a grammatical term), not a free word.
PREFIX_GRAMMAR = re.compile(r'\bprefix\b')
# Parts of speech never right as a component lemma (B4). "in comps" readings
# and prefixes stay available in components.
COMPONENT_NON_FREE_POS = frozenset({"letter", "ve", "cs", "root", "suffix"})
# Parts of speech of DPD headwords that are themselves sandhi/idiom entries,
# never a whole-word reading for B1.
MULTIWORD_POS = frozenset({"sandhi", "idiom"})

PRIORS_DIR = DATA_DIR / "lemmatizer"
PRIORS_FILE = PRIORS_DIR / "lemma_priors_v2.json"

# Parts of speech that are never a free-standing word.
NON_FREE_POS = frozenset({"letter", "prefix", "suffix", "root", "cs", "ve"})
IN_COMPS_PATTERN = re.compile(r'\bin comps\b')
# "<case/person ...> of <lemma>" (first occurrence) and "from <lemma>".
FORM_OF_PATTERN = re.compile(r'\bof\s+([^\s,;()]+)')
FORM_FROM_PATTERN = re.compile(r'\bfrom\s+([^\s,;()]+)')
HOMONYM_DIGITS = re.compile(r'\d+$')
# Rule 3 weight for a reading whose DPD headword is spelled exactly like the
# surface form (the surface is a citation form: sayaṃ, ve, icchā, or a form
# headword such as arahaṃ). From the pālifinder design (~/pali-stemmer), where
# CITATION_PRIOR = 3. It multiplies the reading's corpus mass both in the EM
# rounds and in the final choice, so a frequent other lemma still wins
# (dhammā -> dhamma, not the rare fem dhammā).
CITATION_WEIGHT = 3.0
# Rule 3 moves a form away from DPD's first remaining reading only when the
# winner's weighted mass is at least this many times that reading's. DPD
# lists the usual reading first, so its order is itself evidence, and near
# ties (kappe: kappa 612 vs kappeti 677) are where global counts mislead.
PRIOR_MARGIN = 2.0
# Tense/mood headwords get no citation weight: DPD lists many such forms as
# headwords of their own (bhavissati fut, āmantesi aor) beside the verb, and a
# citation bonus would pull them away from the verb DPD lists first.
NO_CITATION_POS = frozenset({"aor", "fut", "opt", "imperf", "cond", "perf", "imp"})
# Nor do plural headwords (khandhā "masc pl of khanda"): they are spelled like
# the nominative plural of their singular twin, so the spelling is no evidence.
PLURAL_HEADWORD = re.compile(r'^(masc|fem|nt),? pl\b')
# Verbal parts of speech (a form of one resolves to a verb headword).
VERBAL_POS = FINITE_VERB_POS | {"imp", "opt", "cond"}
# How far to follow a form headword that points at another form headword.
MAX_FORM_CHAIN = 3

# Surface forms whose DPD readings corpus counts cannot settle. Each entry is
# (lemma, pos, reason); the lemma/pos must be a real DPD headword (checked in
# tests/test_lemmatizer_v2.py). Applied to free-standing tokens only.
READING_OVERRIDES: dict[str, tuple[str, str, str]] = {
    "ti": ("iti", "ind",
           "Free-standing ti is the quotative clitic cut off by the tokenizer "
           "at a closing quotation mark (dhammo'ti). DPD's readings are ti 1 "
           "(numeral 'three', a stem only), ti 2 ('in comps, abbrev of iti') "
           "and ti 3 (verbal ending). DPD's deconstructor already gives iti "
           "for host + ti splits, so iti keeps the two paths consistent."),
    "tī": ("iti", "ind",
           "Metrically lengthened quotative clitic; as for ti."),
    "no": ("no", "ind",
           "B2 (found in code review): DPD's no 1.x (negative/interrogative "
           "particle) is listed before the pronoun forms, but EM gives it zero "
           "mass because the particle never occurs unambiguously. Code review "
           "samples found the particle in 16-17 of 20 tokens across "
           "the canon and 13-15 of 20 in the suttas alone; ahaṃ (1st pl "
           "acc/instr/dat/gen) stays in lemma_alternatives."),
    "va": ("va", "ind",
           "B2 (found in code review): free-standing va is DPD's abbreviation of "
           "eva, iva, or vā (va 1.1-3.1); Rule 3 had moved all 132 tokens to "
           "vāti 'blows', which is never right. Which of the three it stands "
           "for depends on context, so the lemma stays va with eva, iva, and "
           "vā as alternatives."),
    "assaṃ": ("atthi", "opt",
              "v2.2: assaṃ is DPD's assa 3.1 'opt of atthi' "
              "(lookup grammar 'opt 1st sg'), 'I would be' (piyo ca assaṃ, "
              "sotāpanno assaṃ); a concordance check found it in 19 of 20 random "
              "tokens (the other: assa 'horse', acc). Rule 3 had chosen ima "
              "(fem loc sg), never right in the check. ima and assa stay as "
              "alternatives."),
    "ehi": ("eti", "pr",
            "v2.4: ehi is DPD's ehi 'imp 2nd sg of etu', 'come!', "
            "a form of eti. Rule 3 had chosen the pronoun ima (instr pl), which is "
            "spelled imehi in the canon: a concordance check found the imperative in "
            "40 of 40 random tokens (ehi bhikkhū ti, ehi tvaṃ samma, ehi bhante). "
            "ima stays as an alternative."),
    "ve": ("ve", "ind",
           "The emphatic particle ve has no other form, so its only evidence "
           "is its own count, which ties with the verb vāti 'blows' (ve is "
           "listed as one of its forms) within the Rule 3 margin."),
    "sati": ("sati", "fem",
             "sati 'mindfulness' shares every form with the participle santa "
             "(sati = loc sg, 'when there is'), so counts cannot separate them "
             "and EM gives all to santa. Both are frequent (satindriya contexts "
             "vs imasmiṃ sati); only context can decide. Keep DPD's first "
             "reading, as v1 did."),
    "satiṃ": ("sati", "fem", "Accusative of sati; shared with santa as for sati."),
    "satiyā": ("sati", "fem", "Oblique case of sati; shared with santa as for sati."),
    "pe": ("peyyāla", "nt",
           "pe is the editorial abbreviation for peyyāla (elided repetition). "
           "None of DPD's readings of the spelling (pa adj 'in comps', root "
           "pā, letter pa, pāti, peti) is right, and counts cannot tell. "
           "Tokens are also flagged editorial (EDITORIAL_MARKERS) so that "
           "frequency counts and exports leave them out by default."),
    "sato": ("sata", "pp",
             "Decided 2026-11-19: sato is overwhelmingly "
             "sata 'mindful' (pp of sarati), as in sato sampajāno. DPD lists "
             "it first as the pronoun sa and, by mass, Rule 3 picks the "
             "participle santa ('of one who is'); neither is the usual sense. "
             "santa remains in lemma_alternatives."),
}


# Overrides that settle a genuinely context-dependent form: the other DPD
# readings are kept in lemma_alternatives (for ti, pe, and ve they are not
# real alternatives and are dropped).
CONTEXT_DEPENDENT_OVERRIDES = frozenset({"sato", "sati", "satiṃ", "satiyā", "no", "assaṃ",
                                         "ehi"})
# Overrides belonging to the v2.2 "v22_overrides" rule.
V22_OVERRIDES = frozenset({"assaṃ"})
# Overrides belonging to the v2.4 "verbforms" rule.
V24_VERB_OVERRIDES = frozenset({"ehi"})
# Overrides whose alternatives are fixed rather than taken from DPD's pool.
OVERRIDE_ALTERNATIVES: dict[str, list[str]] = {"va": ["eva", "iva", "vā"]}
# Overrides belonging to the v2.1 "function_words" rule (B2).
FUNCTION_WORD_OVERRIDES = frozenset({"no", "va"})

# Free-standing marks of editorial abbreviation rather than words of the text.
# Such tokens keep their lemma but carry {"editorial": <marker>}, and the
# frequency and stats code (lemmatizer stats, pali.vocab) skips them unless
# asked to include them.
EDITORIAL_MARKERS: dict[str, str] = {"pe": "peyyala"}

# Lemma spellings merged into another lemma wherever they occur (free tokens
# and components, and in the prior table): (target lemma, pos, reason).
LEMMA_MERGES: dict[str, tuple[str, str, str]] = {
    "chandas": ("chanda", "masc",
                "Decided 2026-11-19: DPD lists chandas 2.1 "
                "(mano group, 'desire') beside chanda 1 'desire', so chando "
                "and chandaṃ went to chandas. The word gets one lemma, chanda; "
                "the rare chandas 1.1 'metre' is merged too."),
}


# -----------------------------------------------------------------------------
# v2.4 "variants": spelling-variant headwords
# -----------------------------------------------------------------------------
# DPD often has two full headwords for one word, spelled two ways and not
# linked (thīnamiddha / thinamiddha, saṃkilesa / saṅkilesa, paṭinissajati /
# paṭinissajjati), so the corpus split the word's counts between two lemmas.
# scripts/build_lemma_variant_groups.py groups such headwords (see
# variant_pair_reason for the tests) into data/lemmatizer/
# lemma_variant_groups.json; each group's canonical spelling is the one with
# the larger corpus mass. The folds extend the collation's orthographic
# category (collate_variants.normalize_for_comparison: ṁ/ṃ, ṅ/ṃ before k/g)
# to every nasal before a consonant, and add vowel length, gemination, and ḷ/l.
VARIANT_GROUPS_FILE = DATA_DIR / "lemmatizer" / "lemma_variant_groups.json"
# v2.5: the same table built with the identity guard (variant_pair_reason
# identity=True), used by the "respell" rule.
VARIANT_GROUPS_V25_FILE = DATA_DIR / "lemmatizer" / "lemma_variant_groups_v25.json"
_NASALS = frozenset("ṃṅñṇnm")
_VOWELS = frozenset("aāiīuūeo")
_ASPIRABLE = frozenset("kgcjṭḍtdpb")
# Words of a DPD meaning that do not count as shared content.
VARIANT_STOPWORDS = frozenset("""a an the of to and or in on at by for with from as is are be been
being who which that this one ones someone something thing things etc oneself his her its their it
he she they not no gram lit into onto upon""".split())
_NEG_WORDS = re.compile(r"\b(not|without|non|no|un\w+|lacking|free from)\b")
_NUMBER_WORDS = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
    r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|first|second|third|fourth|fifth|sixth|seventh|eighth|"
    r"ninth|tenth|half|\d+\w*)\b")
# Jaccard overlap of meaning words needed for two headwords to be variants.
VARIANT_MIN_OVERLAP = 0.5
# Parts of speech never grouped (not words, or multiword entries).
VARIANT_EXCLUDED_POS = frozenset({"letter", "root", "suffix", "prefix", "cs", "ve",
                                  "sandhi", "idiom"})


def _phonemes(s: str) -> list:
    """Letters of a Pāli word, with aspirates (kh, gh, ...) as single units."""
    out, i = [], 0
    while i < len(s):
        if i + 1 < len(s) and s[i + 1] == 'h' and s[i] in _ASPIRABLE:
            out.append(s[i:i + 2])
            i += 2
        else:
            out.append(s[i])
            i += 1
    return out


def fold_length(s: str) -> str:
    """Vowel length folded: ā/a, ī/i, ū/u."""
    return s.replace('ā', 'a').replace('ī', 'i').replace('ū', 'u')


def fold_l(s: str) -> str:
    """ḷ/l folded."""
    return s.replace('ḷ', 'l')


def fold_nasal(s: str) -> str:
    """Any nasal (ṃ ṅ ñ ṇ n m) before a consonant folded to one sign; before
    a nasal it is dropped (saṃmā / sammā)."""
    ph, out = _phonemes(s.replace('ṁ', 'ṃ')), []
    for j, p in enumerate(ph):
        n = ph[j + 1] if j + 1 < len(ph) else None
        if p in _NASALS and n is not None and n[0] not in _VOWELS:
            if n not in _NASALS:
                out.append('M')
            continue
        out.append(p)
    return ''.join(out)


def fold_gemination(s: str) -> str:
    """A doubled consonant folded to a single one (jj/j, tth/th)."""
    ph, out = _phonemes(s), []
    for j, p in enumerate(ph):
        n = ph[j + 1] if j + 1 < len(ph) else None
        if (p[0] not in _VOWELS and p != 'ṃ' and n is not None
                and (n == p or (len(n) == 2 and n[0] == p))):
            continue
        out.append(p)
    return ''.join(out)


VARIANT_FOLDS = (fold_nasal, fold_length, fold_gemination, fold_l)


def spelling_fold(s: str) -> str:
    """All four spelling folds at once (used for roots and conjugation signs)."""
    return fold_gemination(fold_nasal(fold_l(fold_length(s))))


def one_fold_apart(a: str, b: str) -> bool:
    """True if two spellings differ by one KIND of fold (possibly at several
    places): thīnamiddha/thinamiddha (length), saṃkilesa/saṅkilesa (nasal),
    paṭinissajati/paṭinissajjati (gemination). kāma/kamma need two kinds
    (length and gemination) and are not one fold apart."""
    return a != b and any(f(a) == f(b) for f in VARIANT_FOLDS)


def meaning_words(m: Optional[str]) -> frozenset:
    """Content words of a DPD meaning (lower case, plural -s dropped)."""
    ws = re.findall(r"[a-z]+", (m or '').lower())
    return frozenset(_plural_s(w) for w in ws if w not in VARIANT_STOPWORDS and len(w) > 2)


def _plural_s(w: str) -> str:
    """A gloss word with a plural -s dropped (meaning_words' normalisation)."""
    return w[:-1] if w.endswith('s') and len(w) > 3 else w


# v2.5 variant identity guard: gloss words that show no shared sense when
# they are all two meanings have in common ("various kinds of oppression" /
# "various kinds of illness"), compared after meaning_words' normalisation.
VARIANT_GENERIC_WORDS = frozenset("""various kind kinds of one who is being state act the""".split())
_GENERIC_NORMALISED = frozenset(w[:-1] if w.endswith('s') and len(w) > 3 else w
                                for w in VARIANT_GENERIC_WORDS)


_CONSTRUCTION_ENDINGS = frozenset({"a", "ā", "i", "ī", "u", "ū", "e", "o", "aṃ", "iṃ", "uṃ"})
_STEM_FINAL = re.compile(r'[ṃmnrdtsḷl]$')


def construction_parts(construction: Optional[str]) -> list:
    """The word constituents of a DPD compound construction, as
    (underlying, surface) lists per line; [] when DPD gives no compound
    construction.

    Only lines joining words with "+" count: a line with a root (√) is a
    derivation ("√kul + a" / "√kul + a + ya" show how kula and kulla are
    formed, not different parts), and a line without "+" lists spellings
    ("kiṇāti kināti"). A constituent's underlying shape is the one before the
    first ">" (dvi > dvī: dvi), its surface shape the one after the last
    (na > a: a). Signs are dropped, and so are inserted letters ("[r]"),
    secondary suffixes ("*a"), a bare augment or linking vowel inside the
    line (pa + a + jaha + i, sama + ā + sama), and a final case ending
    ("+ ā", "+ aṃ"). Parts are folded (spelling_fold)."""
    def clean(p):
        return spelling_fold(re.sub(r'[^a-zāīūṭḍṇṅñṃḷ]', '', p.lower()))
    out = []
    for line in (construction or '').split('\n'):
        if '+' not in line or '√' in line:
            continue
        raw = [p.strip() for p in line.split('+')]
        raw = [p for p in raw if p and not p.startswith('*') and not re.fullmatch(r'\[.*\]', p)]
        if len(raw) > 1 and clean(raw[-1].split('>')[0]) in _CONSTRUCTION_ENDINGS_FOLDED:
            raw.pop()
        raw = [p for k, p in enumerate(raw) if not (0 < k < len(raw) - 1 and p in ('a', 'ā'))]
        under = [w for w in (clean(p.split('>')[0]) for p in raw) if w]
        surface = [w for w in (clean(p.split('>')[-1]) for p in raw) if w]
        if len(under) > 1:
            out.append((under, surface))
    return out


_CONSTRUCTION_ENDINGS_FOLDED = frozenset(spelling_fold(e) for e in _CONSTRUCTION_ENDINGS)
# Most letters a derivational suffix adds at the end of one construction
# and not the other (agāra + iya / agāra + *iya; brahmacariya + ka).
CONSTRUCTION_SUFFIX_LETTERS = 5


def _joined(parts: list) -> str:
    """Constituents joined, with niggahīta before a vowel written m as in
    sandhi (adukkhaṃ + asukha = adukkhamasukha)."""
    return re.sub(r'ṃ(?=[aāiīuūeo])', 'm', ''.join(parts))


def constructions_agree(ca: Optional[str], cb: Optional[str]) -> bool:
    """True unless both headwords have a compound construction
    (construction_parts) and no line of one has the same constituents as a
    line of the other (visabhāga + bādha / visabhāga + ābādha differ;
    thīna + middha / thina + middha agree). The same parts up to a
    stem-final consonant (catur/catu, etad/eta), split more finely
    (thīnamiddha + nīvaraṇa / thina + middha + nīvaraṇa; na > a + manussa +
    X / amanussa + X), or with a short derivational suffix more
    (agāra + iya / agāra) agree."""
    la, lb = construction_parts(ca), construction_parts(cb)
    if not la or not lb:
        return True
    def stem(ws):
        return [_STEM_FINAL.sub('', w) or w for w in ws]
    for ux, sx in la:
        for uy, sy in lb:
            if stem(ux) == stem(uy):
                return True
            for x, y in ((_joined(ux), _joined(uy)), (_joined(sx), _joined(sy))):
                short, long_ = sorted((x, y), key=len)
                if long_.startswith(short) and len(long_) - len(short) <= CONSTRUCTION_SUFFIX_LETTERS:
                    return True
    return False


def variant_pair_reason(a: dict, b: dict, identity: bool = False) -> Optional[str]:
    """Why two DPD headwords (dicts with lemma, pos, meaning, root_key,
    root_sign) are NOT spelling variants of one word, or None if they are.

    Variants: same part of speech; lemmas one fold apart (one_fold_apart)
    with the same first letter (an initial ā/a is the prefix ā-: agā "went",
    āgā "came"); if both have roots, the same root and conjugation sign up to
    the folds (blocks causatives and passives: kāriyamāna/kariyamāna,
    labbhati/labhati); meanings that overlap (Jaccard of content words >=
    VARIANT_MIN_OVERLAP, or one meaning empty) and agree on negation, on
    numbers, and on being a proper name (alīna/allīna, satadhā/sattadhā).
    "Empty" means DPD gives no meaning text; a meaning made only of stopwords
    ("oneself") is compared word for word (samaṃ "evenly" / sāmaṃ "oneself").

    identity (v2.5): also require that the two headwords are built from the
    same parts, when DPD gives both a construction (constructions_agree), and
    that the meanings share at least one word that is not a generic gloss
    word (VARIANT_GENERIC_WORDS: "various kinds of ...")."""
    la, lb = a['lemma'], b['lemma']
    if a['pos'] != b['pos']:
        return "pos"
    if not one_fold_apart(la, lb):
        return "spelling"
    if la[0] != lb[0]:
        return "initial"
    if a.get('root_key') and b.get('root_key'):
        ra = re.sub(r'[√\d\s]', '', a['root_key'])
        rb = re.sub(r'[√\d\s]', '', b['root_key'])
        sa = (a.get('root_sign') or '').replace('*', '')
        sb = (b.get('root_sign') or '').replace('*', '')
        if spelling_fold(ra) != spelling_fold(rb) or spelling_fold(sa) != spelling_fold(sb):
            return "root"
    ma, mb = a.get('meaning') or '', b.get('meaning') or ''
    if bool(_NEG_WORDS.search(ma.lower())) != bool(_NEG_WORDS.search(mb.lower())):
        return "negation"
    if (frozenset(_NUMBER_WORDS.findall(ma.lower()))
            != frozenset(_NUMBER_WORDS.findall(mb.lower()))):
        return "number"
    if ('name of' in ma.lower()) != ('name of' in mb.lower()):
        return "name"
    if ma.strip() and mb.strip():
        wa, wb = meaning_words(ma), meaning_words(mb)
        if not (wa and wb):
            # A meaning of stopwords only ("oneself"): compare all its words.
            wa = frozenset(re.findall(r"[a-z]+", ma.lower()))
            wb = frozenset(re.findall(r"[a-z]+", mb.lower()))
        if not wa or not wb or len(wa & wb) / len(wa | wb) < VARIANT_MIN_OVERLAP:
            return "meaning"
        if identity and not {_plural_s(w) for w in wa & wb} - _GENERIC_NORMALISED:
            return "generic"
    if identity and not constructions_agree(a.get('construction'), b.get('construction')):
        return "construction"
    return None


def load_variant_map(path: Path = VARIANT_GROUPS_FILE) -> dict:
    """{DPD headword id: canonical lemma} from the variant-group table ({} if
    absent). Headwords whose spelling is already canonical, and members the
    homonym guard holds apart ("merged": false), are left out."""
    if not path.exists():
        return {}
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    out = {}
    for g in data["groups"]:
        for m in g["members"]:
            if m["lemma"] != g["canonical"] and m.get("merged", True):
                for hid in m["ids"]:
                    out[hid] = g["canonical"]
    return out


def _homonym_order(lemma_1: str) -> tuple:
    """Sort key of a DPD lemma by its homonym number (jāni 1.1 before
    jāni 2.1; no number first)."""
    m = re.search(r'\s+(\d+)(?:\.(\d+))?$', lemma_1 or '')
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)


def load_respell_map(conn, path: Path = VARIANT_GROUPS_V25_FILE) -> tuple:
    """v2.5 "respell": ({(lemma, pos): canonical}, {lemma: canonical}) from a
    variant-group table and the DPD headwords (conn).

    A reading names a lemma and pos, not a headword, so the map is by (lemma,
    pos). It is respelled to C when DPD's MAIN homonym of that lemma and pos
    (the lowest homonym number, then the lowest id) is a merged member of C's
    group, and no headword with that lemma and pos is merged into another
    group (paṭigaṇhāti pr is in two; it keeps its spelling). So saṃkilesa
    (main homonym saṃkilesa 1 "defilement") is respelled saṅkilesa although
    saṃkilesa 2 "darkening" is not in the group, but jāni (main homonym
    jāni 1.1 "loss") is not respelled janī, although jāni 2.1 "wife" is in
    janī's group. A bare lemma (lemma_alternatives carry no pos) is
    respelled under the same test over all its parts of speech."""
    by_id = load_variant_map(path)
    if not by_id:
        return {}, {}
    keys, lemmas = defaultdict(list), defaultdict(list)
    for r in conn.execute("SELECT id, lemma_1, pos FROM dpd_headwords"):
        lemma = clean_lemma(r[1])
        item = (_homonym_order(r[1]), r[0], by_id.get(r[0]))
        keys[(lemma, r[2])].append(item)
        lemmas[lemma].append(item)

    def decide(items):
        targets = {t for _o, _i, t in items if t}
        main = min(items)[2]
        return main if main and len(targets) == 1 else None
    out_keys = {k: c for k, items in keys.items() if (c := decide(items))}
    out_lemmas = {k: c for k, items in lemmas.items() if (c := decide(items))}
    return out_keys, out_lemmas


def clean_lemma(lemma_1: str) -> str:
    """DPD lemma without its homonym number (dhamma 1.01 -> dhamma)."""
    return LEMMA_VERSION_PATTERN.sub('', lemma_1 or '')


def parse_form_target(grammar: str, stem: str, pattern: str) -> list:
    """Candidate spellings of the lemma a DPD form headword is a form of.

    Form headwords have a stem starting with "!" and a grammar string naming
    the lemma: "masc, voc pl of bhikkhu", "opt of adhigacchati", "aor 1st sg
    of anucaṅkami, irreg form of anucaṅkamiṃ" (the FIRST "of X" names the
    lemma; a later "irreg form of" names the regular spelling). Negated forms
    say "of na X" (ajānaṃ: "prp, masc & nt nom sg of na jānanta"), which
    names the a-/an- compound (ajānanta). Comps-only forms say "from X" (ayo:
    "masc, in comps, mano group, from ayas").

    The stem and inflection pattern also spell the lemma ("!*" + "dvi card" ->
    dvi, "!gacch" + "ati pr" -> gacchati). That spelling comes second: it is
    the only one for strings like "pr" or "card, x pl", and the fallback when
    the grammar names a non-headword such as the imperative "gacchatu" or the
    root "√dis". Returns the candidates in that order, without duplicates.
    """
    grammar = grammar or ''
    out = []
    m = FORM_OF_PATTERN.search(grammar)
    if m:
        target = m.group(1)
        if target == 'na':
            neg = re.search(r'\bof\s+na\s+([^\s,;()]+)', grammar)
            if neg:
                base = neg.group(1)
                if base[0] in 'aāiīuūeo':
                    out.append('an' + base)
                else:
                    out.append('a' + base)
                    # a- often geminates the initial (na ṭhāna -> aṭṭhāna)
                    out.append('a' + base[0] + base)
        else:
            out.append(target)
    else:
        m = FORM_FROM_PATTERN.search(grammar)
        if m:
            out.append(m.group(1))
    stem = stem or ''
    words = (pattern or '').split()
    if stem.startswith('!') and words:
        ending = HOMONYM_DIGITS.sub('', words[0])
        spelled = ending if stem == '!*' else stem[1:] + ending
        if spelled and spelled not in out:
            out.append(spelled)
    return out


def is_non_free(pos: Optional[str], grammar: Optional[str]) -> bool:
    """True if a DPD reading cannot be a free-standing word (Rule 2)."""
    return (pos in NON_FREE_POS) or bool(IN_COMPS_PATTERN.search(grammar or ''))


@dataclass(frozen=True)
class Reading:
    """One candidate lemma for a form, in DPD order."""
    lemma: str
    pos: Optional[str]
    root: Optional[str]
    rank: int            # position of the source headword in DPD's list
    demoted: bool = False
    via_form: bool = False
    citation: bool = False  # source headword spelled like the surface form

    @property
    def key(self) -> str:
        return reading_key(self.lemma, self.pos)

    @property
    def prior_key(self) -> str:
        return prior_key(self.lemma, self.pos)

    @property
    def weight(self) -> float:
        return CITATION_WEIGHT if self.citation else 1.0


def prior_key(lemma: str, pos: Optional[str]) -> str:
    """Prior-table key: the lemma, with "|v" for a verb reading.

    Keyed by lemma, not lemma and pos: DPD often lists one word under several
    parts of speech with identical forms (dhamma masc/adj, citta nt/adj), and
    per-pos priors would split such a word's mass and let an unrelated lemma
    win (kappe -> kappeti). Verbs are kept apart so that a noun spelled like
    a verb (atthi "one who has", masc) does not borrow the verb's mass."""
    return f"{lemma}|v" if pos in VERBAL_POS else lemma


def reading_key(lemma: str, pos: Optional[str]) -> str:
    """Identity of a reading: lemma and part of speech (homonym numbers dropped)."""
    return f"{lemma}|{pos or ''}"


def estimate_lemma_priors(observations: dict, max_iter: int = 20000,
                          tol: float = 1e-3) -> tuple[dict, int]:
    """Estimate lemma priors from ambiguous counts by EM.

    observations maps a candidate set to the number of corpus tokens whose
    form has exactly that set of readings. A set is a tuple of reading keys or
    of (key, weight) pairs (weight 1 if absent; CITATION_WEIGHT for a reading
    spelled like the form). Each round, every set shares its tokens among its
    readings in proportion to mass x weight; a reading's new mass is the sum
    of its shares. Unambiguous sets anchor their lemma with their full count.
    This maximises the likelihood sum_S c_S log(sum_{k in S} w_k p_k), which
    is concave in p, so the optimum does not depend on where EM starts (we
    start from an even split of each set); where the optimum is not unique
    (readings that never occur apart), the start decides, deterministically.
    Iteration stops when no mass moves by more than `tol` tokens or after
    max_iter rounds (the canon converges in about 6,200 rounds). Sets and keys are processed in sorted order and
    returned masses are rounded to 3 decimals, so the table is reproducible.

    Returns ({key: expected token count}, rounds).
    """
    def norm(s):
        pairs = {}
        for item in s:
            k, w = (item, 1.0) if isinstance(item, str) else (item[0], float(item[1]))
            pairs[k] = max(w, pairs.get(k, 0.0))
        return tuple(sorted(pairs.items()))
    # Merge duplicate sets that normalising made identical.
    merged: dict = {}
    for s, c in observations.items():
        if s and c > 0:
            key = norm(s)
            merged[key] = merged.get(key, 0) + c
    sets = sorted(merged.items())
    keys = sorted({k for s, _c in sets for k, _w in s})
    index = {k: i for i, k in enumerate(keys)}
    anchors = [0.0] * len(keys)          # unambiguous sets: constant
    ambiguous = []                       # (count, [(key index, weight), ...])
    mass = [0.0] * len(keys)
    for s, c in sets:
        if len(s) == 1:
            anchors[index[s[0][0]]] += c
        else:
            ambiguous.append((c, [(index[k], w) for k, w in s]))
        for k, _w in s:
            mass[index[k]] += c / len(s)
    rounds = 0
    for rounds in range(1, max_iter + 1):
        new = list(anchors)
        for c, members in ambiguous:
            total = sum(mass[i] * w for i, w in members)
            if total <= 0:
                for i, _w in members:
                    new[i] += c / len(members)
                continue
            for i, w in members:
                new[i] += c * mass[i] * w / total
        delta = max((abs(a - b) for a, b in zip(new, mass)), default=0.0)
        mass = new
        if delta < tol:
            break
    mass = dict(zip(keys, mass))
    return {k: round(v, 3) for k, v in sorted(mass.items())}, rounds


def priors_checksum(priors: dict) -> str:
    """SHA-256 of the canonical JSON of a prior table."""
    import hashlib
    blob = json.dumps(priors, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()


def load_lemma_priors(path: Path = PRIORS_FILE) -> Optional[dict]:
    """Load a prior table ({lemma: mass}), verifying its checksum.
    None if the file is absent."""
    if not path.exists():
        return None
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    priors = data["priors"]
    if priors_checksum(priors) != data.get("sha256"):
        raise ValueError(f"Prior table checksum mismatch: {path}")
    return priors



# Import Token from shared models (canonical data model with to_dict())
try:
    from pali.models import Token as TokenInfo
except ImportError:
    @dataclass(slots=True)
    class TokenInfo:
        """Information about a lemmatized token."""
        word: str
        lemma: Optional[str] = None
        pos: Optional[str] = None
        root: Optional[str] = None
        sandhi: Optional[list] = None
        components: Optional[list] = None
        lemma_alternatives: Optional[list] = None
        editorial: Optional[str] = None

        def to_dict(self) -> dict:
            """Convert to dict, excluding None values."""
            d = {"word": self.word}
            if self.lemma is not None:
                d["lemma"] = self.lemma
            if self.pos is not None:
                d["pos"] = self.pos
            if self.root is not None:
                d["root"] = self.root
            if self.sandhi is not None:
                d["sandhi"] = self.sandhi
            if self.components is not None:
                d["components"] = self.components
            if self.lemma_alternatives:
                d["lemma_alternatives"] = self.lemma_alternatives
            if self.editorial:
                d["editorial"] = self.editorial
            return d


# =============================================================================
# Sandhi Rule Engine
# =============================================================================

@dataclass
class SandhiRule:
    """A single sandhi transformation rule from DPD."""
    index: int
    chA: str      # end of first part in fused form (always 1 char)
    chB: str      # start of second part in fused form (always 1 char)
    ch1: str      # what to reconstruct at end of first word (0-3 chars)
    ch2: str      # what to reconstruct at start of second word (0-3 chars)
    weight: int   # reliability weight from TSV (2-4); identity splits use weight=1


class SandhiRuleEngine:
    """Engine for applying DPD sandhi rules at word boundaries.

    At each candidate split position in a word, looks up matching rules
    by the boundary characters (chA, chB) and returns all possible
    reconstructions of the original two words.
    """

    def __init__(self, path: Path = SANDHI_RULES_FILE):
        self.rules_by_boundary: dict[tuple[str, str], list[SandhiRule]] = {}
        if path.exists():
            self._load_rules(path)

    def _load_rules(self, path: Path) -> None:
        with open(path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for line_num, row in enumerate(reader, start=2):
                try:
                    rule = SandhiRule(
                        index=int(row['index']),
                        chA=row['chA'],
                        chB=row['chB'],
                        ch1=row['ch1'],
                        ch2=row['ch2'],
                        weight=int(row['weight']),
                    )
                except (KeyError, ValueError, TypeError) as e:
                    print(f"Warning: skipping malformed sandhi rule at {path}:{line_num}: {e}")
                    continue
                key = (rule.chA, rule.chB)
                if key not in self.rules_by_boundary:
                    self.rules_by_boundary[key] = []
                self.rules_by_boundary[key].append(rule)

    def apply_at_boundary(self, word: str, split_pos: int) -> list[tuple[str, str, int]]:
        """Apply sandhi rules at a given split position.

        Args:
            word: The fused word
            split_pos: Position to split (left = word[:split_pos], right = word[split_pos:])

        Returns:
            List of (reconstructed_a, reconstructed_b, weight) tuples.
            Always includes the identity split (weight=1) if both halves are non-empty.
        """
        if split_pos <= 0 or split_pos >= len(word):
            return []

        left = word[:split_pos]
        right = word[split_pos:]
        results = []

        # Identity split (no transformation)
        results.append((left, right, 1))

        # Look up rules by boundary characters
        boundary_key = (left[-1], right[0])
        rules = self.rules_by_boundary.get(boundary_key, [])
        for rule in rules:
            reconstructed_a = left[:-1] + rule.ch1
            reconstructed_b = rule.ch2 + right[1:]
            if reconstructed_a and reconstructed_b:
                results.append((reconstructed_a, reconstructed_b, rule.weight))

        return results


# =============================================================================
# Lookup Strategy Infrastructure
# =============================================================================

class LookupStrategy(ABC):
    """Base class for word lookup strategies.

    Each strategy attempts to resolve a word's lemma/sandhi information.
    Strategies are tried in order until one succeeds.
    """

    # Name used for stats tracking
    stat_key: str = ""

    @abstractmethod
    def try_lookup(self, word: str, token: 'TokenInfo', ctx: 'Lemmatizer') -> bool:
        """Attempt to look up the word.

        Args:
            word: The word to look up
            token: TokenInfo to populate if successful
            ctx: Lemmatizer instance for database access and helper methods

        Returns:
            True if lookup succeeded (token was modified), False otherwise
        """
        pass


class DPDLookupStrategy(LookupStrategy):
    """Direct DPD database lookup with normalization variants."""

    stat_key = ""  # Stats managed internally (normalized_variants, metrical_normalizations)

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        row = ctx._lookup_dpd(word)

        # Try normalized variant (-n/-m → -ṃ)
        if not ctx._has_useful_data(row):
            normalized = ctx._normalize_variant(word)
            if normalized != word:
                norm_row = ctx._lookup_dpd(normalized)
                if ctx._has_useful_data(norm_row):
                    row = norm_row
                    ctx.stats["normalized_variants"] += 1

        # Try metrical normalization (long → short vowel)
        if not ctx._has_useful_data(row):
            metrical_base = ctx._try_metrical_normalization(word)
            if metrical_base:
                met_row = ctx._lookup_dpd(metrical_base)
                if ctx._has_useful_data(met_row):
                    row = met_row
                    ctx.stats["metrical_normalizations"] += 1

        # B6: a form whose only DPD readings cannot be free words (cā:
        # the letter ca) is a metrically lengthened word; use its base.
        if ("low" in ctx.rules and ctx._has_useful_data(row) and not row['deconstructor']
                and ctx._only_non_free(row)):
            metrical_base = ctx._try_metrical_normalization(word)
            met_row = ctx._lookup_dpd(metrical_base) if metrical_base else None
            if ctx._has_useful_data(met_row) and not ctx._only_non_free(met_row):
                row = met_row
                ctx.stats["metrical_normalizations"] += 1

        if ctx._has_useful_data(row):
            ctx._process_dpd_result(token, row)
            return True
        return False


class SpellingCorrectionStrategy(LookupStrategy):
    """Follow DPD's spelling-mistake table to the corrected form.

    DPD keeps known misspellings out of its headwords and records the correct
    form in the lookup table's `spelling` column (abhinivejjetvā ->
    abhinivajjetvā, sūdāni -> sūdā hi). The corrected form is resolved with the
    full pipeline; a multi-word correction becomes a sandhi split.
    """

    stat_key = "spelling_corrections"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        row = ctx._lookup_dpd(word)
        if not row or not row['spelling']:
            return False
        try:
            corrections = json.loads(row['spelling'])
        except (json.JSONDecodeError, TypeError):
            return False
        for correction in corrections:
            parts = correction.split()
            if not parts or word in parts:
                continue
            resolved = [ctx.lookup_word(part) for part in parts]
            if not all(t.lemma or t.sandhi for t in resolved):
                continue
            if len(parts) == 1:
                fixed = resolved[0]
                token.lemma, token.pos, token.root = fixed.lemma, fixed.pos, fixed.root
                token.sandhi, token.components = fixed.sandhi, fixed.components
            else:
                token.sandhi, token.components = [], []
                for part, t in zip(parts, resolved):
                    if t.sandhi:
                        token.sandhi += t.sandhi
                        token.components += t.components
                    else:
                        token.sandhi.append(part)
                        comp = {'lemma': t.lemma, 'pos': t.pos}
                        if t.root:
                            comp['root'] = t.root
                        token.components.append(comp)
            return True
        return False


class ShortPronounStrategy(LookupStrategy):
    """Handle short pronoun variants (m, man, tan, etc.)."""

    stat_key = "short_pronouns"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        short_pron = ctx._try_short_pronoun(word)
        if short_pron:
            token.lemma = short_pron['lemma']
            token.pos = short_pron['pos']
            return True
        return False


class SandhiNcaStrategy(LookupStrategy):
    """Handle -ñcā sandhi pattern (wordṃ + ca)."""

    stat_key = "sandhi_nca"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        nca_split = ctx._try_sandhi_nca(word)
        if nca_split:
            base, particle, particle_info = nca_split
            base_token = ctx.lookup_word(base)
            if base_token.lemma or base_token.sandhi:
                if base_token.sandhi:
                    token.sandhi = base_token.sandhi + [particle]
                    token.components = base_token.components + [particle_info]
                else:
                    token.sandhi = [base, particle]
                    comp = {'lemma': base_token.lemma, 'pos': base_token.pos}
                    if base_token.root:
                        comp['root'] = base_token.root
                    token.components = [comp, particle_info]
                return True
        return False


class ParticleSplitStrategy(LookupStrategy):
    """Split off trailing particles (ca, pi, va, etc.)."""

    stat_key = "particle_splits"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        split = ctx._try_particle_split(word)
        if split:
            base, particle, particle_info = split
            base_token = ctx.lookup_word(base)
            if base_token.lemma or base_token.sandhi:
                if base_token.sandhi:
                    token.sandhi = base_token.sandhi + [particle]
                    token.components = base_token.components + [particle_info]
                else:
                    token.sandhi = [base, particle]
                    token.components = [
                        {'lemma': base_token.lemma, 'pos': base_token.pos},
                        particle_info
                    ]
                    if base_token.root:
                        token.components[0]['root'] = base_token.root
                return True
        return False


class DPPNStrategy(LookupStrategy):
    """Match proper nouns from DPPN dictionary."""

    stat_key = "dppn_matches"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        dppn_match = ctx._try_dppn_match(word)
        if dppn_match:
            token.lemma = dppn_match['lemma']
            token.pos = dppn_match['pos']
            return True
        return False


class PronounVerbSplitStrategy(LookupStrategy):
    """Split pronoun-verb fusions (ahamanusāsissāmī → ahaṃ + anusāsissāmi)."""

    stat_key = "pronoun_verb_splits"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        pv_split = ctx._try_pronoun_verb_split(word)
        if pv_split:
            lookup_part, known_part, known_info, is_prefix = pv_split
            lookup_token = ctx.lookup_word(lookup_part)
            if lookup_token.lemma or lookup_token.sandhi:
                if lookup_token.sandhi:
                    lookup_parts = lookup_token.sandhi
                    lookup_comps = lookup_token.components
                else:
                    lookup_parts = [lookup_part]
                    comp = {'lemma': lookup_token.lemma, 'pos': lookup_token.pos}
                    if lookup_token.root:
                        comp['root'] = lookup_token.root
                    lookup_comps = [comp]
                if is_prefix:
                    token.sandhi = [known_part] + lookup_parts
                    token.components = [known_info] + lookup_comps
                else:
                    token.sandhi = lookup_parts + [known_part]
                    token.components = lookup_comps + [known_info]
                return True
        return False


class VerbEndingStrategy(LookupStrategy):
    """Normalize verb endings (-āmā → -āma, -āmī → -āmi)."""

    stat_key = "verb_ending_normalizations"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        verb_norm = ctx._try_verb_ending_normalization(word)
        if verb_norm:
            row = ctx._lookup_dpd(verb_norm)
            if ctx._apply_headword_to_token(token, row):
                return True
        return False


class InternalMetricalStrategy(LookupStrategy):
    """Full internal metrical normalization (all long vowels → short)."""

    stat_key = "internal_metrical"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        internal_norm = ctx._try_internal_metrical_normalization(word)
        if internal_norm:
            row = ctx._lookup_dpd(internal_norm)
            if ctx._apply_headword_to_token(token, row):
                return True
        return False


class KnownCompoundStrategy(LookupStrategy):
    """Match known compound patterns (jhāna compounds, etc.)."""

    stat_key = "known_compounds"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        known = ctx._try_known_compound(word)
        if known:
            token.sandhi = known['sandhi']
            token.components = known['components']
            return True
        return False


class TitleMatchStrategy(LookupStrategy):
    """Match title/chapter patterns (vagga, vatthu endings)."""

    stat_key = "title_matches"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        title_match = ctx._try_title_match(word)
        if title_match:
            token.lemma = title_match['lemma']
            token.pos = title_match['pos']
            token.sandhi = title_match.get('sandhi')
            token.components = title_match.get('components')
            return True
        return False


class ApadanaTitleStrategy(LookupStrategy):
    """Match Apadāna title patterns."""

    stat_key = "apadana_titles"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        apadana_match = ctx._try_apadana_title(word)
        if apadana_match:
            token.lemma = apadana_match['lemma']
            token.pos = apadana_match['pos']
            token.sandhi = apadana_match.get('sandhi')
            token.components = apadana_match.get('components')
            return True
        return False


class CausativeAbsolutiveStrategy(LookupStrategy):
    """Match causative absolutive forms (-ayitvā, -etvā, -āpetvā)."""

    stat_key = "causative_forms"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        causative_base = ctx._try_causative_absolutive(word)
        if causative_base:
            hw_info = ctx._get_headword_info(causative_base)
            if hw_info:
                token.lemma = hw_info.get('lemma')
                token.pos = 'abs'
                token.root = hw_info.get('root')
                return True
        return False


class CompoundSplitStrategy(LookupStrategy):
    """Split long words into compound components."""

    stat_key = "compound_splits"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        if len(word) <= MIN_COMPOUND_LENGTH:
            return False
        parts = ctx._try_compound_split(word)
        if parts and len(parts) > 1:
            token.sandhi = parts
            token.components = []
            for part in parts:
                comp_info = ctx._get_headword_info(part)
                if comp_info:
                    token.components.append(comp_info)
                else:
                    token.components.append({"word": part})
            return True
        return False


class CustomLemmaStrategy(LookupStrategy):
    """Look up words in custom lemma database."""

    stat_key = "custom_lemmas"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        custom = get_custom_lemma(word)
        if custom:
            if "sandhi" in custom:
                token.sandhi = custom["sandhi"]
                token.components = custom["components"]
            else:
                token.lemma = custom.get("lemma")
                token.pos = custom.get("pos")
            return True
        return False


# =============================================================================
# Enhanced Strategies (sandhi-aware)
# =============================================================================

class NegativePrefixStrategy(LookupStrategy):
    """Handle Pali negation prefixes (no-, na-, an-, nā-, a-).

    Tries several negation prefix patterns and validates that the
    remainder resolves via full lookup_word (not just _is_valid_word).
    """

    stat_key = "negative_prefix"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        # Skip words in custom lemma database (they have known correct analysis)
        if get_custom_lemma(word):
            return False

        # Pattern 1: no- prefix (Abhidhamma negation)
        if len(word) >= 5 and word.startswith('no'):
            remainder = word[2:]
            remainder_token = ctx.lookup_word(remainder)
            if remainder_token.lemma or remainder_token.sandhi:
                return self._build_negation_result(token, 'na', remainder, remainder_token)

        # Pattern 2: na- + doubled consonant: nappahoti → na + pahoti
        if len(word) >= 5 and word.startswith('na'):
            c = word[2]
            if c not in 'aeiouāīū' and word[3] == c:
                remainder = word[3:]  # de-geminate: drop the first doubled consonant
                remainder_token = ctx.lookup_word(remainder)
                if remainder_token.lemma or remainder_token.sandhi:
                    return self._build_negation_result(token, 'na', remainder, remainder_token)

        # Pattern 3: an- before vowel: anagga → na + agga
        # For long words (>12), require direct lemma to avoid false splits on compounds
        if len(word) >= 5 and word.startswith('an') and word[2] in 'aeiouāīū':
            remainder = word[2:]
            remainder_token = ctx.lookup_word(remainder)
            if len(word) <= 12 and (remainder_token.lemma or remainder_token.sandhi):
                return self._build_negation_result(token, 'na', remainder, remainder_token)
            elif len(word) > 12 and remainder_token.lemma:
                return self._build_negation_result(token, 'na', remainder, remainder_token)

        # Pattern 4: nā- (lengthened na before vowel)
        if len(word) >= 6 and word.startswith('nā'):
            remainder = word[2:]
            remainder_token = ctx.lookup_word(remainder)
            if remainder_token.lemma or remainder_token.sandhi:
                return self._build_negation_result(token, 'na', remainder, remainder_token)

        # Pattern 5: a- + doubled consonant: aññāṇa → na + ñāṇa
        # Only accept if remainder resolves as a direct lemma (not via compound split)
        if len(word) >= 6 and word[0] == 'a':
            c = word[1]
            if c not in 'aeiouāīū' and word[2] == c:
                remainder = word[2:]  # de-geminate
                remainder_token = ctx.lookup_word(remainder)
                if remainder_token.lemma:
                    return self._build_negation_result(token, 'na', remainder, remainder_token)

        # Pattern 6: a- before consonant (only for longer words, high false-positive risk)
        # Only accept if remainder resolves as a direct lemma
        if len(word) >= 9 and word[0] == 'a' and word[1] not in 'aeiouāīū':
            remainder = word[1:]
            remainder_token = ctx.lookup_word(remainder)
            if remainder_token.lemma:
                return self._build_negation_result(token, 'na', remainder, remainder_token)

        return False

    def _build_negation_result(self, token: TokenInfo, prefix: str,
                                remainder: str, remainder_token: TokenInfo) -> bool:
        na_info = {'lemma': 'na', 'pos': 'ind'}
        if remainder_token.sandhi:
            token.sandhi = [prefix] + remainder_token.sandhi
            token.components = [na_info] + remainder_token.components
        else:
            token.sandhi = [prefix, remainder]
            comp = {'lemma': remainder_token.lemma, 'pos': remainder_token.pos}
            if remainder_token.root:
                comp['root'] = remainder_token.root
            token.components = [na_info, comp]
        return True


@dataclass
class SplitCandidate:
    """A candidate compound split with scoring info."""
    parts: list[str]
    total_weight: int = 0
    num_parts: int = 0
    min_part_len: int = 0

    @property
    def score(self) -> tuple:
        """Score for ranking: fewer parts, lower weight (prefer identity), longer min part.

        Weight preference: lower total_weight is better. Identity splits (no sandhi
        transformation, weight=1) are preferred over sandhi-reconstructed splits
        (weight 2-4) when both produce valid components. This is correct because
        if the raw boundary characters already give valid words, there is no reason
        to apply a sandhi transformation. Sandhi rules only help when the identity
        split fails (e.g. "evaṅ" is not valid, but "evaṃ" via sandhi rule is).
        """
        return (-self.num_parts, -self.total_weight, self.min_part_len)


class EnhancedCompoundSplitStrategy(LookupStrategy):
    """Sandhi-aware compound splitter using DPD sandhi rules.

    Improvements over CompoundSplitStrategy:
    - Lower minimum word length (6 vs 15)
    - Uses sandhi rules at every split position
    - Bidirectional search (longest-prefix and longest-suffix)
    - Weight-based ranking of candidates
    - Skips words in custom lemma database
    """

    stat_key = "enhanced_compound_splits"

    def try_lookup(self, word: str, token: TokenInfo, ctx: 'Lemmatizer') -> bool:
        # Minimum splittable word: 2 * min_component (8 for words < 10 chars)
        if len(word) < 8:
            return False

        # Skip words in custom lemma database
        if get_custom_lemma(word):
            return False

        sandhi_engine = getattr(ctx, 'sandhi_engine', None)
        if sandhi_engine is None:
            return False

        best = self._find_best_split(word, ctx, sandhi_engine, max_depth=4)
        if best and len(best.parts) > 1:
            token.sandhi = best.parts
            token.components = []
            for part in best.parts:
                comp = ctx._get_headword_info(part)
                if not comp:
                    normalized = self._normalize_metrical(part)
                    if normalized != part:
                        comp = ctx._get_headword_info(normalized)
                if comp:
                    token.components.append(comp)
                else:
                    token.components.append({"word": part})
            return True
        return False

    @staticmethod
    def _normalize_metrical(word: str) -> str:
        """Normalize long vowels to short for compound component lookup."""
        result = word
        for long_v, short_v in METRICAL_NORMALIZATIONS.items():
            result = result.replace(long_v, short_v)
        return result

    def _is_valid_component(self, word: str, ctx: 'Lemmatizer') -> bool:
        """Check if a word is a valid compound component (with metrical fallback)."""
        if ctx._is_valid_word(word):
            return True
        normalized = self._normalize_metrical(word)
        if normalized != word and ctx._is_valid_word(normalized):
            return True
        return False

    def _find_best_split(self, word: str, ctx: 'Lemmatizer',
                          sandhi_engine: SandhiRuleEngine,
                          max_depth: int) -> Optional[SplitCandidate]:
        if max_depth <= 0:
            return None

        min_component = 3 if len(word) >= 10 else 4
        candidates = []

        # Try every split position
        for pos in range(min_component, len(word) - min_component + 1):
            reconstructions = sandhi_engine.apply_at_boundary(word, pos)
            for left, right, weight in reconstructions:
                if len(left) < min_component or len(right) < min_component:
                    continue

                left_valid = self._is_valid_component(left, ctx)
                if not left_valid:
                    continue

                right_valid = self._is_valid_component(right, ctx)
                if right_valid:
                    candidates.append(SplitCandidate(
                        parts=[left, right],
                        total_weight=weight,
                        num_parts=2,
                        min_part_len=min(len(left), len(right)),
                    ))
                elif len(right) >= min_component * 2 and max_depth > 1:
                    # Recurse on the right part
                    sub = self._find_best_split(right, ctx, sandhi_engine, max_depth - 1)
                    if sub:
                        candidates.append(SplitCandidate(
                            parts=[left] + sub.parts,
                            total_weight=weight + sub.total_weight,
                            num_parts=1 + sub.num_parts,
                            min_part_len=min(len(left), sub.min_part_len),
                        ))

        if not candidates:
            return None

        # Return best candidate by score
        return max(candidates, key=lambda c: c.score)


# Default strategy pipeline - order matters!
DEFAULT_STRATEGIES: list[LookupStrategy] = [
    DPDLookupStrategy(),
    SpellingCorrectionStrategy(),
    ShortPronounStrategy(),
    SandhiNcaStrategy(),
    ParticleSplitStrategy(),
    DPPNStrategy(),
    PronounVerbSplitStrategy(),
    VerbEndingStrategy(),
    InternalMetricalStrategy(),
    KnownCompoundStrategy(),
    TitleMatchStrategy(),
    ApadanaTitleStrategy(),
    CausativeAbsolutiveStrategy(),
    CompoundSplitStrategy(),
    CustomLemmaStrategy(),
]

# Enhanced strategy pipeline with sandhi-aware splitting
ENHANCED_STRATEGIES: list[LookupStrategy] = [
    DPDLookupStrategy(),
    SpellingCorrectionStrategy(),
    ShortPronounStrategy(),
    SandhiNcaStrategy(),
    ParticleSplitStrategy(),
    DPPNStrategy(),
    PronounVerbSplitStrategy(),
    VerbEndingStrategy(),
    InternalMetricalStrategy(),
    KnownCompoundStrategy(),
    TitleMatchStrategy(),
    ApadanaTitleStrategy(),
    CausativeAbsolutiveStrategy(),
    NegativePrefixStrategy(),         # NEW (after name/title strategies)
    EnhancedCompoundSplitStrategy(),  # NEW (replaces CompoundSplitStrategy)
    CustomLemmaStrategy(),
]


class Lemmatizer:
    """Lemmatizer using the Digital Pali Dictionary."""

    def __init__(self, db_path: Path = DPD_DB, dppn_path: Path = DPPN_FILE,
                 sandhi_rules_path: Path = SANDHI_RULES_FILE,
                 rules: frozenset = V25_RULES, priors: Optional[dict] = None,
                 priors_path: Path = PRIORS_FILE):
        """rules: the v2 rules to apply (frozenset() reproduces v1).
        priors: a prior table ({lemma: mass}); if None and "priors" is in
        rules, it is loaded from priors_path (DPD order is used if absent)."""
        if not db_path.exists():
            raise FileNotFoundError(f"DPD database not found: {db_path}")
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        unknown = set(rules) - ALL_RULES
        if unknown:
            raise ValueError(f"Unknown lemmatizer rules: {sorted(unknown)}")
        self.rules = frozenset(rules)
        if priors is None and "priors" in self.rules:
            priors = load_lemma_priors(priors_path)
        self.priors = priors or {}
        # v2.4 "variants": headword id -> canonical spelling of its group.
        self.variant_map = load_variant_map() if "variants" in self.rules else {}
        # v2.5 "respell": (lemma, pos) -> canonical spelling, and lemma ->
        # canonical spelling for lemma_alternatives (see load_respell_map).
        self.respell_map, self.respell_alt = (
            load_respell_map(self.conn, VARIANT_GROUPS_V25_FILE if "variant_identity" in self.rules
                             else VARIANT_GROUPS_FILE)
            if "respell" in self.rules else ({}, {}))
        self._hw_cache = {}        # headword id -> sqlite3.Row
        self._neg_cache = {}       # (lemma, pos) -> rows for _is_negation_of
        self._lemma_index = None   # clean lemma -> [headword ids], built lazily
        self._form_cache = {}      # form headword id -> [target rows]
        # word -> ((prior key, weight), ...) for free-standing tokens decided
        # among DPD readings (the EM observations), and the rule that decided.
        self.reading_pools = {}
        self.decisions = {}
        self.word_freq = Counter()  # corpus token count per surface form
        self.emitted_lemmas = Counter()  # free-token lemma counts as written
        self._grammar_cache = {}    # word -> DPD lookup grammar analyses
        self._prev_words = []       # words of the segment before (v2.5 context)
        self._next_words = []       # words of the segment after (v2.5 context)
        self.cache = {}  # word -> TokenInfo
        self._lookup_stack = set()  # words being resolved (re-entrancy guard)
        self._valid_word_cache = {}  # word -> bool (for _is_valid_word)
        self._finite_verb_cache = {}  # word -> bool (for _is_finite_verb)
        self._active_strategies = ENHANCED_STRATEGIES
        # The word cache (self.cache) is valid for ONE strategy pipeline at a
        # time; track which, so a switch (legacy vs enhanced on the same
        # instance) cannot serve a result computed under the other pipeline.
        self._cache_pipeline = self._active_strategies
        self.sandhi_engine = SandhiRuleEngine(sandhi_rules_path)
        row = self.conn.execute(
            "SELECT value FROM db_info WHERE key = 'dpd_release_version'").fetchone()
        self.dpd_version = row['value'] if row else None
        self.stats = {
            "total_words": 0,
            "unique_words": set(),
            # words_found, words_not_found, lemma_counts, unknown_words
            # are computed in get_stats() from unique_words + cache
            "sandhi_words": 0,
            "normalized_variants": 0,
            "particle_splits": 0,
            "metrical_normalizations": 0,
            "pronoun_verb_splits": 0,
            "verb_ending_normalizations": 0,
            "internal_metrical": 0,
            "compound_splits": 0,
            "enhanced_compound_splits": 0,
            "negative_prefix": 0,
            "dppn_matches": 0,
            "known_compounds": 0,
            "title_matches": 0,
            "apadana_titles": 0,
            "causative_forms": 0,
            "short_pronouns": 0,
            "sandhi_nca": 0,
            "english_words": 0,
            "custom_lemmas": 0,
            "spelling_corrections": 0,
            "context_sati": 0,
            "context_te": 0,
            "context_vati": 0,
            "context_quote_verb": 0,
            "context_quote_other": 0,
            "context_agent": 0,
            "context_imperative": 0,
            "context_name": 0,
            "context_assu": 0,
        }

        # Load DPPN proper names
        self.dppn = {}
        self.dppn_stems = {}  # stem -> (name, category)
        if dppn_path.exists():
            with open(dppn_path, 'r', encoding='utf-8') as f:
                dppn_data = json.load(f)
            # Build lookup by normalized name
            for entry in dppn_data.get('entries', []):
                name = entry['normalized']
                category = entry['category']
                # Store single-word names
                if ' ' not in name:
                    self.dppn[name] = category
                    # Also store common stems for inflection matching
                    if name.endswith('a'):
                        self.dppn_stems[name[:-1]] = (name, category)
                    elif name.endswith('ā'):
                        self.dppn_stems[name[:-1]] = (name, category)

    def close(self) -> None:
        """Close the database connection."""
        self.conn.close()

    def __enter__(self) -> 'Lemmatizer':
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        """Context manager exit - ensures connection is closed."""
        self.close()
        return False

    def tokenize(self, text: str) -> list[str]:
        """Tokenize Pāli text into words."""
        # Strip HTML tags (e.g., <b>, </b>, <i>, </i>)
        text = HTML_TAG_PATTERN.sub(' ', text)
        # Normalize niggahīta
        text = text.replace('ṁ', 'ṃ')
        # Split on non-Pāli characters
        tokens = PALI_TOKEN_PATTERN.split(text.lower())
        return [t for t in tokens if t]

    def _normalize_variant(self, word: str) -> str:
        """Normalize orthographic variants."""
        # -n and -m are often variants of -ṃ (niggahīta)
        if word.endswith('n'):
            return word[:-1] + 'ṃ'
        if word.endswith('m') and len(word) > 1:
            return word[:-1] + 'ṃ'
        return word

    def _try_particle_split(self, word: str) -> Optional[tuple]:
        """Try to split off trailing particles (ca, pi, ti, etc.)."""
        for particle, particle_info in SANDHI_PARTICLES.items():
            if word.endswith(particle) and len(word) > len(particle) + 1:
                base = word[:-len(particle)]
                # Handle sandhi: ñca → ṃ + ca, etc.
                if base.endswith('ñ') and particle == 'ca':
                    base = base[:-1] + 'ṃ'
                if particle_info['lemma'] == 'iti' and "overrides" not in self.rules:
                    particle_info = {'lemma': 'ti', 'pos': 'ind'}  # v1 behaviour
                return (base, particle, particle_info)
        return None

    def _try_metrical_normalization(self, word: str) -> Optional[str]:
        """Try normalizing metrical lengthening (final long vowel → short)."""
        if word and word[-1] in METRICAL_NORMALIZATIONS:
            return word[:-1] + METRICAL_NORMALIZATIONS[word[-1]]
        return None

    def _try_dppn_match(self, word: str) -> Optional[dict]:
        """Try to match word against DPPN proper names."""
        # Direct match
        if word in self.dppn:
            return {'lemma': word, 'pos': 'name', 'category': self.dppn[word]}

        # Try stem matching for inflected forms
        # Common noun endings: -ssa (gen), -ṃ (acc), -ena (inst), -āya (dat)
        endings = [
            ('ssa', 2),   # genitive -ssa, stem ends in -a
            ('āya', 2),   # dative -āya
            ('ena', 2),   # instrumental -ena
            ('ehi', 2),   # instrumental plural
            ('ānaṃ', 2),  # genitive plural
            ('āsu', 2),   # locative plural
            ('aṃ', 1),    # accusative -aṃ
            ('ā', 1),     # nominative plural / vocative
            ('e', 1),     # locative / vocative
            ('o', 1),     # nominative / vocative
        ]

        for ending, stem_add in endings:
            if word.endswith(ending) and len(word) > len(ending) + 2:
                stem = word[:-len(ending)]
                if stem in self.dppn_stems:
                    name, category = self.dppn_stems[stem]
                    return {'lemma': name, 'pos': 'name', 'category': category}
                # Try with -a ending
                stem_a = stem + 'a'
                if stem_a in self.dppn:
                    return {'lemma': stem_a, 'pos': 'name', 'category': self.dppn[stem_a]}

        return None

    def _try_known_compound(self, word: str) -> Optional[dict]:
        """Check if word is a known compound (jhāna compounds, etc.)."""
        if word in KNOWN_COMPOUNDS:
            parts = KNOWN_COMPOUNDS[word]
            return {
                'sandhi': parts,
                'components': [self._get_headword_info(p) or {'word': p} for p in parts]
            }
        return None

    def _try_title_match(self, word: str) -> Optional[dict]:
        """Check if word is a chapter/story title (vagga, vatthu endings)."""
        for pattern, base_word in TITLE_PATTERNS:
            if pattern.search(word):
                # Extract the title name part
                title_name = pattern.sub('', word)
                if title_name:
                    return {
                        'lemma': word,
                        'pos': 'title',
                        'sandhi': [title_name, base_word],
                        'components': [
                            {'word': title_name, 'pos': 'name'},
                            {'lemma': base_word, 'pos': 'masc'}
                        ]
                    }
        return None

    def _try_apadana_title(self, word: str) -> Optional[dict]:
        """Check if word is an Apadāna title (e.g., koraṇḍapupphiyattheraapadāna)."""
        match = APADANA_PATTERN.match(word)
        if match:
            name_part = match.group(1)
            thera_part = match.group(2)
            apadana_part = match.group(3)
            return {
                'lemma': word,
                'pos': 'title',
                'sandhi': [name_part, thera_part, apadana_part],
                'components': [
                    {'word': name_part, 'pos': 'name'},
                    {'lemma': 'therī' if 'therī' in thera_part else 'thera', 'pos': 'fem' if 'therī' in thera_part else 'masc'},
                    {'lemma': 'apadāna', 'pos': 'nt'}
                ]
            }
        return None

    def _try_causative_absolutive(self, word: str) -> Optional[str]:
        """Try to find the base verb for causative absolutive forms (-ayitvā, -etvā, -āpetvā)."""
        for pattern, replacement in CAUSATIVE_ABSOLUTIVE_PATTERNS:
            match = pattern.match(word)
            if match:
                # Try looking up the causative verb form
                base_verb = pattern.sub(replacement, word)
                if self._is_valid_word(base_verb):
                    return base_verb
                # Try without the causative marker
                stem = match.group(1)
                if len(stem) > 3:
                    # Try common verb endings
                    for ending in ['ati', 'eti', 'oti', 'āti']:
                        if self._is_valid_word(stem + ending):
                            return stem + ending
        return None

    def _try_short_pronoun(self, word: str) -> Optional[dict]:
        """Check if word is a short pronoun variant (m, man, tan, etc.)."""
        if word in SHORT_PRONOUN_VARIANTS:
            return SHORT_PRONOUN_VARIANTS[word]
        return None

    def _try_sandhi_nca(self, word: str) -> Optional[tuple]:
        """Check for -ñcā sandhi pattern (word + ṃ + ca with lengthening)."""
        match = SANDHI_NCA_PATTERN.match(word)
        if match:
            base = match.group(1) + 'ṃ'  # Restore the niggahīta
            return (base, 'ca', {'lemma': 'ca', 'pos': 'ind'})
        return None

    def _try_pronoun_verb_split(self, word: str) -> Optional[tuple]:
        """Try to split pronoun from verb (e.g., ahamanusāsissāmī → ahaṃ + anusāsissāmi).

        Returns (lookup_part, known_part, known_info, is_prefix) where is_prefix
        indicates whether the known_part is a prefix (True) or suffix (False).
        """
        # Check for aham- prefix
        if word.startswith('aham') and len(word) > 6:
            verb_part = word[4:]  # Remove 'aham'
            return (verb_part, 'ahaṃ', {'lemma': 'ahaṃ', 'pos': 'pron'}, True)

        # Check for -osmi/-omhi/-asmi/-amhi suffix (verb "to be" fused with noun/adj)
        for suffix in ['osmī', 'osmi', 'omhī', 'omhi', 'asmī', 'asmi', 'amhī', 'amhi']:
            if word.endswith(suffix) and len(word) > len(suffix) + 2:
                base = word[:-len(suffix)]
                # Restore the -o or -a ending on the base
                if suffix.startswith('o'):
                    base = base + 'o'
                else:
                    base = base + 'a'
                verb_lemma = 'asmi' if 'sm' in suffix else 'amhi'
                if "copula" in self.rules:
                    # B5: the fused first-person copula is atthi (DPD: asmi,
                    # amhi "pr 1st sg of atthi"), not the pronoun attā.
                    info = {'lemma': 'atthi', 'pos': 'pr', 'root': COPULA_ROOT}
                    return (base, suffix, info, False)
                return (base, suffix, {'lemma': 'attā', 'pos': 'pron', 'verb': verb_lemma}, False)

        return None

    def _try_verb_ending_normalization(self, word: str) -> Optional[str]:
        """Try normalizing verb endings (e.g., -āmā → -āma, -āmī → -āmi)."""
        for long_ending, short_ending in VERB_ENDING_NORMALIZATIONS:
            if word.endswith(long_ending):
                return word[:-len(long_ending)] + short_ending
        return None

    def _try_internal_metrical_normalization(self, word: str) -> Optional[str]:
        """Try normalizing internal long vowels (full metrical normalization)."""
        # Replace all long vowels with short ones
        normalized = word
        for long_v, short_v in METRICAL_NORMALIZATIONS.items():
            normalized = normalized.replace(long_v, short_v)
        if normalized != word:
            return normalized
        return None

    def _is_valid_word(self, word: str) -> bool:
        """Check if a word exists in the DPD lookup table (cached)."""
        if word in self._valid_word_cache:
            return self._valid_word_cache[word]
        # Only rows that analyse the word count. DPD's lookup table also holds
        # rows for bare roots, variant readings and misspellings (patikuṭ), which
        # would otherwise license spurious compound splits.
        row = self._lookup_dpd(word)
        result = bool(row and self._has_useful_data(row))
        self._valid_word_cache[word] = result
        return result

    def _try_compound_split(self, word: str, max_depth: int = 8, is_final: bool = True) -> Optional[list]:
        """
        Try to split a long compound into component words.
        Uses greedy longest-match with backtracking.
        Returns list of component words if successful, None otherwise.
        """
        if max_depth <= 0:
            return None

        # Normalize long vowels for lookup (metrical lengthening in compounds)
        normalized = word
        for long_v, short_v in METRICAL_NORMALIZATIONS.items():
            normalized = normalized.replace(long_v, short_v)

        # For final word in compound, try stripping case endings
        if is_final and len(word) > MIN_COMPOUND_PART_LEN + 3:
            for ending in CASE_ENDINGS:
                if word.endswith(ending) or normalized.endswith(ending):
                    stem = word[:-len(ending)]
                    stem_norm = normalized[:-len(ending)]
                    # Check if stem + standard nominative 'a' is valid
                    if self._is_valid_word(stem) or self._is_valid_word(stem_norm):
                        return [word]  # Return the inflected form as-is
                    if self._is_valid_word(stem + 'a') or self._is_valid_word(stem_norm + 'a'):
                        return [word]  # Return the inflected form as-is

        # For short words, just check if valid
        if len(word) < MIN_COMPOUND_PART_LEN * 2:
            if self._is_valid_word(word) or self._is_valid_word(normalized):
                return [word]
            return None

        # Try to find longest valid prefix
        for prefix_len in range(len(word) - MIN_COMPOUND_PART_LEN, MIN_COMPOUND_PART_LEN - 1, -1):
            prefix = word[:prefix_len]
            prefix_norm = normalized[:prefix_len]
            remainder = word[prefix_len:]

            # Check if prefix is a valid word (original or normalized)
            prefix_valid = self._is_valid_word(prefix) or self._is_valid_word(prefix_norm)

            if prefix_valid:
                if len(remainder) == 0:
                    return [prefix]

                if len(remainder) >= MIN_COMPOUND_PART_LEN:
                    remainder_split = self._try_compound_split(remainder, max_depth - 1, is_final)
                    if remainder_split is not None:
                        return [prefix] + remainder_split

            # Try sandhi junction: doubled consonant at boundary
            if len(remainder) >= 2 and remainder[0] == remainder[1] and remainder[0] not in 'aeiouāīū':
                prefix_with_consonant = prefix + remainder[0]
                prefix_wc_norm = prefix_norm + remainder[0]
                if self._is_valid_word(prefix_with_consonant) or self._is_valid_word(prefix_wc_norm):
                    new_remainder = remainder[1:]
                    if len(new_remainder) >= MIN_COMPOUND_PART_LEN:
                        remainder_split = self._try_compound_split(new_remainder, max_depth - 1, is_final)
                        if remainder_split is not None:
                            return [prefix_with_consonant] + remainder_split

            # Try with 'a' added to prefix (compound junction vowel)
            if not prefix.endswith('a') and len(remainder) >= MIN_COMPOUND_PART_LEN:
                prefix_a = prefix + 'a'
                if self._is_valid_word(prefix_a):
                    remainder_split = self._try_compound_split(remainder, max_depth - 1, is_final)
                    if remainder_split is not None:
                        return [prefix_a] + remainder_split

        # If word itself is valid (or normalized form), return as single component
        if self._is_valid_word(word) or self._is_valid_word(normalized):
            return [word]

        return None

    def lookup_word(self, word: str, strategies: list[LookupStrategy] = None) -> TokenInfo:
        """Look up a word and return its lemma info.

        Uses a pipeline of lookup strategies, trying each in order until
        one succeeds.

        Args:
            word: The word to look up
            strategies: Optional custom strategy list (defaults to self._active_strategies)

        Returns:
            TokenInfo with lemma/sandhi information
        """
        # The cache holds results for a single pipeline; if the requested
        # pipeline differs from the one the cache was built under, drop it so a
        # legacy/enhanced switch on the same instance cannot return a stale,
        # cross-pipeline result (and recursive sub-lookups stay consistent).
        if strategies is None:
            strategies = self._active_strategies
        if strategies is not self._cache_pipeline:
            self.cache.clear()
            self._cache_pipeline = strategies

        # Check cache first
        if word in self.cache:
            return self.cache[word]

        # Skip English words (from SuttaCentral placeholder segments)
        if word in ENGLISH_WORDS:
            token = TokenInfo(word=word, lemma=word, pos='eng')
            self.cache[word] = token
            self.stats["english_words"] += 1
            return token

        # Re-entrancy guard: a strategy's sub-lookup can ask for the very word
        # that is already being resolved (e.g. a split whose remainder
        # reconstructs the input, as in "tirittamaṃsaṃ"). The inner call has
        # identical arguments and state, so it could only recurse forever;
        # return a not-found token so the outer call fails that split and
        # tries its next strategy. The inner token is not cached: it reflects
        # the cycle, not the word.
        if word in self._lookup_stack:
            return TokenInfo(word=word)

        token = TokenInfo(word=word)

        self._lookup_stack.add(word)
        try:
            for strategy in strategies:
                # Skip if we already have a result
                if token.lemma or token.sandhi:
                    break

                if strategy.try_lookup(word, token, self):
                    # Update stats for successful strategy
                    if strategy.stat_key:
                        self.stats[strategy.stat_key] += 1
        finally:
            self._lookup_stack.discard(word)

        self.cache[word] = token
        return token

    def _has_useful_data(self, row) -> bool:
        """Check if a DPD lookup row has useful data (not just a stub entry)."""
        return row and (row['headwords'] or row['deconstructor'])

    def _lookup_dpd(self, word: str) -> Optional[sqlite3.Row]:
        """Look up a word in the DPD lookup table."""
        cursor = self.conn.execute("""
            SELECT headwords, deconstructor, spelling, variant
            FROM lookup WHERE lookup_key = ?
        """, (word,))
        return cursor.fetchone()

    # ------------------------------------------------------------------
    # v2 reading machinery
    # ------------------------------------------------------------------

    def _headword_row(self, hw_id: int):
        """Full DPD headword row (cached)."""
        if hw_id not in self._hw_cache:
            self._hw_cache[hw_id] = self.conn.execute(
                "SELECT id, lemma_1, pos, grammar, stem, pattern, root_key "
                "FROM dpd_headwords WHERE id = ?", (hw_id,)).fetchone()
        return self._hw_cache[hw_id]

    def _headwords_for_lemma(self, lemma: str) -> list:
        """Headword ids whose lemma (without homonym number) is `lemma`."""
        if self._lemma_index is None:
            index = {}
            for r in self.conn.execute("SELECT id, lemma_1 FROM dpd_headwords ORDER BY id"):
                index.setdefault(clean_lemma(r['lemma_1']), []).append(r['id'])
            self._lemma_index = index
        return self._lemma_index.get(lemma, [])

    @staticmethod
    def _root_of(row) -> Optional[str]:
        return f"√{row['root_key'].lstrip('√')}" if row['root_key'] else None

    def _resolve_form(self, hw_id: int, depth: int = 0) -> list:
        """Rule 1: the headword rows a form headword is a form of ([] if none).

        Among headwords spelled like the target, prefer ones that are not
        themselves form headwords, then the form's own part of speech (a verb
        form of a verb: opt/aor/... -> pr), then any. A target that is only a
        form headword is followed up to MAX_FORM_CHAIN steps.
        """
        if hw_id in self._form_cache:
            return self._form_cache[hw_id]
        row = self._headword_row(hw_id)
        result = []
        targets = parse_form_target(row['grammar'], row['stem'], row['pattern']) if row else []
        for target in targets:
            if result:
                break
            cands = [self._headword_row(i) for i in self._headwords_for_lemma(target)
                     if i != hw_id]
            lemmas = [c for c in cands if not (c['stem'] or '').startswith('!')]
            if lemmas:
                same = [c for c in lemmas if c['pos'] == row['pos']]
                verbal = [c for c in lemmas
                          if row['pos'] in VERBAL_POS and c['pos'] in VERBAL_POS]
                verbal = [c for c in verbal if c['pos'] == 'pr'] or verbal
                result = same or verbal or lemmas
            elif depth < MAX_FORM_CHAIN:
                for c in cands:
                    for t in self._resolve_form(c['id'], depth + 1):
                        if t not in result:
                            result.append(t)
        self._form_cache[hw_id] = result
        return result

    def _surface_spellings(self, word: str) -> set:
        """The form and the spellings DPD may list it under (-n/-m -> -ṃ,
        metrically lengthened final vowel shortened): for citation matching."""
        out = {word, self._normalize_variant(word)}
        # The shortened spelling only stands in for a surface DPD lacks;
        # otherwise taṇhā would count as a citation of the adjective taṇha.
        if (word and word[-1] in METRICAL_NORMALIZATIONS
                and not self._has_useful_data(self._lookup_dpd(word))):
            out.add(word[:-1] + METRICAL_NORMALIZATIONS[word[-1]])
        return out

    def _readings(self, headword_ids: list, free_standing: bool,
                  word: Optional[str] = None) -> list:
        """Candidate readings for a form, deduplicated by (lemma, pos), DPD order.

        `word` (the surface form) marks citation readings: those whose DPD
        headword, before any form resolution, is spelled like the surface."""
        spellings = self._surface_spellings(word) if word else set()
        by_key = {}
        order = []
        for rank, hid in enumerate(headword_ids):
            row = self._headword_row(hid)
            if not row:
                continue
            non_free = is_non_free(row['pos'], row['grammar']) or (
                "nana" in self.rules and bool(PREFIX_GRAMMAR.search(row['grammar'] or '')))
            citation = (row['pos'] not in NO_CITATION_POS
                        and not PLURAL_HEADWORD.match(row['grammar'] or '')
                        and clean_lemma(row['lemma_1']) in spellings)
            sources = [(row, False)]
            if "forms" in self.rules and (row['stem'] or '').startswith('!'):
                targets = self._resolve_form(hid)
                if targets:
                    sources = [(t, True) for t in targets]
            for src, via_form in sources:
                demoted = (free_standing and "free" in self.rules
                           and (non_free or is_non_free(src['pos'], src['grammar'])))
                if (not free_standing and "comp_free" in self.rules
                        and (row['pos'] in COMPONENT_NON_FREE_POS
                             or src['pos'] in COMPONENT_NON_FREE_POS)):
                    demoted = True
                lemma, pos, root = clean_lemma(src['lemma_1']), src['pos'], self._root_of(src)
                if "overrides" in self.rules and lemma in LEMMA_MERGES:
                    lemma, pos = LEMMA_MERGES[lemma][0], LEMMA_MERGES[lemma][1]
                lemma = self.variant_map.get(src['id'], lemma)
                r = Reading(lemma, pos, root, rank, demoted, via_form, citation)
                prev = by_key.get(r.key)
                if prev is None:
                    by_key[r.key] = r
                    order.append(r.key)
                elif (prev.demoted and not demoted) or (citation and not prev.citation):
                    # Same lemma reached again: keep the earlier DPD rank, but
                    # it is free if either route is, a citation if either is.
                    by_key[r.key] = Reading(prev.lemma, prev.pos, prev.root, prev.rank,
                                            prev.demoted and demoted, prev.via_form,
                                            prev.citation or citation)
        return [by_key[k] for k in order]

    def _choose_reading(self, readings: list) -> tuple:
        """Rules 2 and 3: (chosen Reading, considered pool, deciding rule).

        Rule 2: demoted readings are used only if nothing else is left.
        Rule 3: lemmas (prior_key) compete on prior mass x weight
        (CITATION_WEIGHT if any of the lemma's readings is a citation of this
        form); ties go to DPD order. Within the chosen lemma, DPD's first
        reading supplies pos and root. One exception, in the spirit of Bug B:
        when DPD's first remaining reading is a present verb spelled exactly
        like the form (bhavati, hoti), it stands; a present-tense citation
        form is the verb, however common a homograph's lemma (bhavant).
        Rule label: "priors" if Rule 3 moved the choice away from DPD's first
        remaining reading, "priors_kept" if it agreed or could not move it,
        "dpd_order" if it did not apply.
        """
        pool = [r for r in readings if not r.demoted] or list(readings)
        first = min(pool, key=lambda r: r.rank)
        lemmas = {}
        for r in pool:
            rank, weight = lemmas.get(r.prior_key, (r.rank, 1.0))
            lemmas[r.prior_key] = (min(rank, r.rank), max(weight, r.weight))
        if not ("priors" in self.rules and self.priors and len(lemmas) > 1):
            return first, pool, "dpd_order"
        if first.pos == "pr" and first.citation:
            return first, pool, "priors_kept"
        score = {l: self.priors.get(l, 0.0) * w for l, (_rank, w) in lemmas.items()}
        b = max(lemmas, key=lambda l: (score[l], -lemmas[l][0]))
        if b == first.prior_key or score[b] < PRIOR_MARGIN * score[first.prior_key]:
            return first, pool, "priors_kept"
        return min((r for r in pool if r.prior_key == b), key=lambda r: r.rank), pool, "priors"

    def _override_reading(self, word: str) -> Optional[Reading]:
        """An entry of READING_OVERRIDES as a Reading (None if not listed)."""
        if "overrides" not in self.rules or word not in READING_OVERRIDES:
            return None
        if word in FUNCTION_WORD_OVERRIDES and "function_words" not in self.rules:
            return None
        if word in V22_OVERRIDES and "v22_overrides" not in self.rules:
            return None
        if word in V24_VERB_OVERRIDES and "verbforms" not in self.rules:
            return None
        lemma, pos, _reason = READING_OVERRIDES[word]
        rows = [self._headword_row(h) for h in self._headwords_for_lemma(lemma)]
        # The root of the lemma's headword with this pos; an override whose
        # pos is the form's (assaṃ: opt of atthi) takes the lemma's first root.
        same = [r for r in rows if r['pos'] == pos] or [r for r in rows if r['root_key']]
        root = self._root_of(same[0]) if same else None
        return Reading(lemma, pos, root, -1)

    def _bug_b_choice(self, word: str, headword_ids: list) -> Optional[int]:
        """Bug B (see _apply_headword_to_token): the present-verb headword id to
        use instead of DPD's first reading, or None."""
        first = self._get_headword_by_id(headword_ids[0])
        short = (word[:-1] + METRICAL_NORMALIZATIONS[word[-1]]
                 if word and word[-1] in METRICAL_NORMALIZATIONS else word)
        citation_forms = {word, short}
        if (first and first.get('pos') not in FINITE_VERB_POS
                and first.get('lemma') not in citation_forms
                and (word.endswith('ti') or word.endswith('tī'))):
            for hid in headword_ids[1:]:
                cand = self._get_headword_by_id(hid)
                if (cand and cand.get('pos') == 'pr'
                        and cand.get('lemma') in citation_forms):
                    return hid
        return None

    def _apply_reading_v2(self, token: TokenInfo, headword_ids: list,
                          whole_ids: Optional[list] = None) -> bool:
        """v2 counterpart of _apply_headword_to_token for a free-standing token.

        whole_ids (B1): choose only among the readings of these whole-word
        headwords (see _whole_word_ids); the other readings stay as
        alternatives."""
        word = token.word
        readings = self._readings(headword_ids, free_standing=True, word=word)
        if not readings:
            return False
        restricted = None
        if whole_ids:
            restricted = [r for r in self._readings(whole_ids, free_standing=True, word=word)
                          if not r.demoted] or None
        override = self._override_reading(word)
        bug_b = None if (override or restricted) else self._bug_b_choice(word, headword_ids)
        if restricted:
            chosen, em_pool, rule = self._choose_reading(restricted)
            pool = [r for r in readings if not r.demoted] or list(readings)
            rule = "whole_word"
        else:
            chosen, pool, rule = self._choose_reading(readings)
            em_pool = pool
        if override:
            chosen, rule = override, "override"
            em_pool = [override]  # an override anchors its reading
            if word not in CONTEXT_DEPENDENT_OVERRIDES:
                pool = [override]
            # else the other readings stay visible as alternatives (sato: santa)
        elif bug_b is not None:
            row = self._headword_row(bug_b)
            chosen = Reading(self.variant_map.get(bug_b, clean_lemma(row['lemma_1'])),
                             row['pos'], self._root_of(row),
                             headword_ids.index(bug_b))
            rule = "bug_b"
            em_pool = [chosen]  # a rule-decided token anchors its reading
        # EM observation for this form: the readings its tokens are shared
        # among, with their weights.
        weights = {}
        for r in em_pool:
            weights[r.prior_key] = max(weights.get(r.prior_key, 0.0), r.weight)
        self.reading_pools[word] = tuple(sorted(weights.items()))
        self.decisions[word] = rule
        token.lemma, token.pos, token.root = chosen.lemma, chosen.pos, chosen.root
        alts = []
        for r in pool:
            if r.lemma != chosen.lemma and r.lemma not in alts:
                alts.append(r.lemma)
        if override and word in OVERRIDE_ALTERNATIVES:
            alts = [a for a in OVERRIDE_ALTERNATIVES[word] if a != chosen.lemma]
        token.lemma_alternatives = alts or None
        if "overrides" in self.rules and word in EDITORIAL_MARKERS:
            token.editorial = EDITORIAL_MARKERS[word]
        return True

    def _only_non_free(self, row) -> bool:
        """True if a lookup row has headwords and every one is non-free."""
        try:
            ids = json.loads(row['headwords']) if row['headwords'] else []
        except (json.JSONDecodeError, TypeError):
            return False
        rows = [self._headword_row(i) for i in ids]
        return bool(rows) and all(r and is_non_free(r['pos'], r['grammar']) for r in rows)

    def _whole_word_ids(self, word: str, headword_ids: list) -> list:
        """B1: DPD headwords that make the form a whole word, in DPD order.

        A headword qualifies if it is spelled like the form (or is a form
        headword spelled like it, yassa 1/2), can stand free, and is not
        itself a sandhi, idiom, or phrase-compound entry (is_phrase_compound;
        those are analysed by their split, as elsewhere in the corpus); tense/mood headwords do not
        count (nāssa opt). If DPD lists a sandhi headword spelled like the
        form BEFORE any such word (kinti, tissa, nayidaṃ, yāyaṃ, hesā, kosi),
        DPD itself ranks the split first, so none qualifies."""
        spellings = {word, self._normalize_variant(word)}
        out = []
        for hid in headword_ids:
            row = self._headword_row(hid)
            if not row or clean_lemma(row['lemma_1']) not in spellings:
                continue
            if row['pos'] in MULTIWORD_POS:
                if not out:
                    return []
                continue
            if (row['pos'] in NO_CITATION_POS or is_non_free(row['pos'], row['grammar'])
                    or is_phrase_compound(row['pos'], row['grammar'])):
                continue
            out.append(hid)
        return out

    def _split_reconstructs(self, word: str, parts: list) -> bool:
        """True if DPD's sandhi rules rebuild `word` from a two-part split
        (tu + eva -> tveva yes; iti + eva -> tveva no). Longer splits (v2.2):
        every part must have a DPD reading and the parts' inner letters must
        appear in order in the word (midhekacce is not m + idha + ekacca,
        since m has no reading)."""
        if len(parts) != 2:
            if "splits2" not in self.rules:
                return True
            if not all(self._get_headword_info(p) for p in parts):
                return False
            pos = 0
            for p in parts:
                core = p[1:-1] if len(p) > 2 else ''
                found = word.find(core, pos)
                if found < 0:
                    return False
                pos = found + len(core)
            return True
        if "splits2" in self.rules and parts[0] == 'na' and parts[1][:1] in 'aāiīuūeo':
            # The negative prefix before a vowel: na + X surfaces as anX
            # (anajjava: na + ajjava; anabhinibbatta). Before a consonant
            # (aX, geminated aXX) it is not counted: it would make na + pañca
            # rebuild appañca and na + gīvā rebuild aggīva, where DPD lists
            # those negated readings first but appaṃ + ca and aggi + iva are
            # meant.
            if word == 'an' + parts[1]:
                return True
        target = tuple(parts)
        for pos in range(1, len(word)):
            for left, right, _w in self.sandhi_engine.apply_at_boundary(word, pos):
                if (left, right) == target:
                    return True
        return False

    def _split_score(self, word: str, parts: list) -> tuple:
        """(reconstructs, mass of the weakest part's lemma) for a split."""
        masses = []
        for part in parts:
            info = self._get_headword_info(part)
            masses.append(self.priors.get(prior_key(info['lemma'], info.get('pos')), 0.0)
                          if info else 0.0)
        return (self._split_reconstructs(word, parts), min(masses) if masses else 0.0)

    @staticmethod
    def _negation_variant(first: list, cand: list) -> bool:
        """True if cand is first with one or more parts read as their a-/an-
        negation (magga + pariyāpanna vs magga + apariyāpanna)."""
        if len(first) != len(cand) or first == cand:
            return False
        strip = lambda x: x[:-1] if x.endswith('ṃ') else x  # noqa: E731
        neg = [c in ('a' + f, 'an' + f) for f, c in zip(first, cand)]
        return any(neg) and all(n or strip(c) == strip(f) for n, f, c in zip(neg, first, cand))

    def _assam_in_split(self, parts: list, components: list) -> None:
        """v2.2: inside a split, assaṃ is the optative of atthi only when the
        other parts are the pronoun ahaṃ or particles (cassaṃ = ca + assaṃ,
        panassaṃ, vatassāhaṃ, ahampāssaṃ). Elsewhere (assampi 'the horse
        too', soḷasaṃsaṃ, futures in -issaṃ) the ordinary choice stands."""
        if "context" not in self.rules or 'assaṃ' not in parts:
            return
        others = [p for p in parts if p != 'assaṃ']
        if (all(p in ASSAM_NEIGHBOURS or p in ASSAM_NEUTRAL for p in others)
                and any(p in ASSAM_NEIGHBOURS for p in others)):
            o = self._override_reading('assaṃ')
            if o:
                i = parts.index('assaṃ')
                components[i] = {"lemma": o.lemma, "pos": o.pos, "root": o.root} if o.root \
                    else {"lemma": o.lemma, "pos": o.pos}

    def _double_negation(self, token: TokenInfo, parts: list) -> bool:
        """v2.4 "nana": the Abhidhamma's double negatives (nanahetu "not
        not-a-root", nanadassanena, nanakenaci) are na + na + X. DPD splits
        them as nanu + aX (nanu + ahetu), which also needs an elided u. When
        the form is spelled nana + X, DPD's split is nanu + a..., and X is
        itself a DPD word, the token becomes na + na + X's own analysis.
        Genuine nanu forms are spelled nanv-/nanā- (nanvāyaṃ, nanāyaṃ)."""
        word = token.word
        if not (len(parts) >= 2 and parts[0] == 'nanu' and parts[1].startswith('a')
                and word.startswith('nana') and len(word) > 5):
            return False
        rest = self.lookup_word(word[4:])
        if rest.sandhi:
            rparts = list(rest.sandhi)
            rcomps = [dict(c) for c in rest.components or []]
        elif rest.lemma:
            rparts = [word[4:]]
            rcomps = [{k: v for k, v in (("lemma", rest.lemma), ("pos", rest.pos),
                                         ("root", rest.root)) if v}]
        else:
            return False
        if len(rcomps) != len(rparts) or not all(c.get('lemma') for c in rcomps):
            return False
        na = self._get_headword_info('na')
        if not na:
            return False
        token.sandhi = ['na', 'na'] + rparts
        token.components = [dict(na), dict(na)] + rcomps
        return True

    def _plural_verb_before_iti(self, parts: list, components: list) -> None:
        """v2.4 "verbforms": inside a split, a part in -nti/-ntī right before
        iti that DPD analyses as a 3rd plural present is the verb
        (uttarantīti = uttaranti + iti, "they cross over"; not the adjective
        uttara or the participle), as the free form before ti already is
        (the v2.2 quotative rule)."""
        for j in range(len(parts) - 1):
            p = parts[j]
            if parts[j + 1] != 'iti' or not re.search(r'nt[iī]$', p):
                continue
            if (components[j].get('pos') in VERBAL_POS):
                continue
            verbs = [a for a in self._lookup_grammar(p)
                     if a[2].startswith('pr 3rd pl')]
            if not verbs:
                continue
            r = self._headword_reading(verbs[0][0], 'pr')
            if r:
                components[j] = {"lemma": r.lemma, "pos": r.pos, "root": r.root} if r.root \
                    else {"lemma": r.lemma, "pos": r.pos}

    @staticmethod
    def _fold(part: str) -> str:
        """A part without its stem-final vowel length or niggahīta, for
        comparing splits (avijjā / avijja, citto / citta, pariyāpannaṃ /
        pariyāpanna)."""
        if part.endswith('ṃ'):
            part = part[:-1]
        if part and part[-1] in 'āoeīū':
            part = part[:-1] + {'ā': 'a', 'o': 'a', 'e': 'a', 'ī': 'i', 'ū': 'u'}[part[-1]]
        return part

    def _hides_negation(self, word: str, first: list, cand: list) -> bool:
        """v2.2: True if cand reads a part as the a-/an- negation of a part of
        DPD's first split, and the first split is the plain concatenation of
        its parts (no sound change at any boundary).

        When the form is literally first[0] + first[1] + ..., the plain
        reading needs no elision, while the negated one needs a vowel to
        disappear into the a-: avijjāhetuko = avijjā + hetuko, not avijja +
        ahetuko ("uncaused"). Where the boundary shows the elision (a long
        vowel the plain parts do not have: vipākābyākata), the negated
        reading stays available (vipāka + abyākata).

        v2.3: an a-initial part counts as a negation only with evidence
        (_is_negation_of): a lexical word that merely begins with a (attā,
        attha) is not one, so atthattā = atthi + attā ("is there a self?")
        is not blocked by DPD's first split attha + ttā. A candidate that only
        re-spells the part before (same stem) and moves the boundary a into
        the next part (muttattā: mutto + attā for mutta + ttā, the abstract
        suffix) is still blocked without such evidence: the plain reading
        needs no elision and that one does. So is one that, without
        negation evidence, also gives the word before a different lemma
        (buddhipaṭilābhattā: paṭilābhī + attā for paṭilābha + ttā): that
        re-analyses both words on prior mass alone."""
        if ''.join(first) != word:
            return False
        folded = [self._fold(p) for p in first]
        for c in cand:
            fc = self._fold(c)
            for k, fp in enumerate(folded):
                if c in first or not ((fc.startswith('an') and fc[2:] == fp)
                                      or (fc.startswith('a') and fc[1:] == fp)):
                    continue
                j = cand.index(c)
                respelled = (k > 0 and j > 0
                             and self._fold(cand[j - 1]) == self._fold(first[k - 1]))
                # (a) The candidate only re-spells the part before, which ends
                # in short a, so the plain boundary cannot hide an elided
                # vowel (mutta|ttā, saṅkhāra|hetuka).
                if respelled and first[k - 1].endswith('a'):
                    return True
                # (b) The part before is spelled as its own lemma and the
                # candidate only re-spells it (avijjā|hetuka vs avijja +
                # ahetuka). Where it is an inflected form whose long vowel is
                # the elided a- (vipākā|byākata), the reading stays available.
                info = self._get_headword_info(first[k - 1]) if k > 0 else None
                if respelled and info and info.get('lemma') == first[k - 1]:
                    return True
                # (c) Otherwise the candidate is a different analysis; it is
                # blocked only if its a-/an- part really is the negation of
                # the plain part and the boundary cannot hide the a- (the
                # negation is on the first part, or the part before ends in
                # short a).
                if (k == 0 or first[k - 1].endswith('a')) and self._is_negation_of(
                        c, first[k]):
                    return True
                # (d) Not a negation, but the candidate also gives the word
                # before a different lemma: it then rests on prior mass alone
                # and re-analyses both words, so DPD's first analysis stands
                # (buddhipaṭilābhattā is not paṭilābhī + attā, vādasatassu
                # not sati + assu, yānassu not ya + assu). atthattā keeps
                # DPD's lemma atthi for the word before, so atthi + attā is
                # allowed.
                if k > 0 and j > 0 and first[k - 1].endswith('a'):
                    before = self._get_headword_info(first[k - 1])
                    after = self._get_headword_info(cand[j - 1])
                    if not (before and after and before.get('lemma') == after.get('lemma')):
                        return True
        return False

    def _negation_rows(self, lemma: str, pos: Optional[str]) -> list:
        """(neg, construction, meaning_1) of the DPD headwords for a lemma
        (those with the given pos if any)."""
        key = (lemma, pos)
        if key not in self._neg_cache:
            rows = [self.conn.execute(
                "SELECT pos, neg, construction, meaning_1 FROM dpd_headwords WHERE id = ?",
                (hid,)).fetchone() for hid in self._headwords_for_lemma(lemma)]
            same = [r for r in rows if r['pos'] == pos]
            self._neg_cache[key] = same or rows
        return self._neg_cache[key]

    def _is_negation_of(self, neg_part: str, plain_part: str) -> bool:
        """v2.3: evidence that neg_part is the a-/an- negation of
        plain_part (both split parts). Either DPD analyses neg_part's chosen
        headword as a negative (its neg field, or a construction starting
        with the prefix na: "na > a + hetu + ka"), or plain_part is a DPD
        headword and neg_part's headword is spelled as a(n) + its lemma with a
        negating meaning (or none; apariyāpanna has no meaning or neg mark
        in DPD). attā (atta 1.1 "self") passes neither test."""
        ic = self._get_headword_info(neg_part)
        if not ic or not ic.get('lemma'):
            return False
        rows = self._negation_rows(ic['lemma'], ic.get('pos'))
        for r in rows:
            if (r['neg'] or '').startswith('neg') or NEG_CONSTRUCTION.match(r['construction'] or ''):
                return True
        ip = self._get_headword_info(plain_part)
        if not ip or not ip.get('lemma') or ic['lemma'] not in ('a' + ip['lemma'],
                                                               'an' + ip['lemma']):
            return False
        return any(not (r['meaning_1'] or '').strip()
                   or NEG_MEANING.match(r['meaning_1'] or '') for r in rows)

    def _best_split_v22(self, splits: list, word: str) -> list:
        """v2.2: compare every later split with DPD's FIRST split (v2.1
        compared each with the current best, so an early weak switch could
        block a better later one: saccaṭṭhena went to sati + aṭṭha because sati
        came before sacca + aṭṭha). A candidate qualifies if it rebuilds the
        form and the first does not, or both rebuild and its weakest part's
        prior mass is at least PRIOR_MARGIN x max(first's, MIN_SPLIT_MASS),
        and it is not a negation variant of the first. Among qualifying
        candidates, the one sharing most parts with the first split wins
        (the smallest departure from DPD's analysis), then the higher
        weakest-part mass, then DPD order. (DPD order as the second key was
        tried and lost more than it gained: it fixed aggīva, 13 tokens, but
        broke ahañcamhi = ahaṃ + ca + amhi, 39 tokens.)"""
        first = splits[0]
        f_score = self._split_score(word, first)
        qualified = []
        for idx, cand in enumerate(splits[1:], 1):
            if f_score[0] and self._negation_variant(first, cand):
                continue
            if self._hides_negation(word, first, cand):
                continue
            score = self._split_score(word, cand)
            if (score[0] and not f_score[0]) or (
                    score[0] == f_score[0]
                    and score[1] >= PRIOR_MARGIN * max(f_score[1], MIN_SPLIT_MASS)):
                shared = sum(1 for p in cand if p in first)
                qualified.append((shared, score[1], -idx, cand))
        if not qualified:
            return first
        return max(qualified)[-1]

    def _best_split(self, deconstructions: list, word: str) -> Optional[list]:
        """B1: choose among DPD's deconstructions instead of taking the first.

        A split the sandhi rules reconstruct beats one they do not (tveva: tu +
        eva, not iti + eva; vāpi: vā + api, not ve + api). Among equals, a
        later split replaces the first only if its weakest part's lemma has at
        least PRIOR_MARGIN times the prior mass of the first split's weakest
        part, and at least PRIOR_MARGIN x MIN_SPLIT_MASS (katamañca: katamaṃ +
        ca, not kata + mañca), and is not a negation variant of it."""
        splits = [[p for p in d.replace(' ', '').split('+') if p] for d in deconstructions]
        splits = [s for s in splits if s]
        if not splits:
            return None
        first = splits[0]
        if "splits2" in self.rules:
            return self._best_split_v22(splits, word)
        best, best_score = first, self._split_score(word, first)
        for cand in splits[1:]:
            if best_score[0] and self._negation_variant(best, cand):
                # X + aY for X + Y: the boundary vowel hides the negation, and
                # the plain reading reconstructs, so prior mass must not flip
                # it (pahātabbahetuka is not pahātabba + ahetuka).
                continue
            score = self._split_score(word, cand)
            if score[0] and not best_score[0]:
                best, best_score = cand, score
            elif (score[0] == best_score[0]
                  and score[1] >= PRIOR_MARGIN * max(best_score[1], MIN_SPLIT_MASS)):
                best, best_score = cand, score
        return best

    def _apply_headword_to_token(self, token: TokenInfo, row) -> bool:
        """Apply headword info from a DPD row to a token. Returns True if successful.

        DPD lists the stem/citation reading first, which is correct for the
        common case (so->ta, me->ahaṃ, bhagavā->bhagavant). For a few homographs
        the first reading is a non-verb but the surface IS a present verb's
        citation form (jānāti listed under adj `ja` before verb `jānāti`).

        Bug B fix: override headword[0] ONLY when ALL hold:
          1. headword[0] is not itself a finite verb;
          2. headword[0]'s lemma is NOT this surface (so a word that is itself a
             first-class noun/participle citation — muni, sappi, assa, nikanti —
             keeps that reading; only words whose sole citation match is a verb,
             like jānāti vs the unrelated lemma `ja`, are eligible);
          3. the surface is a present-tense (-ti/-tī) form; and
          4. a candidate headword is a present verb (pos `pr`) whose lemma is the
             surface (or its metrically-shortened final, jānātī->jānāti).
        Tighter than a blanket "lemma == word": blast-radius measurement showed
        the broad form mis-tagged hundreds of common nouns/pronouns that are
        homographs of aorist/optative/imperative entries.
        """
        if not row or not row['headwords']:
            return False
        if self.rules:
            try:
                headword_ids = json.loads(row['headwords'])
            except (json.JSONDecodeError, TypeError):
                return False
            return bool(headword_ids) and self._apply_reading_v2(token, headword_ids)
        try:
            headword_ids = json.loads(row['headwords'])
            if not headword_ids:
                return False
            hw_info = self._get_headword_by_id(headword_ids[0])
            word = token.word
            short = (word[:-1] + METRICAL_NORMALIZATIONS[word[-1]]
                     if word and word[-1] in METRICAL_NORMALIZATIONS else word)
            citation_forms = {word, short}
            if (hw_info and hw_info.get('pos') not in FINITE_VERB_POS
                    and hw_info.get('lemma') not in citation_forms
                    and (word.endswith('ti') or word.endswith('tī'))):
                for hid in headword_ids[1:]:
                    cand = self._get_headword_by_id(hid)
                    if (cand and cand.get('pos') == 'pr'
                            and cand.get('lemma') in citation_forms):
                        hw_info = cand
                        break
            if hw_info:
                token.lemma = hw_info.get('lemma')
                token.pos = hw_info.get('pos')
                token.root = hw_info.get('root')
                return True
        except (json.JSONDecodeError, TypeError):
            pass
        return False

    def _primary_is_finite_verb(self, word: str) -> bool:
        """True if DPD's FIRST headword for `word` is a finite verb.

        Stricter than _is_finite_verb for the -nti test: DPD keeps adding rare
        verbs whose forms are homographs of common quotatives (v0.4 added
        dukkhati, making dukkhanti a 3pl verb as well as dukkhaṃ + iti). The
        verb reading wins only where DPD ranks it first (santi, bhavissanti).
        """
        row = self._lookup_dpd(word)
        if not row or not row['headwords']:
            return False
        try:
            ids = json.loads(row['headwords'])
        except (json.JSONDecodeError, TypeError):
            return False
        info = self._get_headword_by_id(ids[0]) if ids else None
        return bool(info and info.get('pos') in FINITE_VERB_POS)

    def _is_finite_verb(self, word: str) -> bool:
        """True if any DPD headword for `word` is a finite verb (pr/aor/fut/...).

        A finite verb is a complete word, not host + clitic, so a `host + iti`
        deconstruction of one is suspect even when it reconstructs phonologically
        (saṃ + iti -> santi, but santi is the verb 'they are').
        """
        if word in self._finite_verb_cache:
            return self._finite_verb_cache[word]
        result = False
        row = self._lookup_dpd(word)
        if row and row['headwords']:
            try:
                ids = json.loads(row['headwords'])
                if ids:
                    placeholders = ",".join("?" * len(ids))
                    cur = self.conn.execute(
                        f"SELECT pos FROM dpd_headwords WHERE id IN ({placeholders})",
                        ids)
                    result = any(r['pos'] in FINITE_VERB_POS for r in cur)
            except (json.JSONDecodeError, TypeError):
                pass
        self._finite_verb_cache[word] = result
        return result

    def _iti_surface_forms(self, host: str) -> set:
        """Surface words a quotative split `host + iti` can legitimately produce.

        Enumerates the forward-sandhi outcomes so a deconstruction can be
        accepted only if it actually reconstructs the surface word:
        - niggahīta-final host: ṃ + iti -> ...nti (evaṃ+iti->evanti) OR
          ...miti (vimuttaṃ+iti->vimuttamiti);
        - vowel-final host: short final vowel lengthens (atthi+iti->atthīti,
          hoti+iti->hotīti); long vowel / o / e absorbs the i (atthī+iti->
          atthīti, gammo+iti->gammoti); or the iti stays uncontracted in hiatus
          (dhamadhamā+iti->dhamadhamāiti).
        Each outcome also gets a metrically lengthened final (-ti -> -tī, so
        desessaṃ+iti->desessanti->desessantī). This rejects jānaṃ+iti for
        jānāti while keeping vimuttaṃ+iti for vimuttamiti.
        """
        if not host:
            return set()
        forms = set()
        last = host[-1]
        if last == 'ṃ':
            stem = host[:-1]
            forms.add(stem + 'nti')
            forms.add(stem + 'miti')
        elif last in 'aiu':
            forms.add(host[:-1] + VOWEL_LENGTHEN[last] + 'ti')
            forms.add(host + 'ti')
            forms.add(host + 'iti')  # uncontracted hiatus
        elif last in 'āīūoe':
            forms.add(host + 'ti')
            forms.add(host + 'iti')  # uncontracted hiatus (dhamadhamā+iti)
        # Metrically lengthened final: ...ti -> ...tī
        forms |= {f[:-1] + 'ī' for f in list(forms) if f.endswith('ti')}
        return forms

    def _process_dpd_result(self, token: TokenInfo, row) -> None:
        """Process a DPD lookup result and update the token.

        Handles both sandhi decompositions and direct headword lookups.
        """
        # Check for sandhi decomposition first
        if row['deconstructor']:
            try:
                deconstructions = json.loads(row['deconstructor'])
                parts = self._select_deconstruction(deconstructions, token.word)
                if parts and "splits" in self.rules and row['headwords']:
                    # B1: a whole-word headword spelled like the form beats
                    # the split (yassa, sudaṃ, asīti), unless listed in
                    # KEEP_SPLIT.
                    ids = json.loads(row['headwords'])
                    whole = ([] if token.word in KEEP_SPLIT
                             else self._whole_word_ids(token.word, ids))
                    if whole and self._apply_reading_v2(token, ids, whole_ids=whole):
                        return
                if parts and "nana" in self.rules and self._double_negation(token, parts):
                    self.stats["sandhi_words"] += 1
                    return
                if parts:
                    token.sandhi = parts
                    token.components = []
                    for part in parts:
                        comp_info = self._get_headword_info(part)
                        if comp_info:
                            token.components.append(comp_info)
                        else:
                            token.components.append({"word": part})
                    self._assam_in_split(parts, token.components)
                    if "verbforms" in self.rules:
                        self._plural_verb_before_iti(parts, token.components)
                    self.stats["sandhi_words"] += 1
                    return
            except (json.JSONDecodeError, TypeError):
                pass

        # Get headword info if not a sandhi word
        self._apply_headword_to_token(token, row)

    def _select_deconstruction(self, deconstructions: list, word: str) -> Optional[list]:
        """Pick a usable deconstruction, rejecting spurious quotative splits.

        Bug A fix: a two-piece `host + iti` split is accepted only if it
        reconstructs the surface word (see _iti_surface_forms). This rejects
        DPD's phonologically impossible jānaṃ+iti for the verb jānāti while
        keeping valid quotatives (vimuttaṃ+iti, hoti+iti).

        Behaviour is engaged ONLY when the PRIMARY (first) deconstruction is a
        two-piece quotative split. In that case the first quotative split that
        reconstructs wins (atthā+iti rejected -> atthī+iti for atthīti); if none
        reconstruct, fall through to headword lookup. Crucially we never fall
        back to a non-quotative alternative the primary outranks (this avoids
        visesīti's bogus "vise + asīti"). When the primary is non-quotative or
        multi-piece, the prior "use the first deconstruction" behaviour stands.

        Reconstruction alone cannot reject a quotative split whose host is
        niggahīta-final and whose surface is a finite verb: saṃ + iti DOES
        surface as santi, yet santi is the verb "they are" (and saṃ is itself a
        rare optative, so a "host is a verb" test does not help). The signal is
        the -nti ending: a ṃ-host contracts to -nti only as the 3rd-plural verb
        ending; a genuinely QUOTED 3pl verb surfaces as -ntīti (gacchanti+iti ->
        gacchantīti), never bare -nti. So a reconstructing quotative split is
        rejected when the surface ends in -nti (or its metrically lengthened -ntī)
        and is itself a finite verb (santi, bhavissanti, abhinandunti, desessantī
        -> the verb). This mirrors the -ti rule
        for jānāti. Otherwise the first reconstructing candidate wins (we do not
        re-rank hosts among valid quotative splits — that is homograph
        disambiguation outside this fix's scope).
        Returns the chosen parts, or None to fall through to headword lookup.
        """
        if not deconstructions:
            return None
        first = [p for p in deconstructions[0].replace(' ', '').split('+') if p]
        if not (len(first) == 2 and first[-1] == 'iti'):
            # Since DPD v0.4 the ranking can put a non-quotative pair ahead of
            # a valid quotative (visesīti: "vise + asīti" before "visesī +
            # iti"). A two-piece primary yields to a quotative split that
            # reconstructs the surface; longer primaries keep DPD's choice.
            if len(first) == 2:
                for dec in deconstructions[1:]:
                    parts = [p for p in dec.replace(' ', '').split('+') if p]
                    if (len(parts) == 2 and parts[-1] == 'iti'
                            and word in self._iti_surface_forms(parts[0])
                            and not self._is_finite_verb(word)):
                        return parts
            if "splits" in self.rules and len(deconstructions) > 1 and first:
                return self._best_split(deconstructions, word)
            return first or None
        candidates = []
        for dec in deconstructions:
            parts = [p for p in dec.replace(' ', '').split('+') if p]
            if (len(parts) == 2 and parts[-1] == 'iti'
                    and word in self._iti_surface_forms(parts[0])):
                candidates.append(parts)
        if not candidates:
            return None  # no quotative split reconstructs -> headword fallback
        # -nti/-ntī finite verb is a 3rd-plural verb, not a quotative (santi, not
        # saṃ+iti). The metrically lengthened -ntī surface (desessantī) usually
        # lacks its own DPD entry — the split is reached by normalising to -nti —
        # so also test that shortened form for finite-verb status.
        if word.endswith(('nti', 'ntī')):
            short = word[:-1] + 'i' if word.endswith('ntī') else word
            if self._primary_is_finite_verb(word) or self._primary_is_finite_verb(short):
                return None
        return candidates[0]

    def _get_headword_info(self, word: str) -> Optional[dict]:
        """Get headword info for a word (used for sandhi components)."""
        cursor = self.conn.execute("""
            SELECT headwords FROM lookup WHERE lookup_key = ?
        """, (word,))
        row = cursor.fetchone()
        if row and row['headwords']:
            try:
                headword_ids = json.loads(row['headwords'])
                if ("comp_overrides" in self.rules and word in READING_OVERRIDES
                        and word not in EDITORIAL_MARKERS
                        and not (word in V22_OVERRIDES and "context" in self.rules)):
                    # B3: overrides hold inside split words too (satova ->
                    # sata + eva; subhantveva -> ... + iti + eva).
                    o = self._override_reading(word)
                    if o:
                        info = {"lemma": o.lemma, "pos": o.pos}
                        if o.root:
                            info["root"] = o.root
                        return info
                if headword_ids and self.rules:
                    # v2: Rules 1 and 3 for components; no free-standing
                    # demotion (a comps-only reading is right in a compound).
                    readings = self._readings(headword_ids, free_standing=False, word=word)
                    if readings:
                        chosen = self._choose_reading(readings)[0]
                        info = {"lemma": chosen.lemma, "pos": chosen.pos}
                        if chosen.root:
                            info["root"] = chosen.root
                        return info
                if headword_ids:
                    return self._get_headword_by_id(headword_ids[0])
            except (json.JSONDecodeError, TypeError):
                pass
        return None

    def _get_headword_by_id(self, hw_id: int) -> Optional[dict]:
        """Get headword details by ID."""
        cursor = self.conn.execute("""
            SELECT lemma_1, pos, root_key FROM dpd_headwords WHERE id = ?
        """, (hw_id,))
        row = cursor.fetchone()
        if row:
            # Clean lemma (remove version numbers like "dhamma 1.01" -> "dhamma")
            lemma = row['lemma_1']
            if lemma:
                lemma = LEMMA_VERSION_PATTERN.sub('', lemma)

            result = {"lemma": lemma, "pos": row['pos']}
            if row['root_key']:
                # DPD root keys already carry the sign ("√vajj"); don't double it.
                result["root"] = f"√{row['root_key'].lstrip('√')}"
            return result
        return None

    def lemmatize_segment(self, segment: dict,
                          strategies: list[LookupStrategy] = None,
                          prev_pali: Optional[str] = None,
                          next_pali: Optional[str] = None) -> dict:
        """Lemmatize a single segment. prev_pali/next_pali: the text of the
        segments before and after it (None at the edge of a text), which the
        v2.5 context rules may consult (assu lists split one item per
        segment; a Vinaya definition "X nāma" explained in the next segment)."""
        pali_text = segment.get("pali", "")
        tokens = self.tokenize(pali_text)
        self._prev_words = self.tokenize(prev_pali) if prev_pali else []
        self._next_words = self.tokenize(next_pali) if next_pali else []

        token_infos = []
        for word in tokens:
            self.stats["total_words"] += 1
            self.word_freq[word] += 1
            self.stats["unique_words"].add(word)
            token_info = self.lookup_word(word, strategies=strategies)
            token_infos.append(token_info.to_dict())

        if "context" in self.rules:
            self._apply_context_rules(token_infos)
        if self.respell_map:
            token_infos = self._respell_tokens(token_infos)
        for t in token_infos:
            if t.get('lemma') and not t.get('editorial'):
                self.emitted_lemmas[t['lemma']] += 1

        return {
            "id": segment["id"],
            "pali": pali_text,
            "tokens": token_infos
        }

    def _respell_tokens(self, toks: list) -> list:
        """v2.5 "respell": the final step of a segment. Every free lemma and
        component lemma whose (lemma, pos) is in respell_map takes its group's
        canonical spelling, and lemma_alternatives are respelled the same way
        (respell_alt; duplicates and the chosen lemma dropped). Nothing else
        changes. Token dicts are copied, so the word cache keeps DPD's
        spellings and no later choice sees a respelled lemma."""
        def lemma_of(d):
            return self.respell_map.get((d.get('lemma'), d.get('pos')), d.get('lemma'))

        def alts_of(lemma, alts):
            out = []
            for a in alts or []:
                a = self.respell_alt.get(a, a)
                if a != lemma and a not in out:
                    out.append(a)
            return out

        out = []
        for t in toks:
            new = t
            if t.get('lemma') and (t['lemma'], t.get('pos')) in self.respell_map:
                new = dict(t, lemma=lemma_of(t))
            if t.get('lemma_alternatives'):
                alts = alts_of(new.get('lemma'), t['lemma_alternatives'])
                if alts != t['lemma_alternatives']:
                    new = dict(new)
                    if alts:
                        new['lemma_alternatives'] = alts
                    else:
                        new.pop('lemma_alternatives', None)
            comps = t.get('components')
            if comps and any((c.get('lemma'), c.get('pos')) in self.respell_map
                             or c.get('lemma_alternatives') for c in comps):
                new_comps = []
                for c in comps:
                    nc = c
                    if (c.get('lemma'), c.get('pos')) in self.respell_map:
                        nc = dict(c, lemma=lemma_of(c))
                    if c.get('lemma_alternatives'):
                        alts = alts_of(nc.get('lemma'), c['lemma_alternatives'])
                        if alts != c['lemma_alternatives']:
                            nc = dict(nc)
                            if alts:
                                nc['lemma_alternatives'] = alts
                            else:
                                nc.pop('lemma_alternatives', None)
                    new_comps.append(nc)
                if new_comps != comps:
                    new = dict(new, components=new_comps)
            out.append(new)
        return out

    # ------------------------------------------------------------------
    # v2.2 context rules (token level)
    # ------------------------------------------------------------------

    def _lookup_grammar(self, word: str) -> list:
        """DPD's inflection analyses of a form, [(lemma, pos, analysis)],
        without letters, verbal endings, roots, and other non-words; for a
        metrically lengthened final vowel the short spelling is added."""
        if word in self._grammar_cache:
            return self._grammar_cache[word]
        out = []
        spellings = [word]
        if word and word[-1] in METRICAL_NORMALIZATIONS:
            spellings.append(word[:-1] + METRICAL_NORMALIZATIONS[word[-1]])
        if word.endswith(('n', 'm')) and len(word) > 2:
            spellings.append(word[:-1] + 'ṃ')  # gaccheyyun ti = gaccheyyuṃ
        for w in spellings:
            row = self.conn.execute("SELECT grammar FROM lookup WHERE lookup_key = ?",
                                    (w,)).fetchone()
            if row and row['grammar']:
                try:
                    out += [tuple(g[:3]) for g in json.loads(row['grammar'])
                            if len(g) >= 3 and g[1] not in CONTEXT_JUNK_POS]
                except (json.JSONDecodeError, TypeError):
                    pass
        self._grammar_cache[word] = out
        return out

    def _token_analyses(self, tok: dict) -> list:
        """Analyses of a token: of its surface, or of its sandhi parts."""
        out = list(self._lookup_grammar(tok['word']))
        for part in tok.get('sandhi') or []:
            out += self._lookup_grammar(part)
        return out

    def _last_part_analyses(self, tok: dict) -> list:
        """Analyses of the final word of a token (its last sandhi part)."""
        parts = tok.get('sandhi') or [tok['word']]
        return self._lookup_grammar(parts[-1])

    @staticmethod
    def _is_finite(analysis: str) -> bool:
        return analysis.split()[0] in CONTEXT_FINITE

    def _is_sg_vocative(self, tok: dict) -> bool:
        """Every DPD analysis is a vocative, and one is singular (āvuso,
        mahārāja, ānanda, bhante; not bhikkhave, which is plural only)."""
        g = self._lookup_grammar(tok['word'])
        return bool(g) and all(' voc ' in f" {a[2]} " for a in g) and any(
            'voc sg' in a[2] for a in g)

    def _is_2sg_verb(self, tok: dict) -> bool:
        fin = [a for a in self._lookup_grammar(tok['word']) if self._is_finite(a[2])]
        return bool(fin) and any('2nd sg' in a[2] for a in fin) and not any(
            '3rd' in a[2] for a in fin)

    def _apply_context_rules(self, toks: list) -> None:
        """v2.2 token-level rules, applied after type-level lemmatization.

        sati (locative absolute): a free sati right after a word whose last
        part DPD analyses as a locative, skipping up to three enclitics
        (CONTEXT_ENCLITICS: imasmiṃ sati, avijjāya sati, jātiyā kho sati,
        kimhi nu kho sati) is santa, the participle of atthi, in the locative
        absolute ("when there is ..."), as DPD analyses sati 2.1 (prp, masc
        loc sg of santa). Exception: after samaye, a temporal locative, sati
        is the noun (Abhidhamma "tasmiṃ samaye sati hoti").

        te (2nd person): a free te is tvaṃ ("to you, your") if (a) the
        segment has a singular vocative (every DPD analysis vocative, one
        singular), or (b) one of the next two words is a 2nd sg finite verb;
        AND nothing marks te as the plural pronoun: no word within one before
        and three after (vocatives aside) with a nom/acc plural analysis, no
        3rd plural verb anywhere in the segment (including inside sandhi
        tokens), and no relative ye/yā/yāni before te (the correlative "ye
        ... te"). Otherwise te stays ta, with tvaṃ as an alternative.
        """
        for i, tok in enumerate(toks):
            nxt = toks[i + 1]['word'] if i + 1 < len(toks) else None
            word = tok.get('word')
            if (tok.get('lemma') and not tok.get('sandhi') and word and word[-1] in 'īū'
                    and nxt in QUOTATIVE_WORDS):
                self._before_quotative(toks, i)
            else:
                self._context_token(toks, i)

    def _context_token(self, toks: list, i: int) -> None:
        """The token-level rules for toks[i] (sati, te, vāti); see
        _apply_context_rules."""
        tok = toks[i]
        word = tok.get('word')
        nxt = toks[i + 1]['word'] if i + 1 < len(toks) else None
        if word == 'sati' and tok.get('lemma') == 'sati':
            if self._sati_is_loc_abs(toks, i):
                alts = ['sati'] + [a for a in (tok.get('lemma_alternatives') or [])
                                   if a not in ('santa', 'sati')]
                tok.update({'lemma': 'santa', 'pos': 'prp', 'root': COPULA_ROOT,
                            'lemma_alternatives': alts})
                self.stats['context_sati'] += 1
        elif word == 'te' and tok.get('lemma') == 'ta':
            if self._te_is_second_person(toks, i):
                alts = ['ta'] + [a for a in (tok.get('lemma_alternatives') or [])
                                 if a not in ('ta', 'tvaṃ')]
                tok.update({'lemma': 'tvaṃ', 'pos': 'pron', 'lemma_alternatives': alts})
                tok.pop('root', None)
                self.stats['context_te'] += 1
        elif word == 'vāti' and i == 0 and tok.get('sandhi') and nxt is not None:
            # v2.2: segment-initial vāti (verse: "vāti gandho disā sabbā",
            # dhp56 "vāti devesu uttamo") is the verb "blows"; the
            # quotative vā + iti ends a list item, never starts one.
            verb = self._headword_reading('vāti', 'pr')
            if verb:
                for key in ('sandhi', 'components'):
                    tok.pop(key, None)
                tok.update({'lemma': verb.lemma, 'pos': verb.pos,
                            'lemma_alternatives': ['vā', 'iti']})
                if verb.root:
                    tok['root'] = verb.root
                self.stats['context_vati'] += 1
        else:
            self._context_v24(toks, i)

    # ------------------------------------------------------------------
    # v2.4 context rules (token level)
    # ------------------------------------------------------------------

    def _set_reading(self, tok: dict, r: Reading, stat: str) -> None:
        """Give tok the reading r, keeping its old lemma first among the
        alternatives."""
        alts = [tok['lemma']] + [a for a in (tok.get('lemma_alternatives') or [])
                                 if a not in (tok['lemma'], r.lemma)]
        tok.update({'lemma': r.lemma, 'pos': r.pos, 'lemma_alternatives': alts})
        if r.root:
            tok['root'] = r.root
        else:
            tok.pop('root', None)
        self.stats[stat] += 1

    def _word_readings(self, word: str) -> list:
        """The free-standing readings of a form (Rules 1 and 2), DPD order."""
        row = self._lookup_dpd(word)
        if not row or not row['headwords']:
            return []
        try:
            ids = json.loads(row['headwords'])
        except (json.JSONDecodeError, TypeError):
            return []
        return self._readings(ids, free_standing=True, word=word)

    def _name_reading(self, word: str) -> Optional[Reading]:
        """The first DPD reading of a form whose headword is a proper name
        (meaning "name of ..."), after form resolution; None if none."""
        row = self._lookup_dpd(word)
        if not row or not row['headwords']:
            return None
        for hid in json.loads(row['headwords']):
            h = self._headword_row(hid)
            if not h:
                continue
            srcs = [h]
            if (h['stem'] or '').startswith('!'):
                srcs = self._resolve_form(hid) or [h]
            for src in srcs:
                m = self.conn.execute("SELECT meaning_1, meaning_2 FROM dpd_headwords "
                                      "WHERE id = ?", (src['id'],)).fetchone()
                if m and NAME_MEANING.search(m['meaning_1'] or m['meaning_2'] or ''):
                    return Reading(self.variant_map.get(src['id'], clean_lemma(src['lemma_1'])),
                                   src['pos'], self._root_of(src), 0)
        return None

    def _is_name_lemma(self, lemma: str) -> bool:
        """Some DPD headword of this lemma is a proper name (moggallāna,
        nāgasena): the token already has a name reading and keeps it."""
        for hid in self._headwords_for_lemma(lemma):
            m = self.conn.execute("SELECT meaning_1, meaning_2 FROM dpd_headwords WHERE id = ?",
                                  (hid,)).fetchone()
            if m and NAME_MEANING.search(m['meaning_1'] or m['meaning_2'] or ''):
                return True
        return False

    def _noun_singular(self, word: str) -> bool:
        """DPD analyses the form as a noun, and every noun analysis is singular."""
        nouns = [a for a in self._lookup_grammar(word) if a[1] == 'noun']
        return bool(nouns) and all(' sg' in f" {a[2]}" and ' pl' not in f" {a[2]}"
                                   for a in nouns)

    def _context_v24(self, toks: list, i: int) -> None:
        """v2.4 token-level rules for toks[i]: names, agent, verbforms
        (imperative), assu. See the V24_FIXES comment."""
        tok = toks[i]
        word = tok.get('word') or ''
        if not tok.get('lemma') or tok.get('sandhi'):
            return
        prev = toks[i - 1] if i > 0 else None
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if "assu" in self.rules and word == 'assu':
            self._assu(toks, i)
            return
        if "agent" in self.rules and word.endswith('tā') and not tok['lemma'].endswith('tar'):
            j = i + 1
            if j < len(toks) and toks[j]['word'] in CONTEXT_ENCLITICS:
                j += 1
            if (j < len(toks) and toks[j]['word'] in AGENT_COPULAS
                    and not ("agent_subject" in self.rules and self._not_agent_subject(toks, i))):
                agents = [r for r in self._word_readings(word)
                          if r.lemma.endswith('tar') and r.pos == 'masc']
                if agents:
                    self._set_reading(tok, agents[0], 'context_agent')
                    return
        if ("verbforms" in self.rules and IMPERATIVE_ENDING.search(word)
                and tok.get('pos') not in VERBAL_POS and self._imperative_context(toks, i)
                and not ("imperative_noun" in self.rules and self._imperative_is_noun(toks, i))):
            imps = [a for a in self._lookup_grammar(word) if a[2].startswith('imp 2nd sg')]
            r = self._headword_reading(imps[0][0], 'pr') if imps else None
            if r:
                self._set_reading(tok, r, 'context_imperative')
                return
        if "names" in self.rules and tok.get('pos') not in NAME_BLOCKED_POS:
            after_title = (prev is not None and not prev.get('sandhi')
                           and prev.get('lemma') in NAME_TITLE_LEMMAS)
            before_nama = (nxt is not None and nxt['word'] in NAME_MARKERS
                           and tok.get('pos') not in NAME_BLOCKED_BEFORE_NAMA)
            before_noun = (nxt is not None and not nxt.get('sandhi')
                           and nxt.get('lemma') in NAME_HONORIFIC_LEMMAS
                           and tok.get('pos') not in NAME_BLOCKED_BEFORE_NOUN
                           and self._noun_singular(nxt['word']))
            if after_title or before_nama or before_noun:
                if "names_agree" in self.rules:
                    self._agreeing_name(toks, i, after_title, before_nama, before_noun)
                    return
                r = self._name_reading(word)
                if r and r.lemma != tok['lemma'] and not self._is_name_lemma(tok['lemma']):
                    self._set_reading(tok, r, 'context_name')

    # ------------------------------------------------------------------
    # v2.5 context checks
    # ------------------------------------------------------------------

    @staticmethod
    def _features(analyses: list, lemma: Optional[str] = None) -> set:
        """(gender, case, number) of DPD analyses ("masc nom sg"), for one
        lemma if given; analyses that are not nominal are skipped."""
        out = set()
        for lem, _pos, a in analyses:
            parts = a.split()
            if (lemma is None or lem == lemma) and len(parts) == 3 \
                    and parts[0] in GENDERS and parts[2] in ('sg', 'pl'):
                out.add(tuple(parts))
        return out

    def _noun_features(self, tok: dict) -> set:
        """(gender, case, number) of a token's noun analyses (nāma itself
        and its forms are not a referent noun)."""
        nouns = [a for a in self._lookup_grammar(tok['word'])
                 if a[1] == 'noun' and a[0] not in NAME_MARKER_LEMMAS]
        return self._features(nouns)

    @staticmethod
    def _agrees(name: set, noun: set) -> bool:
        """The name's forms and the noun's share a case and number, and a
        gender when the noun shows the referent's sex (all its analyses
        masculine, or all feminine); a neuter noun (nagaraṃ) does not show
        it."""
        genders = {g for g, _c, _n in noun}
        check_gender = len(genders) == 1 and genders <= {'masc', 'fem'}
        return any(c1 == c2 and n1 == n2 and (g1 == g2 or not check_gender)
                   for g1, c1, n1 in name for g2, c2, n2 in noun)

    def _name_readings(self, word: str) -> list:
        """Every DPD reading of a form whose headword is a proper name, in
        DPD order (see _name_reading)."""
        row = self._lookup_dpd(word)
        if not row or not row['headwords']:
            return []
        out = []
        for hid in json.loads(row['headwords']):
            h = self._headword_row(hid)
            if not h:
                continue
            srcs = [h]
            if (h['stem'] or '').startswith('!'):
                srcs = self._resolve_form(hid) or [h]
            for src in srcs:
                m = self.conn.execute("SELECT meaning_1, meaning_2 FROM dpd_headwords "
                                      "WHERE id = ?", (src['id'],)).fetchone()
                if m and NAME_MEANING.search(m['meaning_1'] or m['meaning_2'] or ''):
                    r = Reading(clean_lemma(src['lemma_1']), src['pos'], self._root_of(src), 0)
                    if all(r.key != o.key for o in out):
                        out.append(r)
        return out

    def _is_explained(self, toks: list, i: int) -> bool:
        """The Vinaya's word commentary: "X nāma" followed by an explanation
        of X, which repeats X (the same form or another form of the same
        lemma) after nāma in the segment or in the next segment ("visāṇaṃ
        nāma" / "yaṃ kiñci visāṇaṃ ..."). Then X is the defined word, not a
        name."""
        tok = toks[i]
        later = [t['word'] for t in toks[i + 2:]] + list(self._next_words)
        for w in later:
            if w == tok['word']:
                return True
            other = self.lookup_word(w)
            if other.lemma and other.lemma == tok.get('lemma'):
                return True
        return False

    def _agreeing_name(self, toks: list, i: int, after_title: bool, before_nama: bool,
                       before_noun: bool) -> None:
        """v2.5 "names_agree": the names rule with agreement checks.

        - An imperative 2nd sg before a word that can be a singular vocative
          is the verb ("ciraṃ jīva gahapati": live long, householder), unless
          the token's own lemma has PRIOR_MARGIN times the verb's prior mass
          (ānanda before bhikkhu is the name, not ānandati; rājā rājā).
        - "X nāma" explained in what follows is a definition (_is_explained).
        - Of the DPD name readings, the first whose gender is one the surface
          form has (DPD analyses the form as that name in that gender), and
          which agrees (_agrees) with the noun that shows the referent: the
          title before it (āyasmā), the honorific noun after it, or the noun
          after nāma (or, if none, a noun of the same case and number right
          before X). "sudhammā nāma janikā" is feminine and keeps no
          masculine name; "pokkharaṇiyā rājā" (a locative before a new
          subject) shares no case with rājā and is no name."""
        tok, word = toks[i], toks[i]['word']
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if nxt is not None and nxt['word'] not in NAME_MARKERS and (self._is_vocative(nxt) or any(
                'voc sg' in a[2] for a in self._lookup_grammar(nxt['word']))):
            imps = [a for a in self._lookup_grammar(word) if a[2].startswith('imp 2nd sg')]
            r = self._headword_reading(imps[0][0], 'pr') if imps else None
            if r and (self.priors.get(prior_key(tok['lemma'], tok.get('pos')), 0.0)
                      < PRIOR_MARGIN * self.priors.get(r.prior_key, 0.0)):
                if r.lemma != tok['lemma']:
                    self._set_reading(tok, r, 'context_imperative')
                return
        if before_nama and not after_title and self._is_explained(toks, i):
            return
        if self._is_name_lemma(tok['lemma']):
            return
        nouns = []
        if after_title:
            nouns.append(self._features(self._lookup_grammar(toks[i - 1]['word'])))
        if before_noun:
            nouns.append(self._noun_features(nxt))
        analyses = self._lookup_grammar(word)
        if before_nama:
            f = self._noun_features(toks[i + 2]) if i + 2 < len(toks) else set()
            if not f:
                # No noun after nāma: a noun right before X (skipping ca and
                # enclitics) in the same case and number shows the referent
                # ("mātā ca candimā nāma").
                j = i - 1
                while j >= 0 and toks[j]['word'] in CONTEXT_ENCLITICS:
                    j -= 1
                if j >= 0:
                    prev_f = self._noun_features(toks[j])
                    own = {(c, n) for _g, c, n in self._features(analyses)}
                    if {(c, n) for _g, c, n in prev_f} & own:
                        f = prev_f
            if f:
                nouns.append(f)
        for r in self._name_readings(word):
            forms = {f for f in self._features(analyses, r.lemma) if f[0] == r.pos}
            if forms and all(self._agrees(forms, n) for n in nouns if n):
                if r.lemma != tok['lemma']:
                    self._set_reading(tok, r, 'context_name')
                return

    def _head_analyses(self, tok: dict) -> list:
        """Analyses of a token's main word: the word, or its last sandhi part
        that is not an enclitic (bhittipi: bhitti)."""
        parts = [p for p in (tok.get('sandhi') or [tok['word']])
                 if p not in CONTEXT_ENCLITICS]
        return self._lookup_grammar(parts[-1]) if parts else []

    def _not_agent_subject(self, toks: list, i: int) -> bool:
        """v2.5 "agent_subject": the -tā form at toks[i] is the participle,
        not the agent noun, if the word before it (skipping enclitics and na)
        is an agent in the instrumental plural (every noun and pronoun
        analysis instr or abl, one plural: "aññehi manussehi ñātā hoti",
        known by other people; a singular instrumental is usually manner or
        company: "mettacittena bhāsitā hoti", "janena kattā hoti"), or a
        feminine or neuter subject (a nominative singular noun or pronoun
        analysis, none of them masculine, and no accusative analysis, since a
        neuter in -aṃ is also the object: "dhūmaṃ kattā hoti" is the agent;
        "bhittipi rakkhitā hoti", the wall is protected). Adjective analyses
        do not count (vācaṃ is also the
        neuter nominative of an adjective vāca, but here the object)."""
        j = i - 1
        while j >= 0 and toks[j]['word'] in CONTEXT_ENCLITICS | {'na'}:
            j -= 1
        if j < 0:
            return False
        head = self._head_analyses(toks[j])
        feats = self._features([a for a in head if a[1] in ('noun', 'pron')])
        if not feats:
            return False
        if all(c in ('instr', 'abl') for _g, c, _n in feats) and any(n == 'pl' for *_x, n in feats):
            return True
        nom_sg = {g for g, c, n in feats if c == 'nom' and n == 'sg'}
        if any(c == 'acc' for _g, c, _n in feats):
            return False  # -aṃ nouns are also accusatives: the object (dhūmaṃ kattā)
        return bool(nom_sg) and 'masc' not in nom_sg

    def _imperative_is_noun(self, toks: list, i: int) -> bool:
        """v2.5 "imperative_noun": before a vocative (not before tvaṃ), an
        -ehi form that DPD also analyses as the instrumental or ablative
        plural of a noun stays the noun ("kāmehi, bho gotama").

        In the canon every -ehi form the v2.4 rule made an imperative before
        a vocative also has such a noun reading (āgamehi, pasādehi, kappehi,
        kāmehi), and all but kāmehi are imperatives, so this test does not
        separate them: with it, the -ehi + vocative part of the v2.4 rule
        changes nothing, and only -ehi before tvaṃ is the imperative."""
        j = i + 1
        while j < len(toks) and j - i <= 2 and toks[j]['word'] in IMPERATIVE_SKIP:
            j += 1
        if j < len(toks) and toks[j]['word'] == 'tvaṃ':
            return False
        return any(a[1] == 'noun' and re.search(r'\b(instr|abl) pl\b', a[2])
                   for a in self._lookup_grammar(toks[i]['word']))

    def _neighbour_tokens(self, toks: list, i: int, window: int) -> list:
        """v2.5: tokens of the neighbouring segments that fall within
        `window` words of toks[i] (type-level lemmas), so that a list given
        one item per segment ("medo" / "assu" / "vasā") is read as a list."""
        out = []
        before = window - i
        if before > 0 and self._prev_words:
            out += [self.lookup_word(w).to_dict() for w in self._prev_words[-before:]]
        after = window - (len(toks) - 1 - i)
        if after > 0 and self._next_words:
            out += [self.lookup_word(w).to_dict() for w in self._next_words[:after]]
        return out

    def _imperative_context(self, toks: list, i: int) -> bool:
        """The next word (after tāva, dāni, me) is tvaṃ or a singular
        vocative, not a particle (DPD also analyses na as a vocative)."""
        j = i + 1
        while j < len(toks) and j - i <= 2 and toks[j]['word'] in IMPERATIVE_SKIP:
            j += 1
        if j >= len(toks):
            return False
        t = toks[j]
        w = t['word']
        if w == 'tvaṃ':
            return True
        if w == 'na' or w in CONTEXT_ENCLITICS or w == 'āvuso':
            return False
        return w in ADDRESS_WORDS or self._is_sg_vocative(t)

    def _assu(self, toks: list, i: int) -> None:
        """v2.4 "assu": bare assu is the noun assu "tear" when a word within
        ASSU_WINDOW is a bodily fluid or part or a word of weeping ("medo assu
        vasā", "asuci assu lohitaṃ", "rodantānaṃ assu passannaṃ"); otherwise
        the optative 3rd plural of atthi ("ye assu darathā", "nīlā assu"),
        DPD's assu 3.1. Not the aorist assosi, which v2.3 chose for every
        token. The other readings stay as alternatives."""
        tok = toks[i]
        near = toks[max(0, i - ASSU_WINDOW):i] + toks[i + 1:i + 1 + ASSU_WINDOW]
        clues = ASSU_TEAR_LEMMAS
        if "assu_context" in self.rules:
            near = near + self._neighbour_tokens(toks, i, ASSU_WINDOW)
            clues = ASSU_TEAR_LEMMAS | ASSU_CONTEXT_LEMMAS
        lemmas = set()
        for t in near:
            if t.get('lemma'):
                lemmas.add(t['lemma'])
            for c in t.get('components') or []:
                if c.get('lemma'):
                    lemmas.add(c['lemma'])
        tear = bool(lemmas & clues) or any(
            (t.get('word') or '').startswith(ASSU_TEAR_WORDS) for t in near)
        r = (self._headword_reading('assu', 'nt') if tear
             else Reading('atthi', 'opt', COPULA_ROOT, 0))
        if r and r.lemma != tok['lemma']:
            self._set_reading(tok, r, 'context_assu')

    def _headword_reading(self, lemma: str, pos: str) -> Optional[Reading]:
        """The first DPD headword with this lemma and pos, as a Reading."""
        for hid in self._headwords_for_lemma(lemma):
            row = self._headword_row(hid)
            if row['pos'] == pos:
                return Reading(self.variant_map.get(hid, lemma), pos, self._root_of(row), 0)
        return None

    def _before_quotative(self, toks: list, i: int) -> None:
        """v2.2: a final ī/ū right before the quotative ti is sandhi
        lengthening (atthī ti = atthi + iti), so the word is lemmatized as its
        short form: as the verb if the short form is a finite verb, else by
        the short form's own type-level choice. Applied only when the short
        form resolves to a different lemma.

        v2.3: the short form then goes through the same token-level
        context rules as if it stood in the text (_context_token), so
        "passaddhiyā satī ti" is the locative absolute santa, like
        "passaddhiyā sati". The recorded surface stays the long form."""
        tok = toks[i]
        short = tok['word'][:-1] + METRICAL_NORMALIZATIONS[tok['word'][-1]]
        if not self._has_useful_data(self._lookup_dpd(short)):
            return
        st = self.lookup_word(short).to_dict()
        if not st.get('lemma'):
            return
        if "context" in self.rules:
            probe = dict(st, word=short)
            saved = toks[i]
            toks[i] = probe
            try:
                self._context_token(toks, i)
            finally:
                toks[i] = saved
            st = probe
        if st['lemma'] == tok['lemma']:
            return
        alts = [tok['lemma']] + [a for a in (st.get('lemma_alternatives') or [])
                                 if a != tok['lemma']]
        tok.update({'lemma': st['lemma'], 'pos': st.get('pos'), 'lemma_alternatives': alts})
        if st.get('root'):
            tok['root'] = st['root']
        else:
            tok.pop('root', None)
        key = 'context_quote_verb' if st.get('pos') in FINITE_VERB_POS else 'context_quote_other'
        self.stats[key] += 1

    def _is_vocative(self, tok: dict) -> bool:
        """A word of address: every DPD analysis is a vocative (bhikkhave,
        gotama, mahārāja), or one of ADDRESS_WORDS, which DPD analyses as
        indeclinables or also as other cases (āvuso, bhante, bho)."""
        if tok['word'] in ADDRESS_WORDS:
            return True
        g = self._lookup_grammar(tok['word'])
        return bool(g) and all(' voc ' in f" {a[2]} " for a in g)

    def _sati_is_loc_abs(self, toks: list, i: int) -> bool:
        """v2.2: sati is the locative absolute if (a) the nearest word before
        it, skipping enclitics and vocatives (jātiyā kho sati, rūpe kho
        bhikkhave sati, roge hi bho gotama sati), is a locative other than
        samaye; or (b) the nearest word after it, skipping enclitics and vā,
        is a locative (sati vā upādisese, sati sati āyatane, sati
        satiāyatane)."""
        j, skipped = i - 1, 0
        while j >= 0 and skipped < 4 and (toks[j]['word'] in CONTEXT_ENCLITICS
                                          or self._is_vocative(toks[j])):
            j, skipped = j - 1, skipped + 1
        if j >= 0 and toks[j]['word'] != 'samaye' and toks[j]['word'] not in CONTEXT_ENCLITICS \
                and any(' loc ' in f" {a[2]} " for a in self._last_part_analyses(toks[j])):
            return True
        k = i + 1
        while k < len(toks) and k - i <= 2 and toks[k]['word'] in CONTEXT_ENCLITICS | {'vā'}:
            k += 1
        if k < len(toks) and any(' loc ' in f" {a[2]} " for a in self._lookup_grammar(toks[k]['word'])):
            return True
        return False

    def _te_is_second_person(self, toks: list, i: int) -> bool:
        """te is tvaṃ if the segment has a singular vocative or one of the
        next two words is a 2nd sg finite verb, and nothing marks it as the
        plural pronoun: te does not open the segment (the 2nd-person te is an
        enclitic; v2.2, te na sakkoma); no other word (another te does not
        count, v2.2) within one before and three after with a nom/acc plural
        analysis; no 3rd plural verb in the segment (-un spelled like -uṃ);
        and no relative ye/yā/yāni before it. (A 1st plural verb does not
        block: "nivesanaṃ te deva māpessāma", "we will build for you".)"""
        if i == 0:
            # The 2nd-person te is an enclitic and does not open a clause;
            # segment-initial te is the plural pronoun (te na sakkoma
            # saññāpetuṃ, snp3.9).
            return False
        voc = any(self._is_sg_vocative(t) for t in toks)
        verb = any(self._is_2sg_verb(t) for t in toks[i + 1:i + 3])
        if not (voc or verb):
            return False
        near = [t for t in toks[max(0, i - 1):i + 4]
                if t['word'] != 'te' and not self._is_sg_vocative(t)]
        if any(re.search(r'\b(nom|acc) pl\b', a[2]) for t in near for a in self._token_analyses(t)):
            return False
        if any('3rd pl' in a[2] and self._is_finite(a[2])
               for t in toks for a in self._token_analyses(t)):
            return False
        return not any(t['word'] in CONTEXT_RELATIVES for t in toks[:i])

    def get_stats(self) -> dict:
        """Get current statistics.

        words_found/words_not_found are computed from the corpus word set
        and cache, not from incremental counters, to avoid inflated counts
        from recursive lookups (compound parts, negation remainders).
        """
        # Compute words_found/not_found from actual corpus words only
        unique = self.stats["unique_words"]
        words_found = 0
        words_not_found = 0
        lemma_counts = Counter()
        unknown_words = Counter()
        known_variants = 0  # unresolved, but recorded by DPD as a variant reading
        for word in unique:
            token = self.cache.get(word)
            if token and (token.lemma or token.sandhi):
                words_found += 1
                if token.lemma and not getattr(token, 'editorial', None):
                    # B6: token counts (v2 counted surface forms).
                    lemma_counts[token.lemma] += self.word_freq.get(word, 1)
            else:
                words_not_found += 1
                unknown_words[word] += 1
                row = self._lookup_dpd(word)
                if row and row['variant']:
                    known_variants += 1

        num_unique = len(unique)
        result = {
            "dpd_version": self.dpd_version,
            "lemmatizer_version": ("1" if not self.rules else "2.0" if self.rules == V2_RULES
                                   else "2.1" if self.rules == V21_RULES
                                   else "2.3" if self.rules == V23_RULES
                                   else "2.4" if self.rules == V24_RULES else LEMMATIZER_VERSION),
            "lemmatizer_rules": sorted(self.rules),
            "lemma_priors_sha256": priors_checksum(self.priors) if self.priors else None,
            "total_words": self.stats["total_words"],
            "unique_words": num_unique,
            "words_found": words_found,
            "words_not_found": words_not_found,
            "sandhi_words": self.stats["sandhi_words"],
            "normalized_variants": self.stats["normalized_variants"],
            "particle_splits": self.stats["particle_splits"],
            "metrical_normalizations": self.stats["metrical_normalizations"],
            "pronoun_verb_splits": self.stats["pronoun_verb_splits"],
            "verb_ending_normalizations": self.stats["verb_ending_normalizations"],
            "internal_metrical": self.stats["internal_metrical"],
            "compound_splits": self.stats["compound_splits"],
            "enhanced_compound_splits": self.stats["enhanced_compound_splits"],
            "negative_prefix": self.stats["negative_prefix"],
            "dppn_matches": self.stats["dppn_matches"],
            "known_compounds": self.stats["known_compounds"],
            "title_matches": self.stats["title_matches"],
            "apadana_titles": self.stats["apadana_titles"],
            "causative_forms": self.stats["causative_forms"],
            "short_pronouns": self.stats["short_pronouns"],
            "sandhi_nca": self.stats["sandhi_nca"],
            "custom_lemmas": self.stats["custom_lemmas"],
            "spelling_corrections": self.stats["spelling_corrections"],
            "context_sati_tokens": self.stats["context_sati"],
            "context_te_tokens": self.stats["context_te"],
            "context_vati_tokens": self.stats["context_vati"],
            "context_quote_verb_tokens": self.stats["context_quote_verb"],
            "context_quote_other_tokens": self.stats["context_quote_other"],
            **({"context_name_tokens": self.stats["context_name"],
                "context_agent_tokens": self.stats["context_agent"],
                "context_imperative_tokens": self.stats["context_imperative"],
                "context_assu_tokens": self.stats["context_assu"]}
               if self.rules & V24_FIXES else {}),
            "unknown_dpd_variant_readings": known_variants,
            "english_words": self.stats["english_words"],
            "coverage": f"{words_found / max(1, num_unique) * 100:.1f}%",
            # Free-standing tokens per lemma as written to the corpus, after
            # the context rules (v2.2); sandhi components and editorial tokens
            # not counted. (v2.0 and earlier counted distinct forms.)
            "top_lemmas": (self.emitted_lemmas or lemma_counts).most_common(100),
            "unknown_words": unknown_words.most_common(500),
        }
        return result


def _lemmatize_segments(segments: list, lemmatizer: Lemmatizer,
                        strategies: list[LookupStrategy] = None) -> list:
    """Lemmatize a list of segments. Each segment is given the text of its
    neighbours in the list, for the v2.5 rules that look across segments."""
    out = []
    for k, seg in enumerate(segments):
        prev_pali = segments[k - 1].get("pali", "") if k > 0 else None
        next_pali = segments[k + 1].get("pali", "") if k + 1 < len(segments) else None
        out.append(lemmatizer.lemmatize_segment(seg, strategies, prev_pali, next_pali))
    return out


def process_file(input_path: Path, output_path: Path, lemmatizer: Lemmatizer,
                 strategies: list[LookupStrategy] = None,
                 nested_key: Optional[str] = None) -> None:
    """Process a canonical JSON file, lemmatizing all segments.

    Args:
        input_path: Input JSON file path
        output_path: Output JSON file path
        lemmatizer: Lemmatizer instance
        strategies: Lookup strategies to use
        nested_key: If None, segments are at top level ("segments" key).
                    If set (e.g. "suttas", "items"), segments are nested
                    under each item in that array.
    """
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if nested_key is None:
        # Flat structure: segments at top level (DN, MN, Vinaya, Abhidhamma)
        output = {k: v for k, v in data.items() if k != "segments"}
        output["segments"] = _lemmatize_segments(
            data.get("segments", []), lemmatizer, strategies)
    else:
        # Nested structure: segments inside each item (SN/AN suttas, KN items)
        lemmatized_items = []
        for item in data.get(nested_key, []):
            lemmatized_item = {k: v for k, v in item.items() if k != "segments"}
            lemmatized_item["segments"] = _lemmatize_segments(
                item.get("segments", []), lemmatizer, strategies)
            lemmatized_items.append(lemmatized_item)
        output = {k: v for k, v in data.items() if k != nested_key}
        output[nested_key] = lemmatized_items

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)


def process_collection(collection: str, lemmatizer: Lemmatizer,
                       strategies: list[LookupStrategy] = None) -> None:
    """Process all files in a collection."""
    input_dir = CANONICAL_DIR / collection
    output_dir = LEMMATIZED_DIR / collection

    # Get all JSON files (excluding index)
    files = sorted([f for f in input_dir.glob("*.json") if not f.name.startswith("_")])

    for i, input_path in enumerate(files):
        output_path = output_dir / input_path.name

        if collection in ("dn", "mn", "vinaya", "abhidhamma"):
            process_file(input_path, output_path, lemmatizer, strategies)
        elif collection in ("sn", "an"):
            process_file(input_path, output_path, lemmatizer, strategies, nested_key="suttas")
        elif collection == "kn":
            process_file(input_path, output_path, lemmatizer, strategies, nested_key="items")

        print(f"  [{i+1}/{len(files)}] {input_path.name}")


ALL_COLLECTIONS = ["dn", "mn", "sn", "an", "kn", "vinaya", "abhidhamma"]
NESTED_KEYS = {"sn": "suttas", "an": "suttas", "kn": "items"}


def iter_canonical_segments(collections: list = ALL_COLLECTIONS):
    """Yield every canonical segment dict, in the order the pipeline reads them."""
    for collection in collections:
        files = sorted(f for f in (CANONICAL_DIR / collection).glob("*.json")
                       if not f.name.startswith("_"))
        nested = NESTED_KEYS.get(collection)
        for path in files:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
            if nested is None:
                yield from data.get("segments", [])
            else:
                for item in data.get(nested, []):
                    yield from item.get("segments", [])


def surface_counts(lemmatizer: 'Lemmatizer', collections: list = ALL_COLLECTIONS) -> Counter:
    """Token count of every surface type in the canon (pipeline tokenization)."""
    counts = Counter()
    for seg in iter_canonical_segments(collections):
        counts.update(lemmatizer.tokenize(seg.get("pali", "")))
    return counts


def collect_reading_observations(rules: frozenset, counts: Counter,
                                 strategies: list = None) -> tuple[dict, 'Lemmatizer']:
    """EM observations: {candidate-set: tokens} over the corpus surface types.

    A type contributes its token count to the set of readings its free-standing
    token was chosen from (after Rules 1 and 2; an override anchors its own
    reading). Pools do not depend on the priors, so they are collected with an
    empty prior table. Types are visited in sorted order for reproducibility.
    """
    lem = Lemmatizer(rules=rules, priors={})
    if strategies is not None:
        lem._active_strategies = strategies
    observations = Counter()
    for word in sorted(counts):
        lem.lookup_word(word)
    for word in sorted(counts):
        pool = lem.reading_pools.get(word)
        if pool:
            observations[pool] += counts[word]
    return dict(observations), lem


def build_prior_table(rules: frozenset = V25_RULES, collections: list = ALL_COLLECTIONS,
                      counts: Counter = None) -> dict:
    """Run the EM estimation over the canon and return the prior-file payload."""
    with Lemmatizer(rules=rules, priors={}) as tmp:
        dpd_version = tmp.dpd_version
        if counts is None:
            counts = surface_counts(tmp, collections)
    observations, lem = collect_reading_observations(rules, counts)
    lem.close()
    priors, rounds = estimate_lemma_priors(observations)
    ambiguous = {s: c for s, c in observations.items() if len(s) > 1}
    return {
        "description": ("Lemma priors for lemmatizer v2 Rule 3: expected corpus "
                        "token counts per lemma, estimated by EM over the candidate "
                        "sets of free-standing tokens (estimate_lemma_priors in "
                        "src/lemmatize_canon.py). sha256 is over the canonical JSON "
                        "of priors (priors_checksum)."),
        "lemmatizer_version": LEMMATIZER_VERSION,
        "dpd_version": dpd_version,
        "rules_for_candidate_sets": sorted(rules - {"priors"}),
        "collections": list(collections),
        "corpus_tokens": sum(counts.values()),
        "corpus_types": len(counts),
        "observed_tokens": sum(observations.values()),
        "ambiguous_tokens": sum(ambiguous.values()),
        "candidate_sets": len(observations),
        "ambiguous_sets": len(ambiguous),
        "em_rounds": rounds,
        "citation_weight": CITATION_WEIGHT,
        "priors": priors,
        "sha256": priors_checksum(priors),
    }


def write_prior_table(payload: dict, path: Path = PRIORS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=1, ensure_ascii=False, sort_keys=False)
        f.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lemmatize the Pāli Canon")
    parser.add_argument('--legacy', action='store_true',
                        help='Use legacy pipeline without sandhi-aware splitting')
    parser.add_argument('--collections', nargs='*',
                        default=list(ALL_COLLECTIONS),
                        help='Collections to process (default: all)')
    parser.add_argument('--v1', action='store_true',
                        help='Reproduce lemmatizer v1 (DPD first reading; no v2 rules)')
    parser.add_argument('--v2', action='store_true',
                        help='Lemmatizer v2.0 rules (no v2.1/v2.2 fixes). With --priors set '
                             'to the v2.0 table (git show 1189d1186:data/lemmatizer/'
                             'lemma_priors_v2.json) this reproduces the frozen v2 corpus '
                             'except the custom-lemma corrections made later (gandhāsā etc., '
                             'nosi), which apply to every rule set')
    parser.add_argument('--v21', action='store_true',
                        help='Lemmatizer v2.1 rules (no v2.2 fixes). With --priors set to '
                             'the v2.1 table (git show 8162992da:data/lemmatizer/'
                             'lemma_priors_v2.json) this reproduces the v2.1 corpus except '
                             'the nosi custom-lemma fix')
    parser.add_argument('--v23', action='store_true',
                        help='Lemmatizer v2.3 rules (no v2.4 fixes). With --priors set to '
                             'the v2.3 table (git show d95d9e81d:data/lemmatizer/'
                             'lemma_priors_v2.json) this reproduces the v2.3 corpus exactly')
    parser.add_argument('--v24', action='store_true',
                        help='Lemmatizer v2.4 rules (no v2.5 fixes). With --priors set to '
                             'the v2.4 table (git show 59d4ae2c9:data/lemmatizer/'
                             'lemma_priors_v2.json) this reproduces the v2.4 corpus exactly')
    parser.add_argument('--priors', type=Path, default=None,
                        help='Prior table to use instead of data/lemmatizer/'
                             'lemma_priors_v2.json (not with --estimate-priors)')
    parser.add_argument('--estimate-priors', action='store_true',
                        help=f'Re-estimate the Rule 3 prior table over the WHOLE canon '
                             f'and write {PRIORS_FILE.relative_to(DATA_DIR.parent)} '
                             f'before lemmatizing')
    args = parser.parse_args()
    rules = (frozenset() if args.v1 else V2_RULES if args.v2
             else V21_RULES if args.v21 else V23_RULES if args.v23
             else V24_RULES if args.v24 else V25_RULES)

    if args.estimate_priors and not args.v1:
        print("Estimating lemma priors over the whole canon...")
        payload = build_prior_table(rules)
        write_prior_table(payload)
        print(f"  {len(payload['priors']):,} readings, {payload['ambiguous_tokens']:,} "
              f"ambiguous tokens, {payload['em_rounds']} EM rounds, sha256 "
              f"{payload['sha256'][:12]}")

    pipeline_name = "legacy" if args.legacy else "enhanced"
    strategies = DEFAULT_STRATEGIES if args.legacy else ENHANCED_STRATEGIES

    print("=" * 60)
    print(f"Lemmatizing the Pāli Canon ({pipeline_name} pipeline)")
    print("=" * 60)

    if "priors" in rules and not PRIORS_FILE.exists():
        raise SystemExit(f"No prior table at {PRIORS_FILE}; run with --estimate-priors")

    if args.priors and args.estimate_priors:
        raise SystemExit("--priors and --estimate-priors cannot be combined")
    priors_arg = load_lemma_priors(args.priors) if args.priors else None
    with Lemmatizer(rules=rules, priors=priors_arg) as lemmatizer:
        print(f"DPD release: {lemmatizer.dpd_version}")
        label = ('v1' if not rules else 'v2.0' if rules == V2_RULES
                 else 'v2.1' if rules == V21_RULES else 'v2.3' if rules == V23_RULES
                 else 'v2.4' if rules == V24_RULES else 'v' + LEMMATIZER_VERSION)
        print(f"Lemmatizer: {label} "
              f"rules={sorted(rules)}")
        lemmatizer._active_strategies = strategies
        for collection in args.collections:
            print(f"\nProcessing {collection.upper()}...")
            process_collection(collection, lemmatizer, strategies)

        # Generate and save statistics
        stats = lemmatizer.get_stats()

        LEMMATIZED_DIR.mkdir(parents=True, exist_ok=True)
        with open(LEMMATIZED_DIR / "_stats.json", 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)

        print(f"\n{'=' * 60}")
        print("COMPLETE")
        print(f"{'=' * 60}")
        print(f"Total words:         {stats['total_words']:,}")
        print(f"Unique words:        {stats['unique_words']:,}")
        print(f"Words found:         {stats['words_found']:,}")
        print(f"Words not found:     {stats['words_not_found']:,}")
        print(f"Sandhi words:        {stats['sandhi_words']:,}")
        print(f"Normalized (-n→-ṃ):  {stats['normalized_variants']:,}")
        print(f"Particle splits:     {stats['particle_splits']:,}")
        print(f"Metrical (final):    {stats['metrical_normalizations']:,}")
        print(f"Metrical (internal): {stats['internal_metrical']:,}")
        print(f"Pronoun-verb splits: {stats['pronoun_verb_splits']:,}")
        print(f"Verb ending norm:    {stats['verb_ending_normalizations']:,}")
        print(f"Compound splits:     {stats['compound_splits']:,}")
        print(f"Enh. compounds:      {stats['enhanced_compound_splits']:,}")
        print(f"Negative prefix:     {stats['negative_prefix']:,}")
        print(f"DPPN matches:        {stats['dppn_matches']:,}")
        print(f"Known compounds:     {stats['known_compounds']:,}")
        print(f"Title matches:       {stats['title_matches']:,}")
        print(f"Apadāna titles:      {stats['apadana_titles']:,}")
        print(f"Causative forms:     {stats['causative_forms']:,}")
        print(f"Short pronouns:      {stats['short_pronouns']:,}")
        print(f"Sandhi -ñcā:         {stats['sandhi_nca']:,}")
        print(f"Custom lemmas:       {stats['custom_lemmas']:,}")
        print(f"Spelling corrected:  {stats['spelling_corrections']:,}")
        print(f"Context sati->santa: {stats['context_sati_tokens']:,}")
        print(f"Context te->tvaṃ:    {stats['context_te_tokens']:,}")
        print(f"Unknown, DPD variant:{stats['unknown_dpd_variant_readings']:,}")
        print(f"Coverage:            {stats['coverage']}")
        print(f"\nOutput saved to: {LEMMATIZED_DIR}")


if __name__ == "__main__":
    main()
