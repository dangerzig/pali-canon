# Lemmatizer v2: what changed, and how much

Branch `lemmatizer-v2`, DPD v0.4.20261026. Written 2026-11-19 for the LRE
revision; v2 is to be frozen by 29 Nov 2026, before the blind evaluation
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
     margin keeps 331 types (12,253 tokens) at DPD's order that bare argmax
     would have moved.
   - Ties, and lemmas never seen, go to DPD order. Within the chosen lemma,
     DPD's first reading gives pos and root.
   - The table is `data/lemmatizer/lemma_priors_v2.json`: 48,464 lemmas,
     estimated from 2,514,596 free-standing tokens of which 482,445 are
     ambiguous (5,455 ambiguous candidate sets), converged in 6,159 rounds
     (stop when no mass moves by 0.001 tokens), sha256
     `b25032dfc6a84387bfd5883ccc7201b568b015425cbe4d6f22ca8c551acace27` over the
     canonical JSON of the priors. The lemmatizer verifies the checksum on load.
     `lemmatize_canon.py --estimate-priors` rebuilds it; the run is
     deterministic (types and sets are visited in sorted order; masses are
     rounded to 0.001).
   - DPD's `ebt_count` is not used: it counts a spelling, not a lemma.
4. **Overrides** (`overrides`, `READING_OVERRIDES`), each with its reason in
   the code, for forms counts cannot settle:
   - ti, tī -> iti: the quotative clitic cut off by the tokenizer at a closing
     quotation mark (dhammo’ti). DPD's readings are the numeral stem, ti 2
     "in comps, abbrev of iti", and a verbal ending; the deconstructor already
     gives iti for host + ti splits.
   - pe -> peyyāla: the editorial abbreviation for elided repetition; none of
     DPD's readings of the spelling is right.
   - ve -> ve: the emphatic particle has only its own count as evidence and
     ties with vāti within the margin.
   - sati, satiṃ, satiyā -> sati (fem): every form of sati "mindfulness" is
     also a form of santa, the participle of atthi, so counts cannot separate
     them and EM gives all to santa. Both uses are frequent (sati upaṭṭhitā vs
     imasmiṃ sati); only context can decide, so v2 keeps DPD's first reading,
     as v1 did.

The existing audited behaviour is unchanged: the quotative and homograph
logic (`_select_deconstruction`, Bug A, the -nti rule) runs before any of
this, and Bug B (present-verb citation forms) takes precedence over Rule 3.
The full quotative test file passes unchanged.

**Ambiguity is now recorded.** A free-standing token whose readings (after
Rules 1 and 2) include more than one lemma gets `lemma_alternatives`, the
other candidate lemmas. 482,508 tokens (16.9%; 7,599 types) carry it. The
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

2,834 types and 329,797 tokens (11.58% of tokens) change top-level lemma from
v1 to v2; 57,311 more tokens change only in the lemmas of their sandhi or
compound components (Rules 1 and 3 also apply to components, without Rule 2).
By rule (tables below; each change is attributed to the first rule that made
it):

| Rule | Types | Tokens (lemma) |
|---|---:|---:|
| 1 forms | 201 | 50,049 |
| 2 free | 411 | 109,138 |
| 3 priors | 2,272 | 124,127 |
| overrides | 13 | 94,862 |

The override row is dominated by ti -> iti (50,520) and pe -> peyyāla
(41,575; Rule 2 had moved pe from pa to pāti, and the override fixes that).
Its other rows are knock-on effects through the priors: once pe and sati
anchor their own lemmas, pāti and santa lose mass, so pare returns to para
and petaṃ to peta.

By decision, over all corpus tokens: 1,935,902 are decided by DPD order with
only one lemma left (or no priors), 360,404 by Rule 3 agreeing with DPD's
order, 122,041 by Rule 3 moving away from it, 94,411 by an override, and 1,838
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

### Flagged for Dan

These are the changes I am least sure of. None is unambiguous in context;
some are DPD conventions you may prefer to keep or undo.

1. **ti -> iti** (50,520 tokens) is a convention change: the free-standing
   quotative now has the same lemma as the deconstructor's host + iti splits
   and the treebank, but top-lemma tables in the paper will show iti, not ti.
   The particle-split path (`SANDHI_PARTICLES`, part of the 195 particle-split
   types) still records a trailing ti as lemma ti; I left it alone, but it
   could be changed to iti for consistency.
2. **pe -> peyyāla** (41,575): removes a high-frequency non-word from lemma
   counts in a new way; if the paper's frequency analyses should drop
   peyyāla entirely, that is a filter, not a lemma choice.
3. **bhante -> bhavant** (9,255): DPD's form headword says "voc sg & pl of
   bhavant"; v1 had bhanta "wandering" (pp of bhamati), which is wrong. Many
   grammars treat bhante as from bhadanta. v2 follows DPD.
4. **Ordinal and other adverbs**: paṭhamaṃ, dutiyaṃ (kept by the margin),
   tatiyaṃ, catutthaṃ -> the indeclinables paṭhamaṃ etc. In counting
   formulas ("dutiyampi", "tatiyampi") that is right; where they modify a
   noun (paṭhamaṃ jhānaṃ) the ordinal is right. Context-dependent.
5. **sato** (854) v1 sa (pron, wrong) -> santa (prp). Most tokens are
   probably sata "mindful" (sato sampajāno), which is also among the
   readings; neither version gets it.
6. **chando/chandaṃ -> chandas** (839): DPD lists chandas 2.1 "desire" (mano
   group) beside chanda; v2 now splits one word across two lemma spellings.
   (rasa/rasas and vaya/vayas, which would do the same, are held at DPD's
   order by the margin.)
7. **assa** (792) v1 assa "horse" -> ima (gen/dat). Better on average (assa
   is mostly "of this" or the optative "would be"), but not always.
8. **ito** (805) -> ima (v1 ita, "gone", an in-comps pp). DPD also has ito as
   an adverb; the treebank lemmatizes it ito (or eti).
9. **tvaṃ, tumhe, vo, tuvaṃ** -> tvaṃ (v1 tumha). The 2nd-person pronoun now
   has the lemma tvaṃ (DPD lists both tumha and tvaṃ), parallel to ahaṃ for
   the 1st person.
10. **The sati family** is held at sati by override; the cost is the 20
    locative absolutes in DN 14 and their parallels.
11. **no** stays ahaṃ (pronoun) although DPD's no 1.x is the negative and
    interrogative particle; in the Abhidhamma "no" is mostly the negative.
    Context-dependent; recorded in lemma_alternatives.

## Out of scope (for the paper's error analysis)

Context-dependent choices that type-level lemmatization cannot make: sati as
the locative absolute of atthi ("imasmiṃ sati"), no as negative vs pronoun,
sato as sata vs santa, ordinals vs their adverbs, va as eva vs iva, and
vocative vs other uses. The `lemma_alternatives` field marks these tokens, so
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
| overrides | 13 | 94,862 | 144 | 351 | 1 | 1 |

Net v1 -> v2: 2,834 types / 329,797 tokens change top-level lemma (11.58% of tokens); 57,311 further tokens change only in their component lemmas. (Per-rule rows can sum to more than the net figure where a later rule changes a type again.)

## Ambiguity recorded in v2

Tokens with `lemma_alternatives`: 482,508 (16.9%), 7,599 types.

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
| sato | 854 | sa (pron) | santa (prp) |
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
| ve | 432 | vāti (pr) | ve (ind) |
| pare | 259 | pāti (pr) | para (pron) |
| satiyā | 161 | santa (prp) | sati (fem) |
| sante | 141 | santa (prp) | atthi (pr) |
| satiṃ | 135 | santa (prp) | sati (fem) |
| petaṃ | 26 | peti (pr) | peta (pp) |
| saṃ | 13 | santa (prp) | siyā (opt) |
| pante | 7 | pāti (pr) | panta (adj) |
| satīhi | 4 | santa (prp) | sati (fem) |
| satīnaṃ | 1 | santa (prp) | sati (fem) |

### Rule `overrides`: top 50 sandhi/compound types whose components changed

| Form | Tokens | Before | After |
|---|---:|---|---|
| santeke | 49 | santa+ka | atthi+ka |
| satiñca | 20 | santa+ca | sati+ca |
| satiāyatane | 19 | santa+āyatana | sati+āyatana |
| ottappitabbena | 14 | ottappi+ta+vena | ottappi+ta+va |
| saccappaṭivedho | 12 | santa+appaṭivedha | sati+appaṭivedha |
| satīti | 10 | santa+iti | sati+iti |
| saticariyā | 9 | santa+cariyā | sati+cariyā |
| samphalan | 7 | santa+phala | siyā+phala |
| parepi | 6 | pāti+api | para+api |
| saccānulomikaṃ | 6 | santa+ānulomika | sati+ānulomika |
| satisampannañca | 6 | santa+sampanna+ca | sati+sampanna+ca |
| yathāgatigamanapathamatthakaṃ | 6 | yathāgati+gamana+pāti+matthaka | yathāgati+gamana+patha+matthaka |
| saccaṭṭho | 5 | santa+aṭṭha | sati+aṭṭha |
| saccārammaṇaññeva | 5 | santa+ārammaṇa+eva | sati+ārammaṇa+eva |
| sampaggaṇhāti | 5 | santa+apaggaṇhā+ti | siyā+apaggaṇhā+ti |
| satimābhinande | 5 | santa+abhinandati | sati+abhinandati |
| pantañca | 4 | pāti+ca | panta+ca |
| sampakkhandanalakkhaṇā | 4 | santa+apakkha+inda+anala+kkhaṇā | siyā+apakkha+inda+anala+kkhaṇā |
| sañcetaniyaṃ | 4 | santa+cetas+niya | siyā+cetas+niya |
| cittasampakkhandanatāya | 3 | citta+santa+apakkha+inda+nata | citta+siyā+apakkha+inda+nata |
| saccārammaṇā | 3 | santa+ārammaṇa | sati+ārammaṇa |
| sambujjhitabbaṃ | 3 | santa+bujjhitabba | siyā+bujjhitabba |
| santepi | 3 | santa+api | atthi+api |
| satinimittānaṃ | 3 | santa+nimitta | sati+nimitta |
| saṃviruhitvā | 3 | santa+viruhati+itvā | siyā+viruhati+itvā |
| saṅklesamattano | 3 | santa+klesa+atta | siyā+klesa+atta |
| sabbavākyapathātīto | 2 | sabba+vākya+pāti+atīta | sabba+vākya+patha+atīta |
| saccādi | 2 | santa+ādi | sati+ādi |
| saccānulomikacittena | 2 | santa+ānulomika+citta | sati+ānulomika+citta |
| sampabhāsati | 2 | santa+apa+bhāsati | siyā+apa+bhāsati |
| sampadālessāmi | 2 | santa+apa+dala+ssāmi | siyā+apa+dala+ssāmi |
| sampakkhandati | 2 | santa+apakkha+inda+ti | siyā+apakkha+inda+ti |
| sampamathitā | 2 | santa+apa+mathita | siyā+apa+mathita |
| sampamussati | 2 | santa+apa+mussati | siyā+apa+mussati |
| sampamuyhanti | 2 | santa+apa+muyhati | siyā+apa+muyhati |
| sampaṭipādiyitvā | 2 | santa+apaṭi+padī+itvā | siyā+apaṭi+padī+itvā |
| sandhūmāyanti | 2 | santa+dhūmāyati | siyā+dhūmāyati |
| satiparibandhānaṃ | 2 | santa+paribandha | sati+paribandha |
| satiārakkhena | 2 | santa+ārakkha | sati+ārakkha |
| saṃviditvā | 2 | santa+viditvā | siyā+viditvā |
| saṃvisaṭṭho | 2 | santa+visaṭṭha | siyā+visaṭṭha |
| saṅkalahaṃ | 2 | santa+kalaha | siyā+kalaha |
| abhijānantasatipañha | 1 | abhijānanta+santa+pañha | abhijānanta+sati+pañha |
| abhijānantasatipañho | 1 | abhijānanta+santa+pañha | abhijānanta+sati+pañha |
| accantapemānugatassa | 1 | accanta+pāti+anugata | accanta+pema+anugata |
| anurakkhisaṃ | 1 | anurakkhi+santa | anurakkhi+siyā |
| atisantepi | 1 | ati+santa+api | ati+atthi+api |
| buddhaguṇasatipaṭilābhapañha | 1 | buddhaguṇa+santa+paṭilābha+pañha | buddhaguṇa+sati+paṭilābha+pañha |
| buddhaguṇasatipaṭilābhapañho | 1 | buddhaguṇa+santa+paṭilābha+pañha | buddhaguṇa+sati+paṭilābha+pañha |
| buddhapemagatāsayaṃ | 1 | buddha+pāti+gata+sayaṃ | buddha+pema+gata+sayaṃ |

### Rule `overrides`: top 20 types whose pos alone changed

| Form | Tokens | Lemma | Before pos | After pos |
|---|---:|---|---|---|
| pāti | 1 | pāti | pr | fem |

<!-- END GENERATED -->
