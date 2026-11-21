# Critical apparatus JSON schema (v2)

Produced by `src/build_critical_edition.py` into
`data/critical/<collection>/<id>_critical.json` from the per-text collation
files `data/collation/<collection>/<id>_collation.json` (schema `collation/2`,
written by `src/collate_nikaya.py` with `src/collation_core.py`). The method is
described in `docs/collation_method.md`.

Version 2 replaces v1 (2026-06): v1 kept only PTS-anchored rows, capped each
list at 1,000 entries, selected a "preferred" reading, and used the
evaluative categories `error` ("normalization") and `uncertain`. v2 records every
difference between the witnesses, on the PTS (Ee) base text, descriptively.

Each file is written with one apparatus entry per line (valid JSON).

## Witnesses and sigla

| key | siglum | witness |
|---|---|---|
| `pts` | Ee | PTS edition, GRETIL digitization (the base text) |
| `sc` | M | Mahāsaṅgīti Tipiṭaka, SuttaCentral root text |
| `vri` | Be | Chaṭṭha Saṅgāyana, VRI CST |
| `bjt` | Ce | Buddha Jayanti Tripiṭaka |
| `thai` | Se | Syāmaraṭṭhassa Tepiṭakaṃ (BUDSIR) |

A witness listed in `witnesses` exists for this text; a witness that is not
listed does not exist for it and is never counted as agreeing or differing.

## Top-level object

| field | type | description |
|---|---|---|
| `id` | string | edition id, e.g. `dn1`, `sn12_23`, `dhp`, `mahavagga` |
| `schema_version` | int | `2` |
| `collection` | string | `dn`, `mn`, `sn`, `an`, `kn`, `vinaya`, `abhidhamma` |
| `base` | string | base witness key (`pts`) |
| `excluded_from_stats` | string or null | why the text is left out of the corpus statistics (the Cullaniddesa: GRETIL has Part I only) |
| `apparatus_status` | string | `final`, or `provisional` where alignment quality is below the review targets. Set per collection or per book in `data/collation/_apparatus_status.json` (keys `abhidhamma` or `abhidhamma/patthana`; a book's entry overrides its collection's) |
| `witnesses` | string[] | witnesses present for this text, in key order |
| `sigla`, `witness_names` | object | key → siglum / full name |
| `word_counts` | object | tokens per witness |
| `categories` | string[] | the category vocabulary (below) |
| `apparatus_count` | int | `len(apparatus)` (never capped) |
| `apparatus` | object[] | entries in text order (below) |
| `stats` | object | per-text counts (below) |
| `alignment_quality` | object | per witness: `identical_rate` (share of base tokens paired with an identical token), `low_similarity_pairs`, `unanchored_base_tokens` |
| `provenance` | object | `generated_at`, `builder`, `collation_source`, `collation_algorithm_version`, `dpd_source` (DPD release and dpd.db sha256) |

## Apparatus entry (one variation unit where the witnesses differ)

| field | type | description |
|---|---|---|
| `n` | int | entry number within the text (1-based) |
| `pts` | [int, int] | base (Ee) token span, end exclusive. `[k, k]` = an addition between base tokens k−1 and k |
| `base` | string | the Ee text of the span (`""` for an addition) |
| `category` | string | primary category: the most significant non-peyyāla category among the readings (heading and boundary-slip readings left out), in the order lexical, morphological, omission, addition, word_division, orthographic; `peyyala` only if every differing reading is an abbreviation effect. The same rule is used for the counts in `_stats.json` |
| `categories` | string[] | all categories among the readings, same order |
| `readings` | object[] | every distinct reading (below); the base reading first |
| `loc` | object | per non-base witness: `[lo, hi]` token span in that witness (`lo == hi`: empty reading at that position) |
| `page` | string | PTS page of the base span, e.g. `D i 3` (only where the GRETIL text carries page breaks) |
| `sc_seg` | string | SuttaCentral segment id at the M reading, e.g. `dn1:1.6.3` |
| `heading` | bool | entry in a title, heading, vagga or uddāna name (PTS title in capitals, or a reading with a title word such as …vaggo, …suttaṃ, …suttāni, uddānaṃ, niṭṭhito, samatto); left out of category totals. After M's last word (the end of a unit) headings are decided per reading: a witness's written-out abbreviation there (a peyyāla expansion) is counted as peyyāla, its other readings there (titles, colophon ordinals, uddāna, homage) get the reading flag `heading`, and the entry is a heading only if no counted reading is left (method doc §15). From 2.9.6 a unit-end expansion is counted only when it is not paratext and at least 60% of the witness's unit-end words occur earlier in the unit in the base or another witness (§16). `heading_by` is `markup`, `title_words`, or (2.9.6) `editorial_note`: an editors' note typed into a witness's text (BJT/VRI *Ayaṃ pāṭho machasaṃ potthake na dissate*, *Uddāne … ti suttanāmaṃ*), whose readings carry the reading flag `heading` and are not counted |
| `base_gap` | bool | entry of zero base width at a point where the base edition does not print the text the other witnesses have: the zero-width entries there, each with text in at least three non-base witnesses, add up to 500 words or more (the later Paṭṭhāna divisions, passages Ee abridges). Ee stays the base and the category is unchanged; filter on this flag to leave such stretches out. Algorithm 2.9.6: 66,470 entries in the texts counted in the statistics (Paṭṭhāna 64,597; Yamaka 889; Cullavagga 466; MN 308; Mahāvagga 106; Vibhaṅga 104), 880 of them in headline-scope books; the Cullaniddesa (`excluded_from_stats`) carries 423 more, 66,893 in all files |

Reading object:

| field | type | description |
|---|---|---|
| `text` | string | surface form (first attesting witness's spelling; `""` = no text) |
| `wits` | string[] | witnesses with this reading (identical after encoding folds) |
| `base` | bool | present (true) on the reading shared with Ee |
| `category` | string | category of this reading relative to the base reading (absent on the base reading) |
| `features` | string[] | detail: spelling folds (`nasal`, `vowel_length`, `gemination`, `l_retroflex`, `retroflex_dental`, `vy_by`, `final_vowel_length`), `word_division`, `elision`, `niggahita`, `particle`, `sandhi`, or the categories of the word pairs inside a multi-word reading |
| `singular` | bool | attested by one witness only, with at least three witnesses present |
| `dpd` | (string\|null)[] | per token: `form` (inflected form of a DPD headword), `sandhi` (known to DPD only as a sandhi compound), `variant` (listed by DPD only as a variant or spelling), `null` (not in DPD). DPD v0.4 `dpd.db`, table `lookup` |
| `sim` | float | for `lexical` readings: character similarity to the base (0 to 1) |
| `weak_pairing` | bool | `lexical` reading with `sim` < 0.5: the pairing may reflect misalignment rather than a variant |
| `heading` | bool | (on a reading) this witness's reading is a title, heading, colophon, or uddāna, not text: not counted in statistics or in the entry's category; the entry's other readings are |
| `boundary_slip` | bool | the reading arises from where the unit boundary falls in this witness (see `docs/collation_method.md`); not counted in statistics or in the entry's category |
| `expansion_wits` | string[] | on a reading merged from several readings with the same text (each text appears once per entry): the witnesses for which these words are a peyyāla effect (their own reading was classed `peyyala`: an expansion, abbreviation, or truncation). The reading's `category` is that of its other witnesses; in `_stats.json` the witnesses listed here are counted as `peyyala`, not under the reading's category. Absent when the reading's category is `peyyala` |
| `slip_wits` | string[] | on a merged reading: the witnesses for which the reading is a boundary slip; they are not counted, and the reading's `category` is that of its other witnesses. When every witness of a reading slipped, the reading has `boundary_slip` instead |

## Categories (operational definitions)

Applied to a reading R against the base reading B (token keys after the
encoding folds: case, Unicode composition, ṁ/ŋ → ṃ, hyphens and quotation marks
inside a word):

| category | definition |
|---|---|
| `addition` | B empty, R not (R present in the witness, absent from Ee) |
| `omission` | R empty, B not. Consecutive omissions by the same witnesses, with all other witnesses agreeing with Ee, are one entry |
| `peyyala` | either side contains the abbreviation marker (`…pe…`, `-pe-`, `.pe.`, `…la…`, `…pa…`, `[pe`, PTS `. . .`, PTS Apadāna `a-ti`), or an addition/omission consists only of it, or an omission/addition is the other side of an abbreviation with a marker nearby (feature `expansion`; windows of 3, 8, and 30 base words, method doc §10, §11, §13), or a word cut short in the Yamaka or Paṭṭhāna or near a marker (feature `truncation`). A merged reading of another category is still `peyyala` for the witnesses in its `expansion_wits` |
| `word_division` | the same letters divided differently: R and B concatenate to the same string, or to the same string up to the spelling folds below and vowel coalescence at a junction (*yev' assa* / *yevassa*; *evam āha* / *evamāha*; *yena āyasmā* / *yenāyasmā*), and the sandhi assimilations at a junction: nasal (*paṭhamaṃ jhānaṃ* / *paṭhamajjhānaṃ*), elided final *n* (*n' eva* / *neva*), *ṃ* + *y* → *ññ* (*taṃ yev' ettha* / *taññevettha*) |
| `orthographic` | same division, every word equal after the spelling folds: nasal (ṃ ṅ ñ ṇ n m before a consonant or word-finally; ṃ/m before a vowel), vowel length except word-final, geminate consonants, ḷ/l, retroflex/dental (ṭ ḍ ṇ / t d n), vy/by |
| `morphological` | the same word with another ending: both forms are inflections of a common Digital Pāḷi Dictionary headword (and share their first letters); a form DPD does not know is lexical. Without the DPD the ending list decides (removing an ending from each word leaves the same stem) |
| `lexical` | any other difference |

Vowel length is orthographic everywhere, also word-finally (*udāyi* / *udāyī*); editions differ in final length, so it is not taken as an ending. An enclitic particle (*pi*, *api*, *va*, *eva*, *yeva*, *ca*, *ce*, *ti*, *iti*, *hi*, *nu*, *kho*, *su*, *tu*) added or dropped is an addition or omission with the feature `particle` (*mayaṃ* / *mayampi*; *musā ti* / *musā*), one particle exchanged for another is lexical (`particle`), and only a changed boundary before the same particle is word division. Particles are split off sandhi-aware (*saddhammanti* = *saddhammaṃ ti*, *taññeva*, *tvampi*, *sakko'ti* = *sakkosi ti*); a short form of up to four letters is split where the DPD deconstructor gives the split (*yepi* = *ye* + *api*, *meti* = *me* + *iti*, *ahudeva* = *ahu* + *eva*), so *ye* / *yepi* is a particle addition, not morphological. The sandhi consonant *d* for the niggahīta (*yad* / *yaṃ*, *tad* / *taṃ*) is orthographic (feature `sandhi`). An elided final vowel (*ām' ayya* / *āma ayya*) and a division with the compound's final niggahīta (*evam eva* / *evamevaṃ*) are word division. Retroflex/dental
(*paṭhavī*/*pathavī*) and vy/by (*vyākaroti*/*byākaroti*) are orthographic
(features `retroflex_dental`, `vy_by`); other b/p and v/b alternations are
lexical under these rules. The categories
describe the kind of difference; they do not judge which reading is correct.

## Stats (`stats`)

`base_tokens`, `units` (variation units), `varying_units`, `entries`,
`entries_by_category`, `readings_by_witness` (per non-base witness: count of
entries by the category of that witness's reading, plus `agrees_with_base`),
`singular_readings` (per witness, by category; `base_reading` for Ee),
`tokens_by_witness` (`omitted_base_tokens`, `added_tokens`), `weak_pairings`.

Corpus-wide statistics (collection × witness × category) are produced by
`scripts/collation_stats.py`.

## Exports

- `Canon.export_apparatus(path)` / `pali.apparatus.export_apparatus_csv`: long
  CSV, one row per reading per entry (for R).
- `Canon.export_apparatus_stats(path)`: counts by collection × witness × category.
- `src/typeset_critical.py`: LaTeX (reledmac) of the Mahāsaṅgīti text with the
  apparatus as A-series notes: lemma = printed M reading; other readings with
  sigla; `om.` for omissions; `post X add.` for material M lacks;
  `--categories` tags readings with their category.
