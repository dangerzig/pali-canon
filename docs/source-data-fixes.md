# Source-data and text-mapping fixes (November 2026)

Branch `pipeline-fixes-data`. These fixes concern what each witness file
contains and which PTS unit it is paired with, not the token alignment
algorithm (that is `src/collate_nikaya.py`, revised separately). Each
section ends with a paragraph written for the paper's methods section.
Evaluation numbers come from `scripts/check_witness_mapping.py` (below) and
from the alignment evaluation in `pali-papers/lre/alignment-eval/`.

## Content check used throughout

`scripts/check_witness_mapping.py` loads every collation unit exactly as the
collator does (or through the concordance, `--units`) and compares each
witness with the PTS text by two order-free measures, after folding vowel
length, nasals, and doubled consonants: `cov3`, the share of the PTS unit's
word trigrams that occur in the witness unit, and the Jaccard overlap of
rare words (words in at most three PTS units of the collection). Two editions
of the same text give cov3 about 0.45 to 0.9; a different text gives under
0.2. A unit is flagged MISMATCH when cov3 < 0.25 and rare < 0.15.

> *Methods.* Before alignment, every witness file was checked against the
> PTS text it is paired with: the share of PTS word trigrams present in the
> witness (after folding vowel length, nasals, and gemination) and the
> overlap of rare words. Pairings with fewer than a quarter of the PTS
> trigrams and almost no rare words in common were treated as mapping
> errors and corrected at their source.

## 1. Thai romanization of pre-posed vowels

`src/parse_thai.py`. In Thai-script Pāli a pre-posed vowel (เ e, โ o) is
written before the whole syllable onset; with a consonant cluster (C1 +
phinthu + C2) the romanizer put the vowel after C1 (เทฺว *deva* for *dve*,
ตุเมฺหหิ *tumehahi* for *tumhehi*). 13,529 words changed; *deva* 8,407 →
481, *dve* 0 → 7,927, *tumhe* 8 → 866. Tests: `tests/test_parse_thai.py`.

> *Methods.* The Thai edition was romanized from the Thai-script e-text
> character by character; a pre-posed vowel is placed after the whole
> consonant cluster it precedes in writing (เทฺว → *dve*).

## 2. Thai per-text files

The collator reads Thai per-sutta files for DN and MN and per-text files for
KN and the Abhidhamma, but only volume files were in the repository; a fresh
run silently dropped Thai there. The output of `src/split_thai.py` is now
committed, and `tests/test_witness_files.py` fails if a file named in the
collator's tables is missing.

## 3. The editions' own footnotes

Thai (`parse_thai.py`): the e-text prints each page's footnotes on lines
beginning `#` (or `@`), referenced by bare Thai numerals in the text. They
had been joined into the running text (96,169 tokens, 3.6% of the Thai
corpus). BJT (`parse_bjt.py`): footnote lines were deleted by keyword
heuristics, which missed 3,883 tokens' worth. Both editions' notes are now
kept in a `notes` list beside `text` (page, note number, note text, the
offset of the reference in `text`, and the word it follows): Thai 27,081
notes (98% anchored), BJT 22,186 (67% anchored). Per-text files carry the
notes falling inside them (`src/edition_notes.py`). The notes are not
collated; they are kept for a later apparatus of the editions' own variants.

> *Methods.* The printed footnotes of the Sri Lankan and Thai editions
> (mostly variant readings with sigla) were separated from the running text
> and kept, with the position of their reference marks, as data; they do
> not enter the collation.

## 4. BJT Vinaya file labels

The SLTP files are numbered by PTS Vinaya volume (I = Mahāvagga, II =
Cullavagga, III = Pārājika, IV = Pācittiya, V = Parivāra) but were mapped as
if numbered in book order, so every BJT Vinaya book was collated against a
different book (cov3 0.02 to 0.05; after: 0.45 to 0.56). `parse_bjt.py`
now checks the book title printed at the head of each file.

## 5. Systematic check and the other mismappings found

The content check over every unit and witness found, besides items 4 and
6 to 8:

- BJT "DN 15" was a numbered verse of DN 20 (`split_bjt.py` title pattern
  matched *mānu-sutta-mā*); fixed, and DN 14 and DN 20 restored.
- The Thai edition divides the Suttavibhaṅga as Mahāvibhaṅga (vols 1-2) and
  Bhikkhunīvibhaṅga (vol 3), PTS at the start of the Pācittiya; the Thai
  files are now cut in the PTS division (`split_thai.split_vinaya()`; Thai
  Sv II cov3 0.19 → 0.56).
- VRI AN: each CST book is one nipāta, but `parse_vri_an.py` grouped
  s0402m1-3 as AN 2, s0403m1-3 as AN 3 and s0404m1-4 as AN 4
  (`an4_1.json` was AN 8.1) and reported AN 5-11 missing.
- The PTS side itself was mis-cut: the GRETIL AN parser produced 843 units
  of several suttas each; GRETIL SN ids were one off from the PTS numbers
  printed in the same files, while the collator took SN ids from VRI's
  numbering; GRETIL MN 1 started mid-sutta. These are handled by the
  concordance (item 6).
- The VRI Jātaka has two books (s0513m, s0514m); `collate_nikaya.KN_TEXTS`
  reads only the first (open; collator table).
- GRETIL's Cullaniddesa contains only Part I (the Suttanipāta verses); Part
  II was not digitized by GRETIL (open; see below).

Before/after table: section "Results" below.

## 6-7. Unit concordance for DN, MN, SN and AN

`src/build_concordance.py` → `data/concordance/{dn,mn,sn,an}.json` (+ `.tsv`
for reading); loader `src/witness_units.py`.

The units are SuttaCentral's sutta list (ids such as `sn12.38`,
`an1.1-10`), which follows the PTS numbering for these collections and
carries PTS page references. Every witness, PTS included, is cut into these
units by content rather than by numbering:

1. A witness's volume or book files and the SC text become token streams
   (tokens folded for comparison; page markers and bracketed references are
   not tokens), each token remembering its file and character offsets.
2. Word 4-grams that occur exactly once in both streams are anchors; the
   longest order-preserving chain is kept (longest increasing subsequence),
   and the gaps between anchors are refined recursively with 4-grams unique
   within the gap.
3. Each unit start is projected through the chain and placed exactly by a
   local alignment (difflib) of the stretch between the two surrounding
   anchors, so that it cannot jump to another sutta with the same opening
   formula.
4. A unit whose span shares under 15% of trigrams with the SC unit in both
   directions and is short is marked absent (MN 92 and 98, which PTS prints
   only as references; SN 12.67-68, missing from GRETIL's S ii; units a
   witness abbreviates away). Its few tokens go to the neighbouring unit
   they resemble.

A random spot check of 28 units (`alignment-eval/datafix/spotcheck.md`)
shows the same sutta in every witness, with boundary differences of a title
word or a closing formula.

**Collator integration (not done here; `collate_nikaya.py` belongs to the
collation branch).** `witness_units.load_unit(coll, uid)` returns the same
dictionary as `load_sutta_data`, `load_sutta_data_sn` and
`load_sutta_data_an`, and `witness_units.unit_ids(coll)` replaces
`get_sn_sutta_ids` / `get_an_sutta_ids`. Units whose PTS text is absent
have no `gretil` key and should be skipped (or collated two-way without a
pivot). The legacy per-sutta files (`gretil-parsed/{sn,an}/*_*.json`,
`thai-parsed/{sn,an}/*_*.json`, `alignment/*_bjt_mapping.json`, VRI SN/AN
per-sutta files) are left in place but should no longer be used for
pairing.

> *Methods.* Text units were matched across editions by content, not by
> numbering. Each edition's text of a collection was aligned with the
> SuttaCentral text by word sequences that occur exactly once in both
> (longest order-preserving chain, refined recursively), and the start of
> every SuttaCentral sutta was located in each edition by local alignment
> between the surrounding anchors. Units are named by their SuttaCentral
> identifiers, which follow the PTS numbering for these collections. A
> unit is treated as absent from an edition when the located span shares
> almost no word trigrams with the SuttaCentral text (e.g. MN 92 and 98,
> which the PTS edition gives only as cross-references).

## 8. PTS Jātaka: verses only

`src/extract_jataka_gathas.py`. The PTS Jātaka is the commentary with the
canonical verses embedded; the other witnesses have the verses only. GRETIL
marks each canonical verse (`<span class="blue">`, references
`Ja_IV,1.1(=301).1:` ... `|| Ja_IV:1 ||`); the script keeps these 6,482
verses (91,132 words, from 670,643), joins verses broken by a page, and
excludes the Nidānakathā verses (bold, `JaNi_`). The full text is kept in
`gretil-parsed/kn-atthakatha/`.

> *Methods.* For the Jātaka, only the canonical verses of the PTS edition
> (which prints them within the commentary) were collated; they were taken
> from the verse markup of the GRETIL digitization.

## 9. PTS running heads

`src/clean_gretil_heads.py` (after the GRETIL parsers). Running heads are
read from the GRETIL sources (the italic line after each page marker:
15,245 distinct heads) and removed where they stand after a page marker or
on a line of their own (19,429 occurrences), with GRETIL's notices, the
stray markup of the MN/SN files, the SN reference markers and English
headings (BOOK, CHAPTER). Page markers stay in the text and are listed in
`page_breaks` ({page, offset}).

> *Methods.* Printed running heads and page numbers of the PTS volumes,
> which the digital text carries inline, were removed before collation; page
> breaks are kept as metadata.

## 10. Peyyāla

`src/peyyala.py`. Abbreviations are never expanded. Their notation differs
by edition (PTS `. . . pe . . .`, `--pe--`, `--la--`, a bare `. . .`; BJT
`-pe-`; Thai `.pe.`, `.la.`; SC and VRI `…pe…`); `peyyala.mark()` rewrites
each as `…pe…`, so every abbreviation is the single token `pe`
(`PEYYALA_TOKEN`, `is_peyyala()`) in every witness. It is applied when
witness texts are loaded (`witness_units.py`); the parsed files keep their
own notation so that offsets stay valid. For KN, Vinaya and Abhidhamma the
collator should call `peyyala.mark(text, witness)` in its loaders.

> *Methods.* Abbreviated repetitions (*peyyāla*) were not expanded; each
> edition's abbreviation marks were normalized to a single abbreviation
> token, which the collator treats as such rather than as a reading.

## 11. Provenance manifest

`scripts/build_source_manifest.py` → `data/sources/manifest.json`: edition,
digitizer, URL, download date and its basis, git-tracked status, and
SHA-256 of every file for the 16 source directories.

## Results

PTS tokens in units flagged MISMATCH (share of the collection's PTS tokens).
"Before": released data, collator loaders (data as used for the released
collation, `alignment-eval/mirror`). "After, legacy loaders": fixed data
read by the unchanged collator loaders. "After, concordance": DN-AN through
`witness_units`, other collections through the collator loaders.

| collection | witness | before | after, legacy loaders | after, concordance |
|---|---|---|---|---|
| dn | sc | 0.0% / 0.52 | 0.0% / 0.55 | 0.0% / 0.54 |
| dn | vri | 0.0% / 0.52 | 0.0% / 0.54 | 0.0% / 0.53 |
| dn | bjt | 2.2% / 0.56 | 0.0% / 0.57 | 0.0% / 0.57 |
| dn | thai | 0.0% / 0.49 | 0.0% / 0.51 | 0.0% / 0.51 |
| mn | sc | 0.0% / 0.58 | 0.0% / 0.58 | 0.0% / 0.63 |
| mn | vri | 0.0% / 0.57 | 0.0% / 0.57 | 0.0% / 0.63 |
| mn | bjt | 0.2% / 0.58 | 0.2% / 0.58 | 0.0% / 0.65 |
| mn | thai | 0.0% / 0.55 | 0.0% / 0.56 | 0.0% / 0.62 |
| sn | sc | 16.2% / 0.58 (185 absent) | 16.2% / 0.62 (185 absent) | 0.4% / 0.63 |
| sn | vri | 20.2% / 0.55 (13 absent) | 20.1% / 0.59 (13 absent) | 0.4% / 0.62 |
| sn | bjt | 6.4% / 0.52 | 6.3% / 0.55 | 2.0% / 0.56 (42 absent) |
| sn | thai | 63.3% / 0.00 (197 absent) | 62.8% / 0.00 (232 absent) | 0.6% / 0.60 (19 absent) |
| an | sc | 62.2% / 0.09 | 62.4% / 0.10 | 0.3% / 0.69 |
| an | vri | 32.4% / 0.00 (679 absent) | 32.6% / 0.00 (679 absent) | 0.3% / 0.69 (10 absent) |
| an | bjt | 26.2% / 0.55 | 25.9% / 0.59 | 0.3% / 0.64 (4 absent) |
| an | thai | 47.8% / 0.36 | 47.8% / 0.40 | 0.4% / 0.64 (12 absent) |
| kn | sc | 0.8% / 0.44 | 1.7% / 0.46 | 1.7% / 0.46 |
| kn | vri | 63.1% / 0.43 | 1.7% / 0.46 | 1.7% / 0.46 |
| kn | bjt | 0.8% / 0.41 | 1.7% / 0.43 | 1.7% / 0.43 |
| kn | thai | 0.8% / 0.40 | 1.7% / 0.42 | 1.7% / 0.42 |
| vinaya | sc | 0.0% / 0.28 | 0.0% / 0.29 | 0.0% / 0.29 |
| vinaya | vri | 0.0% / 0.57 | 0.0% / 0.59 | 0.0% / 0.59 |
| vinaya | bjt | 100.0% / 0.03 | 0.0% / 0.56 | 0.0% / 0.56 |
| vinaya | thai | 0.0% / 0.49 | 0.0% / 0.56 | 0.0% / 0.56 |
| abhidhamma | sc | 0.0% / 0.31 | 0.0% / 0.33 | 0.0% / 0.33 |
| abhidhamma | vri | 0.0% / 0.54 | 0.0% / 0.57 | 0.0% / 0.57 |
| abhidhamma | bjt | 0.0% / 0.38 | 0.0% / 0.40 | 0.0% / 0.40 |
| abhidhamma | thai | 0.0% / 0.53 | 0.0% / 0.56 | 0.0% / 0.56 |

Cells: PTS tokens in MISMATCH units / median cov3 over units; "absent" = units the loader returns without that witness.

KN rows understate the Jātaka problem before the fix: the Jātaka unit
(670,643 PTS tokens with the commentary) had cov3 0.03 to 0.06 but rare-word
overlap 0.10 to 0.19, so it was flagged WEAK rather than MISMATCH (VRI:
MISMATCH). After the fix its cov3 is SC 0.45, BJT 0.40, Thai 0.42, VRI 0.21
(VRI reads only the first of its two Jātaka books). The remaining KN
MISMATCH is the Cullaniddesa (GRETIL Part I only). Full per-unit results:
`pali-papers/lre/alignment-eval/datafix/{before,after_legacy,after}/`.

## Open issues

- `collate_nikaya.py` must switch DN/MN/SN/AN loading to `witness_units`
  and call `peyyala.mark` in the KN/Vinaya/Abhidhamma loaders, and
  `KN_TEXTS['ja']` must read both VRI Jātaka books (s0513m, s0514m)
  (collation branch).
- Cullaniddesa: GRETIL has only Part I (the verses commented on, pp. 1-73);
  the PTS Part II is not in the GRETIL file. A keyed PTS text of the whole
  Niddesa exists in the untracked `data/pts-keyed/` (licence and provenance
  unrecorded); until then the Cullaniddesa should be excluded from
  collation statistics.
- Concordance residue: a few dozen SN/AN units per witness remain flagged
  (mostly peyyāla ranges that one edition writes out and another
  abbreviates); see `alignment-eval/datafix/after/mapping_check.md`.
- BJT footnote references written as separate numbers ("anottappī 6 hoti")
  are not anchored (33% of BJT notes have no offset).
