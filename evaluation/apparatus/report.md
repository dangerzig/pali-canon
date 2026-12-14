# Apparatus evaluation v6 (final, blind)

The evaluation agent could not write report files, so it returned this report as text in its final message. The coordinator saved it here verbatim, apart from formatting. Paper numbers are recomputed by the paper's number generator from `judgements.csv` and `positions.csv`, using a normal interval with Agresti–Coull stratum variances. The judge's Wilson/Kish intervals below therefore differ slightly from the paper's.

## Data and protocol

- **Data:** `~/pali-canon-integration` at 9e3ba8ca8 (collation algorithm 2.9.6). No tracked file in the repo was modified.
- **Protocol:** v5's, with these changes:
  - seeds 20261224 (precision) and 20261225 (recall);
  - the single-witness fragment convention and the `fragment` column, both in `judge_brief.txt`. The convention was fixed in the revision plan before any v6 data was drawn;
  - `summarize.py` reports a sensitivity row with every fragment=yes entry counted as PARTLY.
- **Judges:** six parallel judges with the same brief, four on Part 1 and two on Part 2.
- **Pools:** they match `_stats.json` except AN, which has 68,690 in the pool against 68,679 in `_stats.json`. The 11 extra entries are an10_218 #5 and #7–16, the same 11 as in v5, and none was sampled (`pool_diff_check.json`).
- **Streams:** `stream_check.json` covers 180 texts, with 0 word-count mismatches.
- **Bookkeeping:** a clobbered shared script saved the 30 Abhidhamma-provisional rows with id and stratum written as "01" to "30". The agent relabelled those two fields mechanically, after checking text_id and entry_index against the sample. No verdict or reason changed.

## Part 1: precision (30 entries per stratum)

| stratum | pool | CORRECT | PARTLY | WRONG | category right | fragment=yes (of which CORRECT) |
|---|---|---|---|---|---|---|
| DN | 39,172 | 24 | 4 | 2 | 27 | 7 (4) |
| MN | 50,832 | 26 | 3 | 1 | 29 | 10 (6) |
| SN | 84,257 | 27 | 2 | 1 | 29 | 6 (6) |
| AN | 68,690 | 27 | 3 | 0 | 30 | 3 (2) |
| Vinaya | 103,308 | 28 | 2 | 0 | 30 | 10 (8) |
| KN | 134,948 | 27 | 2 | 1 | 28 | 4 (3) |
| Abhidhamma-final | 26,994 | 28 | 2 | 0 | 28 | 1 (1) |
| Abhidhamma-provisional | 183,101 | 7 | 4 | 19 | 10 | 2 (0) |

### Headline

Seven strata, pool-share weighted, Abhidhamma-provisional excluded. The intervals are the judge's (stratified Wilson at Kish effective n).

| measure | weighted % | 95% CI |
|---|---|---|
| CORRECT | 89.8 | 84.5–93.4 |
| CORRECT or PARTLY | 97.7 | 94.3–99.1 |
| category right | 96.2 | 92.2–98.2 |
| WRONG | 2.3 | 0.9–5.7 |
| CORRECT, fragment sensitivity (fragment=yes counted as PARTLY) | 74.3 | 67.3–80.1 |

- Unweighted pooled CORRECT over the headline strata is 187/210 = 89.0% (84.1–92.6).
- **The sensitivity figure is conservative.** The DN/MN judge also marked fragment=yes on 9 entries inside multi-witness expansion runs or abbreviation-omission runs (DN-10, DN-11, DN-14, DN-25, DN-29, MN-04, MN-06, MN-08, and MN-17). Read as no, those 9 give 76.6% (69.7–82.3). This is a diagnostic only; the recorded judgements are unchanged.

### WRONG entries in the headline scope (5)

| entry | location | category | reason |
|---|---|---|---|
| DN-02 | dn29 #911 | addition | Ce is aligned to the next formula item. At Ee's place Ce reads like Ee, so the Ce addition is spurious. |
| DN-22 | dn16 #2731 | addition | *sāvako* is already inside Ee's compound *Tathāgata-sāvako*. The real compound-against-genitive difference (*tathāgatassa sāvako*) is split into a lexical entry plus a false addition. |
| MN-19 | mn12 #173 | lexical | Inside Se's abbreviation, Se *pajānāti* is paired with Ee *upapannā*: a spurious lexical variant. |
| SN-03 | sn24_96 #104 | lexical | Ce *sukhaṃ* comes from a drifted Ce expansion block. It is not a parallel of Ee *oḷārikaṃ vā sukhumaṃ vā*. |
| KN-14 | mnd #13866 | omission | M/Be/Ce write *rūpavedanāsaññāsaṅkhāraviññāṇā* as one compound. That is a compounding difference, but it is recorded as an omission of *rūpaṃ vedanā saññā*. |

### WRONG entries in Abhidhamma-provisional (19, outside the headline)

- **Section drift in the Paṭṭhāna and Yamaka (16):** a witness's text from a distant section is aligned to Ee's place. Entries 01, 03, 04, 05, 07, 10, 11, 13, 16, 17, 18, 20, 21, 22, 23, and 29. Many fall in the last ~240 words of the PTS Dukapaṭṭhāna.
- **12:** a paccanīka sentence is set against an anuloma one.
- **26:** an addition takes in Ee's following words.
- **27:** a misplaced Arūpāvacara-duka entry.

### PARTLY entries in the headline scope

- **Staggered or misgrouped across witnesses in expansion runs:** DN-03, DN-04, DN-11, MN-15, MN-23, MN-25, SN-06, SN-28, AN-17 (a fragment at the wrong base span), Vinaya-01, Vinaya-15, and KN-20.
- **A unit boundary leaves Ee *ca* outside:** AN-07 and AN-13.
- **Category wrong on a correct alignment:**
  - DN-23: an ending called lexical;
  - KN-29: word-final vowel length called orthographic;
  - Abhidhamma-final-07: *sāsavā*/*sāsavehi* called lexical;
  - Abhidhamma-final-30: a particle addition called peyyāla.

## Part 2: recall (20 Ee positions per stratum)

| stratum | weight | with diff | covered | treated correctly |
|---|---|---|---|---|
| DN | 0.080 | 10 | 10 | 6 |
| MN | 0.126 | 8 | 8 | 8 |
| SN | 0.142 | 11 | 11 | 9 |
| AN | 0.171 | 7 | 7 | 7 |
| Vinaya | 0.179 | 10 | 10 | 10 |
| KN | 0.245 | 9 | 9 | 7 |
| Abhidhamma-final | 0.057 | 8 | 8 | 6 |

- **Weighted recall** (combined ratio estimator): 86.6%, stratified bootstrap 95% CI 77.2–94.6.
- **Unweighted recall:** 53/63 = 84.1% (73.2–91.1).
- **Coverage:** every real difference was covered by some entry. All 10 failures are mistreatments, not misses.
- **Difference share:** 45.1% of base words differ in some non-suspect witness (36.4–54.1).
- **Headings:** 4 positions were covered by heading entries, and none was wrongly flagged.

### Mistreated recall positions (10)

| position | location | problem |
|---|---|---|
| P-DN-09 | dn22 #157 | An abbreviated refrain is labelled omission, while the rest of the same run is labelled peyyāla. |
| P-DN-11 | dn23 #330 | Word-final ī/i is labelled orthographic. |
| P-DN-13 | dn25 #182 | A stray "C" markup token in Ce's reading makes the entry lexical. |
| P-DN-18 | dn30 #598/599 | Ce's reading absorbs its section heading, while Be's same heading is a separate entry, so the two are staggered. |
| P-SN-07 | sn22_86 #168–170 | An extra question is split into an addition plus spurious lexical and morphological pairings. |
| P-SN-11 | sn35_32 #74 | Ce is misaligned into a later repetition, and the resulting weak lexical pairing sets the category. |
| P-KN-05 | ja #11726 | Ce is misaligned and recorded inside a spurious Ce omission run. |
| P-KN-10 | ps #8819 | Be is listed as lacking the end-title it has; its words are staggered into #8820 and #8821. |
| P-Abhidhamma-final-03 | kathavatthu #4169 | Text that Ee lacks is recorded only in part, and the rest is scattered. |
| P-Abhidhamma-final-18 | kathavatthu #21961/2 | An end-title variant is labelled peyyāla. This is a judgement call that affects the category only. |

## Judge calls that could move the numbers

- **Word-final vowel length:** the judges were not consistent. AN-22 and SN-10 were accepted as orthographic, while KN-29 and P-DN-11 were faulted. At most 4 items are affected.
- **SN-25 and SN-27:** the same kind of Ce write-out is stored once as an addition and once as peyyāla, and both were accepted.
- **MN-30:** judged CORRECT on the strength of an Ee …pe… in the Ee witness text. The judge could not check whether it is in the printed PTS edition.
- **Abhidhamma-provisional drift additions:** judged WRONG rather than PARTLY, because the brief limits the fragment clause to single-witness fragments.

## Post-review notes (second independent code review)

These notes are added after the evaluation. The recorded verdicts and flags in `judgements.csv` and `positions.csv` are unchanged, and the headline figures stay as recorded.

**Fragment flags outside the definition.**
- `fragment_audit.py` checks each fragment=yes row mechanically against the brief's definition and writes `fragment_audit.csv`.
- 25 of the 43 flagged rows are outside the definition (24 in the first audit; the final CSV, including MN-19, has 25): the written-out words are shared by several witnesses, or the entry is an omission. 15 of those 25 are CORRECT rows, the same 15 that the review found independently.
- The generator reports the sensitivity both ways: as recorded (`AppEvalStrictFragments`, 74.3%) and with the audited flags (`AppEvalStrictFragmentsAudited`).

**The permitted rubric contradicted the implemented rule.**
- The judge brief allowed method §5, which said word-final vowel length is not orthographic. §12 and the code (since 2.7.3) treat it as orthographic. §5 is now corrected.
- Two decisions went against the implemented convention: KN-29 (PARTLY) and P-DN-11 (mistreated). Two comparable items were accepted (AN-22 and SN-10).
- Diagnostic only: bringing KN-29 alone into line gives 90.6% CORRECT, and P-DN-11 alone gives 87.5% recall (the review's figures). The bias is downward. The headline keeps the recorded verdicts.
