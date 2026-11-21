# Lemmatizer v2: what changed, and how much

Branch `lemmatizer-v2`, DPD v0.4.20261026. Written 2026-11-19 for the LRE
revision (revised the same day to apply Dan's decisions); v2 is to be frozen by 29 Nov 2026, before the blind evaluation
sample is drawn. Nothing here looks at a random sample of the corpus: the
blast radius covers every surface type, and the only gold data used is the
UD treebank (DN 14), which is therefore **development data** for v2.

## The four rules

v1 took DPD's first-listed headword for a form. v2 builds every reading DPD
gives the form and chooses among them. The code is in
`src/lemmatize_canon.py` (search for "Lemmatizer v2"); each rule can be
switched off (`Lemmatizer(rules=...)`), and `Lemmatizer(rules=frozenset())` or
`lemmatize_canon.py --v1` reproduces v1 exactly (checked: all 153,715 types
give the committed v1 lemma and pos).

1. **Form headwords** (`forms`). DPD has 1,197 headwords that are inflected
   forms of another lemma (stem starting `!`, grammar such as "masc, voc pl of
   bhikkhu"). The lemma named is read from the grammar: the first "of X" (1,166
   entries; "of na X" names the negated a-/an- compound), else "from X" (9
   in-comps forms such as ayo from ayas), else the stem plus inflection
   pattern (22 entries such as "card, x pl" for dve -> dvi). When the grammar
   names something that is not a headword (imperatives cite the 3sg "gacchatu",
   one aorist cites the root √dis), the stem plus pattern spelling is tried next.
   Among headwords spelled like the target, v2 prefers lemmas over other
   form headwords, then the form's own part of speech (a verb form goes to the
   present verb), and follows chains up to three steps. **1,181 of 1,197
   resolve**; the 16 that do not name a lemma DPD lacks (mostly compounds such
   as bahujanahitāya, nevattahitāya, and yassatthāya, plus nākaramha and
   nānujaññā) and keep their own headword.
2. **Free-standing words** (`free`). 1,540 DPD headwords cannot be a word on
   their own: grammar "in comps" (pañña adj, sañña adj, ti 2) or part of speech
   letter, prefix, suffix, root, conjugational sign, or verbal ending (va 4.1,
   pa 4.1, ma 3.1). For a free-standing token they are demoted: used only if
   nothing else is left. They are not demoted for sandhi or compound
   components, where a comps-only reading is right.
3. **Corpus priors** (`priors`). The remaining readings compete on a prior
   estimated over the whole canon by EM (`estimate_lemma_priors`). Every
   free-standing type contributes its token count to the set of lemmas it can
   be; each round, every set shares its tokens among its lemmas in proportion
   to their current mass times a weight; unambiguous types anchor their lemma.
   The likelihood is concave, so the optimum does not depend on the starting
   point. Details that matter:
   - Priors are keyed by **lemma**, not lemma and pos. DPD lists many words
     under two parts of speech with identical forms (dhamma masc and adj, citta
     nt and adj); keyed by pos, their mass split and unrelated lemmas won
     (kappe -> kappeti, dhamma -> adj). Verbs are kept apart (`atthi|v`), so a
     noun spelled like a verb does not borrow its mass.
   - A reading whose DPD headword is spelled exactly like the form gets weight
     3 (the pālifinder design's citation prior): sayaṃ ind, ve, icchā, taṇhā,
     alaṃ. Tense and mood headwords (bhavissati fut, āmantesi aor) and plural
     headwords (khandhā "masc pl of khanda") get no such weight.
   - A present-verb reading spelled exactly like the form stands (bhavati is
     the verb, not the locative of bhavant), in the spirit of the audited Bug B
     rule.
   - **Margin**: the prior moves a form away from DPD's first remaining reading
     only if the winner's weighted mass is at least twice that reading's
     (`PRIOR_MARGIN = 2`). DPD lists the usual reading first, so its order is
     evidence too; the near ties are where global counts mislead (kappe: kappa
     612 vs kappeti 677; apāyaṃ: apāya vs aorist apāyi; rasa vs rasas). The
     margin keeps 329 types (12,135 tokens) at DPD's order that bare argmax
     would have moved.
   - Ties, and lemmas never seen, go to DPD order. Within the chosen lemma,
     DPD's first reading gives pos and root.
   - The table is `data/lemmatizer/lemma_priors_v2.json`: 48,463 lemmas,
     estimated from 2,514,596 free-standing tokens of which 480,638 are
     ambiguous (5,452 ambiguous candidate sets), converged in 6,159 rounds
     (stop when no mass moves by 0.001 tokens), sha256
     `cb33598bae28a4c6835270ff9dfc96c6c9e995249965e6b3bc8674926fe5f96f` over the
     canonical JSON of the priors. The lemmatizer verifies the checksum on load.
     `lemmatize_canon.py --estimate-priors` rebuilds it; the run is
     deterministic (types and sets are visited in sorted order; masses are
     rounded to 0.001).
   - DPD's `ebt_count` is not used: it counts a spelling, not a lemma.
4. **Overrides** (`overrides`), each with its reason in the code, for forms
   counts cannot settle. Items marked (Dan) are Dan Zigmond's decisions of
   19 Nov 2026 on the questions this report first raised.
   - ti, tī -> iti, **everywhere** (Dan): free-standing ti is the quotative
     clitic cut off by the tokenizer at a closing quotation mark
     (dhammo’ti); DPD's readings are the numeral stem, ti 2 "in comps,
     abbrev of iti", and a verbal ending. The deconstructor already gives iti
     for host + ti splits, and the particle-split path (`SANDHI_PARTICLES`)
     now records iti as well, so the clitic has a single lemma.
   - pe -> peyyāla (Dan): the editorial abbreviation for elided repetition;
     none of DPD's readings of the spelling is right. These tokens also carry
     `"editorial": "peyyala"` (`EDITORIAL_MARKERS`), and the frequency and
     stats code leaves them out by default: `pali.vocab.Vocabulary` (and so
     `Canon.get_vocabulary`, the document-term matrices, and the R-package
     exports built from tokens) unless `include_editorial=True`, and the
     lemmatizer's `top_lemmas` statistics.
   - sato -> sata "mindful" (pp of sarati) (Dan): DPD lists sato first as the
     pronoun sa, and Rule 3 by mass picks santa ("of one who is"); the usual
     sense is sata (sato sampajāno). santa and sa stay in
     `lemma_alternatives`.
   - chandas -> chanda, **every reading** (Dan, `LEMMA_MERGES`): DPD lists
     chandas 2.1 (mano group, "desire") beside chanda 1, so chando and
     chandaṃ had gone to chandas; the word now has one lemma, in free tokens,
     components, and the prior table. (The rare chandas 1.1 "metre" is merged
     too.)
   - ve -> ve: the emphatic particle has only its own count as evidence and
     ties with vāti within the margin.
   - sati, satiṃ, satiyā -> sati (fem): every form of sati "mindfulness" is
     also a form of santa, the participle of atthi, so counts cannot separate
     them and EM gives all to santa. Both uses are frequent (sati upaṭṭhitā vs
     imasmiṃ sati); only context can decide, so v2 keeps DPD's first reading,
     as v1 did. santa stays in `lemma_alternatives`.

   For sato and the sati family (`CONTEXT_DEPENDENT_OVERRIDES`) the other
   readings are kept as alternatives; for ti, pe, and ve they are not real
   alternatives and are dropped.

The existing audited behaviour is unchanged: the quotative and homograph
logic (`_select_deconstruction`, Bug A, the -nti rule) runs before any of
this, and Bug B (present-verb citation forms) takes precedence over Rule 3.
The full quotative test file passes unchanged.

**Ambiguity is now recorded.** A free-standing token whose readings (after
Rules 1 and 2) include more than one lemma gets `lemma_alternatives`, the
other candidate lemmas. 483,439 tokens (17.0%; 7,595 types) carry it. The
field is optional: `pali.models.Token`, `Segment.from_dict`, the exports, and
the R-package export all handle its absence or presence (the R export works
from lemmas only and ignores it).

## Results

### Coverage

Unchanged: 151,913 of 153,715 types (98.83%) and 2,844,747 of 2,847,446
tokens (99.905%) are resolved, before and after. v2 changes which lemma a
form gets, never whether it gets one.

### Treebank (DN 14, development data)

`~/pali-papers/ud-pali/compare_lemmas_v2.py` (a copy of `compare_lemmas.py`
that takes the corpus checkout), 1,258 single words compared:

| Outcome | v1 | v2 |
|---|---:|---:|
| Same lemma | 720 (57.2%) | 950 (75.5%) |
| Corpus took another DPD reading (`dpd_choice`) | 215 (17.1%) | 17 (1.4%) |
| No DPD reading matches the treebank (convention) | 322 (25.6%) | 290 (23.1%) |
| No corpus lemma | 1 | 1 |

Because DN 14 shaped v2 (bhikkhave, bhagavato, arahaṃ, vā, paññā, taṇhā, and
ti come from its error list), these figures are optimistic; the blind sample
is the honest test. Of the 17 remaining `dpd_choice` tokens, 7 are adverbs DPD
lists beside a noun or adjective (pubbe, paṭhamaṃ, ciraṃ, accayena, lahukaṃ,
appaṃ, pakatiyā) where v2 and the treebank chose differently, 3 are the
feminine proper name bandhumatī (v2: bandhumant), 2 are bho (v2: bhavant), and
5 are single cases. The 20 sati -> atthi tokens (the
locative absolute "imasmiṃ sati") are context-dependent and stay as errors.

### Blast radius

2,828 types and 328,831 tokens (11.55% of tokens) change top-level lemma from
v1 to v2; 57,351 more tokens change only in the lemmas of their sandhi or
compound components (Rules 1 and 3 also apply to components, without Rule 2).
By rule (tables below; each change is attributed to the first rule that made
it):

| Rule | Types | Tokens (lemma) |
|---|---:|---:|
| 1 forms | 201 | 50,049 |
| 2 free | 411 | 109,138 |
| 3 priors | 2,272 | 124,127 |
| overrides | 24 | 96,714 |

The override row is dominated by ti -> iti (50,520) and pe -> peyyāla
(41,575; Rule 2 had moved pe from pa to pāti, and the override fixes that).
It also holds sato -> sata (854), the sati family (1,889), and every chandas
form -> chanda (970, chando and chandaṃ above all). Its other rows are
knock-on effects through the priors: once pe, sati, and sato anchor their
own lemmas, pāti and santa lose mass, so pare returns to para, petaṃ to
peta, and satānaṃ (28) moves from santa to sata (genitive plural; it may be
santa "of the good" or sata "hundred" in context). 41,575 tokens (all of pe)
carry the editorial flag.

By decision, over all corpus tokens: 1,936,855 are decided by DPD order with
only one lemma left (or no priors), 360,433 by Rule 3 agreeing with DPD's
order, 120,205 by Rule 3 moving away from it, 95,265 by an override, and 1,838
by Bug B.

## Spot checks and reasoning

I read the top 50 of every table below (and about 150 more Rule 3 changes).

- **Rule 1** is almost all clear gains: bhikkhave/bhikkhavo -> bhikkhu,
  bhagavato/bhagavatā/bhagavati -> bhagavant, rañño/raññā -> rāja, tayo -> ti,
  amhākaṃ/amhe -> ahaṃ, tava -> tvaṃ, kareyya -> karoti, gaccha -> gacchati,
  idaṃ/asmiṃ -> ima (which v1 already used for imaṃ, imassa, and the rest).
  One inconsistency comes from DPD itself: ahu "aor of hoti" goes to hoti,
  while ahesuṃ "aor 3rd pl of ahosi" goes to the aorist headword ahosi.
- **Rule 2** removes absurd readings: vā as the letter va (33,918 tokens), ce
  as the letter ca, dānaṃ as the letter da, mā and mānaṃ as the verbal ending
  ma, ahaṃ as the noun aha, paññā/saññā/vācā/cetanā/abhiññā as in-comps
  adjectives, gato as ga, brūhi as the root brū.
- **Rule 3** mostly fixes wrong homonyms: bhikkhū and bhikkhuṃ (v1: the aorist
  bhikkhi, 7,453 tokens), ayaṃ -> ima (v1: aya, "income"), āyasmā -> āyasmant
  (v1: āya), nikāya, arahant for arahaṃ/arahā/arahato, taṇhā, saddhā,
  vijjā, sikkhā, paṭipadā, satthā -> satthar, and many adverbs DPD lists as
  their own indeclinables (yathābhūtaṃ, ajjhattaṃ, bahiddhā, tathā, sammā,
  santike, sayaṃ, alaṃ, pacchā).

### Decisions (Dan Zigmond, 19 Nov 2026)

The first version of this report flagged the changes below. Dan decided:

1. **ti -> iti everywhere**, including sandhi-split particles. Applied.
2. **pe -> peyyāla**, flagged editorial and left out of frequency counts and
   exports by default. Applied.
3. **sato -> sata** by override, santa kept as an alternative. Applied.
4. **chandas -> chanda** for every reading. Applied.
5. **Accepted as DPD convention:** bhante -> bhavant (DPD: "voc sg & pl of
   bhavant"; v1's bhanta "wandering" was wrong), assa -> ima, ito -> ima,
   and tumha -> tvaṃ (tvaṃ, tumhe, vo, tuvaṃ, tumhākaṃ, tuyhaṃ).
6. **No change; for the error analysis:** ordinals vs their adverbs
   (paṭhamaṃ, tatiyaṃ, catutthaṃ now the indeclinables; dutiyaṃ kept as the
   ordinal by the margin), sati as the locative absolute (held at sati by
   override), no (stays ahaṃ although in the Abhidhamma it is mostly the
   negative), and va (eva vs iva).

## Out of scope (for the paper's error analysis)

Context-dependent choices that type-level lemmatization cannot make: sati as
the locative absolute of atthi ("imasmiṃ sati"), no as negative vs pronoun,
sato as sata (chosen) vs santa, ordinals vs their adverbs, va as eva vs iva,
and vocative vs other uses. The `lemma_alternatives` field marks these tokens, so
the evaluation can report accuracy separately for ambiguous and unambiguous
tokens.

## Reproducing

```
PYTHONPATH=src python3 src/lemmatize_canon.py --estimate-priors   # priors + full corpus
PYTHONPATH=src python3 src/lemmatizer_v2_report.py               # tables below
PYTHONPATH=src python3 -m pytest tests/test_lemmatizer_v2.py
```

`lemmatizer_v2_report.py` caches each stage under `work/lemmatizer_v2/` and
resumes after an interruption.

## v2.2 review fixes (review2-lemmatizer.md, R2-1 to R2-10)

A change review of v2.2 (`~/pali-papers/lre/code-review-2026-11/review2-lemmatizer.md`) found nothing critical or high and ten medium or low issues. All are fixed here as general rules with tests (`TestReview2` in `tests/test_lemmatizer_v2.py`), on the same `context`, `splits2`, and `v22_overrides` rules, so `--v21` and `--v2` are unaffected.
- The evidence is the review, DPD, and concordances of the forms concerned.
- The held-out gold set was not opened, and DPD's example and source fields were not used.
- Precision and recall samples are `docs/lemmatizer_v22r_*.tsv` (drawn by `scripts/review2_samples.py`) and summarised below. Every sample was judged by me in context.

- **R2-1: negations hidden in an elided vowel** (about 200 tokens; avijjāhetuko, saṅkhārakkhandhapariyāpanno, saṅkhārahetukaṃ, cittahetukaṃ, vedanāhetukā, taṇhāhetukaṃ, napariyāpannaṃ, upetarūpaṃ, nāmahetuk-).
  - *Rule (`_hides_negation`):* a candidate split that reads a part of DPD's first split as its a-/an- negation is never chosen when the first split is the plain concatenation of its parts AND either the part before ends in short a (saṅkhāra|hetuka: an elided a- would leave ā) or that part is spelled as its own lemma and the candidate only re-spells it (avijjā|hetuka vs avijja + ahetuka). Parts are compared with the stem-final vowel folded (ā/a, o/a, ī/i, ṃ).
  - *Not blocked:* where the boundary vowel is an inflected form's long ā that really is the elided a-, the negated reading stays available (vipākābyākataṃ = vipāka + abyākata, kusalābyākate).
  - The coordinator's simpler formulation ("never introduce a negation when a split without one reconstructs") would have broken those two, so the narrower rule is used.
  - This also restores saṅkhāra (not saṅkhā).
  - *Residuals, wrong before and after:* kiriyābyākata and kusalākusalābyākata get byākata where abyākata is meant, because DPD lists the plain split first and the prior margin does not move it.
- **R2-2: atthī before the quotative.**
  - *Rule (`_before_quotative`, context pass):* a free word ending in ī or ū directly before ti/iti is lemmatized as its short form, as the verb if the short form is a finite verb, else by the short form's own type-level choice. The lengthening is sandhi before the quotative (atthī ti = atthi + iti).
  - It applies only when the short form gives a different lemma. **2,847 tokens**, far more than the 108 atthī: most are present-tense verbs that v2.x had given the participle lemma (vijjatī ti → vijjanta, now vijjati; viharatī, pabhāsatī, upapajjatī, gacchantī, hontī), plus atthī → atthi and dehī → deti.
  - Precision on 40 random affected tokens (seed 1103): **39/40**. The miss is assū ti (optative 3rd pl of atthi), now assosi, which was also wrong before (assu).
  - The atthī change in the frozen v2.2 came from the re-estimated priors and no rule: the assaṃ override anchored atthi as a verb and moved the noun mass. It was the one change no rule accounted for; with this rule every change below is attributed to a fix ("other" is 0).
- **R2-3: sati recall.** The locative absolute is about 60–65% of sati, not 35% (corrected above).
  - *Extended rule (`_sati_is_loc_abs`):* (a) the nearest word before sati, skipping enclitics and words of address (all DPD analyses vocative, or ADDRESS_WORDS: āvuso, bhante, bho, …), is a locative other than samaye; or (b) the nearest word after it, skipping enclitics and vā, is a locative.
  - Examples: rūpe kho bhikkhave sati, roge hi bho gotama sati, sati vā upādisese, sati sati āyatane, sati antarāye, sati paccaye.
  - **805 tokens** (was 602).
  - Precision of the new firings: **40/40** on 40 of the 204 (seed 1101).
  - Recall: 1 of 20 random untouched sati (seed 1102) is a locative absolute ("parihāyi sati uttariṃ karaṇīye", locative two words after). That suggests about 40 of the 783 remaining sati tokens are still missed.
  - A clause-wide search for any earlier locative was not adopted: sati "mindfulness" often follows a locative of place or object in the same clause ("tasmiṃ tasmiṃ vatthusmiṃ sati sūpaṭṭhitā").
- **R2-4: te.**
  - Another te nearby no longer counts as a plural marker. Formulas such as "idaṃ te khāditabbaṃ idaṃ te na khāditabbaṃ" now get the same lemma throughout.
  - *Plural cases:* te at the start of a segment is now the plural pronoun, because the 2nd-person te is an enclitic and does not open a clause ("te na sakkoma saññāpetuṃ", snp3.9, mn98). A 3rd plural verb spelled -un (gaccheyyun ti) is recognised.
  - *Tried and rejected:* letting a 1st plural verb block the rule, as suggested. It would have reverted 19 right tvaṃ tokens ("nivesanaṃ te deva māpessāma", "we will build for you"; "sace te agaru vaseyyāma") to fix 2.
  - **967 tokens.** Precision **39/40** (seed 1105; the miss, "apāhaṃ te na jānāmi", is unclear).
  - Recall: 5 of 20 untouched te (seed 1106) are still "you" (tasmātiha te gahapati, yattha te vusitaṃ pure), about 25%, so about 3,100 tokens. These keep tvaṃ as an alternative.
- **R2-5:** `_stats.json` `top_lemmas` now counts the lemmas as written to the corpus, after the context rules.
- **R2-6:** a new `--priors PATH` option. The help text now says exactly what `--v2` and `--v21` reproduce: the corpus of that version, given that version's prior table from git, except the custom-lemma corrections (gandhāsā etc., nosi), which apply to every rule set.
- **R2-7:** the split regressions it lists are the R2-1 cases and are fixed. aggīva (13 tokens, aggi + eva) remains, as documented in the v2.2 section.
- **R2-8: assaṃ.**
  - The override's pos is now opt, as in DPD (root √as 1 kept); this changes the pos of the 154 free assaṃ tokens and the 57 component ones, which the lemma-level table below does not count.
  - Inside a split, assaṃ is atthi only when the other parts are ahaṃ or particles (cassaṃ, panassaṃ, vatassāhaṃ, ahampāssaṃ, assan ti); the neutral particles api/eva alone do not decide.
  - assampi "the horse too", assamāruyha, soḷasaṃsaṃ, pīṇaṃsaṃ, and the futures in -issaṃ now get the ordinary choice. This is still ima, wrong but no longer the copula.
  - 97 component tokens: 57 atthi (all right), 40 other.
- **R2-9: KEEP_SPLIT.**
  - The chāpi comment is corrected: DPD has no meaning_1, but meaning_2 "young of an animal; chick".
  - *vāti:* the verb in verse opens the line ("vāti gandho disā sabbā", dhp56 "vāti devesu uttamo"), while the quotative vā + iti closes a list item. A segment-initial vāti followed by more text is therefore the verb "blows". All 8 such tokens are the verb; the other 206 stay vā + iti.
  - From the earlier concordance of all 214, one mid-segment verb remains split: thag12.1 "yena vāti disodisaṃ".
- **R2-10:** a split of three or more parts now "reconstructs" only if every part has a DPD reading and the parts' inner letters appear in order in the word. midhekacce is no longer m + idha + ekacca with a lemma-less "m".

**Results**
- **Change counts:** see the generated table below (3,594 tokens, 0.13%, all attributed to a fix).
- **Prior table:** re-estimated, and unchanged: sha256 `d6195282037575221fcb7929d71e2ced51f8ac49e0bd671583ab1a9a075c4141`. The fixes act on splits, components, and context, not on the free-standing candidate sets.
- **Coverage:** unchanged.
- **DN 14 (development data):** 951/1,258 (75.6%), 17 other-DPD-reading, and 290 convention, identical to the frozen v2.2 token for token. No DN 14 compared word is touched by the fixes: its sati tokens were already caught, and its te and quotative tokens are unaffected.
- **Fresh random sample:** 60 tokens, seed 20261126, `docs/lemmatizer_v22r_sample60_seed20261126.tsv`. **59/60 in both the frozen v2.2 and the fixed version**; no sampled token differs. The miss is #22 itthattāyā ti (ittha + tāyi instead of itthatta), wrong in both.

## v2.3 fixes (review2-codex.md, R2-CX-3 and R2-CX-4)

A second Codex review of v2.2 (`~/pali-papers/lre/code-review-2026-11/review2-codex.md`) found two lemmatizer regressions. Both are fixed as general rules on the existing `splits2` and `context` rules (so `--v21` and `--v2` are unaffected), with tests (`TestCodexReview2` in `tests/test_lemmatizer_v2.py`). No rule is keyed to a text, sutta, or token. The held-out gold set was not opened, and DPD's example and source fields were not used (the new code reads DPD's `neg`, `construction`, and `meaning_1`).

- **R2-CX-3: a lexical a-word mistaken for a negation.** `_hides_negation` (R2-1) treated any initial a/an difference as a negation, so for atthattā it rejected atthi + attā ("is there a self?") because attā looks like a + ttā next to DPD's first split attha + ttā.
  - *Rule:* a candidate whose a-/an- part differs from the plain split only by that prefix is blocked as a hidden negation only with evidence of negation (`_is_negation_of`): DPD marks the a-form's headword as negative (its `neg` field, or a construction starting with the prefix na: "na > a + hetu + ka"), or the plain part is a DPD headword and the a-form is spelled a(n) + its lemma with a negating (or empty) meaning (apariyāpanna has no neg mark or meaning in DPD). attā (atta 1.1 "self") has neither.
  - *Kept without negation evidence:* (a) a candidate that only re-spells the word before and moves the boundary a into the next part (muttattā is mutta + ttā, the abstract suffix, not mutto + attā), and (b) R2-1's lemma-spelled case (avijjā + hetuko).
  - *Added (d):* without negation evidence, a candidate that also gives the word before a different lemma is blocked, since it re-analyses both words on prior mass alone. Without (d), the first run changed 14 tokens: the 5 atthattā right, but buddhipaṭilābhattā (paṭilābhī + attā) and vādasatassu (sati + assu) worse, and yānassu (6, ya + assosi) and paññapanena (paññā + ima) different but still wrong. With (d), atthattā (which keeps DPD's lemma atthi for the word before) is the only type affected.
  - **5 tokens change** (all atthattā, SN 44.10), all 5 judged right: atthi + attā, components atthi/pr and atta/masc.
- **R2-CX-4: quote normalisation bypassed the context rules.** `_before_quotative` (R2-2) took the short form's type-level lemma, so "passaddhiyā satī ti" got the noun sati, while "passaddhiyā sati" is the locative absolute santa.
  - *Rule:* the short form goes through the same token-level rules (`_context_token`: sati, te, vāti) in its place in the segment, then the result is compared with the long form's lemma; the recorded surface stays the long form.
  - **1 token changes** (ne15:25.1 satī: sati → santa), judged right.
  - *assū ti (10 tokens, AN 5.48, AN 5.50, Mnd 16, Vinaya ss10):* unchanged, still assosi. No context rule covers assu, so the context pass has nothing to apply. Bare assu is the same type-level assosi throughout the corpus (about 200 tokens), almost always the optative copula ("ye assu darathā") or the noun "tear" ("medo assu vasā"). That is a type-level choice for a later fix, not a quote-rule effect.

**Results**
- **Change counts** vs f2b5b33a4 (all 2,847,446 tokens, `scripts/codex2_samples.py`, list in `docs/lemmatizer_v23_all_changes.tsv`): split 5, quote 1, other 0. Every change was hand-checked: 6/6 right.
- **Prior table:** re-estimated, unchanged: sha256 `d6195282037575221fcb7929d71e2ced51f8ac49e0bd671583ab1a9a075c4141`.
- **Coverage:** unchanged.
- **DN 14 (development data):** 951/1,258 (75.6%), 17 other-DPD-reading, 290 convention, identical to v2.2 token for token (`~/pali-papers/ud-pali/summary_v23.txt`).
- **Fresh random sample:** 60 tokens, seed 20261127, `docs/lemmatizer_v23_sample60_seed20261127.tsv`. **57/60 in both v2.2 and v2.3**; no sampled token differs. Misses: #12 assu → assosi (the optative copula, see above), #20 nānaṃ → na (nāna "different"), and #57 nanahetu → nanu + ahetu (na + na + hetu).

<!-- BEGIN V2.2 REVIEW GENERATED by src/lemmatizer_v22_report.py; do not edit by hand -->

### frozen v2.2 -> v2.2 with review fixes change counts (token by token)

All 2,847,446 tokens at commit 2eb82571c compared with the working tree.

| Fix | Tokens changed |
|---|---:|
| sati (R2-3) | 205 |
| te (R2-4) | 95 |
| before quotative (R2-2) | 2,847 |
| vāti (R2-9) | 8 |
| assaṃ (R2-8) | 37 |
| splits (R2-1, R2-10) | 402 |
| other | 0 |
| **all** | **3,594** (0.13%) |

#### sati (R2-3): top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| sati | 204 | sati | santa |
| sati | 1 | santa | sati |

#### te (R2-4): top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| te | 56 | ta | tvaṃ |
| te | 39 | tvaṃ | ta |

#### before quotative (R2-2): top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| vijjatī | 156 | vijjanta | vijjati |
| viharatī | 154 | viharanta | viharati |
| pabhāsatī | 133 | pabhāsanta | pabhāsati |
| atthī | 108 | atthī | atthi |
| upapajjatī | 107 | upapajjanta | upapajjati |
| viharantī | 82 | viharanta | viharati |
| gacchatī | 67 | gacchanta | gacchati |
| passatī | 64 | passanta | passati |
| hontī | 59 | honta | hoti |
| tiṭṭhatī | 58 | tiṭṭhanta | tiṭṭhati |
| dehī | 48 | dehī | deti |
| pavedentī | 47 | pavedenta | pavedeti |
| uppajjatī | 39 | uppajjanta | uppajjati |
| karontī | 39 | karonta | karoti |
| āgacchatī | 38 | āgacchanta | āgacchati |
| upapajjantī | 37 | upapajjanta | upapajjati |
| gacchantī | 36 | gacchanta | gacchati |
| āpajjatī | 33 | āpajjanta | āpajjati |
| bhaṇatī | 31 | bhaṇanta | bhaṇati |
| pasavatī | 29 | pasavanta | pasavati |
| maññatī | 29 | maññatī | maññati |
| bhavissantī | 28 | bhavissantī | bhavati |
| vandatī | 28 | vandanta | vandati |
| paṭivijjhatī | 26 | paṭivijjhanta | paṭivijjhati |
| paṭisaṃvedentī | 25 | paṭisaṃvedenta | paṭisaṃvedeti |

#### vāti (R2-9): top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| vāti | 8 | vā+iti | vāti |

#### assaṃ (R2-8): top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| pamādassaṃ | 8 | pamāda+atthi | pamāda+ima |
| assampi | 6 | atthi+api | ima+api |
| punarāvajissaṃ | 6 | puna+rāva+jī+atthi | puna+rāva+jī+ima |
| soḷasaṃsaṃ | 5 | soḷasa+atthi | soḷasa+ima |
| assamāruyha | 2 | atthi+āruyha | ima+āruyha |
| pīṇaṃsaṃ | 2 | pīṇa+atthi | pīṇa+ima |
| vatassaṃ | 2 | vata+atthi | vata+ima |
| assamaddasa | 1 | atthi+addasa | ima+addasa |
| pakittissaṃ | 1 | api+akitti+atthi | api+akitti+ima |
| assamimaṃ | 1 | ima+ima | ima+ima |
| assaṃva | 1 | atthi+eva | ima+eva |
| tatthassaṃ | 1 | tattha+atthi | tattha+ima |
| udakamāhissaṃ | 1 | udaka+atthi+atthi | udaka+atthi+ima |

#### splits (R2-1, R2-10): top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| saṅkhārakkhandhapariyāpannā | 22 | saṅkhārakkhandha+apariyāpanna | saṅkhārakkhandha+pariyāpanna |
| bījatthañca | 21 | bījī+attha+ca | bīja+attha+ca |
| saṅkhārakkhandhapariyāpanno | 20 | saṅkhārakkhandha+apariyāpanna | saṅkhārakkhandha+pariyāpanna |
| saṅkhārahetukaṃ | 17 | saṅkhā+ahetuka | saṅkhāra+hetuka |
| cittahetukaṃ | 16 | citta+ahetuka | citta+hetuka |
| avijjāhetuko | 16 | avijjā+ahetuka | avijjā+hetuka |
| evamevāhaṃ | 16 | evaṃ+evaṃ+ahaṃ | evaṃ+eva+ahaṃ |
| napariyāpannaṃ | 12 | nu+apariyāpanna | na+pariyāpanna |
| vedanāhetukā | 12 | vedanā+ahetuka | vedanā+hetuka |
| taṇhāhetukaṃ | 12 | taṇhā+ahetuka | taṇhā+hetuka |
| taṃpayogappaṭippassaddhattā | 11 | ta+payoga+appaṭippassaddha+ttā | ta+payoga+appaṭippassaddha+atta |
| cevāyaṃ | 9 | ca+evaṃ+ima | ca+eva+ima |
| nacittasaṃsaṭṭhasamuṭṭhānasahabhuṃ | 8 | nu+acitta+tta+saṃsaṭṭha+samuṭṭhāna | nu+acitta+saṃsaṭṭha+samuṭṭhāna+sahabhū |
| nacittasaṃsaṭṭhasamuṭṭhānānuparivattiṃ | 8 | nu+acitta+tta+saṃsaṭṭha+samuṭṭhāna+nu | nu+acitta+saṃsaṭṭha+samuṭṭhāna+nu+parivatti |
| upetarūpaṃ | 8 | upeti+arūpa | upeta+rūpa |
| pajānitattā | 8 | pajā+ānita+ttā | pajā+ānita+atta |
| bhavamevābhinandati | 7 | bhavant+evaṃ+abhinandati | bhavant+eva+abhinandati |
| saṅkhārakkhandhapariyāpannaṃ | 6 | saṅkhārakkhandha+apariyāpanna | saṅkhārakkhandha+pariyāpanna |
| tenevāhaṃ | 6 | ta+evaṃ+ahaṃ | ta+eva+ahaṃ |
| yānassu | 6 | ya+assosi | yāna+ssu |
| saccārammaṇaññeva | 5 | sati+ārammaṇa+eva | sacca+ārammaṇa+eva |
| napariyāpanno | 5 | nu+apariyāpanna | na+pariyāpanna |
| nāmahetukaṃ | 5 | nāma+ahetuka | nāma+hetuka |
| atthattā | 5 | atthi+atta | atthi+ttā |
| nāmahetuko | 4 | nāma+ahetuka | nāma+hetuka |

<!-- END V2.2 REVIEW GENERATED -->

## v2.1 -> v2.2 (ROUND9 residual errors)

Fixes for the residual errors listed in `~/pali-papers/lre/code-review-2026-11/ROUND9.md` (Lemmatizer items 1 to 6), as **v2.2** (`LEMMATIZER_VERSION = "2.2"`, default `V22_RULES`; `--v21` reproduces v2.1). Every rule is general and documented in `src/lemmatize_canon.py`.
- The evidence is the review, DPD (lookup analyses and headwords), DN 14 (dev set), and concordances of the forms concerned.
- The held-out gold set was not opened, and DPD's example and source fields were not used.

**Context rules (new: lemmatization is no longer purely type-level).** After type-level lemmatization, `Lemmatizer._apply_context_rules` looks at neighbouring tokens, using DPD's lookup `grammar` analyses.

1. **sati as the locative absolute** (item 1).
   - *Rule:* a free sati right after a word whose final part DPD analyses as a locative, skipping up to three enclitics (kho, nu, pana, hi, ca, pi, …), becomes santa (prp, the participle of atthi). This follows DPD's sati 2.1, "prp, masc loc sg of santa".
   - Examples: imasmiṃ sati, avijjāya sati, jātiyā kho sati.
   - *Exception:* after samaye, the temporal locative of the Abhidhamma formula "tasmiṃ samaye sati hoti".
   - The type-level lemma stays sati, and sati remains an alternative.
   - **602 tokens.** Precision on 50 random affected tokens (seed 20261125, `docs/lemmatizer_v22_precision_sati_seed20261125.tsv`): **48/50**.
   - The misses are two genuine "mindfulness" readings: "tasmiṃ vatthusmiṃ sati sūpaṭṭhitā hoti" and "tadanudhammatāya ca sati saṇḍahati".
   - An earlier version without the enclitic skip scored 49/50 on 546 tokens (seed 20261123) but missed DN 14's "jātiyā kho sati".
2. **te as "you"** (item 2).
   - *Rule:* a free te becomes tvaṃ (with ta as an alternative) only if one of these holds:
     - (a) the segment contains a singular vocative (every DPD analysis vocative, one singular), or
     - (b) one of the next two words is a 2nd sg finite verb.
   - *And* nothing marks te as the plural pronoun:
     - no word within one before or three after (vocatives aside) has a nom/acc plural analysis;
     - there is no 3rd plural verb in the segment, including inside sandhi tokens;
     - there is no relative ye/yā/yāni before it (the correlative "ye … te").
   - Everything else stays ta, with tvaṃ as an alternative.
   - **950 tokens** of 13,540. Precision on 50 random affected tokens (seed 20261124): **49/50**.
   - The miss is "te na ceva aññamaññaṃ saññāpetha", where te is the plural "they/those" with a 2nd plural verb.
   - Recall is deliberately limited: the review's sample suggests about 5,000 te tokens are 2nd person, so about 4,000 remain ta. They are marked with tvaṃ as an alternative.
   - **me** needs no rule: every DPD reading of me other than ahaṃ is a letter, a verbal ending, or mā, so me is always ahaṃ.

**Type-level fixes**

3. **assaṃ → atthi** (item 3, override).
   - assaṃ is DPD's assa 3.1, "opt of atthi" (lookup "opt 1st sg"): "I would be".
   - A concordance check found that reading in 19 of 20 random tokens; the other was assa "horse".
   - ima and assa stay as alternatives. Overrides also apply in components, so cassaṃ, ahampāssaṃ, and panassaṃ follow.
   - **250 tokens.** A few compounds where -assaṃ is not the verb (soḷasaṃsaṃ, punarāvajissaṃ) were wrong before and are still wrong.
4. **Worse split choices** (item 4). Two general causes in the v2.1 rule, both fixed (rule `splits2`):
   - (a) *Greedy comparison.* Each candidate was compared with the current best rather than with DPD's first split, so an early weak switch blocked a better later one. saccaṭṭhena went to sati + aṭṭha because that came before sacca + aṭṭha. Now every candidate is compared with DPD's first, and among qualifying candidates the one sharing most parts with it wins, then the higher mass, then DPD order. (Using DPD order as the second key was tried: it fixed aggīva, 13 tokens, but broke ahañcamhi, 39.)
   - (b) *Negation not rebuilt.* The sandhi rules did not rebuild na + X as anX, so DPD's correct first split of anajjavo (na + ajjava) "failed" and was replaced (anu + ajjava). This now counts as a reconstruction for vowel-initial X. The consonant forms (aX, aXX) were tried and dropped: they made na + pañca rebuild appañca and na + gīvā rebuild aggīva.
   - Result: saccaṭṭhena and anajjavo are fixed. sadāmattañca and panesāhaṃ are unchanged; they are margin cases (the readings differ in a context-dependent pronoun or noun) that no general rule settles.
   - **815 tokens** change. Judged by me:
     - top 25 changed types by tokens: 18 better, 6 neutral, 1 worse (aggīva: aggi + iva → aggi + eva);
     - 20 random changed types (seed 13): 14 better, 3 neutral, 3 worse (satārahā, ekamantamhi, nirodhaṭṭhaṃ).
     - Most gains are negated words: anabhinibbatta, anāsevana, anadhimutta, and anuppādin had become anu + ….
5. **KEEP_SPLIT** (item 5). Each entry now gives its DPD evidence, as a comment in the code; the list affects **414 tokens**:

   | Entries | Evidence | Tokens |
   |---|---|---:|
   | vāti | DPD lists a sandhi headword of the same spelling (vāti 2.1 "or + quote"); 18 of 20 concordance tokens are the split | 214 |
   | kodha | DPD sandhi headword kodha 2.1 "who here"; all 13 tokens are the split | 13 |
   | yodha | DPD sandhi headword yodha 2.1 "whoever here"; all of 8 sampled are the split | 32 |
   | mañca | DPD deconstructs maṃ + ca and lists the pronoun first | 16 |
   | kañca | DPD deconstructs kaṃ + ca and lists the pronoun first | 1 |
   | neso, nesā, nete | DPD's own grammar is "nom sg/pl of neta", and neta is "from na eta" | 87 / 35 / 14 |
   | chāpi | the DPD headword has no meaning recorded | 2 |

   No general rule reproduces the list: "DPD lists a sandhi headword of that spelling" would also undo yassa, sudaṃ, asīti, and hatthi, which DPD lists the same way.
6. **Data fix found while counting.** The custom sandhi entry for nosi had `parts: [no, asi]`, which YAML reads as `[false, "asi"]`. Since v1 the corpus released the part as `false` (7 tokens). It is now quoted, and a test checks that every custom part is a string.

**Results** (item 6)
- **Prior table.** Re-estimated (the assaṃ override anchors its reading): sha256 `d6195282037575221fcb7929d71e2ced51f8ac49e0bd671583ab1a9a075c4141`, 469,223 ambiguous tokens. Re-estimating with the final code reproduces it.
- **Coverage.** Unchanged.
- **Change counts** v2.1 → v2.2, token by token: see the generated table below (2,725 tokens in all, 0.10%).
- **DN 14 (development data, `compare_lemmas_v2.py`).** v2.1 and v2.2 both have 951/1,258 matching (75.6%), 17 other-DPD-reading, and 290 convention.
  - The 20 DN 14 locative absolutes ("jātiyā kho sati") moved from sati to santa. The treebank lemmatizes participles to the verb (atthi), so they stay in the convention class (santa vs atthi), where sati vs atthi stood before. The fix is right by DPD's analysis but invisible in this score.
  - DN 14 has no te tokens that the te rule changed, and no assaṃ.
- **Fresh random sample.** 60 tokens, stratified as before, seed 20261122 (`docs/lemmatizer_v22_sample60_seed20261122.tsv`): **60/60 in both v2.1 and v2.2**; no sampled token differs. The v2.2 changes touch 0.1% of tokens, so a 60-token sample cannot measure them; the 50-token precision checks above do.

<!-- BEGIN V2.2 GENERATED by src/lemmatizer_v22_report.py; do not edit by hand -->

### v2.1 -> v2.2 change counts (token by token)

All 2,847,446 tokens of v2.1 (commit 8162992da) compared with v2.2.

| Fix | Tokens changed |
|---|---:|
| context_sati | 602 |
| context_te | 950 |
| assaṃ | 250 |
| splits2 | 815 |
| other | 108 |
| **all** | **2,725** (0.10%) |

#### assaṃ: top 25 changed types

| Form | Tokens | v2.1 | v2.2 |
|---|---:|---|---|
| assaṃ | 154 | ima | atthi |
| cassaṃ | 20 | ca+ima | ca+atthi |
| ahampāssaṃ | 16 | ahaṃ+api+ima | ahaṃ+api+atthi |
| panassaṃ | 12 | pana+ima | pana+atthi |
| vatassāhaṃ | 9 | vata+ima+ahaṃ | vata+atthi+ahaṃ |
| pamādassaṃ | 8 | pamāda+ima | pamāda+atthi |
| assampi | 6 | ima+api | atthi+api |
| punarāvajissaṃ | 6 | puna+rāva+jī+ima | puna+rāva+jī+atthi |
| soḷasaṃsaṃ | 5 | soḷasa+ima | soḷasa+atthi |
| assanti | 3 | ima+iti | atthi+iti |
| assamāruyha | 2 | ima+āruyha | atthi+āruyha |
| pīṇaṃsaṃ | 2 | pīṇa+ima | pīṇa+atthi |
| vatassaṃ | 2 | vata+ima | vata+atthi |
| assamaddasa | 1 | ima+addasa | atthi+addasa |
| pakittissaṃ | 1 | api+akitti+ima | api+akitti+atthi |
| assaṃva | 1 | ima+eva | atthi+eva |
| tatthassaṃ | 1 | tattha+ima | tattha+atthi |
| udakamāhissaṃ | 1 | udaka+atthi+ima | udaka+atthi+atthi |

#### splits2: top 25 changed types

| Form | Tokens | v2.1 | v2.2 |
|---|---:|---|---|
| chaṭṭhāyatanapaccayā | 117 | chaṭṭha+āyatana+paccaya | chaṭṭha+āyatana+paccaya |
| chaṭṭhāyatanaṃ | 106 | chaṭṭha+āyatana | chaṭṭha+āyatana |
| dvādasāyatanāni | 33 | dvādasa+āyatana | dvādasa+āyatana |
| pacchājātāsevana | 20 | pacchājāta+vana | pacchājāta+āsevana |
| anupaṭṭhānakusalo | 19 | anupa+ṭhānakusala | na+upaṭṭhānakusala |
| saṅkhārahetukaṃ | 17 | saṅkhāra+ahetuka | saṅkhā+ahetuka |
| ekamattānaṃ | 15 | eka+atta | eka+atta |
| chaṭṭhāyatanasampayutto | 13 | chaṭṭha+āyatana+sampayutta | chaṭṭha+āyatana+sampayutta |
| aggīva | 13 | aggi+iva | aggi+eva |
| anabhinibbattaṃ | 12 | anu+abhinibbatta | na+abhinibbatta |
| mamassā | 10 | ahaṃ+ima | ahaṃ+ima |
| santānanda | 10 | santa+ānanda | santa+ānanda |
| vimuttaṭṭhena | 10 | vimutti+aṭṭha | vimutta+aṭṭha |
| udakāsanavagga | 10 | udaka+āsana+vagga | udaka+āsana+vagga |
| asārajjanā | 9 | atthi+arajjana | asāra+jana |
| anāsevanā | 9 | anu+asevanā | na+āsevana |
| saccaṭṭhena | 9 | sati+aṭṭha | sacca+aṭṭha |
| guṇamaññāya | 9 | guṇa+añña | guṇa+añña |
| aniccaṭṭhena | 8 | anicca+aṭṭha | anicca+aṭṭha |
| anabhisambujjhati | 8 | anu+abhisambujjhati | na+abhisambujjhati |
| anadhimutto | 7 | anu+adhimutta | na+adhimutta |
| nosi | 7 | na+atthi | na+atthi |
| soḷasāsiṃsu | 7 | soḷasa+āsi | soḷasa+āsi |
| anuppādino | 6 | anuppāda+ina | na+uppādī |
| anavakāriṃ | 6 | anu+avakāri | na+avakāri |

#### other: top 25 changed types

| Form | Tokens | v2.1 | v2.2 |
|---|---:|---|---|
| atthī | 108 | atthi | atthī |

<!-- END V2.2 GENERATED -->

## v2 -> v2.1 (code review fixes, 20 Nov 2026)

Code review of the frozen v2 (20 Nov 2026; `~/pali-papers/lre/code-review-2026-11/`,
findings L-1 to L-11 and CX-5) confirmed every v2 number and checksum and found
systematic problems, fixed here as **v2.1** (`LEMMATIZER_VERSION = "2.1"`).
Each fix is a rule (`V21_FIXES`), so `Lemmatizer(rules=V2_RULES)` still
reproduces v2 (with v2's prior table) and `--v2` runs it. The fixes come from
the review, DPD itself, and DN 14 (dev set) only; the held-out gold set was
not opened. DPD's example and source fields were not used.

**The fixes**

- **B1 splits (L-1).**
  - *A whole word beats a split.* A DPD headword spelled like the form (or a form headword spelled like it) beats DPD's deconstruction. Examples: yassa → ya (not yo + assa, ya + ima), sudaṃ, asīti "eighty", sāyaṃ "evening", hatthi, papañca.
  - Exceptions:
    - DPD itself lists a sandhi headword of that spelling first: kinti, tissa "ti assa", nayidaṃ, yāyaṃ, hesā, and kosi stay split.
    - The headword is a tense or mood form (nāssa opt), a phrase compound ("comp vb"; "ind, comp"), or non-free.
    - It is on a short `KEEP_SPLIT` list, each entry with a concordance reason: vāti (vā + iti), kodha, yodha, mañca, kañca, neso, nesā, nete, chāpi.
  - *Choosing among several splits.* DPD's first deconstruction is no longer taken blindly:
    - A split that DPD's sandhi rules rebuild beats one they do not: tveva = tu + eva, not iti + eva; vāpi = vā + api, not ve + api.
    - Among splits the rules rebuild equally, a later split wins only if its weakest part's lemma has at least twice the prior mass of the first split's weakest part, and at least 200 tokens (`MIN_SPLIT_MASS` 100 × margin 2). Example: katamañca = katamaṃ + ca.
    - A split is never switched to read a part as its a-/an- negation: pahātabbahetuka stays pahātabba + hetuka, not + ahetuka. This guard was added after a first run made that error on 4,436 tokens.
  - *Precision check.* I judged the split changes myself (not gold).
    - Top 40 by tokens: 38 better, 1 neutral (dukkhassā, wrong both ways), 1 worse (nasanidassanaṃ → natthi + anidassana).
    - 30 random changed types (seed 11): 20 better, 6 neutral, 4 worse (saccaṭṭhena, sadāmattañca, panesāhaṃ, anajjavo).
- **B2 function words (L-2, L-3).**
  - *no* → the particle *no* (ind), with *ahaṃ* and *na* as alternatives. The reviewer's samples found the particle in 16–17 of 20 tokens canon-wide and 13–15 of 20 in the suttas.
  - *va* → *va* (ind), with alternatives eva, iva, and vā. Rule 3 had given all 132 tokens vāti "blows".
  - *te* is unchanged (*ta*; *tvaṃ* is an alternative). The reviewer found the 2nd person in about 8 of 20 tokens, so about 40% of *te* is wrong. This belongs in the error analysis, with *sati* (about 35% locative absolute by the first review's 20-token sample; the second review and the v2.2 rules put it at about 60-65%, see the review-fixes section) and *no* (now right about 80% of the time instead of 20%).
- **B3 overrides inside split words (L-4).** satova → sata + eva; subhantveva → … + iti + eva; satiyāpi → sati.
- **B4 components (L-5).** Letters, verbal endings, conjugational signs, roots, and suffixes are demoted inside components too ("in comps" readings and prefixes stay). Examples: cepi = ce + api (not ca), tañce, hīnañca = hīna + ca, lokahito = … + hita, yānasukhaṃ = yāna + ….
- **B5 copula (CX-5).** Fused -asmi/-amhi/-osmi/-omhi is the copula *atthi* (pr, √as 1), as DPD gives asmi and amhi ("pr 1st sg of atthi"), not the pronoun attā. This affects 92 tokens in 32 types.
- **B6 LOW items.**
  - L-8: a free form whose only DPD readings are non-free uses its metrical base. cā → ca **ind** (was letter), hī → hi ind, ahū → hoti. This is 72 tokens with a new lemma and 690 with a new pos.
  - L-7: `_stats.json` `top_lemmas` now counts tokens, not distinct forms.
  - L-9: `export_tipitaka_raw` and `export_tipitaka_suttas_raw` now honour `use_lemmas`. True gives lemmatized text; the default is now False, raw text, with the …pe… elision marks removed unless `include_editorial=True`.
  - L-10: the invented masculine lemmas gandhāsa, rasāsa, phoṭṭhabbāsa, and puttāsa are now X + āsā "longing" (32 tokens). This custom-lemma change applies to every rule set. nekāsī is kept as a potential DPD addition.
  - L-11: pos and root come from DPD's first reading of the chosen lemma, and `lemma_alternatives` lists other *lemmas* only. Same-spelling homonyms (patta "bowl"/"attained"/"leaf") therefore get the right lemma string but possibly the wrong pos or root, with no alternative recorded. Pos- and root-level counts should be read with that in mind.
- **Change-rate wording (L-6).** The v1 → v2 figure of 11.55% counts top-level lemmas only. Counting tokens whose sandhi components changed as well, v1 → v2 changed 386,182 tokens (13.56%). The v2 → v2.1 table below gives top-level, components-only, and any.

**Results**

- **Prior table.** Re-estimated: `data/lemmatizer/lemma_priors_v2.json`, sha256 `415a96a23d6fb723aee6fd4f10097bfeaa651a39613cba9a442c1144e49441ae`. It has 48,466 lemmas and 469,377 ambiguous tokens in 5,450 sets, and converged in 6,159 rounds. The v2 table (`cb33598b…`) is kept in git history at 1189d1186.
- **Coverage.** Unchanged: 151,913 of 153,715 types and 2,844,747 tokens resolved.
- **DN 14 (development data, `compare_lemmas_v2.py`, as in summary_v2.txt):**

  | | v2 | v2.1 |
  |---|---:|---:|
  | Same lemma | 950 (75.5%) | 951 (75.6%) |
  | Other DPD reading | 17 | 17 |
  | Convention | 290 | 290 |
  | Unresolved | 1 | 0 |

  The one change is sudaṃ (B1). DN 14 compares single words only, and the treebank splits sandhi tokens, so most v2.1 changes (component lemmas, *no*, which does not occur there as a compared word) are invisible on it.
- **Fresh random sample.** 60 tokens, stratified 9 DN, 9 MN, 9 SN, 9 AN, 8 KN, 8 Vinaya, and 8 Abhidhamma, with seed 20261121 (the review used 20261120). Drawn by `scripts/sample_tokens_v21.py`; the table is `docs/lemmatizer_v21_sample60_seed20261121.tsv`.
  - Judged by lemma, including component lemmas, under DPD conventions: **59/60 in v2 and 59/60 in v2.1**. None of the 60 tokens differs between the versions, which is expected, since v2.1 changes 1.1% of tokens.
  - The one error is #24 *assaṃ* ("vippaṭisārī assaṃ", the optative "I would be" of atthi), lemmatized as ima in both.
- **Ambiguity.** 489,396 tokens (17.2%) carry `lemma_alternatives`.

<!-- BEGIN V2.1 GENERATED by src/lemmatizer_v21_report.py; do not edit by hand -->

### v2 -> v2.1 data tables

Every surface type of the canon (153,715 types, 2,847,446 tokens), resolved under cumulative rule sets; each change is attributed to the first fix that made it. *Top-level* = the token's own lemma changed; *components only* = a sandhi/compound token whose sequence of component lemmas changed (or that changed between split and whole word); *any* = either.

| Fix | Types (any) | Tokens top-level | Tokens components only | Tokens any |
|---|---:|---:|---:|---:|
| B1 whole word / best split | 1,504 | 6,832 | 8,351 | 15,183 |
| B2 no, va | 44 | 11,385 | 60 | 11,445 |
| B3 overrides in components | 27 | 0 | 1,943 | 1,943 |
| B4 non-free readings demoted in components | 502 | 0 | 2,448 | 2,448 |
| B5 copula atthi | 32 | 0 | 92 | 92 |
| B6 metrical base (cā) | 5 | 72 | 0 | 72 |

Net v2 -> v2.1: 2,071 types; 18,289 tokens change top-level lemma, 12,832 more change only in components; 31,121 tokens in all (1.09%). Tokens with lemma_alternatives in v2.1: 489,396 (17.2%).

Final prior table re-estimated here matches the committed data/lemmatizer/lemma_priors_v2.json.

#### B1 whole word / best split: top 30 changed types

| Form | Tokens | v2-side | after |
|---|---:|---|---|
| yassa | 5,696 | ya+ima | ya |
| uppādakkhaṇe | 952 | uppādī+akkhaṇa | uppāda+khaṇa |
| sudaṃ | 859 | su+ima | sudaṃ |
| ārammaṇādhipati | 572 | ārammaṇa+ādhipati | ārammaṇa+adhipati |
| tveva | 362 | iti+eva | tu+eva |
| katamañca | 314 | kata+ahaṃ | katama+ca |
| vāpi | 258 | ve+api | vā+api |
| dasahāyatanehi | 215 | dasaha+yatana | dasa+āyatana |
| tīhaṅgehi | 168 | tīha+ga | ti+aṅga |
| rūpañca | 165 | rū+pañca | rūpa+ca |
| sāyaṃ | 119 | ta+ima | sāyaṃ |
| chaṭṭhāyatanapaccayā | 117 | chaṭṭha+yatana+paccaya | chaṭṭha+āyatana+paccaya |
| dvīhāyatanehi | 113 | dvīha+yatana | dvi+āyatana |
| chaṭṭhāyatanaṃ | 106 | chaṭṭha+yatana | chaṭṭha+āyatana |
| kenaṭṭhena | 106 | ka+ṭha | ka+aṭṭha |
| sahetukañca | 83 | sahetu+ka | sahetuka+ca |
| bahiddhārammaṇo | 82 | bahiddha+ārammaṇa | bahiddhā+ārammaṇa |
| paṭhamañca | 82 | paṭhati+ahaṃ | paṭhamaṃ+ca |
| tadāhaṃ | 69 | tada+ahaṃ | tadā+ahaṃ |
| metādiso | 65 | ahaṃ+etādisa | ahaṃ+tādisa |
| vipākābyākataṃ | 65 | vipāka+byākata | vipāka+abyākata |
| dvāyatanā | 64 | dvāya+tani | dvi+āyatana |
| katihāyatanehi | 54 | katiha+yatana | kati+āyatana |
| naahetukañca | 53 | na+ahetu+ka | na+ahetuka+ca |
| bahiddhārammaṇā | 48 | bahiddha+ārammaṇa | bahiddhā+ārammaṇa |
| asīti | 44 | atthi+iti | asīti |
| bahiddhārammaṇaṃ | 41 | bahiddha+ārammaṇa | bahiddhā+ārammaṇa |
| vipākābyākatā | 40 | vipāka+byākata | vipāka+abyākata |
| ahañcamhi | 39 | na+hañci+atthi | ahaṃ+ca+atthi |
| ahetukañca | 39 | ahetu+ka | ahetuka+ca |

#### B2 no, va: top 30 changed types

| Form | Tokens | v2-side | after |
|---|---:|---|---|
| no | 11,169 | ahaṃ | no |
| va | 132 | vāti | va |
| vasi | 51 | vāti | vasī |
| vare | 31 | vāti | vara |
| saṃyuttanikāyavare | 10 | saṃyuttanikāya+vāti | saṃyuttanikāya+vara |
| jinasāsanavare | 4 | jinasāsana+vāti | jinasāsana+vara |
| vasitattā | 3 | vāti+tatta | vasī+atta |
| vante | 2 | vāti | vanta |
| aṭṭhaṅgavarenupetaṃ | 2 | aṭṭhaṅga+vāti+anupeti | aṭṭhaṅga+vara+anupeti |
| dānavare | 2 | dāna+vāti | dāna+vara |
| dīghanikāyavare | 2 | dīghanikāya+vāti | dīghanikāya+vara |
| girivare | 2 | giri+vāti | giri+vara |
| sāsanavare | 2 | sāsana+vāti | sāsana+vara |
| vantattā | 2 | vāti+atta | vanta+ttā |
| vasiyo | 2 | vāti+ya | vasī+ya |
| akataññūvare | 1 | akataññū+vāti | akataññū+vara |
| antobyamhavare | 1 | anta+byamha+vāti | anta+byamha+vara |
| antoñāṇavare | 1 | anta+ñāṇa+vāti | anta+ñāṇa+vara |
| aṅguttaranikāyavare | 1 | aṅguttaranikāya+vāti | aṅguttaranikāya+vara |
| byamhavare | 1 | byamha+vāti | byamha+vara |
| guṇavare | 1 | guṇa+vāti | guṇa+vara |
| kulavare | 1 | kula+vāti | kula+vara |
| kūṭāgāravare | 1 | kūṭāgāra+vāti | kūṭāgāra+vara |
| maggavare | 1 | magga+vāti | magga+vara |
| nipātavare | 1 | nipāta+vāti | nipāta+vara |
| nopagacchāmi | 1 | ahaṃ+agati+hati | na+agati+hati |
| nopalabbhati | 1 | ahaṃ+alabbha+iti | na+alabbha+iti |
| pāsāṇakacetiyavare | 1 | pāsāṇaka+cetiya+vāti | pāsāṇaka+cetiya+vara |
| rathavare | 1 | ratha+vāti | ratha+vara |
| rogāvāse | 1 | roga+vāti | roga+va |

#### B3 overrides in components: top 30 changed types

| Form | Tokens | v2-side | after |
|---|---:|---|---|
| nonatthiyā | 689 | ahaṃ+na+atthī | no+na+atthī |
| noupādā | 372 | ahaṃ+upādā | no+upādā |
| noavigate | 164 | ahaṃ+avigata | no+avigata |
| noāsavo | 136 | ahaṃ+āsava | no+āsava |
| nocitto | 120 | ahaṃ+citta | no+citta |
| noatthiyā | 107 | ahaṃ+atthī | no+atthī |
| nocittaṃ | 89 | ahaṃ+citta | no+citta |
| nocittasamuṭṭhāno | 87 | ahaṃ+cittasamuṭṭhāna | no+cittasamuṭṭhāna |
| nopi | 60 | ahaṃ+api | no+api |
| satova | 53 | santa+eva | sata+eva |
| noti | 18 | ahaṃ+iti | no+iti |
| nocittañca | 15 | ahaṃ+citta+ca | no+citta+ca |
| satoti | 8 | santa+iti | sata+iti |
| notevettha | 4 | ahaṃ+iti+eva+ettha | no+iti+eva+ettha |
| satiyāpi | 4 | santa+api | sati+api |
| satokārissa | 3 | santa+kārī | sata+kārī |
| subhantveva | 3 | subha+ti+eva | subha+iti+eva |
| nomhi | 2 | ahaṃ+atthi | no+atthi |
| nocamesiyā | 1 | ahaṃ+ca+ahaṃ+siyā | no+ca+ahaṃ+siyā |
| nocedañca | 1 | ahaṃ+ca+ima+ca | no+ca+ima+ca |
| nocidhāpagataṃ | 1 | ahaṃ+ca+idha+apagata | no+ca+idha+apagata |
| satiyāyetaṃ | 1 | santa+eta | sati+eta |
| satokāriñāṇaniddesa | 1 | santa+kārī+añāṇa+niddesa | sata+kārī+añāṇa+niddesa |
| satokāriñāṇaniddeso | 1 | santa+kārī+añāṇa+niddesa | sata+kārī+añāṇa+niddesa |
| satopi | 1 | santa+api | sata+api |
| satoyevettha | 1 | santa+eva+ettha | sata+eva+ettha |
| tidhammo | 1 | ti+dhamma | iti+dhamma |

#### B4 non-free readings demoted in components: top 30 changed types

| Form | Tokens | v2-side | after |
|---|---:|---|---|
| cepi | 473 | ca+api | ce+api |
| parinibbantānaṃ | 410 | parinibbi+ta | parinibbi+tāna |
| tañce | 209 | ta+ca | ta+ce |
| nonatthipaccayā | 51 | nu+ī+atthi+paccaya | nu+ina+atthi+paccaya |
| anāsañcepi | 48 | anāsā+ca+api | anāsā+ce+api |
| cedaṃ | 42 | ca+ima | ce+ima |
| evañce | 29 | evaṃ+ca | evaṃ+ce |
| yañce | 29 | ya+ca | ya+ce |
| evarūpañce | 28 | evarūpa+ca | evarūpa+ce |
| yāvatatiyañce | 26 | yāva+tatiyaṃ+ca | yāva+tatiyaṃ+ce |
| nānāsañcepi | 24 | na+anāsā+ca+api | na+anāsā+ce+api |
| āsañcepi | 24 | ima+ca+api | ima+ce+api |
| chāyāva | 20 | cha+iva | chāyā+iva |
| padaṭṭhāno | 20 | padī+aṭṭha+ī | padī+aṭṭha+ina |
| cepāhaṃ | 15 | ca+api+ahaṃ | ce+api+ahaṃ |
| sukhañce | 15 | sukha+ca | sukha+ce |
| tasmiñce | 15 | ta+ca | ta+ce |
| bahuñcepi | 14 | bahu+ca+api | bahu+ce+api |
| dakkhiṇañcepi | 14 | dakkhiṇa+ca+api | dakkhiṇa+ce+api |
| imañce | 14 | ima+ca | ima+ce |
| nahīnaṃ | 14 | na+hi | na+hīna |
| ottappitabbena | 14 | ottappi+ta+va | ottappi+ta+vena |
| vūpasantañce | 14 | vūpasanta+ca | vūpasanta+ce |
| uttarañcepi | 13 | uttara+ca+api | uttara+ce+api |
| varañce | 13 | varaṃ+ca | varaṃ+ce |
| adukkhamasukhañce | 12 | adukkhamasukha+ca | adukkhamasukha+ce |
| dukkhañce | 12 | dukkha+ca | dukkha+ce |
| mañcepi | 12 | ahaṃ+ca+api | ahaṃ+ce+api |
| tathāgatenā | 12 | tathāgata+ī | tathāgata+ina |
| ahañce | 11 | ahaṃ+ca | ahaṃ+ce |

#### B5 copula atthi: top 30 changed types

| Form | Tokens | v2-side | after |
|---|---:|---|---|
| brāhmaṇosmī | 11 | brāhmaṇa+attā | brāhmaṇa+atthi |
| parisuddhasīlomhī | 9 | parisuddhasīla+attā | parisuddhasīla+atthi |
| parisuddhañāṇadassanomhī | 9 | parisuddhañāṇadassana+attā | parisuddhañāṇadassana+atthi |
| sekhosmī | 6 | sekha+attā | sekha+atthi |
| asekhosmī | 5 | asekha+attā | asekha+atthi |
| parisuddhadhammadesanomhī | 5 | parisuddhadhammadesana+attā | parisuddhadhammadesana+atthi |
| parisuddhaveyyākaraṇomhī | 5 | parisuddhaveyyākaraṇa+attā | parisuddhaveyyākaraṇa+atthi |
| parisuddhājīvomhī | 5 | parisuddhājīva+attā | parisuddhājīva+atthi |
| ananuyuttomhī | 4 | ananuyutta+attā | ananuyutta+atthi |
| nibbānādhimuttohamasmī | 4 | nibbānādhimutta+ahaṃ+attā | nibbānādhimutta+ahaṃ+atthi |
| anupādānohamasmī | 3 | anupādāna+ahaṃ+attā | anupādāna+ahaṃ+atthi |
| appaññātomhī | 3 | appaññāta+attā | appaññāta+atthi |
| diṭṭhasutaparisaṅkitomhī | 3 | diṭṭhasutaparisaṅkita+attā | diṭṭhasutaparisaṅkita+atthi |
| upekkhakosmī | 2 | upekkhaka+attā | upekkhaka+atthi |
| abhivāsitasattatimamhi | 1 | abhi+vāsita+asattati+eti+attā | abhi+vāsita+asattati+eti+atthi |
| ajjhāpannosmī | 1 | ajjhāpanna+attā | ajjhāpanna+atthi |
| appasmi | 1 | appa+attā | appa+atthi |
| appesakkhohamasmī | 1 | appesakkha+ahaṃ+attā | appesakkha+ahaṃ+atthi |
| aññathādhammohamasmī | 1 | aññathādhamma+ahaṃ+attā | aññathādhamma+ahaṃ+atthi |
| cāgabahulomhī | 1 | cāgabahula+attā | cāgabahula+atthi |
| dubbalacīvaromhī | 1 | dubbalacīvara+attā | dubbalacīvara+atthi |
| dubbalohamasmi | 1 | dubbala+ahaṃ+attā | dubbala+ahaṃ+atthi |
| dukkhitosmī | 1 | dukkhita+attā | dukkhita+atthi |
| gilānomhī | 1 | gilāna+attā | gilāna+atthi |
| laddhapakkhomhī | 1 | laddha+pakkha+attā | laddha+pakkha+atthi |
| māgatosmi | 1 | maga+attā | maga+atthi |
| oruddhapaṭiruddhosmi | 1 | oruddha+paṭi+ruddha+attā | oruddha+paṭi+ruddha+atthi |
| paripuṇṇomhī | 1 | paripuṇṇa+attā | paripuṇṇa+atthi |
| paṭilābhakosmi | 1 | paṭi+lābhako+attā | paṭi+lābhako+atthi |
| saṃviruḷhamhi | 1 | siyā+viruḷha+attā | siyā+viruḷha+atthi |

#### B6 metrical base (cā): top 30 changed types

| Form | Tokens | v2-side | after |
|---|---:|---|---|
| ahū | 40 | ahu | hoti |
| kareyyā | 29 | kareyya | karoti |
| ativattā | 1 | ativatta | ativattati |
| khādiyā | 1 | khādī | kha+ādiyati |
| mayamhā | 1 | maya | ahaṃ+atthi |

<!-- END V2.1 GENERATED -->

<!-- BEGIN GENERATED by src/lemmatizer_v2_report.py; do not edit by hand -->

## Data tables

Generated by `src/lemmatizer_v2_report.py` over every surface type of the canon (no sampling). A token *changes lemma* when its top-level lemma changes; sandhi/compound tokens (no top-level lemma) change when the sequence of component lemmas changes. Each change is attributed to the first stage that produced it (stages are cumulative).

Corpus: 153,715 types, 2,847,446 tokens.

## Coverage

| Stage | Types resolved | Tokens resolved |
|---|---:|---:|
| v1 | 151,913 (98.83%) | 2,844,747 (99.905%) |
| forms | 151,913 (98.83%) | 2,844,747 (99.905%) |
| free | 151,913 (98.83%) | 2,844,747 (99.905%) |
| priors | 151,913 (98.83%) | 2,844,747 (99.905%) |
| overrides | 151,913 (98.83%) | 2,844,747 (99.905%) |

## Changes by rule

| Rule | Types changed (lemma) | Tokens changed (lemma) | Types changed (components only) | Tokens changed (components only) | Types: pos only | Tokens: pos only |
|---|---:|---:|---:|---:|---:|---:|
| forms | 201 | 50,049 | 824 | 8,309 | 0 | 0 |
| free | 411 | 109,138 | 3 | 5 | 265 | 14,868 |
| priors | 2,272 | 124,127 | 8,842 | 49,740 | 17 | 243 |
| overrides | 24 | 96,714 | 255 | 572 | 1 | 1 |

Net v1 -> v2: 2,828 types / 328,831 tokens change top-level lemma (11.55% of tokens); 57,351 further tokens change only in their component lemmas. (Per-rule rows can sum to more than the net figure where a later rule changes a type again.)

## Ambiguity recorded in v2

Tokens with `lemma_alternatives`: 483,439 (17.0%), 7,595 types.

| Form | Tokens | v2 lemma | Alternatives |
|---|---:|---|---|
| so | 15,276 | ta | sa, so |
| taṃ | 14,016 | ta | tvaṃ, tumha |
| te | 13,540 | ta | ti, tumha, tvaṃ |
| dhammaṃ | 13,520 | dhamma | dhammā |
| dhammā | 13,317 | dhamma | dhammā |
| no | 11,169 | ahaṃ | na, no |
| tassa | 11,165 | ta | tassa |
| bhante | 9,255 | bhavant | bhanta, bhāti |
| ayaṃ | 8,235 | ima | aya, ayas |
| atthi | 7,684 | atthi | atthī |
| tena | 7,137 | ta | tena |
| yaṃ | 7,015 | ya | yaṃ |
| ye | 6,595 | ya | yāti |
| bhikkhū | 6,303 | bhikkhu | bhikkhi |
| cittaṃ | 6,187 | citta | cittā |
| khandhā | 5,737 | khandha | khandhā |
| idaṃ | 4,779 | ima | idaṃ |
| khandhe | 3,769 | khandha | khandhā |
| satta | 3,714 | satta | sattar |
| yena | 3,678 | ya | yena |
| nikāya | 3,413 | nikāya | nika |
| āyasmā | 3,409 | āyasmant | āya |
| tato | 3,383 | ta | tata, tato |
| honti | 3,048 | hoti | honta |
| samaye | 3,022 | samaya | samayati |
| kiṃ | 2,973 | ka | ki, kiṃ, kī |
| tvaṃ | 2,855 | tvaṃ | tumha |
| khandhānaṃ | 2,615 | khandha | khandhā |
| maṃ | 2,580 | ahaṃ | maṃ |
| dukkhaṃ | 2,516 | dukkha | dukkhaṃ |
| kathaṃ | 2,405 | kathaṃ | kathā |
| dhamme | 2,329 | dhamma | dhammā |
| paraṃ | 2,251 | paraṃ | para |
| ānanda | 2,033 | ānanda | ānandati |
| puna | 2,012 | puna | punāti |
| yathābhūtaṃ | 1,980 | yathābhūtaṃ | yathābhūta |
| sā | 1,960 | ta | sa |
| kusalā | 1,925 | kusala | kusalā |
| upasampajja | 1,850 | upasampajja | upasampajjati, upasampajji |
| paṭhamaṃ | 1,819 | paṭhamaṃ | paṭhama, paṭhamā |

## Net v1 -> v2: top 50 types whose lemma changed

| Form | Tokens | v1 (lemma, pos) | v2 (lemma, pos) |
|---|---:|---|---|
| ti | 50,520 | ti (card) | iti (ind) |
| pe | 41,575 | pa (adj) | peyyāla (nt) |
| vā | 33,918 | va (letter) | vā (ind) |
| bhikkhave | 26,517 | bhikkhave (masc) | bhikkhu (masc) |
| bhante | 9,255 | bhanta (pp) | bhavant (masc) |
| ayaṃ | 8,235 | aya (masc) | ima (pron) |
| bhikkhū | 6,303 | bhikkhi (aor) | bhikkhu (masc) |
| idaṃ | 4,779 | idaṃ (pron) | ima (pron) |
| bhagavato | 4,084 | bhagavato (masc) | bhagavant (masc) |
| nikāya | 3,413 | nika (masc) | nikāya (masc) |
| āyasmā | 3,409 | āya (masc) | āyasmant (masc) |
| tayo | 3,168 | tayo (card) | ti (card) |
| ahaṃ | 3,072 | aha (nt) | ahaṃ (pron) |
| tvaṃ | 2,855 | tumha (pron) | tvaṃ (pron) |
| bhagavatā | 2,639 | bhagavatā (masc) | bhagavant (masc) |
| kathaṃ | 2,405 | katha (adj) | kathaṃ (ind) |
| paraṃ | 2,251 | para (pron) | paraṃ (ind) |
| yathābhūtaṃ | 1,980 | yathābhūta (adj) | yathābhūtaṃ (ind) |
| paṭhamaṃ | 1,819 | paṭhama (ordin) | paṭhamaṃ (ind) |
| paññā | 1,811 | pañña (adj) | paññā (fem) |
| mā | 1,785 | ma (ve) | mā (ind) |
| tathā | 1,668 | tatha (adj) | tathā (ind) |
| ce | 1,660 | ca (letter) | ce (ind) |
| ajjhattaṃ | 1,364 | ajjhatta (adj) | ajjhattaṃ (ind) |
| saccaṃ | 1,319 | sacca (nt) | saccaṃ (ind) |
| sammā | 1,256 | samma (nt) | sammā (ind) |
| pubbe | 1,238 | pubba (adj) | pubbe (ind) |
| dānaṃ | 1,166 | da (letter) | dāna (nt) |
| bhikkhuṃ | 1,150 | bhikkhi (aor) | bhikkhu (masc) |
| vo | 1,131 | tumha (pron) | tvaṃ (pron) |
| catutthaṃ | 1,125 | catuttha (ordin) | catutthaṃ (ind) |
| saññā | 1,122 | sañña (adj) | saññā (fem) |
| bahiddhā | 1,076 | bahiddha (adj) | bahiddhā (ind) |
| vācāya | 1,073 | vāca (adj) | vācā (fem) |
| cetanā | 1,061 | cetana (adj) | cetanā (fem) |
| tatiyaṃ | 1,052 | tatiya (ordin) | tatiyaṃ (ind) |
| paṭipadā | 1,047 | paṭipada (nt) | paṭipadā (fem) |
| paññāya | 991 | pañña (adj) | paññā (fem) |
| catasso | 965 | catasso (card) | catu (card) |
| satthā | 956 | sattha (masc) | satthar (masc) |
| santike | 950 | santika (adj) | santike (ind) |
| tumhe | 947 | tumha (pron) | tvaṃ (pron) |
| rañño | 911 | rañño (masc) | rāja (masc) |
| arahato | 895 | araha (adj) | arahant (masc) |
| bhavaṃ | 880 | bhava (masc) | bhavant (masc) |
| ṭhānaṃ | 879 | ṭha (adj) | ṭhāna (nt) |
| sato | 854 | sa (pron) | sata (pp) |
| taṇhā | 819 | taṇha (adj) | taṇhā (fem) |
| ito | 805 | ita (pp) | ima (pron) |
| assa | 792 | assa (masc) | ima (pron) |

## Rule `forms`: top 50 types whose lemma changed

| Form | Tokens | Before (lemma, pos) | After (lemma, pos) |
|---|---:|---|---|
| bhikkhave | 26,517 | bhikkhave (masc) | bhikkhu (masc) |
| idaṃ | 4,779 | idaṃ (pron) | ima (pron) |
| bhagavato | 4,084 | bhagavato (masc) | bhagavant (masc) |
| tayo | 3,168 | tayo (card) | ti (card) |
| bhagavatā | 2,639 | bhagavatā (masc) | bhagavant (masc) |
| catasso | 965 | catasso (card) | catu (card) |
| rañño | 911 | rañño (masc) | rāja (masc) |
| kareyya | 684 | kareyya (opt) | karoti (pr) |
| ahesuṃ | 512 | ahesuṃ (aor) | ahosi (aor) |
| amhākaṃ | 490 | amhākaṃ (pron) | ahaṃ (pron) |
| ahu | 458 | ahu (aor) | hoti (pr) |
| asati | 417 | asati (prp) | asanta (prp) |
| tava | 353 | tava (pron) | tvaṃ (pron) |
| gaccha | 234 | gaccha (imp) | gacchati (pr) |
| bhagavati | 195 | bhagavati (masc) | bhagavant (masc) |
| bhikkhavo | 184 | bhikkhavo (masc) | bhikkhu (masc) |
| arahatā | 180 | arahatā (masc) | arahant (masc) |
| duve | 166 | duve (card) | dvi (card) |
| mahatā | 164 | mahatā (adj) | mahanta (adj) |
| tiṃsa | 160 | tiṃsa (card) | tiṃsā (card) |
| jānatā | 148 | jānatā (prp) | jānanta (prp) |
| siyanti | 144 | siyaṃ (opt) | siyā (opt) |
| arahataṃ | 134 | arahataṃ (masc) | arahant (masc) |
| byākareyya | 109 | byākareyya (opt) | byākaroti (pr) |
| raññā | 102 | raññā (masc) | rāja (masc) |
| amhe | 96 | amhe (pron) | ahaṃ (pron) |
| karoto | 94 | karoto (prp) | karonta (prp) |
| natthī | 89 | natthī (pr) | natthi (pr) |
| asmiṃ | 82 | asmiṃ (pron) | ima (pron) |
| aṭṭhaṃsu | 76 | aṭṭhaṃsu (aor) | aṭṭhāsi (aor) |
| siyaṃ | 72 | siyaṃ (opt) | siyā (opt) |
| agamaṃsu | 67 | agamaṃsu (aor) | agamāsi (aor) |
| amhehi | 66 | amhehi (pron) | ahaṃ (pron) |
| mahatiyā | 56 | mahatiyā (adj) | mahanta (adj) |
| yanti | 49 | yanti (pr) | yāti (pr) |
| byākarissati | 45 | byākarissati (fut) | byākaroti (pr) |
| bhavataṃ | 42 | bhavataṃ (masc) | bhavant (masc) |
| dammi | 42 | dammi (pr) | dadāti (pr) |
| puccha | 40 | puccha (imp) | pucchati (pr) |
| sīlavatī | 38 | sīlavatī (adj) | sīlavant (adj) |
| amma | 36 | amma (fem) | ammā (fem) |
| udapajjatha | 34 | udapajjatha (imperf) | udapajjā (imperf) |
| dammī | 33 | dammi (pr) | dadāti (pr) |
| najjo | 33 | najjo (fem) | nadī (fem) |
| ahuvattha | 32 | ahuvattha (aor) | ahosi (aor) |
| ahāsi | 32 | ahāsi (aor) | harati (pr) |
| mahatī | 32 | mahatī (adj) | mahanta (adj) |
| bhava | 31 | bhava (imp) | bhavati (pr) |
| adaṃsu | 30 | adaṃsu (aor) | adāsi (aor) |
| lokasmi | 29 | lokasmi (masc) | loka (masc) |

### Rule `forms`: top 50 sandhi/compound types whose components changed

| Form | Tokens | Before | After |
|---|---:|---|---|
| yadidaṃ | 961 | ya+idaṃ | ya+ima |
| sudaṃ | 859 | su+idaṃ | su+ima |
| seyyathidaṃ | 669 | ta+yathā+idaṃ | ta+yathā+ima |
| idamavoca | 305 | idaṃ+avoca | ima+avoca |
| idameva | 271 | idaṃ+eva | ima+eva |
| idampi | 261 | idaṃ+api | ima+api |
| hidaṃ | 242 | hi+idaṃ | hi+ima |
| yampidaṃ | 210 | ya+api+idaṃ | ya+api+ima |
| buddhapūjāyidaṃ | 159 | buddhapūjā+idaṃ | buddhapūjā+ima |
| yathayidaṃ | 151 | yathā+idaṃ | yathā+ima |
| idametaṃ | 143 | idaṃ+eta | ima+eta |
| nayidaṃ | 141 | na+idaṃ | na+ima |
| idañca | 140 | idaṃ+ca | ima+ca |
| idamassa | 134 | idaṃ+assa | ima+assa |
| ahosī | 121 | ahu+osi | hoti+osi |
| vuttamarahatāti | 112 | vutta+arahatā+iti | vutta+arahant+iti |
| tayome | 108 | tayo+ima | ti+ima |
| yamidaṃ | 107 | ya+idaṃ | ya+ima |
| tayidaṃ | 90 | ta+idaṃ | ta+ima |
| kammassidaṃ | 87 | kamma+idaṃ | kamma+ima |
| idampissa | 75 | idaṃ+api+assa | ima+api+assa |
| evañcidaṃ | 74 | evaṃ+ca+idaṃ | evaṃ+ca+ima |
| panidaṃ | 73 | pana+idaṃ | pana+ima |
| tatridaṃ | 67 | tatra+idaṃ | tatra+ima |
| phaladānassidaṃ | 50 | phaladāna+idaṃ | phaladāna+ima |
| tasmātihānanda | 50 | ta+iti+ahu+ānanda | ta+iti+hoti+ānanda |
| ekamidāhaṃ | 46 | eka+idaṃ+aha | eka+ima+aha |
| evamidaṃ | 45 | evaṃ+idaṃ | evaṃ+ima |
| cedaṃ | 42 | ca+idaṃ | ca+ima |
| yāvañcidaṃ | 41 | yāva+ca+idaṃ | yāva+ca+ima |
| catassopi | 40 | catasso+api | catu+api |
| amhākampi | 36 | amhākaṃ+api | ahaṃ+api |
| ahudeva | 33 | ahu+eva | hoti+eva |
| tadamināpetaṃ | 32 | ta+aminā+api+eta | ta+ima+api+eta |
| bhagavatāti | 31 | bhagavatā+iti | bhagavant+iti |
| kareyyāti | 31 | kareyya+iti | karoti+iti |
| māhu | 29 | ma+ahu | ma+hoti |
| noāsavā | 29 | na+āsa+vā | na+atthi+vā |
| pañcatiṃsa | 28 | pañca+tiṃsa | pañca+tiṃsā |
| dammīti | 27 | dammi+iti | dadāti+iti |
| jhānantarikāti | 26 | jhā+ānantarika+iti | jhāyati+ānantarika+iti |
| taveva | 26 | tava+eva | tvaṃ+eva |
| gacchāvuso | 24 | gaccha+āvuso | gacchati+āvuso |
| panamhākaṃ | 24 | pana+amhākaṃ | pana+ahaṃ |
| suññamidaṃ | 24 | suñña+idaṃ | suñña+ima |
| itipidaṃ | 23 | iti+api+idaṃ | iti+api+ima |
| idamatthajotakānī | 21 | idaṃ+atthajotaka+ī | ima+atthajotaka+ī |
| idamettha | 20 | idaṃ+ettha | ima+ettha |
| idampāhaṃ | 20 | idaṃ+api+aha | ima+api+aha |
| laddhamidaṃ | 20 | laddha+idaṃ | laddha+ima |

## Rule `free`: top 50 types whose lemma changed

| Form | Tokens | Before (lemma, pos) | After (lemma, pos) |
|---|---:|---|---|
| pe | 41,575 | pa (adj) | pāti (pr) |
| vā | 33,918 | va (letter) | vā (ind) |
| ahaṃ | 3,072 | aha (nt) | ahaṃ (pron) |
| kathaṃ | 2,405 | katha (adj) | kathaṃ (ind) |
| paññā | 1,811 | pañña (adj) | paññā (fem) |
| mā | 1,785 | ma (ve) | mā (ind) |
| ce | 1,660 | ca (letter) | ce (ind) |
| dānaṃ | 1,166 | da (letter) | dāna (nt) |
| saññā | 1,122 | sañña (adj) | saññā (fem) |
| vācāya | 1,073 | vāca (adj) | vācā (fem) |
| cetanā | 1,061 | cetana (adj) | cetanā (fem) |
| paññāya | 991 | pañña (adj) | paññā (fem) |
| ṭhānaṃ | 879 | ṭha (adj) | ṭhāna (nt) |
| ito | 805 | ita (pp) | ima (pron) |
| sayaṃ | 784 | saya (adj) | sayanta (prp) |
| abhiññā | 713 | abhiñña (adj) | abhiññā (fem) |
| mano | 661 | mana (adj) | manas (masc) |
| re | 608 | ra (letter) | re (ind) |
| dāni | 510 | da (adj) | dāni (ind) |
| vācaṃ | 486 | vāca (adj) | vācā (fem) |
| ādāya | 467 | āda (adj) | ādāya (ger) |
| abhiññāya | 432 | abhiñña (adj) | abhiññā (fem) |
| ve | 432 | va (letter) | vāti (pr) |
| vācato | 343 | vāca (adj) | vācā (fem) |
| kathāya | 340 | katha (adj) | kathā (fem) |
| vācā | 323 | vāca (adj) | vācā (fem) |
| saññaṃ | 311 | sañña (adj) | saññā (fem) |
| saññāya | 311 | sañña (adj) | saññā (fem) |
| jānaṃ | 286 | ja (adj) | jānanta (prp) |
| mānaṃ | 276 | ma (ve) | māna (masc) |
| jivhā | 273 | jivha (adj) | jivhā (fem) |
| gato | 271 | ga (adj) | gata (pp) |
| brūhi | 261 | brū (root) | brūti (pr) |
| hīnaṃ | 247 | hi (ve) | hīna (pp) |
| jivhāya | 243 | jivha (adj) | jivhā (fem) |
| passa | 243 | pa (adj) | passa (nt) |
| pariññāya | 224 | pariñña (adj) | pariññā (fem) |
| jānato | 216 | jāna (adj) | jānanta (prp) |
| udānaṃ | 210 | uda (nt) | udāna (masc) |
| jino | 205 | ji (adj) | jina (masc) |
| kattā | 188 | katta (pp) | kattar (masc) |
| ciraṃ | 178 | cira (adj) | ciraṃ (ind) |
| paññaṃ | 170 | pañña (adj) | paññā (fem) |
| icchā | 141 | iccha (adj) | icchanta (prp) |
| dehi | 132 | da (letter) | deti (pr) |
| jivhaṃ | 122 | jivha (adj) | jivhā (fem) |
| manaṃ | 110 | mana (adj) | manas (masc) |
| māse | 108 | ma (ve) | māsa (masc) |
| kathā | 103 | katha (adj) | kathā (fem) |
| tejo | 94 | teja (adj) | tejas (masc) |

### Rule `free`: top 50 sandhi/compound types whose components changed

| Form | Tokens | Before | After |
|---|---:|---|---|
| manavā | 2 | mana+vā | manas+vā |
| māvaca | 2 | ma+va+ca | mā+va+ca |
| hanātu | 1 | hana+tu | hananta+tu |

### Rule `free`: top 20 types whose pos alone changed

| Form | Tokens | Lemma | Before pos | After pos |
|---|---:|---|---|---|
| hetu | 3,979 | hetu | adj | masc |
| hetuṃ | 815 | hetu | adj | masc |
| hetussa | 760 | hetu | adj | masc |
| hetū | 713 | hetu | adj | masc |
| ārāme | 628 | ārāma | adj | masc |
| kāmehi | 559 | kāma | adj | masc |
| vitthārena | 491 | vitthāra | adj | masc |
| kāmā | 475 | kāma | adj | masc |
| saha | 397 | saha | adj | ind |
| kāmesu | 360 | kāma | adj | masc |
| kāme | 314 | kāma | adj | masc |
| mahato | 299 | maha | root | adj |
| attato | 295 | atta | adj | nt |
| care | 274 | cara | adj | masc |
| anto | 243 | anta | adj | masc |
| mānasaṃ | 187 | mānasa | adj | nt |
| vitthāro | 187 | vitthāra | adj | masc |
| suddhāvāsānaṃ | 178 | suddhāvāsa | masc | adj |
| hāro | 168 | hāra | adj | masc |
| ārāmaṃ | 166 | ārāma | adj | masc |

## Rule `priors`: top 50 types whose lemma changed

| Form | Tokens | Before (lemma, pos) | After (lemma, pos) |
|---|---:|---|---|
| bhante | 9,255 | bhanta (pp) | bhavant (masc) |
| ayaṃ | 8,235 | aya (masc) | ima (pron) |
| bhikkhū | 6,303 | bhikkhi (aor) | bhikkhu (masc) |
| nikāya | 3,413 | nika (masc) | nikāya (masc) |
| āyasmā | 3,409 | āya (masc) | āyasmant (masc) |
| tvaṃ | 2,855 | tumha (pron) | tvaṃ (pron) |
| paraṃ | 2,251 | para (pron) | paraṃ (ind) |
| yathābhūtaṃ | 1,980 | yathābhūta (adj) | yathābhūtaṃ (ind) |
| paṭhamaṃ | 1,819 | paṭhama (ordin) | paṭhamaṃ (ind) |
| tathā | 1,668 | tatha (adj) | tathā (ind) |
| sati | 1,588 | sati (fem) | santa (prp) |
| ajjhattaṃ | 1,364 | ajjhatta (adj) | ajjhattaṃ (ind) |
| saccaṃ | 1,319 | sacca (nt) | saccaṃ (ind) |
| sammā | 1,256 | samma (nt) | sammā (ind) |
| pubbe | 1,238 | pubba (adj) | pubbe (ind) |
| bhikkhuṃ | 1,150 | bhikkhi (aor) | bhikkhu (masc) |
| vo | 1,131 | tumha (pron) | tvaṃ (pron) |
| catutthaṃ | 1,125 | catuttha (ordin) | catutthaṃ (ind) |
| bahiddhā | 1,076 | bahiddha (adj) | bahiddhā (ind) |
| tatiyaṃ | 1,052 | tatiya (ordin) | tatiyaṃ (ind) |
| paṭipadā | 1,047 | paṭipada (nt) | paṭipadā (fem) |
| satthā | 956 | sattha (masc) | satthar (masc) |
| santike | 950 | santika (adj) | santike (ind) |
| tumhe | 947 | tumha (pron) | tvaṃ (pron) |
| arahato | 895 | araha (adj) | arahant (masc) |
| bhavaṃ | 880 | bhava (masc) | bhavant (masc) |
| sato | 854 | sa (pron) | santa (prp) |
| taṇhā | 819 | taṇha (adj) | taṇhā (fem) |
| assa | 792 | assa (masc) | ima (pron) |
| sayaṃ | 784 | sayanta (prp) | sayaṃ (ind) |
| nāgasena | 705 | nāgasa (masc) | nāgasena (masc) |
| anagāriyaṃ | 668 | anagāriya (nt) | anagāriyā (fem) |
| arahā | 653 | araha (adj) | arahant (masc) |
| saddhā | 632 | saddha (adj) | saddhā (fem) |
| āyatiṃ | 603 | āyati (fem) | āyatiṃ (ind) |
| pacchā | 540 | paccha (adj) | pacchā (ind) |
| alaṃ | 523 | ala (masc) | alaṃ (ind) |
| chando | 516 | chanda (masc) | chandas (masc) |
| arahaṃ | 514 | araha (adj) | arahant (masc) |
| atthiyā | 504 | atthiya (adj) | atthī (adj) |
| aṭṭhamaṃ | 491 | aṭṭhama (ordin) | aṭṭhamaṃ (ind) |
| vitthārena | 491 | vitthāra (masc) | vitthārena (ind) |
| vijjā | 419 | vijjanta (prp) | vijjā (fem) |
| satimā | 412 | satima (adj) | satimant (adj) |
| pure | 393 | pura (nt) | pure (ind) |
| dīgharattaṃ | 388 | dīgharatta (nt) | dīgharattaṃ (ind) |
| anulomaṃ | 381 | anuloma (adj) | anulomaṃ (ind) |
| sikkhā | 376 | sikkhanta (prp) | sikkhā (fem) |
| niccaṃ | 365 | nicca (adj) | niccaṃ (ind) |
| adhammena | 363 | adhamma (masc) | adhammena (ind) |

### Rule `priors`: top 50 sandhi/compound types whose components changed

| Form | Tokens | Before | After |
|---|---:|---|---|
| yassa | 5,696 | ya+assa | ya+ima |
| caparaṃ | 1,469 | ca+para | ca+paraṃ |
| kathañca | 954 | katha+ca | kathaṃ+ca |
| kathañhi | 873 | katha+hi | kathaṃ+hi |
| ayampi | 696 | aya+api | ima+api |
| nonatthiyā | 689 | ahaṃ+na+atthiya | ahaṃ+na+atthī |
| tassuddānaṃ | 659 | ta+udda | ta+uddāna |
| nāhaṃ | 550 | na+aha | na+ahaṃ |
| evamassa | 462 | evaṃ+assa | evaṃ+ima |
| tatiyampi | 412 | tatiya+api | tatiyaṃ+api |
| yannūnāhaṃ | 412 | ya+nūna+aha | ya+nūna+ahaṃ |
| cassa | 377 | ca+assa | ca+ima |
| natthiyā | 362 | na+atthiya | na+atthī |
| yenāyasmā | 347 | ya+āya | ya+āyasmant |
| parañca | 344 | para+ca | paraṃ+ca |
| pattacīvaramādāya | 309 | patta+cīvara+āda | patta+cīvara+ādāya |
| nānākkhaṇikā | 307 | na+ikkhaṇika | na+ikkhaṇikā |
| khvāhaṃ | 306 | kho+aha | kho+ahaṃ |
| sohaṃ | 295 | ta+aha | ta+ahaṃ |
| panassa | 283 | pana+assa | pana+ima |
| tamahaṃ | 282 | ta+aha | ta+ahaṃ |
| vāpi | 258 | va+api | ve+api |
| ahampi | 257 | aha+api | ahaṃ+api |
| panāhaṃ | 251 | pana+aha | pana+ahaṃ |
| yvāyaṃ | 250 | ya+aya | ya+ima |
| ṭhānametaṃ | 222 | ṭha+eta | ṭhānaṃ+eta |
| vāti | 214 | va+iti | vā+iti |
| pubbeva | 211 | pubba+eva | pubbe+eva |
| nesohamasmi | 193 | na+eta+aha+atthi | na+eta+ahaṃ+atthi |
| ayameva | 167 | aya+eva | ima+eva |
| cāhaṃ | 164 | ca+aha | ca+ahaṃ |
| ayamāyasmā | 163 | aya+āya | ima+āyasmant |
| cāyaṃ | 161 | ca+aya | ca+ima |
| tissa | 158 | iti+assa | iti+ima |
| esohamasmi | 156 | eta+aha+atthi | eta+ahaṃ+atthi |
| iccāyasmā | 156 | iti+āya | iti+āyasmant |
| idhāhaṃ | 153 | idha+aha | idha+ahaṃ |
| ahañhi | 140 | aha+hi | ahaṃ+hi |
| saccikaṭṭhaparamatthenā | 140 | saccikaṭṭha+para+atthena | saccikaṭṭha+paraṃ+atthena |
| assasissāmī | 139 | assa+sāmī | assati+sāmī |
| sammadeva | 139 | samma+eva | sammā+eva |
| nacirasseva | 137 | na+cira+eva | na+cirassa+eva |
| khvassa | 136 | kho+assa | kho+ima |
| ayañca | 135 | aya+ca | ima+ca |
| yamahaṃ | 135 | ya+aha | ya+ahaṃ |
| idamassa | 134 | ima+assa | ima+ima |
| panāyaṃ | 128 | pana+aya | pana+ima |
| nāssa | 122 | na+assa | na+ima |
| anulomampi | 119 | anuloma+api | anulomaṃ+api |
| sāyaṃ | 119 | ta+aya | ta+ima |

### Rule `priors`: top 20 types whose pos alone changed

| Form | Tokens | Lemma | Before pos | After pos |
|---|---:|---|---|---|
| pati | 61 | pati | aor | masc |
| alattha | 57 | alattha | aor | abs |
| avadhi | 27 | avadhi | aor | masc |
| patiṃ | 26 | pati | aor | masc |
| passi | 21 | passi | aor | masc |
| patī | 11 | pati | aor | masc |
| nibbattiṃ | 9 | nibbatti | fem | aor |
| pāyāsiṃ | 7 | pāyāsi | aor | masc |
| hari | 6 | hari | aor | masc |
| abhivaḍḍhi | 5 | abhivaḍḍhi | aor | fem |
| avadhī | 5 | avadhi | aor | masc |
| avadhiṃ | 2 | avadhi | aor | masc |
| nibbattī | 2 | nibbatti | fem | aor |
| abhivaḍḍhiṃ | 1 | abhivaḍḍhi | aor | fem |
| passiṃ | 1 | passi | aor | masc |
| patin | 1 | pati | aor | masc |
| pāti | 1 | pāti | fem | pr |

## Rule `overrides`: top 50 types whose lemma changed

| Form | Tokens | Before (lemma, pos) | After (lemma, pos) |
|---|---:|---|---|
| ti | 50,520 | ti (card) | iti (ind) |
| pe | 41,575 | pāti (pr) | peyyāla (nt) |
| sati | 1,588 | santa (prp) | sati (fem) |
| sato | 854 | santa (prp) | sata (pp) |
| chando | 516 | chandas (masc) | chanda (masc) |
| ve | 432 | vāti (pr) | ve (ind) |
| chandaṃ | 323 | chandas (masc) | chanda (masc) |
| pare | 259 | pāti (pr) | para (pron) |
| satiyā | 161 | santa (prp) | sati (fem) |
| sante | 141 | santa (prp) | atthi (pr) |
| satiṃ | 135 | santa (prp) | sati (fem) |
| chandassa | 51 | chandas (masc) | chanda (masc) |
| chandā | 41 | chandas (masc) | chanda (masc) |
| satānaṃ | 28 | santa (masc) | sata (pp) |
| petaṃ | 26 | peti (pr) | peta (pp) |
| saṃ | 13 | santa (prp) | siyā (opt) |
| chande | 10 | chandas (masc) | chanda (masc) |
| chandasā | 9 | chandas (masc) | chanda (masc) |
| chandena | 8 | chandas (masc) | chanda (masc) |
| chandaso | 7 | chandas (masc) | chanda (masc) |
| pante | 7 | pāti (pr) | panta (adj) |
| chandan | 5 | chandas (masc) | chanda (masc) |
| satīhi | 4 | santa (prp) | sati (fem) |
| satīnaṃ | 1 | santa (prp) | sati (fem) |

### Rule `overrides`: top 50 sandhi/compound types whose components changed

| Form | Tokens | Before | After |
|---|---:|---|---|
| santeke | 49 | santa+ka | atthi+ka |
| satiñca | 20 | santa+ca | sati+ca |
| chandañca | 19 | chandas+ca | chanda+ca |
| satiāyatane | 19 | santa+āyatana | sati+āyatana |
| ottappitabbena | 14 | ottappi+ta+vena | ottappi+ta+va |
| saccappaṭivedho | 12 | santa+appaṭivedha | sati+appaṭivedha |
| akkusaloti | 10 | na+kusala+ti | na+kusala+iti |
| satīti | 10 | santa+iti | sati+iti |
| saticariyā | 9 | santa+cariyā | sati+cariyā |
| samphalan | 7 | santa+phala | siyā+phala |
| kissati | 6 | ka+ti | ka+iti |
| parepi | 6 | pāti+api | para+api |
| saccānulomikaṃ | 6 | santa+ānulomika | sati+ānulomika |
| satisampannañca | 6 | santa+sampanna+ca | sati+sampanna+ca |
| yathāgatigamanapathamatthakaṃ | 6 | yathāgati+gamana+pāti+matthaka | yathāgati+gamana+patha+matthaka |
| bhavacchando | 5 | bhavati+chandas | bhavati+chanda |
| nibbattayati | 5 | nir+vattayanta+ti | nir+vattayanta+iti |
| saccaṭṭho | 5 | santa+aṭṭha | sati+aṭṭha |
| saccārammaṇaññeva | 5 | santa+ārammaṇa+eva | sati+ārammaṇa+eva |
| sampaggaṇhāti | 5 | santa+apaggaṇhā+ti | siyā+apaggaṇhā+iti |
| satimābhinande | 5 | santa+abhinandati | sati+abhinandati |
| upalakkhayitvāti | 5 | upalakkheti+ti | upalakkheti+iti |
| vītivattayīti | 5 | vīta+iva+tvaṃ+ti | vīta+iva+tvaṃ+iti |
| chandoti | 4 | chandas+iti | chanda+iti |
| nevācinati | 4 | na+cinanta+ti | na+cinanta+iti |
| pantañca | 4 | pāti+ca | panta+ca |
| pavīsati | 4 | pavisati+ti | pavisati+iti |
| sampakkhandanalakkhaṇā | 4 | santa+apakkha+inda+anala+kkhaṇā | siyā+apakkha+inda+anala+kkhaṇā |
| sañcetaniyaṃ | 4 | santa+cetas+niya | siyā+cetas+niya |
| vibhāvīyati | 4 | vibhoti+vīyati+ti | vibhoti+vīyati+iti |
| ālimpīyati | 4 | āli+apiya+ti | āli+apiya+iti |
| bhavachando | 3 | bhavati+chandas | bhavati+chanda |
| chandañce | 3 | chandas+ca | chanda+ca |
| chandāgamanaṃ | 3 | chandas+gamana | chanda+gamana |
| cittasampakkhandanatāya | 3 | citta+santa+apakkha+inda+nata | citta+siyā+apakkha+inda+nata |
| ekacchandā | 3 | eka+chandas | eka+chanda |
| nonīvaraṇādhipati | 3 | na+nīvaraṇa+adhipa+ti | na+nīvaraṇa+adhipa+iti |
| noparāmāsādhipati | 3 | na+parāmāsa+adhipa+ti | na+parāmāsa+adhipa+iti |
| noupādādhipati | 3 | na+upādā+adhipa+ti | na+upādā+adhipa+iti |
| noupādānādhipati | 3 | na+upādāna+adhipa+ti | na+upādāna+adhipa+iti |
| paribhogacchando | 3 | paribhoga+chandas | paribhoga+chanda |
| pariyesanacchando | 3 | pariyesanā+chandas | pariyesanā+chanda |
| paṭilābhacchando | 3 | paṭilābha+chandas | paṭilābha+chanda |
| saccārammaṇā | 3 | santa+ārammaṇa | sati+ārammaṇa |
| sambujjhitabbaṃ | 3 | santa+bujjhitabba | siyā+bujjhitabba |
| sannidhicchando | 3 | sannidhi+chandas | sannidhi+chanda |
| santepi | 3 | santa+api | atthi+api |
| satinimittānaṃ | 3 | santa+nimitta | sati+nimitta |
| saṃviruhitvā | 3 | santa+viruhati+itvā | siyā+viruhati+itvā |
| saṅklesamattano | 3 | santa+klesa+atta | siyā+klesa+atta |

### Rule `overrides`: top 20 types whose pos alone changed

| Form | Tokens | Lemma | Before pos | After pos |
|---|---:|---|---|---|
| pāti | 1 | pāti | pr | fem |

<!-- END GENERATED -->
