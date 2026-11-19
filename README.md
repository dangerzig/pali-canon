# Pāli Canon Critical Edition

> **Known issues (November 2026).** A review of this release found errors that affect some of the data here. A corrected, tagged release will follow. Until then:
>
> - **Thai witness:** a romanization bug corrupts about 13,500 words in the Thai text (for example, *dve* appears as *deva* and *tumhe* as *tumeha*). All Thai readings and Thai statistics are unreliable.
> - **Collation and critical apparatus (`data/critical/`):** apparatus lists were capped at 1,000 entries per category per text, so they are incomplete. Some witness files are matched to the wrong text: the BJT Vinaya books, much of the Aṅguttara Nikāya (sutta numbering differs between editions), Thai Saṃyutta Nikāya, and the PTS Jātaka, which includes its commentary. Readings found in only one non-PTS witness are not recorded. The Dīgha and Majjhima Nikāyas are the most reliable.
> - **Lemmas:** lemmatization takes the Digital Pāli Dictionary's first reading for each form, so some lemmas are inflected forms (*bhikkhave*, *bhagavato*) or the wrong homonym (*araha* for *arahaṃ*). An improved lemmatizer is in progress.
> - **Licensing:** the licence statement in this README is being revised. Source texts and the Digital Pāli Dictionary keep their own licences.

A digital critical edition of the complete Pāli Tipiṭaka with multi-witness collation, lemmatization, and analysis tools.

## Overview

This project provides:
- **Five-witness collation** of the complete Tipiṭaka (SuttaCentral, GRETIL PTS, VRI CST, BJT, Thai Syām Raṭṭha)
- **Lemmatization** using the Digital Pāli Dictionary (DPD)
- **Vocabulary analysis** and document-term matrices for computational analysis
- **PTS correction catalog** documenting transcription errors in the PTS edition

## Quick Start

```python
from pali import Canon

# Initialize (uses default data directory)
canon = Canon()

# Load a sutta
sutta = canon.get_sutta("dn1")
print(sutta.title_pali)  # "Brahmajālasutta"
print(sutta.text[:100])  # First 100 chars of text

# Get lemmatized version with tokens
sutta = canon.get_sutta("dn1", lemmatized=True)
for token in sutta.segments[0].tokens[:5]:
    print(f"{token.word} -> {token.lemma} ({token.pos})")

# Vocabulary statistics
vocab = canon.get_vocabulary("dn1")
print(f"Unique lemmas: {vocab.unique_lemmas}")
print(f"Top 10: {vocab.top_lemmas[:10]}")

# Search by lemma
results = canon.search_lemma("dhamma")
print(f"Found {results.total} occurrences")
print(f"By nikaya: {results.by_nikaya}")
```

## Data Coverage

| Piṭaka | Texts | Witnesses | SC Words |
|--------|-------|-----------|----------|
| **Vinaya** | 5 | SC, GRETIL, VRI, BJT, Thai | ~421K |
| **Sutta** | 273 units | SC, GRETIL, VRI, BJT, Thai | ~1.6M |
| **Abhidhamma** | 7 | SC, GRETIL, VRI, BJT, Thai | ~820K |

### Sutta Piṭaka Detail

| Nikāya | Suttas | SC | GRETIL | VRI | BJT | Thai |
|--------|--------|-----|--------|-----|-----|------|
| DN | 34 | 144K | 175K | 144K | 216K | 145K |
| MN | 152 | 247K | 250K | 249K | 295K | 249K |
| SN | 56 files | 265K | 280K | 268K | 551K | 265K |
| AN | 11 files | 301K | 334K | 303K | 452K | 300K |
| KN | 20 texts | 640K | 1.1M | 524K | 644K | 523K |

## Installation

Requires Python 3.10+.

```bash
# Clone the repository
git clone https://github.com/dangerzig/pali-canon.git
cd pali-canon

# Install the package (core dep: pyyaml)
pip install -e .

# Optional extras: analysis (pandas/scipy/numpy), dev (pytest)
pip install -e ".[analysis,dev]"

# Or just run with PYTHONPATH (no install needed)
pip install pyyaml
PYTHONPATH=src python -c "from pali import Canon; print(Canon().list_nikayas())"
```

### External data

The pipeline needs external data (the DPD database, sandhi rules, etc.). Check
what is present and what is missing:

```bash
pali-check-data            # after pip install
# or: PYTHONPATH=src python src/pali_check_data.py
```

## Testing

```bash
pytest -m "not slow and not corpus"   # fast unit tests (~4s)
pytest                                 # full acceptance run (needs corpus + DPD)
```

## Project Structure

```
pali/
├── src/
│   ├── pali/              # Core library
│   │   ├── __init__.py    # Public API (Canon class)
│   │   ├── models.py      # Data models (Sutta, Segment, Token)
│   │   ├── store.py       # JSON file access
│   │   ├── text.py        # Text utilities (tokenization, normalization)
│   │   ├── search.py      # Lemma and text search (SQLite FTS5)
│   │   ├── index.py       # SQLite search index
│   │   ├── vocab.py       # Vocabulary analysis & R package export
│   │   ├── export.py      # LaTeX/PDF export
│   │   ├── custom_lemmas.py    # Custom lemma lookups
│   │   └── custom_lemmas.yaml  # Custom lemma mappings
│   ├── parse_*.py         # Source file parsers
│   ├── lemmatize_canon.py # Lemmatization pipeline
│   └── build_critical_edition.py   # Critical-apparatus edition builder
├── data/
│   ├── canonical/         # SC Mahāsaṅgīti texts
│   ├── lemmatized/        # Lemmatized SC texts
│   ├── gretil-parsed/     # Parsed GRETIL PTS texts
│   ├── vri-parsed/        # Parsed VRI CST texts
│   ├── bjt-parsed/        # Parsed BJT texts
│   ├── thai-parsed/       # Parsed Thai Royal Edition texts
│   ├── critical/          # Critical edition output
│   └── collation/         # Collation results
└── docs/
    ├── methodology.md     # Scholarly methodology
    └── ARCHITECTURE.md    # Technical architecture
```

## Documentation

- **[Methodology](docs/methodology.md)** - Scholarly approach and editorial decisions
- **[Architecture](docs/ARCHITECTURE.md)** - Technical design and data flow
- **[Critical Edition Summary](CRITICAL_EDITION_SUMMARY.md)** - Complete statistics

## Key Features

### Lemmatization

99.90% token-level coverage across the complete Tipiṭaka (~2.85M tokens) using the Digital Pāli Dictionary, with 193 custom lemma entries for rare forms.

```python
# Get lemmatized tokens
sutta = canon.get_sutta("dn1", lemmatized=True)
for token in sutta.segments[0].tokens:
    print(f"{token.word} -> {token.lemma} ({token.pos})")
```

### Search

Full-text and lemma search across the canon:

```python
# Search by lemma
results = canon.search_lemma("nibbāna")

# Full-text search
results = canon.search_text("evaṃ me sutaṃ")
```

### Vocabulary Analysis

Document-term matrices for computational analysis:

```python
# Get vocabulary for a nikāya
vocab = canon.get_vocabulary(nikaya="dn")

# Export document-term matrix
canon.export_dtm("dn", "dn_dtm.csv")
```

### R Package Export

Generate data files for the [tipitaka](https://github.com/dangerzig/tipitaka) and tipitaka.critical R packages:

```python
# Full export for tipitaka R package
canon.export_tipitaka_data("../tipitaka/data-raw/critical/")

# Texts export for tipitaka.critical R package (surface + lemmatized text)
canon.export_tipitaka_texts("../tipitaka.critical/data-raw/texts.csv")
```

The `export_tipitaka_data` generates 7 CSV files covering all three piṭakas. The `export_tipitaka_texts` generates a single CSV with both surface and lemmatized text per text unit.

## Sources

- **SuttaCentral (SC)**: Mahāsaṅgīti edition with segment IDs
- **GRETIL**: PTS (Pali Text Society) edition digitized by Göttingen
- **VRI**: Chaṭṭha Saṅgāyana Tipiṭaka (CST4) from Vipassana Research Institute
- **BJT**: Buddha Jayanti Tipitaka, Sri Lankan government edition (1957–1989)
- **Thai**: Syām Raṭṭha (Royal Thai Edition), from E-Tipitaka

## License

Data sources retain their original licenses. Code is available under MIT license.

## Acknowledgments

- SuttaCentral for the Mahāsaṅgīti edition
- Digital Pāli Dictionary (DPD) for lemmatization
- GRETIL for PTS digitization
- VRI for the Chaṭṭha Saṅgāyana edition
- Buddha Jayanti Tipitaka for the Sri Lankan edition
