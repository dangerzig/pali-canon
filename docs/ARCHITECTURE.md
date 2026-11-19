# Pāli Canon Critical Edition - Code Architecture

## Overview

This project creates a digital critical edition of the complete Pāli Tipiṭaka by collating five independent textual witnesses:
- **GRETIL**: PTS (Pali Text Society) edition transcriptions
- **VRI**: Vipassana Research Institute Chaṭṭha Saṅgāyana (CST4)
- **SuttaCentral**: Mahāsaṅgīti edition with modern segmentation
- **BJT**: Buddha Jayanti Tipitaka (Sri Lankan edition)
- **Thai**: Syām Raṭṭha (Royal Thai Edition, from E-Tipitaka)

## Codebase Statistics

- **Total Lines**: ~23,000 lines of Python
- **Files**: 57 Python modules (51 in `src/`, 6 in `scripts/`)
- **Language**: Python 3.10+
- **Dependencies**: Standard library + PyYAML (json, re, pathlib, sqlite3, difflib, yaml)

---

## Directory Structure

```
pali/
├── src/                    # All Python source code
│   ├── pali/               # Core library modules
│   │   ├── __init__.py     # Canon API (main entry point)
│   │   ├── models.py       # Data models (Token, Segment, Sutta)
│   │   ├── store.py        # JSON data access layer
│   │   ├── text.py         # Text utilities (tokenization, normalization)
│   │   ├── search.py       # Lemma and text search
│   │   ├── index.py        # SQLite search index
│   │   ├── vocab.py        # Vocabulary statistics and R exports
│   │   ├── export.py       # LaTeX/PDF export
│   │   └── custom_lemmas.py # Custom lemma database
│   ├── parse_*.py          # Source text parsers
│   ├── build_*.py          # Pipeline builders
│   ├── lemmatize_*.py      # Lemmatization tools
│   └── *.py                # Analysis and utility scripts
├── scripts/                # Validation and analysis scripts
│   ├── validate_corpus.py  # Corpus integrity tests
│   ├── test_lemmatization.py  # Lemmatization quality tests
│   ├── test_custom_lemmas.py  # Custom lemma validation
│   ├── test_collation.py   # Collation data validation
│   └── measure_*.py        # Coverage measurement
├── data/
│   ├── vri-raw/            # Raw VRI CST files
│   ├── vri-parsed/         # Parsed VRI JSON
│   ├── gretil-pts/         # Raw GRETIL HTML files
│   ├── gretil-parsed/      # Parsed GRETIL JSON
│   ├── bjt-raw/            # Raw BJT HTML files
│   ├── bjt-parsed/         # Parsed BJT JSON (volumes + per-sutta)
│   ├── thai-parsed/        # Parsed Thai Royal Edition
│   ├── canonical/          # SuttaCentral source files
│   ├── critical/           # Output: critical edition files
│   ├── lemmatized/         # Output: lemmatized texts
│   ├── dpd/                # Digital Pāli Dictionary database
│   └── dppn/               # Dictionary of Pāli Proper Names
└── docs/                   # Documentation and papers
```

---

## Pipeline Architecture

### Stage 1: Parsing Source Texts

```
Raw Sources → Parsers → Normalized JSON
```

| Parser | Input | Output | Description |
|--------|-------|--------|-------------|
| `parse_gretil_complete.py` | `*.htm` | `gretil-parsed/*.json` | Parse GRETIL PTS HTML files |
| `parse_vri_complete.py` | `*.mul.txt` | `vri-parsed/*.json` | Parse VRI CST text files |
| `parse_bjt.py` | `*.html` | `bjt-parsed/*.json` | Parse BJT HTML files |
| `split_bjt.py` | `bjt-parsed/*_vol*.json` | `bjt-parsed/*/*.json` | Split BJT volumes into per-sutta files |
| `parse_thai.py` | E-Tipitaka SQLite | `thai-parsed/*_vol*.json` | Parse Thai Royal Edition |
| `split_thai.py` | `thai-parsed/*_vol*.json` | `thai-parsed/*/*.json` | Split Thai volumes into per-text/per-sutta files |
| `build_canonical_*.py` | SC bilara | `canonical/*.json` | Process SuttaCentral data |

**Output JSON format:**
```json
{
  "file": "filename.htm",
  "text": "Cleaned Pāli text...",
  "word_count": 12345
}
```

### Stage 2: Building Critical Editions

```
Parsed JSON → Critical Builder → Critical Edition JSON
```

| Builder | Witnesses | Coverage |
|---------|-----------|----------|
| `build_critical_edition.py` | up to 5 | All collated texts (2,622 editions) |

**Critical edition output format:**
```json
{
  "id": "mn1",
  "witnesses": ["SC", "GRETIL", "VRI", "BJT", "Thai"],
  "word_count": 5432
}
```

### Stage 3: Lemmatization

```
Canonical JSON → Lemmatizer → Lemmatized JSON
```

| Tool | Input | Output |
|------|-------|--------|
| `lemmatize_canon.py` | `canonical/*.json` | `lemmatized/*.json` |

Uses:
- Digital Pāli Dictionary (DPD) SQLite database
- Dictionary of Pāli Proper Names (DPPN)

**Lemmatized segment format:**
```json
{
  "id": "mn1:1.1",
  "pali": "Evaṃ me sutaṃ",
  "tokens": [
    {"word": "evaṃ", "lemma": "evaṃ", "pos": "ind"},
    {"word": "me", "lemma": "ahaṃ", "pos": "pron"},
    {"word": "sutaṃ", "lemma": "suṇāti", "pos": "pp", "root": "√su"}
  ]
}
```

---

## Key Modules

### Parsing Layer

#### `parse_gretil_complete.py` (453 lines)
Parses complete GRETIL archive:
- Vinaya Piṭaka (5 texts)
- Sutta Piṭaka (5 nikāyas)
- Abhidhamma Piṭaka (7 texts)

Key functions:
- `clean_html_text()`: Strip HTML, normalize whitespace
- `parse_vinaya()`: Handle Vinaya-specific file patterns
- `parse_sutta_nikaya()`: Generic nikāya parser
- `parse_kn()`: Special handling for Khuddaka (22 texts)
- `parse_abhidhamma()`: Abhidhamma with Paṭṭhāna variants

#### `parse_vri_complete.py` (292 lines)
Parses VRI Chaṭṭha Saṅgāyana files:
- Handles `.mul.txt` (mūla/root text) files
- BOM stripping and encoding normalization
- Word count using Pāli character regex

### Building Layer

#### `build_critical_edition.py` (supported critical-edition builder)
Assembles the apparatus-bearing critical editions in `data/critical/` from the
collation output. Each `<id>_critical.json` records, per divergent position, the
selected reading, rejected readings, witness support, confidence, type, notes,
and provenance. Schema: `docs/critical_edition_schema.md`. Run:

```bash
PYTHONPATH=src python src/build_critical_edition.py
```

> `build_critical_complete.py` is **superseded**: it emitted summary-only
> records (id, witnesses, word_count), not an apparatus. It is retained only for
> its witness-loading / per-nikaya configuration helpers.

### Lemmatization Layer

#### `lemmatize_canon.py` (~1,165 lines)
The most complex module. Features:

1. **DPD Integration**: SQLite queries against DPD headwords
2. **Sandhi Decomposition**: Uses DPD's deconstructor field
3. **Normalization Strategies**:
   - Orthographic variants (`-n` → `-ṃ`)
   - Metrical lengthening (final `ā` → `a`)
   - Internal metrical normalization
4. **Particle Splitting**: `dhammañca` → `dhammaṃ + ca`
5. **Pronoun-Verb Fusion**: `ahamanusāsissāmi` → `ahaṃ + anusāsissāmi`
6. **Compound Decomposition**: Greedy longest-match with backtracking
7. **DPPN Matching**: Proper noun identification
8. **Custom Lemmas**: Fallback for words not in DPD

Key class:
```python
class Lemmatizer:
    def __init__(self, db_path, dppn_path)
    def tokenize(self, text) -> list[str]
    def lookup_word(self, word) -> TokenInfo
    def lemmatize_segment(self, segment) -> dict
```

#### `pali/custom_lemmas.py` + `custom_lemmas.yaml`
Custom lemma database for words not in DPD. Loads from YAML for easy editing. Organized into:

1. **potential_dpd_additions** (83 entries): Legitimate words for upstream contribution
2. **metrical_variants** (42 entries): Vowel length variations for meter
3. **project_specific** (30 entries): Proper nouns, rare compounds
4. **sandhi_decompositions** (38 entries): Complex sandhi not in DPD

```python
def get_custom_lemma(word: str) -> Optional[dict]
def get_potential_dpd_additions() -> dict  # For upstream contribution
```

### Analysis Layer

#### `generate_final_summary.py` (230 lines)
Aggregates statistics from all pipeline stages.

#### `analyze_unknown_words.py` (219 lines)
Categorizes words not found in DPD for potential contribution.

---

## Data Formats

### SuttaCentral Canonical Format

DN/MN (flat segments):
```json
{
  "id": "dn1",
  "segments": [
    {"id": "dn1:1.1", "pali": "..."}
  ]
}
```

SN/AN (nested suttas):
```json
{
  "id": "sn1",
  "suttas": [
    {
      "id": "sn1.1",
      "segments": [...]
    }
  ]
}
```

KN (nested items):
```json
{
  "id": "dhp",
  "items": [
    {
      "id": "dhp1-20",
      "segments": [...]
    }
  ]
}
```

### Critical Edition Format

```json
{
  "timestamp": "2026-02-04T18:15:07",
  "vinaya_pitaka": {...},
  "sutta_pitaka": {
    "dn": {...},
    "mn": {...},
    "sn": {...},
    "an": {...},
    "kn": {...},
    "totals": {...}
  },
  "abhidhamma_pitaka": {...},
  "grand_totals": {
    "sc_words": 2837350,
    "gretil_words": 3059680,
    "vri_words": 2618883,
    "bjt_words": 3514083,
    "thai_words": 2642000
  }
}
```

---

## Dependencies

### External Data
- **DPD**: `data/dpd/dpd.db` (SQLite, ~400MB)
- **DPPN**: `data/dppn/proper_names.json`

### Python Standard Library
- `json`: Data serialization
- `re`: Pāli text tokenization
- `pathlib`: Cross-platform paths
- `sqlite3`: DPD database access
- `difflib.SequenceMatcher`: Text alignment
- `collections.Counter`: Statistics
- `dataclasses`: TokenInfo structure

---

## Canon API (`pali/__init__.py`, `pali/vocab.py`)

The `Canon` class provides a high-level Python API for accessing the critical edition data. Key capabilities:

### Core Access
- `get_sutta(sutta_id)` — Load a single sutta with text and metadata
- `get_text(sutta_id)` — Get plain text for a sutta
- `list_suttas(nikaya)` — List all suttas in a nikaya
- `search_lemma(lemma)` — Find all occurrences of a lemma across the corpus
- `search_text(query)` — Full-text search using SQLite FTS5

### Vocabulary Analysis
- `get_vocabulary(sutta_id=, nikaya=)` — Vocabulary statistics
- `document_term_matrix(nikaya)` — Sparse document-term matrix (requires scipy)

### R Package Export (`export_tipitaka_data()`)
Generates all CSV files needed for the `tipitaka` R package:

| Method | Output File | Description |
|--------|------------|-------------|
| `export_tipitaka_raw()` | `tipitaka_raw.csv` | Full text per collection (7 rows) |
| `export_tipitaka_suttas_raw()` | `tipitaka_suttas_raw.csv` | Full text per text unit (5,777 rows) |
| `export_tipitaka_long()` | `tipitaka_long.csv` | Lemma frequencies by nikaya |
| `export_tipitaka_long(use_lemmas=False)` | `tipitaka_long_words.csv` | Surface form frequencies by nikaya |
| `export_tipitaka_wide()` | `tipitaka_wide.csv` | Lemma frequency matrix by nikaya |
| `export_tipitaka_suttas_long()` | `tipitaka_suttas_long.csv` | Lemma frequencies by sutta |
| `export_tipitaka_wide(by_sutta=True)` | `tipitaka_suttas_wide.csv` | Lemma frequency matrix by sutta |

Usage:
```python
from pali import Canon
canon = Canon()
canon.export_tipitaka_data("../tipitaka/data-raw/critical/")
```

### LaTeX/PDF Export
- `to_latex(sutta_ids)` — Generate LaTeX document
- `export_pdf(sutta_ids, output_path)` — Export to PDF (requires XeLaTeX)

---

## Future Extensions

### 1. REST API
```
GET /api/sutta/{id}           → Critical edition JSON
GET /api/sutta/{id}/lemmas    → Lemmatized version
GET /api/search?q={query}     → Full-text search
GET /api/variants/{id}        → Variant readings
```

### 2. LaTeX Typesetting
Generate print-ready critical apparatus:
```latex
\begin{criticalapparatus}
  \variant{1.1}{dhamma}{dhammo}{VRI}
\end{criticalapparatus}
```

### 3. TEI-XML Export
Standard scholarly edition format for interoperability.

### 4. Variant Alignment
Word-level alignment between witnesses for detailed apparatus.

---

## Running the Pipeline

```bash
# Parse all sources
python src/parse_gretil_complete.py
python src/clean_gretil_heads.py      # strip PTS running heads, GRETIL notices; page markers -> metadata
python src/extract_jataka_gathas.py   # PTS Jātaka: canonical verses only (commentary -> gretil-parsed/kn-atthakatha/)
python src/parse_vri_complete.py
python src/parse_bjt.py
python src/split_bjt.py
python src/parse_thai.py
python src/split_thai.py              # incl. split_vinaya(): Thai Suttavibhaṅga in the PTS division
python src/build_concordance.py       # DN/MN/SN/AN unit concordance -> data/concordance/ (load with src/witness_units.py)
python scripts/check_witness_mapping.py --units --out OUTDIR   # content check of every witness pairing
python scripts/build_source_manifest.py --data PATH/TO/data      # provenance + checksums -> data/sources/manifest.json

# Build critical editions (apparatus, from collation output)
python src/build_critical_edition.py

# Run lemmatization
python src/lemmatize_canon.py

# Generate summary
python src/generate_final_summary.py
```

---

## Statistics

| Metric | Value |
|--------|-------|
| Total Python code | ~23,000 lines |
| Python modules | 57 files |
| GRETIL words | 3,059,680 |
| VRI words | 2,618,883 |
| SC words | 2,837,350 |
| BJT words | 3,514,083 |
| Thai words | ~2,642,000 |
| Unique word forms | 153,715 |
| Token-level coverage | 99.90% |
| Custom lemmas | 193 entries |
| Unknown tokens | ~1,837 (~0.10% of corpus) |

---

*Last updated: March 2026*

---

## Algorithm Notes

### Correction vs Variant Classification

**Status:** ✓ VERIFIED CORRECT (February 2026)

The `classify_variant()` function in `collate_nikaya.py` correctly implements five-witness classification:

1. **Error** (high confidence): SC=VRI=BJT≠PTS AND PTS reading is NOT in DPD → transcription/OCR error
2. **Error** (standard): SC=VRI≠PTS AND PTS reading is NOT in DPD → transcription/OCR error
3. **Variant**: Multiple witnesses differ AND all readings ARE in DPD → legitimate textual variant
4. **Split**: SC=VRI≠PTS, BJT=PTS (2 vs 2 split) → variant with reduced confidence

BJT participation raises confidence when it agrees with the SC/VRI majority (3 vs 1) and notes splits when it agrees with PTS instead (2 vs 2).

### Alignment Artifact Detection

**Status:** Minor improvement possible

The `words_are_related()` function uses a similarity threshold of 0.5 to detect alignment artifacts. Some misaligned words slip through at exactly this boundary (e.g., `bhagavantaṃ` vs `viharanti` = 0.500 ratio). Consider raising threshold to 0.55-0.6 if cleaner variant data is needed.

*Verified: February 2026*
