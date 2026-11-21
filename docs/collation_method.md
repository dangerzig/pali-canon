# Five-witness collation: method (algorithm 2.9.6)

Code: `src/collation_core.py` (alignment, variation units, classification),
`src/collate_nikaya.py` (loading and cleaning the witnesses, running whole
collections), `src/build_critical_edition.py` (apparatus files),
`scripts/collation_stats.py` (corpus statistics). Output schema:
`docs/critical_edition_schema.md`. Tests: `tests/test_collation_logic.py`,
`tests/test_critical_edition.py`, `tests/test_apparatus_export.py`.

This replaces the collation used for the first submission (difflib pivot
alignment; apparatus lists capped at 1,000 entries; categories "error"
(normalization), "variant", "uncertain"). Paragraphs marked **Methods note**
are written to be adapted for the paper.

## 1. Witnesses and units

Five witnesses, with the sigla used in Pāli philology: Ee (PTS, GRETIL
digitization; the base text), M (Mahāsaṅgīti, SuttaCentral root text), Be (VRI
Chaṭṭha Saṅgāyana), Ce (Buddha Jayanti), Se (Syāmaraṭṭhassa Tepiṭakaṃ). The unit
of collation is the sutta (DN, MN, SN, AN) or the book (KN, Vinaya,
Abhidhamma). For DN, MN, SN, and AN the units are SuttaCentral's sutta list
(PTS numbering), and every witness, PTS included, is cut into them by the
content-verified concordance of the data branch (`data/concordance/`,
`src/witness_units.py`, described in `docs/source-data-fixes.md`); units whose
PTS text is absent are skipped. For KN, Vinaya, and Abhidhamma the units are
books, read from the per-book files. A witness that has no text for a unit is
*unavailable* and is left out of every count for that unit. The Cullaniddesa is
collated but left out of all statistics: the GRETIL PTS text contains Part I
only.

## 2. Tokens and what is (not) normalized

**Methods note.** A token is a maximal run of Pāli letters. Only encoding
differences are neutralized before comparison: letter case, Unicode
composition, the two transliterations of niggahīta (ṁ and ṃ), hyphens inside a
word (PTS marks compound boundaries with hyphens), and quotation marks written
between letters without a space (M and Be write *bhikkhusatehī”ti* for
*bhikkhusatehīti*). Punctuation and numbers are not tokens. No spelling is
rewritten: earlier versions silently replaced *saṅgh-* by *saṃgh-* in every
witness, so the apparatus could not show the Ee/Se *saṃgha* against M/Be/Ce
*saṅgha*; now every such difference is recorded and labelled orthographic. The
PTS elision mark (*yev' assa*) is kept on the displayed reading. Abbreviation
markers (*…pe…*, *-pe-*, *.pe.*, *…la…*, *…pa…*, *[pe*, PTS *. . .*; normalized
by `src/peyyala.py` in every witness) become one marker token,
so that an abbreviation in one witness is aligned with the abbreviation or the
written-out text in another. SuttaCentral's editorial headings (segment ids
ending in `.0`) are not part of M's text and are excluded.

**PTS editorial apparatus (methods note).** The digitized PTS text contains, besides the
Pāli, the editors' apparatus: word abbreviations with a full stop (*c. u.* for
*cittassa upakkileso*, *ā. u. dh.*, *Y. kāma. t. vici.* in the Yamaka), truncated words
(*a- a-*), the Paṭṭhāna's count tables (*H 3 K 3 Āh 3*), GRETIL text references
(*Sn_IV,1.1(=766):*, *ApTha_1,1.1*), cross-reference notes (*(Cfr. Dhp. vv.328-30)*),
English editorial sentences, list markers (*(i)*, *(ix, a)*), and section numerals.
Abbreviations become the abbreviation marker; references, notes, English sentences,
and numerals are removed. Forms with elision (*t' eva*, *tv eva*, *'si*) are text and
are kept. A corpus test checks that fewer than 0.1% of apparatus entries have a PTS
word that is not a plausible Pāli word, and that no unit loses more than a fifth of
its PTS words in cleaning.

**PTS page breaks (methods note).** The GRETIL text carries the printed page
breaks (`[page 002]`, and in DN running-head lines such as `D. i. 1. 7] OF
PRAISE AND BLAME. 3`). They are converted into metadata attached to the next
word, so each apparatus entry can cite its Ee page (*D i 3*); the page number,
running head, and bracketed section reference that follow a page break are
removed, so they no longer appear as words (previously they were tokens that
interrupted the alignment).

## 3. Pairwise alignment

**Methods note.** Each witness is aligned with Ee in two stages. First, exact
anchors: the longest common beginning and end, then words (and, failing that,
word sequences of length 2 to 16) that occur exactly once in both texts within
the current stretch, chained in order by a longest-increasing-subsequence step
and applied recursively between anchors (the "patience" strategy). Repeated
formulas therefore cannot attract one another: a word is used as an anchor
only where it is unique in both stretches. Second, every stretch between
anchors is aligned with the Needleman–Wunsch algorithm. The score of pairing
two words is 2s − 1, where s is their character similarity (1 minus the
normalized edit distance after the spelling folds of section 4, 0.98 for words
equal after folding, 1 for identical words); leaving a word unpaired costs 0.5.
The alignment may also pair two to five words of one witness with one word of
the other (and vice versa) when they differ only in word division (section 4),
which models compounds and sandhi written as one word or several. Stretches too
large for an exact dynamic programme without any exact anchor (a sign that the
texts do not correspond) are split proportionally and counted
(`unanchored_base_tokens`). The procedure is deterministic and takes about
[N] minutes of processor time for the whole canon.

What changed: the earlier aligner (Python difflib) took the longest identical
block first, ignored frequent words in long texts (`autojunk`), and paired the
remaining words of a differing stretch by position, with no similarity test.

## 4. Variation units and readings

**Methods note.** The four pairwise alignments are combined into *variation
units*. Ee words are grouped so that a word-division merge in any witness falls
inside one unit; words a witness has and Ee lacks form their own units at their
position, and the additions of several witnesses at the same place are aligned
with each other. Every word of every witness belongs to exactly one unit. In
each unit every available witness has a reading, possibly empty (it lacks the
text there). A unit in which all available witnesses have the same reading is
not in the apparatus; every other unit is an apparatus entry, listing each
distinct reading once with the witnesses that attest it. Consecutive entries in
which the same witnesses lack successive Ee words, and all others agree with
Ee, are merged into one omission. An unavailable witness is never counted as
agreeing; a witness with an empty reading is recorded as omitting.

Earlier versions kept one row per PTS word only, so words present in M, Be,
Ce, or Se but not in Ee were discarded, and readings found in only one
non-PTS witness (or where only Ce or Se differed) never reached the apparatus.

## 5. Categories

**Methods note.** Each reading is described by its relation to the Ee reading
of the same unit, following the classes of the Pāḷi Canon Variant Explorer
(palivariants.com): orthographic, word division, morphological, lexical,
omission, addition, and, for abbreviation, peyyāla. The categories are
descriptive: none implies that a reading is wrong, and no reading is
preferred. Operational definitions, applied in this order:

1. *addition*: Ee has no text in the unit, the witness has.
2. *omission*: the witness has no text, Ee has.
3. *peyyāla*: either reading contains an abbreviation marker.
4. *word division*: the same letters divided differently, also allowing the
   spelling folds below and the vowel coalescence or nasal assimilation of
   sandhi at the junction: *yev' assa* / *yevassa*, *evam āha* / *evamāha*,
   *bhikkhusaṃghañ ca* / *bhikkhusaṅghañca*, *yena āyasmā* / *yenāyasmā*,
   *paṭhamaṃ jhānaṃ* / *paṭhamajjhānaṃ*.
5. *orthographic*: the same division, and every word equal after these
   spelling folds: nasals (ṃ ṅ ñ ṇ n m before a consonant or at the end of a
   word, and ṃ/m before a vowel: *saṃgha*/*saṅgha*, *evaṃ*/*evam*); vowel length,
   inside a word (*vāṇṇaṃ*/*vaṇṇaṃ*) and, since 2.7.3, at the end of a word
   (*bhikkhu*/*bhikkhū*, feature `final_vowel_length`; see §12); doubled consonants
   (*ubbillāvita-*/*ubbilāvita-*); ḷ/l; retroflex/dental ṭ ḍ ṇ / t d n
   (*paṭhavī*/*pathavī*); and vy/by (*vyākaroti*/*byākaroti*). The folds that
   apply are recorded (`features`).
6. *morphological*: the same stem with a different ending: removing an
   inflectional ending (a fixed list of nominal and verbal endings) from each
   word leaves the same stem, doubled letters folded (*tumhe*/*tumhehi*,
   *bhikkhu*/*bhikkhū*, *ubbillāvitā*/*ubbilāvino*, *paṭijāgaronti*/
   *paṭijāgarenti*). (Since 2.7.3 the DPD decides; see §12.) Stem-internal spellings (*santuṭṭo*/*santuṭṭho*,
   *parisandeti*/*parisanneti*) and misspellings (*vattababo*/*vattabbo*) are
   lexical. Enclitic particles are not endings: a particle added or dropped
   (*mayaṃ*/*mayampi*, *musā ti*/*musā*) is an addition or omission with the
   feature `particle`; one particle for another (*ajānīye ca*/*ājānīyeva*) is
   lexical (`particle`); only a different boundary before the same particle is
   word division. A geminate nasal (*kaṇṇikārā*) is gemination, not
   assimilation, so *kaṇikārā*/*kaṇṇikārā* is orthographic.
7. *lexical*: any other difference (including aspiration, voicing, b/p, and
   different words).

An entry's primary category is the most substantive among its readings
(lexical, morphological, omission, addition, peyyāla, word division,
orthographic). A lexical reading whose character similarity to Ee is below 0.5
is flagged `weak_pairing`: the pairing may come from misalignment rather than
a variant. This flag replaces the former "uncertain" category, which mixed
three different situations (PTS words missing from both M and Be, three-way
disagreements, and readings absent from the dictionary).

**Dictionary attestation (methods note).** Separately from the category, each
word of each reading is annotated with its status in the Digital Pāḷi
Dictionary (v0.4, `lookup` table): an inflected form of a headword, a known
sandhi compound, a listed variant or spelling, or absent. This is a neutral
annotation. The former category "error" (shown in the paper as
"normalization") was decided by this test alone (M and Be agree, the Ee word is
absent from the dictionary, theirs is present) and labelled many Ee word
divisions (*yev*, *evam*) and genuine readings (*ubbillāvitā*) as errors.

**Abbreviation against written-out text (methods note).** When one witness
abbreviates a passage (*pe*) that another writes out, only the abbreviation itself
is set aside. A reading containing the marker is compared with the other reading
with the marker and the written-out words removed, so a spelling, division, or
inflection difference next to an abbreviation keeps its category (*vacī-saṃkhārā
…pe…* against *vacīsaṅkhārā* is orthographic). In a run of adjacent entries, an
omission by a witness that abbreviates in the run, or an addition where the base
abbreviates, is labelled *peyyāla* (feature `expansion`); other readings keep their
category, and an entry's category is its most significant non-peyyāla category.
Consecutive expansion entries by the same witnesses are merged. Peyyāla entries are
reported separately and excluded from variant totals.

**Unit-boundary slips (methods note).** The unit boundaries of different
editions can differ by a word or two (an opening *evaṃ me* assigned to the end
of the previous sutta, a *Cattāro* printed before a sutta number). At each end
of a unit, the differences of a witness in the entries that run from the edge
are treated as a boundary slip (the edge-most entry, and omissions or additions
further in; spelling and word-division differences stay) if base and witness become identical once up to
three words from the neighbouring unit (in either edition) are added at that
end, comparing after the spelling folds and ignoring word division. Slip
readings are flagged and not counted; entries with no other difference are
removed from the apparatus and listed separately (`boundary_slips`). In the
full run this suppressed 562 entries and flagged 344 further readings (entries
suppressed / readings flagged: DN 0 / 1, MN 0 / 0, SN 126 / 195, AN 436 / 148;
the book-length units of KN, Vinaya, and Abhidhamma have no neighbours).

**Abhidhamma (methods note).** The SuttaCentral Abhidhamma and Vinaya book files list
their text units in lexical id order (vb10 before vb1; kv1.10 before kv1.1); M is put
in book order (natural id order, and for the Suttavibhaṅga the order of the VRI
text) before collation. In the Abhidhamma the other editions, which write out what
the PTS edition abbreviates, are aligned with M and composed with the PTS–M
alignment, so that Be, Ce, and Se stay consistent with one another. In the PTS
Yamaka and Paṭṭhāna, abbreviated words (*kāma.*, *vici.*, *somanassind*) and count
tables are abbreviation markers; a word cut short in any witness (*atthi* for
*atthipaccayena*) is an abbreviation, not a variant. Long repetitive stretches are
anchored on word sequences found in order. Even so, a review of 30 random
Abhidhamma entries found 10 correct, 11 partly wrong, and 9 wrong, concentrated in
the Paṭṭhāna and Yamaka; the Abhidhamma apparatus is therefore marked provisional
and left out of the headline statistics (`headline` scope).

**Headings.** Entries in titles, headings, vagga and uddāna names are flagged and
not counted as variants.

## 6. What is recorded for each entry

Ee token span and page, the SuttaCentral segment of M's reading, each
witness's token span, every distinct reading with its witnesses, category,
spelling features, singular-reading flag (one witness only, at least three
available), and dictionary status. Nothing is truncated (the earlier
apparatus stored only the first 1,000 entries per category and text).

## 7. Statistics

`scripts/collation_stats.py` writes `data/collation/_stats.json`: for each
collection, piṭaka, and the whole canon, apparatus entries by category, each
witness's readings by category (relative to Ee), singular readings, added and
omitted words, weak pairings, dictionary attestation by category, and the
identity rate of each witness. Witness–text pairs in which fewer than 10% of
Ee words have an identical partner, or fewer than 25% while M reaches 45%
(`collation_core.suspect_witnesses`), are listed as probable file-mapping
errors (the witness file is a different text); every count is reported with
and without them (`all`, `reliable`, and `headline`, which also leaves out the
provisional books). Each entry is counted under its stored `category` (§5:
the most significant non-peyyāla category), the same rule as the critical
files.

## 8. Known limitations

- The base is Ee; readings are classified relative to Ee, and the statistics
  are Ee-relative. A reading shared by M, Be, Ce, and Se against Ee is one
  entry with one non-base reading.
- Word-division merges are limited to five words against one.
  Sandhi that changes consonants beyond nasal assimilation (*iti evaṃ* /
  *iccevaṃ*; *tumhaṃ yev' assa* / *tumhaññevassa*) is aligned word by word and
  appears as a lexical reading plus an omission.
- The morphological rule looks at word endings only; differences in stem
  vowels (*dakkhinti*/*dakkhanti*) are lexical.
- The aligner cannot repair a wrong file mapping; it reports it
  (`identical_rate`, `unanchored_base_tokens`).
- Where one witness gives a repeated block once and the others twice
  (Ce SN 35.246), the two placements of the shorter text cost the same, and
  the aligner may place the omission at either copy. Both are correct
  collations of the same text; the apparatus records one of them.
- Apparatus quality is set per collection or per book in
  `data/collation/_apparatus_status.json`. After the 2.4.x review the
  Abhidhamma is provisional except the Kathāvatthu and Dhātukathā. The PTS
  Paṭṭhāna has no text for most of the later divisions, so Paṭṭhāna entries
  there have an arbitrary base position; the Yamaka base is placed inside
  dense …pe… abbreviations; and the Ce Vibhaṅga and Puggalapaññatti are
  misaligned over some stretches.

## 9. Headings and uddāna by markup; drift repair (2.5)

- Headings and uddāna come from the SuttaCentral HTML templates
  (`scripts/extract_sc_heading_segments.py` → `data/sc-markup/heading_segments.json`):
  `<header>`, `<h1>`–`<h6>`, end-of-text paragraphs (endsutta, endvagga,
  endsection, endkanda, endbook, end, namo), uddāna-intro and uddāna verse
  blocks. An entry is a heading when its M span lies wholly in such segments,
  or when M has nothing at a place where an uncollated SC title stood or
  between two heading words; where the base has text at a title position only
  the inserted readings are flagged. Other entries fall back to the title-word
  list. Entries record `heading_by` (`markup` or `title_words`; from 2.9.6 also `editorial_note`, §16). Variants inside
  uddāna verses are thereby left out of the counts with the titles.
- Drift repair: each witness is also aligned with M piecewise between M's
  paragraphs, composed with base↔M; the two alignments are cut at the
  identical pairs both make and the better one is kept piece by piece
  (`merge_best`). `alignment.<w>.reanchored_units` and
  `stats.low_identity_units` record where it helped.
- `agrees_with_base` counts witnesses that agree with Ee only inside entries
  that vary and are not headings, so it falls when headings are recognized or
  when a witness is re-aligned so that a unit stops varying.

## 10. Changes in 2.6 (after the blind evaluation of 2.5.1)

- Wrong-text units: a witness is suspect for a unit when less than 10% of
  the base is identical (absolute), or less than 25% while M reaches 45%
  (relative; e.g. Ce SN 45.150-169, where BJT writes out a peyyāla vagga).
  Collation and critical files list `suspect_witnesses` with the reason; the
  reliable and headline statistics leave those readings out.
- Staggered additions: adjacent units in which two witnesses have the same
  text over the run but differ unit by unit are merged (at most 6 units and
  6 base words), so witnesses with the same extra text share one reading.
- Compounds divided differently and sandhi (*kāḷāyapabhivattāni* / *kalāya
  paṭibhastāni*; *hetu-dhammehi* / *hetūhi dhammehi*; *n' atth' ayyo* /
  *natthāyyā*) are one unit: an addition or omission next to a differing
  pairing is merged with it when together they match the base clearly better
  (similarity ≥ 0.7, gain ≥ 0.15).
- Peyyāla needs an abbreviation marker in an entry at most 8 base words
  away from the entry itself; a written-out word against a base that keeps
  only its ending or beginning needs the base marker within 2 words. (2.7
  added the witness-own-text rules of §11; since 2.8 no rule chains more than
  30 base words from an actual marker, §13.)
- The PTS editors' English notes (parenthesized or bracketed notes with an
  English word, 'repeat from p. … to p. …', 'X substitute Y') become the
  peyyāla marker, with the Pāli words that belong to the instruction.
- Pages: DN-AN units take the page where the unit begins in the GRETIL
  volume; Vinaya, Abhidhamma, and Khuddaka pages carry their volume (Vin
  iii 23, Yam ii 5, Tikap 69, Nidd I 12); Jātaka pages come from the
  SuttaCentral PTS references (`page_source: sc_reference`).
- Kathāvatthu Ce speaker labels and source citations are removed; readings
  touching a heading word of M or lying at the end of the unit are titles.
- A run of at least 4 base words a witness leaves unpaired, with an
  unpaired stretch of that witness nearby, is re-aligned locally (repeated
  formula paired with the wrong copy).
- Inputs outside git (the SuttaCentral markup) are recorded with the
  bilara-data commit and checksums in `data/sources/manifest.json` and in
  `_stats.json` (`provenance`). `scripts/install_collation.py` installs a run
  without touching the curated `_apparatus_status.json`.

## 11. Changes in 2.7 (after the second blind evaluation)

- Morphological is "same stem, different ending" taken literally: an
  ending from a fixed list of nominal and verbal endings is removed from each
  word and the stems must agree (doubled letters folded). Enclitic particles,
  stem-internal spellings, and misspellings are classed apart (§5).
- Abbreviation seen from each witness's own text: an omission is peyyāla
  when the witness has its marker within 3 words; an addition when the base
  marks within 3 words, when another witness has only its marker in the same
  entry (where the base has nothing), or when a passage of 4+ words (also
  split over several entries at one base gap) has a marker within 30 base
  words; and an omission or addition touching an entry in which the same
  witness's reading is peyyāla. PTS 'tipe' is 'ti …pe…'.
- Witness titles and labels: title-only lines of the BJT and VRI texts
  (…sikkhāpadaṃ, …suttaṃ, …vaggo, …kathā, …ādi, …niṭṭhitaṃ) are removed, as
  M's own titles are; so are Ce speaker labels in parentheses, Kathāvatthu
  section labels, and stray single letters.
- At a title position where M has nothing, base text of two or more words
  (or one long word) that M lacks is heading material: the PTS prints the
  vagga uddānas of a whole nipāta after its last sutta.
- Drift: a run of base words a witness leaves unpaired is also re-aligned
  against the place where the witness has those words verbatim (within 600
  words). A word-by-word pairing of a different line (two or more
  substitutions of dissimilar words, the whole not similar) is one reading.

## 12. Morphology in 2.7.3

- Vowel length is folded word-finally too (orthographic: *udāyi*/*udāyī*,
  *bhikkhu*/*bhikkhū*). Capitals and quote marks were already folded.
- Particles are split off sandhi-aware before the ending test: quotative *ti*
  after a lengthened vowel or after *n* from the niggahīta (*saddhammanti*),
  *pi*/*api* (*tvampi*), *va*/*eva*/*yeva*/*ñeva*, *ca*/*ñca*, *ce*, also
  with an elided syllable before *ti* (*sakko'ti*). Same stem, particle
  added or dropped: addition or omission (feature `particle`).
- An elided final vowel (*ām' ayya*/*āma ayya*) and a division with the
  final niggahīta of the joined form (*evam eva*/*evamevaṃ*) are word
  division (features `elision`, `niggahita`).
- Morphological needs both forms to be inflections of a common DPD headword;
  a form DPD does not know (*paṭicci*) and a sandhi contraction (*metaṃ*/
  *me*) are lexical. (Without the DPD the ending list of §5 decides.)

## 13. Changes in 2.8 (after the code review)

- Particles: the same joined letters (after the folds), sandhi at a
  junction, or the final niggahīta of a joined form are word division before
  any particle test, so *saṃkhārā ti* / *saṅkhārāti* is never an omission. No
  syllable is taken as elided before *ti* (*deseti* / *desesi* is an ending).
  With the DPD, a one-word pair of known forms is a particle difference only
  when DPD analyses the longer form as the shorter plus a particle
  (*mayampi* = *mayaṃ* + *api*).
- A single e/i or o/u vowel difference inside the word (*desissāmi* /
  *desessāmi*) is a spelling, not an ending (lexical; 2.7.4).
- Title words: ordinals, *suttanto*, *sutta*, *samattaṃ*, *ṭhapanā*,
  *catukkaṃ* are no longer title words. The title-word fallback applies only
  where the markup cannot decide (never where M has words in a body
  segment) and only to readings of at most four words; the title word must
  end the reading or follow its first word (*Suttaṃ geyyaṃ veyyākaraṇaṃ* is a
  list). A PTS heading printed in capitals is always a heading.
- Peyyāla needs real abbreviation evidence: a word cut short is an
  abbreviation (feature `truncation`) only in the Yamaka and Paṭṭhāna or
  with a marker at most 8 base words away, or when the cut is evident (the
  short form ends in a consonant other than ṃ, PTS *thullaccayāp*; or the long
  form is the short one plus *nidānaṃ*, *Sāvatthi* / *Sāvatthinidānaṃ*); the
  contiguity rule does not chain beyond 30 base words from a marker. The PTS
  Apadāna colophon *a-ti* is a marker.
- Pages: for the Jātaka and Apadāna the SuttaCentral PTS reference replaces
  a GRETIL page that lags behind it (the GRETIL Jātaka verses carry no page
  breaks after Ja iv 440). A unit's start page comes from the volume file the
  concordance names.
- The Ce Kathāvatthu's speaker and section labels are removed only in the
  Kathāvatthu (elsewhere *Sa* is the pronoun).
- `_stats.json` counts entries by their stored category (§7).
- A failed rerun removes the stale output and keeps the failure in the
  collection summary. Provenance records the DPD release and dpd.db sha256.

## 14. Changes in 2.9 (after the fourth blind evaluation)

Every change is a general rule with a test in `tests/test_collation_logic.py`.

- **Page-break hyphens.** A GRETIL word broken across a page (`pathamā- [page 104] bhisambuddho`) is joined into one word, the page marker kept after it (21 distinct breaks in the collated texts: SN 18, MN 1, Abhidhamma 2; each had produced a spurious peyyāla pair or a merged entry). At 2.9.3 two were wrong: a dash before a new sentence printed as a hyphen at a page break was joined (SN 36.8 *hoti- Kathaṃ*), and a hyphen standing apart from the word was missed (Dhammasaṅgaṇī *nīvaraṇasam - [page 252] payuttā*); both are fixed in 2.9.4 (§15).
- **One reading per text.** Readings of an entry with the same text are merged (9,975 entries at 2.8.1 had two, 8,351 of them counted entries; 10,798 merges at 2.9.2); witnesses whose copy is a peyyāla expansion are listed in `expansion_wits`. At 2.9.3 the merge lost each witness's status in the per-witness counts (peyyāla witnesses were counted as omissions or additions, and a slip witness merged with a counted one was counted); 2.9.4 keeps it (§15). A corpus test checks the schema invariants of every entry.
- **Particles and elision.** nu, su, tu, hi, and kho attached to a word are split off only where the DPD deconstructor analyses the word so (katamannu = katamaṃ + nu); fused ca + eva (-ñceva) is two particles; a one-letter elided form (c', v', t') before a vowel is word division with `elision`; with the DPD, short forms of one headword (yaṃ / ye) are morphological, and a particle word itself (ca / ce, ti / te) never is; at 2.9.3 a short form with an attached particle (ye / yepi, me / meti) was still taken as morphological, fixed in 2.9.4 (§15).
- **Long boundary differences.** A run of four or more base words a witness lacks at the unit's start (end) that the witness's previous (next) unit has, verbatim or at its adjoining end with similarity >= 0.85, is a boundary slip, as are words a witness adds that the base's neighbouring unit has. Neighbour context is 80 words.
- **The next unit's title** printed at the end of a unit (up to four base words M lacks, similar >= 0.8 to M's next title without -sutta/-vagga) is a heading.
- **Staggered merge** does not run across a unit in which a witness differs from the base only in word division (*avipākan ti* / *avipākanti*), so the division is not swallowed into a multi-word lexical entry. (Restricting the merge to non-base pairs, tried first, cut merges by 14% and added entries.) Inside a peyyāla window the guard does not apply (2.9.2): the merged entry is a peyyāla entry, and stopping there split a written-out formula into fragments with spurious pairings (MN 9 Ce at 2.9.0–2.9.1).
- **Nidāna abbreviation.** In Be, Ce, and Se a place name followed by `nidānaṃ` (Sāvatthi nidānaṃ) stands for the written-out opening: `nidānaṃ` becomes the peyyāla marker.
- **Displaced additions (items 8 and 9): not achieved; experimental and off.** Two extensions of the displaced-formula repair were built and are kept behind switches in `collation_core.py`, both off from 2.9.1: `DISPLACED_ADDITIONS` (the repair also runs in each witness's view, so an expansion placed at the wrong copy of a formula would be re-aligned) and `DISPLACED_SHORT_RUNS` (runs of one to three words tried against a verbatim copy of at least `DISPLACED_MIN_LETTERS` = 8 letters). The witness-view repair fixed none of the four evaluation cases (DN 11, DN 14, Vinaya 20 and 23): the misplacements sit among zero-width additions against an Ee abbreviation, which this repair does not reach. It saved about 5 entries in the Kathāvatthu and roughly tripled the Yamaka and Paṭṭhāna runtimes; the short runs added entries and cost about 40% runtime. Kathāvatthu ablation (entries / seconds): both on 23,483 / 89.5; no short runs 23,436 / 64.3; no witness view 23,488 / 65.9; neither 23,472 / 64.5 (`collation-v2-run/round9_ablation.json`). Expansions placed at the wrong copy of a formula, and a secondary witness grouped with Ee though it has the words nearby, remain known limitations.
- **Non-text in witness files.** Ce Sinhala page labels (`Piṭuva: 22`, `Piṭu aṃka:112`; 17), Se's -tata for word-final -tuṃ (437, unless the DPD knows the -tata form), and Se's stray `h` after a full stop (26) are cleaned.
- **Base gaps.** Where the base does not print text the other witnesses have (zero-width entries at one point, each in three or more non-base witnesses, totalling 500+ words), the entries get `base_gap: true`; Ee stays the base. The Paṭṭhāna remains provisional. At 2.9.3: 66,470 entries in the texts counted in the statistics (Paṭṭhāna 64,597, Yamaka 889, Cullavagga 466, MN 308 in MN 36, 42, 85, 94, 100, Mahāvagga 106, Vibhaṅga 104); 880 in headline-scope books. The released files carry 423 more in the Cullaniddesa, which is shipped with the flag but left out of all statistics (66,893 in all files).
- **Heading categories.** A heading entry whose readings are all heading readings keeps its category after the duplicate-reading merge (2.9.3; at 2.9.2 225 such entries were left with none).
- **Numbers at 2.9.3** (2.8.1 in brackets; 2.9.3 differs from 2.9.2 only in those 225 heading categories). All texts: 692,907 entries [690,235] = 444,936 variants [443,555] + 247,971 peyyāla [246,680]; 39,585 heading entries [38,782]; 66,470 base_gap entries [none]. Headline scope: 508,629 entries [506,359], 396,209 variants [395,089], 112,420 peyyāla. No headline book changes by more than 2% in entries (largest Cariyāpiṭaka +1.6%, Khuddakapāṭha +1.1%; DN +0.6%, MN +0.4%, SN +0.7%, AN +0.3%, Vinaya books −0.1% to +0.3%, Kathāvatthu +0.8%, Dhātukathā +0.5%). Most of the growth is the staggered-merge guard splitting old over-merged multi-word entries into word-division, orthographic, and peyyāla entries; in SN 45 the nidāna marker (Se *Sāvatthi nidānaṃ*) splits entries where Ce's unit holds other text. Hand checks (`collation-v2-run/round9_check_*.txt`): page-break joins 19/20; particles, elision, and paradigm forms 16/20 (2 misses in the Yamaka); long boundary slips 18/20; base gaps 19/20 in the Paṭṭhāna and 10/10 elsewhere.

## 15. Changes in 2.9.4–2.9.5 (after the third code review)

Every change is a general rule with a test in `tests/test_collation_logic.py`; none keys on a text id or a cited word. 2.9.4 was run once in full and not released: it left 724 heading entries without a category and, through the new n/m junction rule, broke the nasal-assimilation test of `sandhi_equal` (*kathaṃ nu kho* / *kathannukho* split into omission + lexical); both are fixed in 2.9.5.

- **Per-witness status through the duplicate-reading merge (R3-1).** When readings with the same text merge, each witness keeps its status: witnesses whose own reading was classed peyyāla are listed in `expansion_wits` (counted as peyyāla), witnesses for which it was a boundary slip in `slip_wits` (not counted); the reading's category is that of its other witnesses, and a heading flag of any part is kept. `collation_stats.py` and the per-text stats count per witness (`collation_core.witness_category`), and a corpus test checks `readings_by_witness` and `tokens_by_witness` against a recount from `data/critical`. At 2.9.3 the merged peyyāla witnesses were counted as omissions or additions (M +1,378, Be +1,294, Ce +263, Se +947 omissions in the headline scope) and slip witnesses merged with counted ones were counted. 287 witness-readings now carry `slip_wits`. Headline omissions by witness (M, Be, Ce, Se): 2.8.1 11,360 / 10,731 / 14,658 / 12,451; 2.9.3 12,815 / 12,025 / 14,841 / 13,342; 2.9.5 11,403 / 10,698 / 14,558 / 12,333. Additions: 2.8.1 7,648 / 7,682 / 10,519 / 7,548; 2.9.3 7,882 / 7,840 / 10,652 / 7,731; 2.9.5 7,864 / 7,763 / 10,582 / 7,719.
- **Unit-end headings per reading (R3-3).** After M's last word (M has only its colophon or nothing from there on) the other witnesses' readings are judged one by one. A written-out abbreviation there (a peyyāla reading, or any reading of a witness that has one among the unit-end entries: Ce *paññāya abhisamayo …*, *karaṇīyaṃ sāvakānaṃ …* in SN 12, 43, 45) is counted as peyyāla instead of being hidden because another witness's title stands at the same place. Titles, colophon ordinals, the next unit's title (similar ≥ 0.8), homage formulas, empty readings, and every reading of an entry in which M's own words are uddāna verse or other paratext stay headings. A first version that also counted all other non-title text was rejected on the partial run: it turned MN uddāna verses and *Namo tassa …* into additions. Heading entries 39,585 → 37,494 (headline 30,001 → 27,922), almost all in SN (7,100 → 6,140) and AN (4,018 → 2,915); the entries move to peyyāla (SN +911, AN +1,091 headline). Hand check 15/20: the 5 misses are Ce note fragments and a Be homage now counted as peyyāla, never as variants.
- **Short form plus particle (R3-2).** A form of up to four letters is split into stem + particle where the DPD deconstructor gives that split (*yepi* = *ye* + *api*, *meti* = *me* + *iti*, *teva*, *ahudeva* = *ahu* + *eva*, *ceva* = *ca* + *eva*), before the short-form morphology rule: *ye* / *yepi* is an addition with the feature `particle`. The niggahīta against its sandhi consonant *d* (*yad* / *yaṃ*, *tad* / *taṃ*) is orthographic with the feature `sandhi`; *yan* / *yaṃ* already was. §14's "particles never" applied only to particle words (*ca* / *ce*), not to attached particles. Over the shipped readings of up to three words (witness-readings): lexical → addition 292 (*ca* / *ceva*, *vā* / *vāti*), morphological → addition 171, lexical → omission 73, lexical → word division 67, morphological → orthographic 9. Hand check 18/20 (miss: *mam pi* / *mamampi*, which the DPD splits as *mama* + *api*).
- **Sandhi-aware one-to-many merge (R3-4).** `sandhi_equal`, used by the 1:k alignment merges and the classifier, also accepts at a token junction an elided final *n* (folded to *m*: *n' eva* / *neva*, *ten' upasaṃkami*) and *ṃ* + *y* → *ññ* (*taṃ yev' ettha* / *taññevettha*). Such places are one word-division unit instead of an omission plus a lexical reading. The review's count of adjacent omission + lexical pairs whose joined letters are similar (≥ 0.85) to the lexical reading falls from 618 to 585. **Limitation:** the rest are not sandhi-equal under these rules (*ciravāsissa mātā* / *ciravāsimātā*, *ti eva* / *tveva*, and about a third real omissions such as *saṃkhatā ca dhātu* / *saṅkhatādhātu*); a looser similarity merge was not adopted because it would also swallow real omissions. Hand check 19/20 (miss: *tvaṃ yeva tassa* / *tvaññevetassa*, where *etassa* is another pronoun form hidden by the vowel leniency at the junction).
- **Evident truncation (R3-5).** A shorter form ending in *m* or *n* (sandhi *idam*, *yam*) or written with an elision apostrophe (*idh'*, *tatth'*) is no longer an evident cut; it is classified as an ordinary reading unless an abbreviation marker is near (dn34 *Idh'* / *idhāvuso* stays peyyāla for that reason). Truncation readings outside the Yamaka and Paṭṭhāna: 1,769 → 1,645.
- **Page-break joins (R3-6).** The hyphen may stand apart from the first half (Dhammasaṅgaṇī *nīvaraṇasam - [page 252] payuttā*), but not be part of a dash (`--`). A capitalised second half is not joined when both halves are DPD words and the joined form is not (SN 36.8 *hoti- Kathaṃ*); *saha- Jāto* and *Nīvaraṇasampa- Yutte* are still joined. Distinct joins: 21 (one false join removed, one missed join added).
- **Ordinal colophons and abbreviated closes (R3-8)** are never boundary slips (*Navamaṃ*, *Dasamaṃ*, *Aṭṭhārasamaṃ*; *…pe… amatadvāraṃ āhacca tiṭṭhati itipī”ti*): the heading and peyyāla rules judge them.
- **Numbers at 2.9.5** (2.9.3 in brackets). All texts: 694,923 entries [692,907] = 444,883 variants [444,936] + 250,040 peyyāla [247,971]; 37,494 heading entries [39,585]; 66,474 base_gap entries in the counted texts [66,470] (Paṭṭhāna 64,601; the Cullaniddesa, shipped but not counted, has 423 more). Headline scope: 510,532 entries [508,629], 396,163 variants [396,209], 114,369 peyyāla [112,420]. No headline book changes by more than 2% in variants (largest Cullavagga +0.4%). Peyyāla entries change by more than 2% only in AN (+8.1%) and SN (+4.9%), and entries in AN (+1.5%) and SN (+1.1%): the unit-end expansions formerly hidden as headings (R3-3). Hand checks: `collation-v2-run/round10_check_{1,2,3,4}.txt`.


## 16. Changes in 2.9.6 (round 11, after the diagnosis of the fifth blind evaluation)

The diagnosis (`apparatus-eval-v5/diagnosis.md`) found two small regressions (round 10's unit-end unhiding, R3-3; round 9's word-division guard) and two long-standing noise sources (Kathāvatthu Ce labels; editors' notes typed into Ce). Each fix is a general rule with a test in `tests/test_collation_logic.py` (and a corpus test for the labels); none keys on a text id or a cited word.

- **Unit-end expansions must expand text of the unit (fixes R3-3).** A witness's text after M's last word (§15) is counted as peyyāla only when it is not paratext and at least 60% of its words (ortho keys; ordinals and markers left out; judged over all of that witness's unit-end text, so an expansion split over several entries is counted or hidden as a whole) occur earlier in the same unit in the base or another witness. Paratext stays a heading: uddāna forms (*Tassuddānaṃ*, *Tatruddānaṃ*, *Uddāne*), vagga and peyyāla titles, *samatto*/*niṭṭhitaṃ*, the homage and book titles (*sammāsambuddhassa*, *-piṭake*, *-nikāyo*), BJT note words, colophon ordinals, and a lone next-unit nidāna (*Sāvatthi*, *Sāvatthinidānaṃ*, *Rājagahe nidānaṃ*) or a lone marker. Of the 1,984 SN/AN entries unhidden in 2.9.5, 1,680 are headings again (AN 1,044, SN 636) and 304 are still counted; of the 650 fragmented-expansion runs that were new or changed since 2.9.3, 568 are gone (runs AN 3,804 → 3,425, SN 4,414 → 4,292; 2.9.3 had 3,417 and 4,238). More are re-hidden than the diagnosis estimated (about 850) because SN witnesses also write out text that the base abbreviates throughout the unit, and the unit then holds too few of its words; those return to their 2.9.3 state (heading entries, kept in the apparatus, not counted). Hand check (`collation-v2-run/round11_check_1.txt`): re-hidden 15/20 right (5 such expansions), still counted 12/20 (8 are the next sutta's text inside a witness's unit, which shares the unit's vocabulary).
- **Kathāvatthu Ce labels.** The label and speaker patterns are case-insensitive; chained labels may be separated by a stop, colon, comma, apostrophe, or a space (*Sa anu:*, *Anu, pā:*, *Pa.Paṭi'*, *Anu: pā:*, *anu. Ā:*); a chain ending in a colon, or of two or more labels, is removed anywhere in a line; labels that are never words alone (*paṭi*, *pā*, *ṭha*, *pu*, …) are removed; citation tails (*- pu.*, *a.Ni.*, a numbered heading's *- pa. A.*) go. Still only in the Kathāvatthu. Ce label tokens 255 → 16 (12 of them the text abbreviation *pa*); Kv pool entries carrying a Ce label 235 → 10. Bare *pa* labels had been read as abbreviation markers, so Kv peyyāla entries fall 3.4%. Hand check 19/20 (`round11_check_2.txt`).
- **Editors' notes (heading_by `editorial_note`).** A reading that carries BJT/VRI note vocabulary (*-pāṭho*, *potthake*/*potthakesu* with an edition qualifier, *suttanāmaṃ*, *Uddāne … padañca*) or, in a reading of at most six words, an edition siglum (*machasaṃ*, *sīmu*, *sachasaṃ*) is flagged `heading` and not counted; an entry left with no counted reading is a heading entry. M has none of these words, the DPD has no entry for the sigla, and its examples for *pāṭha* 'variant reading' and *potthaka* 'book' are bracketed CST notes; *potthaka* 'bark cloth' (*potthako*, *varapotthake*) is not matched. Counted note readings 190 → 0 (stats `editorial_note_readings`: 146 in the counted texts; 127 entries became headings). **Limitation:** a long Ce reading in which a note sits inside written-out text is hidden whole. Hand check 18/20 (`round11_check_3.txt`).
- **Word-division guard per witness (fixes the round 9 guard, SN 22.15).** `merge_staggered` may cross a division-only unit when the merge makes another witness, one that differs from the base in the window, ortho- or sandhi-equal to the base over the window, and every dividing witness keeps a reading sandhi-equal to the base; a window that crossed a division-only unit without passing stays guarded when it reaches an abbreviation marker (`DIVISION_GUARD_PER_WITNESS`, on). On 468 sampled DN–AN units (`collation-v2-run/round11_guard_sample.txt`) it frees 21 split word divisions (the quotative *ahosīti Evam āvuso ti*, *Disvā v' ahan*, SN 22.15 *aniccam yad aniccaṃ*) and swallows none; the Kathāvatthu *avipākan ti* entries stay separate. Hand check 18/20 (`round11_check_4.txt`; the misses are one AN 5.57 place where Be's added clause is merged into a lexical entry).
- **Numbers at 2.9.6** (2.9.5 in brackets). All texts: 692,465 entries [694,923] = 444,378 variants [444,883] + 248,087 peyyāla [250,040]; 39,381 heading entries [37,494]. Headline scope: 508,190 entries [510,532], 395,683 variants [396,163], 112,507 peyyāla [114,369], 29,793 headings [27,922]. Headline omissions by witness (M, Be, Ce, Se): 11,396 / 10,692 / 14,517 / 12,324 [11,403 / 10,698 / 14,558 / 12,333]; additions 7,850 / 7,745 / 10,383 / 7,706 [7,864 / 7,763 / 10,582 / 7,719]. No headline book changes by more than 2% in entries or variants (largest AN −1.6% and Kathāvatthu −1.1% in entries, Kathāvatthu −0.6% in variants). Peyyāla entries change by more than 2% in AN (−7.2%) and SN (−3.3%), the unit-end text unhidden in 2.9.5 going back to headings, and in the Kathāvatthu (−3.4%), the bare *pa* labels. `collation-v2-run/round11_perbook_headline.txt`.
