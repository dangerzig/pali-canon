# Lemmatizer v2: what changed, and how much

Branch `lemmatizer-v2`, DPD v0.4.20261026. Written 2026-11-19 for the LRE
revision (revised the same day to apply the decisions below); v2 is to be frozen by 29 Nov 2026, before the blind evaluation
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
   counts cannot settle. Items marked (decided) were decided on
   19 Nov 2026 on the questions this report first raised.
   - ti, tī -> iti, **everywhere** (decided): free-standing ti is the quotative
     clitic cut off by the tokenizer at a closing quotation mark
     (dhammo’ti); DPD's readings are the numeral stem, ti 2 "in comps,
     abbrev of iti", and a verbal ending. The deconstructor already gives iti
     for host + ti splits, and the particle-split path (`SANDHI_PARTICLES`)
     now records iti as well, so the clitic has a single lemma.
   - pe -> peyyāla (decided): the editorial abbreviation for elided repetition;
     none of DPD's readings of the spelling is right. These tokens also carry
     `"editorial": "peyyala"` (`EDITORIAL_MARKERS`), and the frequency and
     stats code leaves them out by default: `pali.vocab.Vocabulary` (and so
     `Canon.get_vocabulary`, the document-term matrices, and the R-package
     exports built from tokens) unless `include_editorial=True`, and the
     lemmatizer's `top_lemmas` statistics.
   - sato -> sata "mindful" (pp of sarati) (decided): DPD lists sato first as the
     pronoun sa, and Rule 3 by mass picks santa ("of one who is"); the usual
     sense is sata (sato sampajāno). santa and sa stay in
     `lemma_alternatives`.
   - chandas -> chanda, **every reading** (decided, `LEMMA_MERGES`): DPD lists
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

`compare_lemmas_v2.py` (a copy of the treebank comparison script
`compare_lemmas.py`, kept outside this repository, that takes the corpus checkout), 1,258 single words compared:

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

### Decisions (19 Nov 2026)

The first version of this report flagged the changes below. They were decided as follows:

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

## v2.5

Version 2.5 makes seven fixes from an independent code review of v2.4; it is the last lemmatizer version. The fixes are a new rule set, `V25_FIXES` = {`respell`, `variant_identity`, `names_agree`, `agent_subject`, `imperative_noun`, `assu_context`}, and `V25_RULES` = `V24_RULES` − {`variants`} + `V25_FIXES` is the default. `--v24` (`V24_RULES`) with the v2.4 prior table reproduces v2.4 exactly (checked below). Tests: `TestV25Identity`, `TestV25Respell`, `TestV25Rules` in `tests/test_lemmatizer_v2.py` (`TestV24Rules` now runs on the v2.4 rule set). No rule keys on a text, segment, token position, or the passages named in the review; they are reported below only as checks. The held-out gold set and the blind evaluation sample were not opened, and DPD's example and source fields were not used (the new code reads `construction`, `meaning_1`/`meaning_2`, and the lookup grammar).

**Attribution is by ablation.** `scripts/v25_runs.py` lemmatizes the whole canon once per configuration: v2.5; v2.5 with each v2.5 rule switched off (for the variant redesign: the v2.4 design, merged readings and the v2.4 priors, with the other v2.5 rules on); and v2.5 with each rule family (a v2.4 rule and its v2.5 refinement) switched off, with its own re-estimated prior table where the family changes the EM candidate sets (verbforms, nana). `scripts/v25_changes.py` then attributes every changed token to each rule whose switching off gives back the old analysis. No change is left unattributed ("interaction" = 0). Fifteen tokens are restored by switching off either `respell` or `variant_identity` and are labelled `respell+variant_identity`; every other change is restored by exactly one rule. The respell row below counts only the respell-alone tokens (1,241); switching off respell restores 1,256. The four *asutavāditā* → *assutavāditar* tokens that v2.4 labelled "agent" are, by ablation, spelling merges (variants family).

### Summary

| Rule | What it does | Tokens (types) vs v2.4 | Family vs v2.3 | Precision |
|---|---|---:|---:|---|
| respell | variant groups applied only as a final respelling | 1,241 (181) | variants 4,291 (1,300) | 34/40 tokens changed vs v2.4 (seed 20261311); 40/40 respelled tokens keep their word (20261317); 40/40 groups (20261301) |
| variant_identity | identity guard on the groups | 15 (13) | (in variants) | 15/15 right lemma, no longer merged; 22 groups judged: 2 right removals |
| names_agree | agreement checks for names | 22 (12) | names 147 (38) | 19/22 (all); family 40/40 (20261321) |
| agent_subject | agent noun only with a masculine person as subject | 2 (2) | agent 394 (27) | 2/2 (all); family 40/40 (20261322) |
| imperative_noun | -ehi + vocative: noun test | 27 (4) | verbforms 369 (21) | 1/27 (all): fails, so the -ehi + vocative part is in effect dropped; family 38/40 (20261323) |
| assu_context | tear clues across segments, heat/stain adjectives | 4 (1) | assu 203 (2) | 4/4 (all); family 40/40 (20261324) |
| (nana, unchanged) | | 0 | nana 645 (22) | population identical to v2.4: v2.4's 40/40 (20261215) stands |
| **all** | | **1,311 (213)** | **6,049 (1,410)** (0.21% of 2,847,446) | |

Samples: `docs/lemmatizer_v25_precision_<rule>_<base>_seed<N>.tsv` (base v24 = tokens changed v2.4 → v2.5; v23 = the family's tokens changed v2.3 → v2.5), `docs/lemmatizer_v25_precision_variant_{groups,tokens}_seed<N>.tsv`, and `docs/lemmatizer_v25_identity_guard_changes.tsv`. Every v2.4 → v2.5 change, with its rule: `docs/lemmatizer_v25_all_changes.tsv`. Where a v2.5 rule changed fewer than 40 tokens, all were judged.

### Variants as a final respelling (`respell`)

- **Design.** In v2.4 the variant map rewrote readings in `_readings`, so merged spellings pooled their mass in the EM candidate sets and the prior table, and that moved unrelated homonyms. In v2.5 the readings, the candidate sets, the prior table, the type-level choice, and the context rules all work on DPD's own spellings, exactly as with no variant groups; `Lemmatizer._respell_tokens` then runs as the last step of each segment and respells the chosen lemma of every free token and component (and the lemma alternatives) to its group's canonical spelling. The word cache keeps DPD's spellings, so no later choice sees a respelled lemma.
- **Map.** A reading names a lemma and pos, not a headword, so the respelling is by (lemma, pos) (`load_respell_map`): it applies when DPD's *main* homonym of that lemma and pos (lowest homonym number) is a merged member of the group, and no headword of that lemma and pos is in another group. *saṃkilesa* (main homonym "defilement") is respelled *saṅkilesa*; *jāni* (main homonym jāni 1.1 "loss") is not respelled *janī*, although jāni 2.1 "wife" is in janī's group (a first version keyed on any homonym did respell it; the precision sample caught it). 1,527 (lemma, pos) keys.
- **No knock-ons, by construction, and checked.** The prior table estimated with the v2.5 rules is identical to the table estimated with v2.4 minus `variants` (sha256 `03c02bcc5086…15e7` both). Over the whole canon, the v2.5 corpus differs from v2.5 without variant groups in **4,291 tokens, and every one is a pure respelling**: same pos, same split, same number of components, and each changed lemma is the respelling map's image of the unmerged lemma (0 exceptions; `respell_purity` in the change summary). The v2.3 → v2.5 variants family is exactly these 4,291 tokens.
- **v2.4 → v2.5:** 1,241 tokens (181 types), of which **1,005 are v2.4 knock-ons undone** (the reading returns to the choice made without the merge) and 236 differ only in spelling (the map is now per main homonym, and the groups lost by the identity guard). The largest: *anagāriyaṃ* and its sandhi forms (≈700; back to DPD's *anagāriyā* fem from v2.4's *anagāriya* nt; both "homelessness", right either way); *sahasā*/*sahā* (64; back to v2.3's *sahas*, where v2.4's knock-on had happened to give the better *sahasā* ind and *saha*); *sadhammakusala-* (39; *sa* + *dhammakusala*); *upaṭṭhapenti* (23), *thīnaṃ* (18; back to *thī* "woman", worse), *khuddaṃ* (7; *khudda* "small", better, but also where it means hunger). Undoing a knock-on returns the v2.3 reading, so some v2.4 improvements that came only from the merge (*thīnaṃ*, *sahasā*, *dukhañcāpi*) are lost; that is the price of a merge that cannot move any choice.
- **Precision.** Tokens changed vs v2.4: **34/40** (seed 20261311): 3 are v2.4-right knock-ons undone (*dukhañcāpi*, *thīnan*, *khuddaṃ* "hunger"), 3 wrong in both versions (*nāṭakaṃ*, *viruhāpeti*, *paṭippassaddhaṭṭhena*). Respelled tokens (the variants rule's own effect): **40/40 keep the chosen word** (seed 20261317). This sample judges only whether the respelling preserves the word; it does not judge the rest of the analysis, and some sampled tokens keep a wrong split from before (*Sālakusumiyavaggo* with *mīyati*, *ekūposathikā* with an unlemmatized *ikā*). The one item first marked wrong, *kaliṅgesu* → *kāliṅga*, was corrected after review: DPD's *kāliṅga 1* (masc) is the country, as is *kaliṅga*. Groups: **40/40** of the 1,544 respelling groups of the v2.5 table (seed 20261301).
- **Known map errors (no corpus effect).** Two groups still join an individual with a group of the same name, which the identity review treats as different referents (it removed *sātāgira*/*sātāgirā* on that ground): *hemavata 1* "a daemon king" with *hemavatā* "a group of daemons", and *vessāmitta 2* "a daemon" with *vessāmittā* "a group of daemons". The construction test compares bases without endings, and the glosses share the name. No corpus token is respelled through either group (checked over all 4,291 respellings); they are left in the table and documented here.

### Variant identity guard (`variant_identity`)

- `variant_pair_reason(identity=True)` adds two tests (`scripts/build_lemma_variant_groups.py` writes the result to `data/lemmatizer/lemma_variant_groups_v25.json`; `--v24` rebuilds the v2.4 table byte for byte):
  - *Constituents* (`construction_parts`, `constructions_agree`): when both headwords have a DPD compound construction, the constituents must be equal after the spelling folds. Only lines that join words with "+" count; a line with a root (√) is a derivation (√kul + a / √kul + a + ya show how *kula* and *kulla* are formed, not different parts) and a line without "+" is a list of spellings. Allowed: a stem-final consonant (*catur*/*catu*, *etad*/*eta*), a finer split of the same letters (*thīnamiddha* + *nīvaraṇa* / *thina* + *middha* + *nīvaraṇa*; *na* > *a* + *manussa* / *amanussa*), a bare augment or linking vowel, and up to five letters of suffix more at the end (*agāra* + *iya* / *agāra* + \**iya*). *visabhāga* + *bādha* vs *visabhāga* + *ābādha* differ.
  - *Generic gloss words*: meanings that share only "various", "kinds", "of", "one", "who", "is", "being", "state", "act", "the" do not overlap ("various kinds of oppression" / "various kinds of illness").
- **Effect: 22 v2.4 groups change** (21 removed, 1 split), 1,602 → 1,581 groups; 15 corpus tokens change (*aññatrayogena*, *ālayārāma-*, *gaddūhanamatta-*, …), each now the token's own DPD spelling.
- **Judged each group** (`docs/lemmatizer_v25_identity_guard_changes.tsv`): **2 right removals** (*visabhāgabādha*/*visabhāgābādha*; *sātāgirā*, a group of daemons, vs *sātāgira*, one daemon) and **20 removals of true variants** that DPD analyses with different constituents (*ālaya* + *rāma*/*ārāma*, *aññatra* + *yoga*/*āyoga*, *koṭṭha* + *saya*/*āsaya*, *vījīya*/*bījiya*, a construction that omits *na* (*asaṃkilesika*), …). Three looser constituent tests were tried first; the strictest literal one removed 116 groups, nearly all true variants. The guard as specified is conservative: it costs 20 real merges (15 tokens in the corpus) to block one false group, which has no corpus tokens.

### Proper names (`names_agree`)

- *Agreement* (`_agreeing_name`): of DPD's name readings, the first is taken whose gender is one the surface form has (DPD analyses the form as that name in that gender) and which shares a case and number, and a gender when the noun shows the referent's sex (all its analyses masculine, or all feminine; a neuter *nagaraṃ* does not), with the noun of the phrase: the *āyasmant* form before it, the title noun after it, the noun after *nāma*, or, if none, a noun of the same case and number right before it (*mātā ca candimā nāma*). *sudhammā nāma janikā* and *saddhā nāma upāsikā* keep the feminine (no masculine monk). The case check is also the clause check: *pokkharaṇiyā rājā mahāsudassano* (a locative before a new nominative subject) shares no case with *rājā* and is not a name.
- *nāma*: as in v2.4, *nāma* must follow X directly. *Definitions* (`_is_explained`): "X nāma" is the Vinaya's word commentary when X (the same form, or another form of the same lemma) comes again after *nāma* in the segment or in the next segment (*visāṇaṃ nāma* / *yaṃ kiñci visāṇaṃ …*); then X is the defined word. To see the next segment, `lemmatize_segment` now receives the text of the segments before and after it.
- *Imperatives*: a name candidate DPD also analyses as an imperative 2nd sg, right before a word that can be a singular vocative, is the verb (*ciraṃ jīva gahapati*, *abhikkama gahapati*, *vasa brāhmaṇa*), unless the token's own lemma has twice the verb's prior mass (*ānanda bhikkhu*, *rājā rājā*: a first version made 130 *ānanda* tokens a verb; the run review caught it), and not before *nāma*.
- **22 tokens changed (12 types), all judged: 19/22.** Misses: *vasavattī nāma devaputto* (DPD's only name is the plural group; the adjective is not right either), *mātā ca candimā nāma* (wrong in both: DPD has only the masculine deity), *bhikkhu sikkhā sāmaṇera* (an abbreviated list, made an imperative). Family vs v2.3 (147 tokens): **40/40** (seed 20261321).

### Agent nouns (`agent_subject`)

- `_not_agent_subject`: the -tā form before a singular *hoti* is the participle when the word before it (skipping enclitics and *na*) is an agent in the instrumental plural (every noun/pronoun analysis instr or abl, one plural: *aññehi manussehi ñātā hoti*) or a feminine or neuter subject (a nominative singular noun/pronoun analysis, none masculine and none accusative: *bhittipi rakkhitā hoti*). Accusatives are excluded because a neuter in -aṃ is also the object (*dhūmaṃ kattā hoti*, *cārittaṃ āpajjitā hoti*), and singular instrumentals because they are mostly manner or company (*mettacittena bhāsitā hoti*, *janena kattā hoti*); a first version made both mistakes (22 tokens) and was caught in the run review.
- **2 tokens changed, both right** (*bhittipi rakkhitā*, *aññehi manussehi ñātā*). A woman as subject outside the clause (the subject in an earlier segment) is not detected. Family vs v2.3 (394 tokens): **40/40** (seed 20261322).

### -ehi imperatives before a vocative (`imperative_noun`)

- The test: before a vocative (not before *tvaṃ*), an -ehi form that DPD also analyses as the instrumental/ablative plural of a noun stays the noun (*kāmehi, bho gotama*). Bare *ehi* → *eti* is kept.
- **Result: it does not separate the cases.** Every -ehi form v2.4 made an imperative before a vocative has such a noun reading (*āgamehi*, *pasādehi*, *kappehi*, *kāmehi*), and 26 of the 27 are imperatives. The rule changes all 27 back to the noun: **1/27**. No other general test reached 95%. So, as the review required, the **-ehi + vocative part is dropped**: with this rule it changes nothing, and only -ehi before *tvaṃ* (13 *āgamehi* tokens) remains. 26 right imperatives are lost (*āgamehi samma/bhante/mahārāja/tāva …*, *pasādehi kokālika*, *kappehi samma*). Verbforms family vs v2.3 (369 tokens, now mostly *ehi*): **38/40** (seed 20261323; misses *kammantikathā* and *jarayetha*, prior knock-ons of the *ehi* override, wrong in v2.3 too).

### assu "tear" (`assu_context`)

- `_neighbour_tokens`: when the window of three words around bare *assu* runs past the segment, it continues into the neighbouring segments (Paṭisambhidāmagga and Milinda lists give one item per segment: *medo* / *assu* / *vasā*). *uṇha*, *samala* (heat, staining) and *khīra* (milk, listed with tears) are clues for the noun. Otherwise the optative stays.
- **4 tokens changed, all right** (mil3.1.1 *assu* alone in a body-part list, *assu abhiññeyyaṃ*, *assu khīrañca pabbataṃ*, *assu … samalaṃ uṇhaṃ*). Assu family vs v2.3 (203 tokens): **40/40** (seed 20261324).

### Checks of the cases named in the review

These are outcomes; no rule mentions them.

- **The 17 regressions, all right in v2.5** (each back to its v2.3 analysis): *mudhā* ×6 = *mudhā* ind; *sahassampi* ×2 and *sahassamapi* ×4 = *sahassa* + *api*; *khuddamācare* ×2 = *khudda* + *ācarati*; *khuddā vitakkā* = *khudda*; *ussukkaṃ na karī* = *kari* (aor); *vāsaṃ kappesahaṃ* = *kappeti* + *ahaṃ*.
- *visabhāgabādha*/*visabhāgābādha*: no longer a group (no corpus tokens).
- *Sudhammā nāma janikā* = *sudhammā* fem; *saddhā nāma upāsikā* = *saddhā* fem; *visāṇaṃ nāma* = *visāṇa* nt; *pokkharaṇiyā rājā mahāsudassano* = *pokkharaṇī*; *ciraṃ jīva gahapati* = *jīvati*. (Eight other *ciraṃ jīva* / *jīva tvaṃ* tokens keep v2.3's *jīva* nt: no name rule reaches them, and v2.4 did not change them.)
- *bhittipi rakkhitā hoti* = *rakkhita* pp; *aññehi manussehi ñātā hoti* = *ñāta* pp.
- *Kāmehi, bho gotama* = *kāma* (and, as above, so are the 26 imperatives).
- *assu khīrañca*, the Milinda and Paṭisambhidāmagga one-per-segment lists, *assu … samalaṃ uṇhaṃ*: *assu* "tear".
- *asutavāditā* ×4: attributed to variants (respelling), not agent.

### Top changed types

From `work/lemmatizer_v2/v25/changes_summary.json` (`scripts/v25_changes.py`); up to 10 types per rule.

#### v2.4 → v2.5, by v2.5 rule

*respell*

| Form | Tokens | v2.4 | v2.5 |
|---|---:|---|---|
| anagāriyaṃ | 668 | anagāriya/nt | anagāriyā/fem |
| sahasā | 45 | sahasā/ind | sahas/masc |
| sadhammakusalassa | 31 | sadhamma+kusalassa [saddhamma/masc, kusala/adj] | sa+dhammakusalassa [ta/pron, dhammakusala/adj] |
| upaṭṭhapenti | 23 | upaṭṭhāpeti/pr | upaṭṭhapeti/pr |
| agārasmānagāriyaṃ | 23 | agārasmā+anagāriyaṃ [agāra/nt, anagāriya/nt] | agārasmā+anagāriyaṃ [agāra/nt, anagāriyā/fem] |
| sahā | 19 | saha/ind | sahas/masc |
| thīnaṃ | 15 | thina/nt | thī/fem |
| ānītā | 13 | ānita/pp | ānīta/pp |
| anagāriyan | 11 | anagāriya/nt | anagāriyā/fem |
| vigayha | 11 | viggayha/ger | vigayha/ger |

*names_agree*

| Form | Tokens | v2.4 | v2.5 |
|---|---:|---|---|
| abhikkama | 10 | abhikkama/masc | abhikkamati/pr |
| thūṇaṃ | 2 | thūṇā/fem | thūṇa/masc |
| vasavattī | 1 | vasavattino/masc | vasavattī/adj |
| pokkharaṇiyā | 1 | pokkharaṇiyā/fem | pokkharaṇī/fem |
| sudhammā | 1 | sudhamma/masc | sudhammā/fem |
| sīlavā | 1 | sīlava/masc | sīlavant/adj |
| vasa | 1 | vasa/masc | vasati/pr |
| jīva | 1 | jīvā/fem | jīvati/pr |
| candimā | 1 | candima/masc | candimas/masc |
| sikkhā | 1 | sikkhā/fem | sikkhati/pr |

*imperative_noun*

| Form | Tokens | v2.4 | v2.5 |
|---|---:|---|---|
| āgamehi | 16 | āgameti/pr | āgama/masc |
| pasādehi | 9 | pasādeti/pr | pasāda/masc |
| kappehi | 1 | kappeti/pr | kappa/adj |
| kāmehi | 1 | kāmeti/pr | kāma/masc |

*variant_identity*

| Form | Tokens | v2.4 | v2.5 |
|---|---:|---|---|
| aññatrayogena | 2 | aññatrāyoga/adj | aññatrayoga/adj |
| ālayārāmataṃ | 2 | ālayārāma+taṃ [ālayarāma/adj, ta/pron] | ālayārāma+taṃ [ālayārāma/adj, ta/pron] |
| gaddūhanamattampi | 1 | gaddūhanamattaṃ+api [gadduhanamattaṃ/ind, api/ind] | gaddūhanamattaṃ+api [gaddūhanamattaṃ/ind, api/ind] |
| sūcimukhī | 1 | sucimukhī/fem | sūcimukhī/fem |
| asārādāni | 1 | asārada/adj | asārāda/adj |
| ālayārāmā | 1 | ālayarāma/adj | ālayārāma/adj |
| dhammānudhammapaṭipannassa | 1 | dhammānudhammappaṭipanna/adj | dhammānudhammapaṭipanna/adj |
| dhammānudhammapaṭipannoyanti | 1 | dhammānudhammapaṭipanno+ayaṃ+iti [dhammānudhammappaṭipanna/adj, ima/pron, iti/ind] | dhammānudhammapaṭipanno+ayaṃ+iti [dhammānudhammapaṭipanna/adj, ima/pron, iti/ind] |
| gaddūhanamattampī | 1 | gaddūhanamattaṃ+api [gadduhanamattaṃ/ind, api/ind] | gaddūhanamattaṃ+api [gaddūhanamattaṃ/ind, api/ind] |
| catukuṇḍiko | 1 | catukkuṇḍika/adj | catukuṇḍika/adj |

*assu_context*

| Form | Tokens | v2.4 | v2.5 |
|---|---:|---|---|
| assu | 4 | atthi/opt | assu/nt |

*agent_subject*

| Form | Tokens | v2.4 | v2.5 |
|---|---:|---|---|
| rakkhitā | 1 | rakkhitar/masc | rakkhita/pp |
| ñātā | 1 | ñātar/masc | ñāta/pp |

#### v2.3 → v2.5, by rule family

*variants*

| Form | Tokens | v2.3 | v2.5 |
|---|---:|---|---|
| sekho | 85 | sekha/masc | sekkha/masc |
| pakkamiṃsu | 65 | pakkami/aor | pakkāmi/aor |
| parisuddhiṃ | 64 | parisuddhi/fem | pārisuddhi/fem |
| paggāho | 63 | paggāha/masc | paggaha/masc |
| sekhassa | 52 | sekha/masc | sekkha/masc |
| paññāpeti | 48 | paññāpeti/pr | paññapeti/pr |
| jahāti | 45 | jahāti/pr | jahati/pr |
| kattabbaṃ | 44 | kattabba/ptp | kātabba/ptp |
| paṭipassaddhā | 39 | paṭipassaddha/pp | paṭippassaddha/pp |
| yapeti | 37 | yapeti/pr | yāpeti/pr |

*names*

| Form | Tokens | v2.3 | v2.5 |
|---|---:|---|---|
| channaṃ | 31 | cha/card | channa/masc |
| yaso | 20 | yasas/masc | yasa/masc |
| abhikkama | 10 | abhikkama/masc | abhikkamati/pr |
| tisso | 10 | ti/card | tissa/masc |
| yasassa | 8 | yasas/masc | yasa/masc |
| nandiyo | 6 | nandī/fem | nandiya/masc |
| yasaṃ | 5 | yasas/masc | yasa/masc |
| candimā | 4 | candimas/masc | candima/masc |
| vajirāya | 4 | vajira/nt | vajirā/fem |
| valliyo | 4 | vallī/fem | valliya/masc |

*verbforms*

| Form | Tokens | v2.3 | v2.5 |
|---|---:|---|---|
| ehi | 282 | ima/pron | eti/pr |
| ehambho | 22 | ehi+ambho [ima/pron, ambho/ind] | ehi+ambho [eti/pr, ambho/ind] |
| ehāvuso | 14 | ehi+āvuso [ima/pron, āvuso/ind] | ehi+āvuso [eti/pr, āvuso/ind] |
| āgamehi | 13 | āgama/masc | āgameti/pr |
| ehāyye | 12 | ehi+ayye [ima/pron, ayyā/fem] | ehi+ayye [eti/pr, ayyā/fem] |
| ehimaṃ | 3 | ehi+imaṃ [ima/pron, ima/pron] | ehi+imaṃ [eti/pr, ima/pron] |
| uttarantīti | 3 | uttaranti+iti [uttara/adj, iti/ind] | uttaranti+iti [uttarati/pr, iti/ind] |
| ehīti | 2 | ehi+iti [ima/pron, iti/ind] | ehi+iti [eti/pr, iti/ind] |
| handehi | 2 | handa+ehi [handa/ind, ima/pron] | handa+ehi [handa/ind, eti/pr] |
| pahīneyyāti | 2 | pahīne+ayya+iti [pahīna/pp, ayya/masc, iti/ind] | pahīna+eyya+iti [pahīna/pp, eti/pr, iti/ind] |

*assu*

| Form | Tokens | v2.3 | v2.5 |
|---|---:|---|---|
| assu | 154 | assosi/aor | atthi/opt |
| assu | 39 | assosi/aor | assu/nt |
| assū | 10 | assosi/aor | atthi/opt |

*agent*

| Form | Tokens | v2.3 | v2.5 |
|---|---:|---|---|
| bhāsitā | 167 | bhāsita/nt | bhāsitar/masc |
| kattā | 67 | kattā/abs | kattar/masc |
| gajjitā | 18 | gajjita/pp | gajjitar/masc |
| paṭicchādetā | 17 | paṭicchādenta/prp | paṭicchādetar/masc |
| pūjetā | 17 | pūjenta/prp | pūjetar/masc |
| sotā | 16 | sota/masc | sotar/masc |
| āpajjitā | 14 | āpajjita/pp | āpajjitar/masc |
| paripucchitā | 8 | paripucchita/pp | paripucchitar/masc |
| khantā | 8 | khanta/pp | khantar/masc |
| codetā | 8 | codenta/prp | codetar/masc |

*nana*

| Form | Tokens | v2.3 | v2.5 |
|---|---:|---|---|
| nanahetu | 246 | nanu+ahetu [nanu/ind, ahetu/adj] | na+na+hetu [na/ind, na/ind, hetu/masc] |
| nanahetuṃ | 128 | nanu+ahetuṃ [nanu/ind, ahetu/adj] | na+na+hetuṃ [na/ind, na/ind, hetu/masc] |
| nānaṃ | 53 | na/masc | nānaṃ/ind |
| nanadassanena | 48 | nanu+adassanena [nanu/ind, adassana/nt] | na+na+dassanena [na/ind, na/ind, dassana/nt] |
| nanabhāvanāya | 30 | nanu+abhāvanāya [nanu/ind, abhāvanā/fem] | na+na+bhāvanāya [na/ind, na/ind, bhāvanā/fem] |
| nanahetuñca | 27 | nanu+ahetuṃ+ca [nanu/ind, ahetu/adj, ca/ind] | na+na+hetuṃ+ca [na/ind, na/ind, hetu/adj, ca/ind] |
| nanahetussa | 19 | nanu+ahetussa [nanu/ind, ahetu/adj] | na+na+hetussa [na/ind, na/ind, hetu/masc] |
| nanakenaci | 18 | nanu+akenaci [nanu/ind, akaci/pron] | na+na+kenaci [na/ind, na/ind, kaci/pron] |
| nānan | 16 | na/masc | nānaṃ/ind |
| nanakāmāvacaraṃ | 11 | nanu+akāma+avacaraṃ [nanu/ind, akāma/adj, avacara/adj] | na+na+kāmāvacaraṃ [na/ind, na/ind, kāmāvacara/adj] |

### Results

- **Prior table:** re-estimated with the v2.5 rules: sha256 `03c02bcc5086c9259b6b69c6097db7337a4562f4678173ec7c537d07a52215e7` (48,466 readings, 467,633 ambiguous tokens, 6,159 EM rounds), identical to the table estimated with v2.4 minus `variants`, as the design requires (v2.4: `56cbd90e…3e55`, 47,867 readings).
- **Coverage:** unchanged, 98.8% (151,913 of 153,715 types found).
- **Tokens changed:** v2.4 → v2.5 **1,311** (213 types); v2.3 → v2.5 **6,049** (1,410 types, 0.21%), against 7,329 for v2.3 → v2.4.
- **DN 14 (development data):** `compare_lemmas_v2.py ~/pali-canon-v2 v25`: **951/1,258 match (75.6%), 17 dpd_choice, 290 convention, 0 unresolved**, the same as v2.4 (and v2.3). Three rows differ, only in the corpus lemma: *anagāriyaṃ* ×3, *anagāriya* nt → *anagāriyā* fem (convention either way; the treebank has *agāriya*). Tokens with alternatives: 227 (v2.4: 227).
- **Fresh random sample:** 60 tokens, seed 20261331, stratified as before (`docs/lemmatizer_v25_sample60_seed20261331.tsv`): **60/60 in both v2.4 and v2.5**; no sampled token differs (#52 *sahāpi*: lemma right, but *saha* is given pos adj where the indeclinable "together" is meant).
- **Tests:** full suite (with the merged tree) **807 passed, 1 skipped**; the lemmatizer v2 file 142 passed (`TestV25Identity`, `TestV25Respell`, `TestV25Rules` new).
- **--v24:** `PYTHONPATH=src python3 src/lemmatize_canon.py --v24 --priors <v2.4 table>` (from `git show 59d4ae2c9:data/lemmatizer/lemma_priors_v2.json`) gives every corpus file of v2.4 byte for byte; `_stats.json` differs only in which of the many unknown words seen once fill its top-500 list (their order comes from set iteration and varies between runs; the counts of all other keys are equal). In-process, the v2.4 rule set with that table also reproduces the v2.4 token dump exactly.

**Dropped:** the -ehi + vocative imperatives, as above: 26 right imperatives lost, 1 wrong one fixed. **Kept although costly:** the identity guard's constituent test removes 20 true variant groups to block 1 false one. **Lost by design:** v2.4 readings that were right only through merge knock-ons (*thīnaṃ* "sloth", *sahasā* "suddenly", *dukhañcāpi*, *khuddaṃ* "hunger" in places) return to their v2.3 readings.

Reproducing v2.5:

```
python3 scripts/build_lemma_variant_groups.py           # v2.5 groups (--v24: the v2.4 table)
PYTHONPATH=src python3 src/lemmatize_canon.py --estimate-priors
PYTHONPATH=src python3 scripts/v25_runs.py              # ablation runs (resumable)
PYTHONPATH=src python3 scripts/v25_changes.py [RULE:N:SEED[:v23] ...]   # attribution, samples
PYTHONPATH=src python3 scripts/v25_variant_samples.py groups:40:SEED tokens:40:SEED
```


## v2.4

Version 2.4 makes six fixes from an error analysis; the analysis named no items, so every case was found with corpus concordances (`work/lemmatizer_v2/v24/`) and DPD. They are a new rule set, `V24_FIXES` = {`variants`, `names`, `agent`, `verbforms`, `assu`, `nana`}; `--v23` (`V23_RULES`, the v2.2 rule set under which v2.3 changed code) with the v2.3 prior table reproduces v2.3 exactly, and `--v21`/`--v2` are unaffected. Each rule has tests in `TestV24Rules` (and `TestV24Folds`) in `tests/test_lemmatizer_v2.py`. No rule keys on a text, sutta, segment, or token position. The held-out gold set and the blind evaluation sample were not opened, and DPD's example and source fields were not used (the new code reads `meaning_1`/`meaning_2`, `root_key`, `root_sign`, `inflections`, and the lookup grammar).

Precision was measured on 40 random affected tokens per rule (40 random groups for `variants`), with fresh seeds, on the final code and data, each judged by me in context. The bar was 38/40. Two rules failed it on their first version and were narrowed and remeasured (below); none was dropped.

| Rule | Tokens changed | Precision sample | Result |
|---|---:|---|---|
| variants | 5,541 (4,541 respelled + 1,000 knock-on) | 40 groups, seed 20261216 | **40/40** |
| names | 144 | seed 20261221 | **38/40** (first version 33/40, seed 20261211) |
| agent | 400 | seed 20261212 | **40/40** |
| verbforms | 388 + 8 knock-on | seed 20261223 | **40/40** |
| assu | 203 | seed 20261222 | **39/40** (first version 33/40, seed 20261214) |
| nana | 645 | seed 20261215 | **40/40** |

Samples: `docs/lemmatizer_v24_precision_<rule>_seed<N>.tsv`.

### The rules

- **variants: spelling-variant headwords (the main fix).**
  - *Groups* (`scripts/build_lemma_variant_groups.py` -> `data/lemmatizer/lemma_variant_groups.json`): two DPD headwords (not form headwords, not letters/roots/suffixes/prefixes/sandhi/idioms) are linked when `variant_pair_reason` accepts them: the same part of speech; lemmas (homonym numbers stripped) that are equal under ONE kind of fold (`one_fold_apart`): every nasal before a consonant folded (the collation's orthographic ṁ/ṃ, ṅ/ṃ fold extended to all nasals), vowel length, gemination (jj/j, tth/th), or ḷ/l; the same first letter (an initial ā/a is the prefix ā-: *agā* "went" / *āgā* "came", *ayati*/*āyāti*); where both have roots, the same root and conjugation sign up to the folds (blocks causatives and passives: *kāriyamāna*/*kariyamāna*, *gāhetabba*/*gahetabba*, *labbhati*/*labhati*); and meanings that overlap (Jaccard of content words >= 0.5, or one meaning empty) and agree on negation, numbers, and "name of" (*alīna*/*allīna*, *satadhā*/*sattadhā*, *ghaṭikāra*/*ghaṭīkara*). Linked headwords form groups (connected components with two or more spellings): **1,602 groups, 3,263 headwords** (1,687 links of 6,082 candidate pairs). Words that READING_OVERRIDES handles (va) are left out.
  - *False merges caught while building it:* *bhava*/*bhāva*, *kammabhava*/*kāmabhava*, *kāma*/*kamma* (pos and two folds), *sabbattha*/*sabbathā*, *satadhā*/*sattadhā*, *alīna*/*allīna*, *samaṃ* "evenly" / *sāmaṃ* "oneself" (a meaning of stopwords only, now compared word for word).
  - *Canonical spelling:* the member with the larger corpus mass = `text_mass` (v2.3 tokens and split parts spelled as an inflection of that member only, i.e. how often the text uses the spelling) + `lemma_mass` (v2.3 tokens already given that lemma and pos); ties go to DPD's order. The lemma mass settles i/ī stems whose forms coincide (*itthī*, *hirī*, *sabrahmacārī* keep their citation forms).
  - *Homonym guard:* a spelling that keeps other DPD headwords outside the group, and whose v2.3 tokens are mostly another part of speech, is not merged (`"merged": false`; 37 members), because priors are kept per lemma and its forms would then compete with an unrelated homograph: *pāda* 7 "foot" (nt) would pull *pāda* 1 (masc) towards *pada*; *kula* "family" would have absorbed *kulla*, a monk's name.
  - *Applied* to free tokens, components, the Bug-B path, and context-rule readings (the variant map is keyed by DPD headword id, so an unrelated homonym of a merged spelling is untouched: *saṃkilesa* 2 "darkening" stays), and so to the EM candidate sets and the re-estimated prior table, as LEMMA_MERGES does for chandas. I did **not** add a `lemma_variants` token field; the group table carries the other spellings.
  - *Precision (groups):* 40 random groups of the 1,565 that merge at least one spelling, seed 20261216: **40/40** are one word spelled two ways. On an earlier version of the table (seed 20261203) also 40/40.
  - *Knock-on effects:* merging changes some candidate sets and priors. The largest: *anagāriyaṃ* (668 tokens) moves from DPD's *anagāriyā* (fem) to *anagāriya* (nt), both "homelessness" (neutral); *thīnaṃ* (15) from *thī* "woman" to *thina* "sloth" (better); *sahasā* (45) from *sahas* to the adverb *sahasā* (better); *sadhammakusala-* (39) is now split *sadhamma* + *kusala* and lemmatized *saddhamma* (DPD's sadhamma 1.1 and saddhamma 2.1, both "one's own teaching", are a group, but the lemma *saddhamma* is also "the true Dhamma"); *sūriyarasmi* (2) *sūriya* + *asmi* (worse).
- **names: proper names after a title.**
  - *Rule (`_context_v24`):* a free token right after a form of *āyasmant*, right before *nāma*, or right before a singular form of a title noun (bhikkhu, bhikkhunī, thera, therī, brāhmaṇa, paribbājaka, gahapati, upāsaka, upāsikā, devaputta, yakkha, kumāra, rāja, isi, sāmaṇera, sāmaṇerī, devatā, devī, licchavi, nāgarāja; singular = every DPD noun analysis is singular) takes the first DPD reading whose meaning says "name of" (after form resolution), unless its current reading is a function word or verb, already a name (*moggallāna*, *nāgasena*), or, before a title noun, an adjective or participle that modifies it (*sīlavā bhikkhu*). Plural nouns block it (*channaṃ bhikkhūnaṃ* stays "six").
  - *Context words rejected:* bhante (before or after) brought in *kiṃ*, *tathā*, *ñātike*; they are not used.
  - *First version* 33/40 (seed 20261211): six misses were the Vinaya's definitions *ukkaṭṭhaṃ nāma nāmaṃ* / *ukkaṭṭhā nāma jāti* ("the superior name/birth"), one *visāṇaṃ nāma*. *Narrowed:* no participle before *nāma*. *Final* **38/40** (seed 20261221); misses: *cetiyaṃ uttamaṃ nāma* (probably "the supreme shrine"), *mātā ca candimā nāma* (DPD offers only the masculine deity).
  - 144 tokens, 41 types.
- **agent: agent nouns in -tā hoti.**
  - *Rule:* a free form in *-tā* followed (after at most one enclitic) by a singular form of hoti/bhavati or *siyā* (hoti, hotu, ahosi, ahu, hohiti, hessati, homi, hosi, bhavati, bhaveyya, siyā, …) is the agent noun in *-tar* when DPD offers one (*bhāsitā*, *kattā*, *paṭicchādetā*, *pūjetā*, *sotā*, *khantā*, *codetā*, *katthitā siyā*).
  - The periphrasis with the participle occurs with the plural *honti* (*gopānasiyopi rakkhitā honti*, *te dhammā ñātā honti*, *sattā honti*): the concordance showed it is the plural that marks the participle, so plurals are excluded. The "preceded by an object accusative" context was not used separately: the singular-copula rule already covers those tokens (*vācaṃ bhāsitā hoti*).
  - **40/40** (seed 20261212). 400 tokens, 29 types.
- **verbforms: causatives and verb-form homographs.**
  - *ehi* is an override (V24_VERB_OVERRIDES): DPD's *ehi* "imp 2nd sg of etu, come!" resolves to *eti*; Rule 3 had chosen the pronoun *ima* for all 283 tokens. Concordance (seed 11): 40/40 imperative. *ima* stays an alternative; the override also holds in splits (*ehāyye*, *ehambho*, *ehīti*).
  - *-ehi imperatives:* a free *-ehi*/*-ehī* form with a DPD "imp 2nd sg" analysis, not read as a verb, is the imperative when the next word (after tāva, dāni, me) is *tvaṃ* or a singular vocative, but not a particle (*na* is analysed by DPD as a vocative of na 4) or *āvuso* (*āgamehi tvaṃ mahānāma*, *pasādehi kokālika*); *kilesehi kho vāhana* and *tehi kilesehi na limpati* stay nouns.
  - *-nti before iti in splits:* a split part in -nti/-ntī before iti that DPD analyses as a present 3rd plural is the verb (*uttarantīti*). The free form before the quotative is already handled by the quotative rule of v2.2: there are no free -nti/-ntī ti tokens left with the participle.
  - *Not done:* optatives (*sakkuṇeyya*, *vijeyya*, *padīpeyya*: DPD's gerund/ptp homographs) and the -etha forms (*vissajjetha*, *parivattetha*: causative pr/imp 2nd pl vs the simple verb's optative): neither ending nor nearby context decides, so no rule met the bar. *khamehi* and *okāsehī* occur once each and are not before a vocative.
  - **40/40** (seed 20261223; mostly ehi). 388 tokens, 19 types, plus 8 knock-on split changes from the larger *eti* prior (below).
- **assu.**
  - *Rule (`_assu`):* bare *assu* (and *assū* before the quotative, via the v2.2 quotative rule) is the noun *assu* "tear" when a word within three tokens is a bodily fluid or part or a word of weeping (meda, vasā, lohita, seda, kheḷa, pubba, pitta, semha, lasikā, siṅghāṇikā, mutta, karīsa, thañña, rudhira, asuci, rodati/rodanta, kandati/kandanta, paggharita; or the forms *assūni*, *assumukha*); otherwise it is the optative 3rd plural of *atthi* (DPD assu 3.1), lemma *atthi*, pos opt, root √as 1. The aorist *assosi* (v2.3's choice for all tokens) and the other readings stay as alternatives.
  - *First version* 33/40 (seed 20261214): the lengthened optative *assū* next to *assu* ("amittāpi attamanā assu mittāpi dummanā assū ti") counted as a tear clue. *Narrowed:* only *assūni*/*assumukha* forms count. *Final* **39/40** (seed 20261222); miss: *assu khīrañca pabbataṃ* ("tears and milk", no listed clue). A known miss outside the sample: Milinda lists body parts one per segment (mil3.1.1:3.34 "assu …"), and the rule does not look across segments.
  - *assū ti:* the 10 tokens are now *atthi* (opt), right.
  - 203 tokens (all bare assu and assū ti): 35 tear, 168 atthi (158 assu + 10 assū ti).
- **nana: nānaṃ and nanahetu.**
  - *nānaṃ:* DPD lists *na* 4 "(gram) negative prefix na" as a masculine noun ("masc, prefix"), so Rule 2 did not demote it and its prior beat DPD's *nānaṃ* (ind, "acc sg of nāna", "various; different"). *Rule:* a reading whose DPD grammar says "prefix" is not a free word (only na 4 and ṇa have it). The 53 *nānaṃ* and 16 *nānan* tokens ("byañjanameva nānaṃ") now get *nānaṃ*; one *nato* ("tena teneva nato", "bent towards it") moves from na 4 to *nata*, also right.
  - *nanahetu:* DPD's only deconstruction is nanu + ahetu, which needs an elided u. *Rule (`_double_negation`):* when the form is spelled nana + X, DPD's split is nanu + a…, and X is itself a DPD word, the token is na + na + X's own analysis (*nanahetu*, *nanahetuṃ*, *nanadassanena*, *nanabhāvanāya*, *nanakenaci*, *nanarūpāvacaro*, *nanapītisahagataṃ*). Genuine nanu forms are spelled nanv-/nanā- and are untouched (*nanvāyaṃ*, *nanāyaṃ*).
  - **40/40** (seed 20261215). 645 tokens, 22 types.

### Attribution and knock-on changes

`scripts/v24_changes.py` compares every token of the v2.3 corpus with v2.4 and attributes each change to a rule by what changed (a lemma respelled to its group's canonical form; a free -tā now -tar; ehi; na + na; a name reading; assu). Changes that no rule makes directly come from the re-estimated prior table. `scripts/v24_prior_ablation.py` estimates the priors three more times, each with one of the three type-level rules that change the EM candidate sets switched off (variants, verbforms, nana), and re-lemmatizes each such type with the full v2.4 rules but that table: the token is attributed to the rule without whose priors it returns to its v2.3 analysis. Merged spellings that enter a form's candidate set directly (*thīnaṃ*: *thī* vs *thina*) are counted under variants as well. Result: every change is attributed; **other = 0**.

- Prior knock-ons attributed to variants: 941 (the merged-candidate effects above) + 59 ("sahasā" 45, *paṭippassaddhaṭṭhena* 10 now + *iṭṭhena* (worse), *sūriyarasmi* 2 (worse), *sahaṃ* 1).
- Prior knock-ons attributed to verbforms: 8. The ehi override gives *eti* 330 more tokens of prior mass, which moves four split types: *kammantikathā*, *jivhākammanti* (kamma + enti instead of kammaṃ + iti; worse), *pahīneyyāti* (pahīna + eyya + iti; both wrong), *bhontaṃ*, *jarayetha* (both wrong).

<!-- BEGIN V2.4 GENERATED by src/lemmatizer_v24_report.py; do not edit by hand -->

### v2.3 -> v2.4 change counts (token by token)

All 2,847,446 tokens of the v2.3 corpus (d95d9e81d) compared with v2.4. Every changed token is listed in docs/lemmatizer_v24_all_changes.tsv.

| Rule | Tokens changed | Types |
|---|---:|---:|
| variants | 5,541 | 1,491 |
| names | 144 | 41 |
| agent | 400 | 29 |
| verbforms | 396 | 24 |
| assu | 203 | 2 |
| nana | 645 | 22 |
| other | 0 | 0 |
| **all** | **7,329** (0.26%) | 1,609 |

Of these:

- variants: knock-on (candidate set or prior): 941
- variants: knock-on via the prior table: 59
- variants: lemma respelled to the canonical form: 4,541
- verbforms: knock-on via the prior table: 8

#### variants: top 25 changed types

| Form | Tokens | v2.3 | v2.4 |
|---|---:|---|---|
| anagāriyaṃ | 668 | anagāriyā/fem | anagāriya/nt |
| sekho | 85 | sekha/masc | sekkha/masc |
| pakkamiṃsu | 65 | pakkami/aor | pakkāmi/aor |
| parisuddhiṃ | 64 | parisuddhi/fem | pārisuddhi/fem |
| paggāho | 63 | paggāha/masc | paggaha/masc |
| sekhassa | 52 | sekha/masc | sekkha/masc |
| paññāpeti | 48 | paññāpeti/pr | paññapeti/pr |
| sahasā | 45 | sahas/masc | sahasā/ind |
| jahāti | 45 | jahāti/pr | jahati/pr |
| kattabbaṃ | 44 | kattabba/ptp | kātabba/ptp |
| paṭipassaddhā | 39 | paṭipassaddha/pp | paṭippassaddha/pp |
| yapeti | 37 | yapeti/pr | yāpeti/pr |
| satīmā | 37 | satīmant/adj | satimant/adj |
| ponobbhavikā | 36 | ponobbhavika/adj | ponobhavika/adj |
| taṇhākkhayo | 35 | taṇhākkhaya/masc | taṇhakkhaya/masc |
| cīvarapiṇḍapātasenāsanagilānapaccayabhesajjaparikkhārānaṃ | 35 | cīvarapiṇḍapātasenāsanagilānapaccayabhesajjaparikkhāra/masc | cīvarapiṇḍapātasenāsanagilānappaccayabhesajjaparikkhāra/masc |
| sekhā | 33 | sekha/masc | sekkha/masc |
| ekatiṃse | 32 | ekatiṃsa/ordin | ekattiṃsa/ordin |
| sabbaññutaññāṇaṃ | 32 | sabbaññutaññāṇa/nt | sabbaññutañāṇa/nt |
| sadhammakusalassa | 31 | sa+dhammakusalassa [ta/pron, dhammakusala/adj] | sadhamma+kusalassa [saddhamma/masc, kusala/adj] |
| sekhaṃ | 25 | sekha/masc | sekkha/masc |
| cīvarapiṇḍapātasenāsanagilānapaccayabhesajjaparikkhāraṃ | 24 | cīvarapiṇḍapātasenāsanagilānapaccayabhesajjaparikkhāra/masc | cīvarapiṇḍapātasenāsanagilānappaccayabhesajjaparikkhāra/masc |
| vimariyādīkatena | 24 | vimariyādīkata/adj | vimariyādikata/adj |
| paññāpessatīti | 24 | paññāpessati+iti [paññāpeti/pr, iti/ind] | paññāpessati+iti [paññapeti/pr, iti/ind] |
| pavisiṃsu | 23 | pavisi/aor | pāvisi/aor |

#### names: top 25 changed types

| Form | Tokens | v2.3 | v2.4 |
|---|---:|---|---|
| channaṃ | 31 | cha/card | channa/masc |
| yaso | 20 | yasas/masc | yasa/masc |
| tisso | 10 | ti/card | tissa/masc |
| yasassa | 8 | yasas/masc | yasa/masc |
| nandiyo | 6 | nandī/fem | nandiya/masc |
| candimā | 5 | candimas/masc | candima/masc |
| yasaṃ | 5 | yasas/masc | yasa/masc |
| vajirāya | 4 | vajira/nt | vajirā/fem |
| valliyo | 4 | vallī/fem | valliya/masc |
| sobhanaṃ | 3 | sobhanā/fem | sobhana/masc |
| sandhito | 3 | sandhi/masc | sandhita/masc |
| somāya | 3 | soma/masc | somā/fem |
| khiḍḍāpadosikā | 2 | khiḍḍāpadosika/adj | khiḍḍāpadosikā/masc |
| manopadosikā | 2 | manopadosika/adj | manopadosikā/masc |
| dhanavatī | 2 | dhanavant/adj | dhanavatī/fem |
| visāṇā | 2 | visāṇa/nt | visāṇā/fem |
| yasavatī | 2 | yasavant/adj | yasavatī/fem |
| sudhammā | 2 | sudhammā/fem | sudhamma/masc |
| asito | 2 | asi/masc | asita/masc |
| hārito | 2 | hārī/adj | hārita/masc |
| thūṇaṃ | 2 | thūṇa/masc | thūṇā/fem |
| cīrāya | 2 | cīra/nt | cīrā/fem |
| candimaṃ | 2 | candimas/masc | candima/masc |
| candimaso | 2 | candimas/masc | candimasa/masc |
| yasena | 2 | yasas/masc | yasa/masc |

#### agent: top 25 changed types

| Form | Tokens | v2.3 | v2.4 |
|---|---:|---|---|
| bhāsitā | 167 | bhāsita/nt | bhāsitar/masc |
| kattā | 67 | kattā/abs | kattar/masc |
| gajjitā | 18 | gajjita/pp | gajjitar/masc |
| paṭicchādetā | 17 | paṭicchādenta/prp | paṭicchādetar/masc |
| pūjetā | 17 | pūjenta/prp | pūjetar/masc |
| sotā | 16 | sota/masc | sotar/masc |
| āpajjitā | 14 | āpajjita/pp | āpajjitar/masc |
| khantā | 8 | khanta/pp | khantar/masc |
| paripucchitā | 8 | paripucchita/pp | paripucchitar/masc |
| codetā | 8 | codenta/prp | codetar/masc |
| kāretā | 8 | kārenta/prp | kāretar/masc |
| vassitā | 6 | vassita/pp | vassitar/masc |
| pavattā | 6 | pavatta/pp | pavattar/masc |
| vasitā | 5 | vasitā/fem | vasitar/masc |
| rakkhitā | 5 | rakkhita/pp | rakkhitar/masc |
| vattā | 5 | vatti/aor | vattar/masc |
| ubbejitā | 4 | ubbejita/pp | ubbejitar/masc |
| desetā | 4 | desenta/prp | desetar/masc |
| asutavāditā | 4 | asutavāditar/masc | assutavāditar/masc |
| paṭisevitā | 3 | paṭisevita/pp | paṭisevitar/masc |
| vissajjetā | 2 | vissajjenta/prp | vissajjetar/masc |
| saritā | 1 | saritā/fem | saritar/masc |
| anabhijjhitā | 1 | anabhijjhita/adj | anabhijjhitar/masc |
| uppādetā | 1 | uppādenta/prp | uppādetar/masc |
| vācetā | 1 | vācenta/prp | vācetar/masc |

#### verbforms: top 25 changed types

| Form | Tokens | v2.3 | v2.4 |
|---|---:|---|---|
| ehi | 282 | ima/pron | eti/pr |
| āgamehi | 29 | āgama/masc | āgameti/pr |
| ehambho | 22 | ehi+ambho [ima/pron, ambho/ind] | ehi+ambho [eti/pr, ambho/ind] |
| ehāvuso | 14 | ehi+āvuso [ima/pron, āvuso/ind] | ehi+āvuso [eti/pr, āvuso/ind] |
| ehāyye | 12 | ehi+ayye [ima/pron, ayyā/fem] | ehi+ayye [eti/pr, ayyā/fem] |
| pasādehi | 9 | pasāda/masc | pasādeti/pr |
| ehimaṃ | 3 | ehi+imaṃ [ima/pron, ima/pron] | ehi+imaṃ [eti/pr, ima/pron] |
| uttarantīti | 3 | uttaranti+iti [uttara/adj, iti/ind] | uttaranti+iti [uttarati/pr, iti/ind] |
| jivhākammanti | 2 | jivhā+kammaṃ+iti [jivhā/fem, kamma/nt, iti/ind] | jivhā+kamma+enti [jivhā/fem, kamma/nt, eti/pr] |
| kammantikathā | 2 | kammaṃ+iti+kathā [kamma/nt, iti/ind, kathā/fem] | kamma+enti+kathā [kamma/nt, eti/pr, kathā/fem] |
| handehi | 2 | handa+ehi [handa/ind, ima/pron] | handa+ehi [handa/ind, eti/pr] |
| pahīneyyāti | 2 | pahīne+ayya+iti [pahīna/pp, ayya/masc, iti/ind] | pahīna+eyya+iti [pahīna/pp, eti/pr, iti/ind] |
| tarantīti | 2 | tarantī+iti [taranta/prp, iti/ind] | tarantī+iti [tarati/pr, iti/ind] |
| ehīti | 2 | ehi+iti [ima/pron, iti/ind] | ehi+iti [eti/pr, iti/ind] |
| kappehi | 1 | kappa/adj | kappeti/pr |
| ehī | 1 | ima/pron | eti/pr |
| jarayetha | 1 | jara+yetha [jarā/fem, yāti/pr] | jara+etha [jarā/fem, eti/pr] |
| bhontaṃ | 1 | bho+antaṃ [bhavant/masc, anta/adj] | bho+entaṃ [bhavant/masc, eti/pr] |
| santapantīti | 1 | santa+pantī+iti [santa/prp, panti/fem, iti/ind] | santa+pantī+iti [santa/prp, pāti/pr, iti/ind] |
| malyadāmehi | 1 | male+adāma+ehi [mala/nt, adati/pr, ima/pron] | male+adāma+ehi [mala/nt, adati/pr, eti/pr] |
| ehibhikkhuko | 1 | ehi+bhikkhuko [ima/pron, bhikkhuka/adj] | ehi+bhikkhuko [eti/pr, bhikkhuka/adj] |
| itiheke | 1 | iti+ehi+eke [iti/ind, ima/pron, eka/adj] | iti+hi+eke [iti/ind, hi/ind, eka/adj] |
| kāmehi | 1 | kāma/masc | kāmeti/pr |
| cehi | 1 | ca+ehi [ca/ind, ima/pron] | ce+hi [ce/ind, hi/ind] |

#### assu: top 25 changed types

| Form | Tokens | v2.3 | v2.4 |
|---|---:|---|---|
| assu | 158 | assosi/aor | atthi/opt |
| assu | 35 | assosi/aor | assu/nt |
| assū | 10 | assosi/aor | atthi/opt |

#### nana: top 25 changed types

| Form | Tokens | v2.3 | v2.4 |
|---|---:|---|---|
| nanahetu | 246 | nanu+ahetu [nanu/ind, ahetu/adj] | na+na+hetu [na/ind, na/ind, hetu/masc] |
| nanahetuṃ | 128 | nanu+ahetuṃ [nanu/ind, ahetu/adj] | na+na+hetuṃ [na/ind, na/ind, hetu/masc] |
| nānaṃ | 53 | na/masc | nānaṃ/ind |
| nanadassanena | 48 | nanu+adassanena [nanu/ind, adassana/nt] | na+na+dassanena [na/ind, na/ind, dassana/nt] |
| nanabhāvanāya | 30 | nanu+abhāvanāya [nanu/ind, abhāvanā/fem] | na+na+bhāvanāya [na/ind, na/ind, bhāvanā/fem] |
| nanahetuñca | 27 | nanu+ahetuṃ+ca [nanu/ind, ahetu/adj, ca/ind] | na+na+hetuṃ+ca [na/ind, na/ind, hetu/adj, ca/ind] |
| nanahetussa | 19 | nanu+ahetussa [nanu/ind, ahetu/adj] | na+na+hetussa [na/ind, na/ind, hetu/masc] |
| nanakenaci | 18 | nanu+akenaci [nanu/ind, akaci/pron] | na+na+kenaci [na/ind, na/ind, kaci/pron] |
| nānan | 16 | na/masc | nānaṃ/ind |
| nanakāmāvacaraṃ | 11 | nanu+akāma+avacaraṃ [nanu/ind, akāma/adj, avacara/adj] | na+na+kāmāvacaraṃ [na/ind, na/ind, kāmāvacara/adj] |
| nanakāmāvacaro | 9 | nanu+akāma+avacaro [nanu/ind, akāma/adj, avacara/adj] | na+na+kāmāvacaro [na/ind, na/ind, kāmāvacara/adj] |
| nanarūpāvacaraṃ | 8 | nanu+arūpāvacaraṃ [nanu/ind, arūpāvacara/adj] | na+na+rūpāvacaraṃ [na/ind, na/ind, rūpāvacara/adj] |
| nanapītisahagataṃ | 7 | nanu+api+iti+sahagataṃ [nanu/ind, api/ind, iti/ind, sahagata/adj] | na+na+pītisahagataṃ [na/ind, na/ind, pītisahagata/adj] |
| nanasukhasahagataṃ | 7 | nanu+asukha+sahagataṃ [nanu/ind, asukha/adj, sahagata/adj] | na+na+sukhasahagataṃ [na/ind, na/ind, sukhasahagata/adj] |
| nanapītisahagato | 4 | nanu+api+iti+sahagato [nanu/ind, api/ind, iti/ind, sahagata/adj] | na+na+pītisahagato [na/ind, na/ind, pītisahagata/adj] |
| nanasukhasahagato | 4 | nanu+asukha+sahagato [nanu/ind, asukha/adj, sahagata/adj] | na+na+sukhasahagato [na/ind, na/ind, sukhasahagata/adj] |
| nanarūpāvacaro | 4 | nanu+arūpāvacaro [nanu/ind, arūpāvacara/adj] | na+na+rūpāvacaro [na/ind, na/ind, rūpāvacara/adj] |
| nanakāmāvacarañca | 2 | nanu+akāma+avacaraṃ+ca [nanu/ind, akāma/adj, avacara/adj, ca/ind] | na+na+kāmāvacaraṃ+ca [na/ind, na/ind, kāmāvacara/adj, ca/ind] |
| nanapītisahagatañca | 1 | nanu+api+iti+sahagataṃ+ca [nanu/ind, api/ind, iti/ind, sahagata/adj, ca/ind] | na+na+pītisahagataṃ+ca [na/ind, na/ind, pītisahagata/adj, ca/ind] |
| nanasukhasahagatañca | 1 | nanu+asukha+sahagataṃ+ca [nanu/ind, asukha/adj, sahagata/adj, ca/ind] | na+na+sukhasahagataṃ+ca [na/ind, na/ind, sukhasahagata/adj, ca/ind] |
| nanarūpāvacarañca | 1 | nanu+arūpāvacaraṃ+ca [nanu/ind, arūpāvacara/adj, ca/ind] | na+na+rūpāvacaraṃ+ca [na/ind, na/ind, rūpāvacara/adj, ca/ind] |
| nato | 1 | na/masc | nata/pp |

<!-- END V2.4 GENERATED -->

### Results

- **Prior table:** re-estimated with the v2.4 rules: sha256 `56cbd90e08b556a317c773111de2e3b57a235f6dedcce5d6262932793ffa3e55` (47,867 readings, 448,535 ambiguous tokens, 3,425 EM rounds; v2.3 `d6195282…4141`, 48,466 readings). It reproduces on a second run.
- **Coverage:** unchanged: 98.8%; 151,913 of 153,715 types found, 1,802 not found, exactly as in v2.3.
- **DN 14 (development data):** `compare_lemmas_v2.py ~/pali-canon-v2 v24`: **951/1,258 match (75.6%), 17 dpd_choice, 290 convention, 0 unresolved**, the same counts as v2.3 (951/17/290/0, `summary_v23.txt`). Five compared rows differ only in the corpus lemma, without changing their outcome: *anagāriyaṃ* ×3 (anagāriyā → anagāriya, convention either way: the treebank has agāriya), and two multiword tokens respelled by variants (*surāmerayamajjappamādaṭṭhānā*, *vivaṭacchado*). Tokens with alternatives: 232 → 227.
- **Fresh random sample:** 60 tokens, seed 20261224, `docs/lemmatizer_v24_sample60_seed20261224.tsv`, stratified as before. **59/60 in both v2.3 and v2.4**; no sampled lemma differs (two tokens lose an alternative: *khandhā* loses *khandhā*, *no* loses *na*). The miss is #19 *aparitassaṃ* → *aparitassa* (adj), where the present participle *aparitassanta* ("not being agitated") is right; it is an alternative.
- **Tests:** full suite 529 passed, 1 skipped (`TestV24Folds` and `TestV24Rules` new).
- **--v23:** `PYTHONPATH=src python3 src/lemmatize_canon.py --v23 --priors <v2.3 table>` (the table from `git show d95d9e81d:data/lemmatizer/lemma_priors_v2.json`) was run and gives every corpus file of v2.3 byte for byte.

Reproducing v2.4:

```
python3 scripts/build_lemma_variant_groups.py                  # variant groups (mass from the v2.3 corpus)
PYTHONPATH=src python3 src/lemmatize_canon.py --estimate-priors  # priors + full corpus
PYTHONPATH=src python3 scripts/v24_changes.py                  # attribution vs v2.3 (and samples: RULE:N:SEED)
PYTHONPATH=src python3 scripts/v24_prior_ablation.py           # knock-on attribution
python3 src/lemmatizer_v24_report.py                            # the change tables above
```

**Noticed, not fixed** (outside the v2.4 list, and changing them would move v2.2 results): DPD analyses *na* as "masc voc sg" (of na 4), so `_is_sg_vocative` counts it as a singular vocative; this can let the v2.2 *te* rule fire in segments with *na*. The new imperative rule excludes *na* explicitly.

## v2.2 follow-up fixes

A code review of the changes in v2.2 found nothing critical or high and ten medium or low issues. All are fixed here as general rules with tests (`TestV22Fixes` in `tests/test_lemmatizer_v2.py`), on the same `context`, `splits2`, and `v22_overrides` rules, so `--v21` and `--v2` are unaffected.
- The evidence is the code review, DPD, and concordances of the forms concerned.
- The held-out gold set was not opened, and DPD's example and source fields were not used.
- Precision and recall samples are `docs/lemmatizer_v22r_*.tsv` (drawn by `scripts/v22_samples.py`) and summarised below. Every sample was judged by me in context.

- **Negations hidden in an elided vowel** (about 200 tokens; avijjāhetuko, saṅkhārakkhandhapariyāpanno, saṅkhārahetukaṃ, cittahetukaṃ, vedanāhetukā, taṇhāhetukaṃ, napariyāpannaṃ, upetarūpaṃ, nāmahetuk-).
  - *Rule (`_hides_negation`):* a candidate split that reads a part of DPD's first split as its a-/an- negation is never chosen when the first split is the plain concatenation of its parts AND either the part before ends in short a (saṅkhāra|hetuka: an elided a- would leave ā) or that part is spelled as its own lemma and the candidate only re-spells it (avijjā|hetuka vs avijja + ahetuka). Parts are compared with the stem-final vowel folded (ā/a, o/a, ī/i, ṃ).
  - *Not blocked:* where the boundary vowel is an inflected form's long ā that really is the elided a-, the negated reading stays available (vipākābyākataṃ = vipāka + abyākata, kusalābyākate).
  - A simpler formulation ("never introduce a negation when a split without one reconstructs") would have broken those two, so the narrower rule is used.
  - This also restores saṅkhāra (not saṅkhā).
  - *Residuals, wrong before and after:* kiriyābyākata and kusalākusalābyākata get byākata where abyākata is meant, because DPD lists the plain split first and the prior margin does not move it.
- **atthī before the quotative.**
  - *Rule (`_before_quotative`, context pass):* a free word ending in ī or ū directly before ti/iti is lemmatized as its short form, as the verb if the short form is a finite verb, else by the short form's own type-level choice. The lengthening is sandhi before the quotative (atthī ti = atthi + iti).
  - It applies only when the short form gives a different lemma. **2,847 tokens**, far more than the 108 atthī: most are present-tense verbs that v2.x had given the participle lemma (vijjatī ti → vijjanta, now vijjati; viharatī, pabhāsatī, upapajjatī, gacchantī, hontī), plus atthī → atthi and dehī → deti.
  - Precision on 40 random affected tokens (seed 1103): **39/40**. The miss is assū ti (optative 3rd pl of atthi), now assosi, which was also wrong before (assu).
  - The atthī change in the frozen v2.2 came from the re-estimated priors and no rule: the assaṃ override anchored atthi as a verb and moved the noun mass. It was the one change no rule accounted for; with this rule every change below is attributed to a fix ("other" is 0).
- **sati recall.** The locative absolute is about 60–65% of sati, not 35% (corrected above).
  - *Extended rule (`_sati_is_loc_abs`):* (a) the nearest word before sati, skipping enclitics and words of address (all DPD analyses vocative, or ADDRESS_WORDS: āvuso, bhante, bho, …), is a locative other than samaye; or (b) the nearest word after it, skipping enclitics and vā, is a locative.
  - Examples: rūpe kho bhikkhave sati, roge hi bho gotama sati, sati vā upādisese, sati sati āyatane, sati antarāye, sati paccaye.
  - **805 tokens** (was 602).
  - Precision of the new firings: **40/40** on 40 of the 204 (seed 1101).
  - Recall: 1 of 20 random untouched sati (seed 1102) is a locative absolute ("parihāyi sati uttariṃ karaṇīye", locative two words after). That suggests about 40 of the 783 remaining sati tokens are still missed.
  - A clause-wide search for any earlier locative was not adopted: sati "mindfulness" often follows a locative of place or object in the same clause ("tasmiṃ tasmiṃ vatthusmiṃ sati sūpaṭṭhitā").
- **te.**
  - Another te nearby no longer counts as a plural marker. Formulas such as "idaṃ te khāditabbaṃ idaṃ te na khāditabbaṃ" now get the same lemma throughout.
  - *Plural cases:* te at the start of a segment is now the plural pronoun, because the 2nd-person te is an enclitic and does not open a clause ("te na sakkoma saññāpetuṃ", snp3.9, mn98). A 3rd plural verb spelled -un (gaccheyyun ti) is recognised.
  - *Tried and rejected:* letting a 1st plural verb block the rule, as suggested. It would have reverted 19 right tvaṃ tokens ("nivesanaṃ te deva māpessāma", "we will build for you"; "sace te agaru vaseyyāma") to fix 2.
  - **967 tokens.** Precision **39/40** (seed 1105; the miss, "apāhaṃ te na jānāmi", is unclear).
  - Recall: 5 of 20 untouched te (seed 1106) are still "you" (tasmātiha te gahapati, yattha te vusitaṃ pure), about 25%, so about 3,100 tokens. These keep tvaṃ as an alternative.
- **Statistics:** `_stats.json` `top_lemmas` now counts the lemmas as written to the corpus, after the context rules.
- **Priors option:** a new `--priors PATH` option. The help text now says exactly what `--v2` and `--v21` reproduce: the corpus of that version, given that version's prior table from git, except the custom-lemma corrections (gandhāsā etc., nosi), which apply to every rule set.
- **Split regressions:** the split regressions found are the elided-vowel negation cases above and are fixed. aggīva (13 tokens, aggi + eva) remains, as documented in the v2.2 section.
- **assaṃ.**
  - The override's pos is now opt, as in DPD (root √as 1 kept); this changes the pos of the 154 free assaṃ tokens and the 57 component ones, which the lemma-level table below does not count.
  - Inside a split, assaṃ is atthi only when the other parts are ahaṃ or particles (cassaṃ, panassaṃ, vatassāhaṃ, ahampāssaṃ, assan ti); the neutral particles api/eva alone do not decide.
  - assampi "the horse too", assamāruyha, soḷasaṃsaṃ, pīṇaṃsaṃ, and the futures in -issaṃ now get the ordinary choice. This is still ima, wrong but no longer the copula.
  - 97 component tokens: 57 atthi (all right), 40 other.
- **KEEP_SPLIT.**
  - The chāpi comment is corrected: DPD has no meaning_1, but meaning_2 "young of an animal; chick".
  - *vāti:* the verb in verse opens the line ("vāti gandho disā sabbā", dhp56 "vāti devesu uttamo"), while the quotative vā + iti closes a list item. A segment-initial vāti followed by more text is therefore the verb "blows". All 8 such tokens are the verb; the other 206 stay vā + iti.
  - From the earlier concordance of all 214, one mid-segment verb remains split: thag12.1 "yena vāti disodisaṃ".
- **Long splits:** a split of three or more parts now "reconstructs" only if every part has a DPD reading and the parts' inner letters appear in order in the word. midhekacce is no longer m + idha + ekacca with a lemma-less "m".

**Results**
- **Change counts:** see the generated table below (3,594 tokens, 0.13%, all attributed to a fix).
- **Prior table:** re-estimated, and unchanged: sha256 `d6195282037575221fcb7929d71e2ced51f8ac49e0bd671583ab1a9a075c4141`. The fixes act on splits, components, and context, not on the free-standing candidate sets.
- **Coverage:** unchanged.
- **DN 14 (development data):** 951/1,258 (75.6%), 17 other-DPD-reading, and 290 convention, identical to the frozen v2.2 token for token. No DN 14 compared word is touched by the fixes: its sati tokens were already caught, and its te and quotative tokens are unaffected.
- **Fresh random sample:** 60 tokens, seed 20261126, `docs/lemmatizer_v22r_sample60_seed20261126.tsv`. **59/60 in both the frozen v2.2 and the fixed version**; no sampled token differs. The miss is #22 itthattāyā ti (ittha + tāyi instead of itthatta), wrong in both.

## v2.3 fixes

A second code review of v2.2 found two lemmatizer regressions. Both are fixed as general rules on the existing `splits2` and `context` rules (so `--v21` and `--v2` are unaffected), with tests (`TestV23Fixes` in `tests/test_lemmatizer_v2.py`). No rule is keyed to a text, sutta, or token. The held-out gold set was not opened, and DPD's example and source fields were not used (the new code reads DPD's `neg`, `construction`, and `meaning_1`).

- **A lexical a-word mistaken for a negation.** `_hides_negation` (the v2.2 elided-vowel negation rule) treated any initial a/an difference as a negation, so for atthattā it rejected atthi + attā ("is there a self?") because attā looks like a + ttā next to DPD's first split attha + ttā.
  - *Rule:* a candidate whose a-/an- part differs from the plain split only by that prefix is blocked as a hidden negation only with evidence of negation (`_is_negation_of`): DPD marks the a-form's headword as negative (its `neg` field, or a construction starting with the prefix na: "na > a + hetu + ka"), or the plain part is a DPD headword and the a-form is spelled a(n) + its lemma with a negating (or empty) meaning (apariyāpanna has no neg mark or meaning in DPD). attā (atta 1.1 "self") has neither.
  - *Kept without negation evidence:* (a) a candidate that only re-spells the word before and moves the boundary a into the next part (muttattā is mutta + ttā, the abstract suffix, not mutto + attā), and (b) the lemma-spelled case of the v2.2 negation rule (avijjā + hetuko).
  - *Added (d):* without negation evidence, a candidate that also gives the word before a different lemma is blocked, since it re-analyses both words on prior mass alone. Without (d), the first run changed 14 tokens: the 5 atthattā right, but buddhipaṭilābhattā (paṭilābhī + attā) and vādasatassu (sati + assu) worse, and yānassu (6, ya + assosi) and paññapanena (paññā + ima) different but still wrong. With (d), atthattā (which keeps DPD's lemma atthi for the word before) is the only type affected.
  - **5 tokens change** (all atthattā, SN 44.10), all 5 judged right: atthi + attā, components atthi/pr and atta/masc.
- **Quote normalisation bypassed the context rules.** `_before_quotative` (the v2.2 quotative rule) took the short form's type-level lemma, so "passaddhiyā satī ti" got the noun sati, while "passaddhiyā sati" is the locative absolute santa.
  - *Rule:* the short form goes through the same token-level rules (`_context_token`: sati, te, vāti) in its place in the segment, then the result is compared with the long form's lemma; the recorded surface stays the long form.
  - **1 token changes** (ne15:25.1 satī: sati → santa), judged right.
  - *assū ti (10 tokens, AN 5.48, AN 5.50, Mnd 16, Vinaya ss10):* unchanged, still assosi. No context rule covers assu, so the context pass has nothing to apply. Bare assu is the same type-level assosi throughout the corpus (about 200 tokens), almost always the optative copula ("ye assu darathā") or the noun "tear" ("medo assu vasā"). That is a type-level choice for a later fix, not a quote-rule effect.

**Results**
- **Change counts** vs f2b5b33a4 (all 2,847,446 tokens, `scripts/v23_samples.py`, list in `docs/lemmatizer_v23_all_changes.tsv`): split 5, quote 1, other 0. Every change was hand-checked: 6/6 right.
- **Prior table:** re-estimated, unchanged: sha256 `d6195282037575221fcb7929d71e2ced51f8ac49e0bd671583ab1a9a075c4141`.
- **Coverage:** unchanged.
- **DN 14 (development data):** 951/1,258 (75.6%), 17 other-DPD-reading, 290 convention, identical to v2.2 token for token (`summary_v23.txt`).
- **Fresh random sample:** 60 tokens, seed 20261127, `docs/lemmatizer_v23_sample60_seed20261127.tsv`. **57/60 in both v2.2 and v2.3**; no sampled token differs. Misses: #12 assu → assosi (the optative copula, see above), #20 nānaṃ → na (nāna "different"), and #57 nanahetu → nanu + ahetu (na + na + hetu).

<!-- BEGIN V2.2 REVIEW GENERATED by src/lemmatizer_v22_report.py; do not edit by hand -->

### frozen v2.2 -> v2.2 with review fixes change counts (token by token)

All 2,847,446 tokens at commit 2eb82571c compared with the working tree.

| Fix | Tokens changed |
|---|---:|
| sati | 205 |
| te | 95 |
| before quotative | 2,847 |
| vāti | 8 |
| assaṃ | 37 |
| splits (negations, long splits) | 402 |
| other | 0 |
| **all** | **3,594** (0.13%) |

#### sati: top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| sati | 204 | sati | santa |
| sati | 1 | santa | sati |

#### te: top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| te | 56 | ta | tvaṃ |
| te | 39 | tvaṃ | ta |

#### before quotative: top 25 changed types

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

#### vāti: top 25 changed types

| Form | Tokens | before | after |
|---|---:|---|---|
| vāti | 8 | vā+iti | vāti |

#### assaṃ: top 25 changed types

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

#### splits (negations, long splits): top 25 changed types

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

## v2.1 -> v2.2 (residual errors)

Fixes for six residual lemmatizer errors found after an evaluation of v2.1, as **v2.2** (`LEMMATIZER_VERSION = "2.2"`, default `V22_RULES`; `--v21` reproduces v2.1). Every rule is general and documented in `src/lemmatize_canon.py`.
- The evidence is the evaluation, DPD (lookup analyses and headwords), DN 14 (dev set), and concordances of the forms concerned.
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
   - Recall is deliberately limited: the evaluation's sample suggests about 5,000 te tokens are 2nd person, so about 4,000 remain ta. They are marked with tvaṃ as an alternative.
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

Code review of the frozen v2 (20 Nov 2026) confirmed every v2 number and checksum and found
systematic problems, fixed here as **v2.1** (`LEMMATIZER_VERSION = "2.1"`).
Each fix is a rule (`V21_FIXES`), so `Lemmatizer(rules=V2_RULES)` still
reproduces v2 (with v2's prior table) and `--v2` runs it. The fixes come from
the review, DPD itself, and DN 14 (dev set) only; the held-out gold set was
not opened. DPD's example and source fields were not used.

**The fixes**

- **B1 splits.**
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
- **B2 function words.**
  - *no* → the particle *no* (ind), with *ahaṃ* and *na* as alternatives. Samples in the code review found the particle in 16–17 of 20 tokens canon-wide and 13–15 of 20 in the suttas.
  - *va* → *va* (ind), with alternatives eva, iva, and vā. Rule 3 had given all 132 tokens vāti "blows".
  - *te* is unchanged (*ta*; *tvaṃ* is an alternative). A sample check found the 2nd person in about 8 of 20 tokens, so about 40% of *te* is wrong. This belongs in the error analysis, with *sati* (about 35% locative absolute by the first 20-token sample check; a later check and the v2.2 rules put it at about 60-65%, see the v2.2 follow-up fixes section) and *no* (now right about 80% of the time instead of 20%).
- **B3 overrides inside split words.** satova → sata + eva; subhantveva → … + iti + eva; satiyāpi → sati.
- **B4 components.** Letters, verbal endings, conjugational signs, roots, and suffixes are demoted inside components too ("in comps" readings and prefixes stay). Examples: cepi = ce + api (not ca), tañce, hīnañca = hīna + ca, lokahito = … + hita, yānasukhaṃ = yāna + ….
- **B5 copula.** Fused -asmi/-amhi/-osmi/-omhi is the copula *atthi* (pr, √as 1), as DPD gives asmi and amhi ("pr 1st sg of atthi"), not the pronoun attā. This affects 92 tokens in 32 types.
- **B6 LOW items.**
  - *Metrical base:* a free form whose only DPD readings are non-free uses its metrical base. cā → ca **ind** (was letter), hī → hi ind, ahū → hoti. This is 72 tokens with a new lemma and 690 with a new pos.
  - *Statistics:* `_stats.json` `top_lemmas` now counts tokens, not distinct forms.
  - *Raw exports:* `export_tipitaka_raw` and `export_tipitaka_suttas_raw` now honour `use_lemmas`. True gives lemmatized text; the default is now False, raw text, with the …pe… elision marks removed unless `include_editorial=True`.
  - *Custom lemmas:* the invented masculine lemmas gandhāsa, rasāsa, phoṭṭhabbāsa, and puttāsa are now X + āsā "longing" (32 tokens). This custom-lemma change applies to every rule set. nekāsī is kept as a potential DPD addition.
  - *Pos and root:* pos and root come from DPD's first reading of the chosen lemma, and `lemma_alternatives` lists other *lemmas* only. Same-spelling homonyms (patta "bowl"/"attained"/"leaf") therefore get the right lemma string but possibly the wrong pos or root, with no alternative recorded. Pos- and root-level counts should be read with that in mind.
- **Change-rate wording.** The v1 → v2 figure of 11.55% counts top-level lemmas only. Counting tokens whose sandhi components changed as well, v1 → v2 changed 386,182 tokens (13.56%). The v2 → v2.1 table below gives top-level, components-only, and any.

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
- **Fresh random sample.** 60 tokens, stratified 9 DN, 9 MN, 9 SN, 9 AN, 8 KN, 8 Vinaya, and 8 Abhidhamma, with seed 20261121 (the code review's sample check used 20261120). Drawn by `scripts/sample_tokens_v21.py`; the table is `docs/lemmatizer_v21_sample60_seed20261121.tsv`.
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
