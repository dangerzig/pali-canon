# Random-token lemma evaluation: protocol (fixed 2026-11-21, before any judging)

Purpose: estimate lemma accuracy on ordinary corpus text. The held-out DPD-example
set over-represents rare words and is closed, so it cannot measure the released
lemmatizer. This evaluation also measures lemmatizer v2.4 (round 12) against v2.3.

Sample (`sample.py`, seed 20261229, drawn from the v2.3 freeze, integration 921c91bd5):
- stratum *ambiguous*: tokens carrying `lemma_alternatives` (492,034 tokens);
- stratum *unambiguous*: the other non-editorial tokens (2,313,837 tokens);
- 300 and 200 tokens, simple random within each stratum. Weights are the stratum sizes.

Judging:
- Judges are language-model instances (Claude), given `judge_brief.txt` only. They do not see
  which lemmatizer version produced an analysis and do not read the pipeline code, the gold-dpd
  set, or any other evaluation. They may query the DPD database read-only.
- Verdicts are CORRECT, ACCEPTABLE (right word, different citation convention or spelling of the
  same headword), and WRONG.

Round A (baseline): every item is judged on its v2.3 analysis.

Round B (after v2.4 is frozen):
- Items whose analysis changed (lemma, POS, components, or alternatives) are re-judged on the
  v2.4 analysis by fresh judges with the same brief.
- So are 50 randomly chosen unchanged items (seed 20261230), as a drift check: their round-B
  verdicts measure judge consistency and do not replace the round-A verdicts.
- Unchanged items keep their round-A verdict.

Reported:
- weighted accuracy (CORRECT) and weighted CORRECT+ACCEPTABLE, for v2.3 and v2.4, overall and
  per stratum;
- Wilson intervals per stratum and normal intervals for the weighted figure, as in the apparatus
  evaluation;
- the drift-check agreement.

The lemmatizer agent for v2.4 is barred from this directory. No rule may be changed in response
to this evaluation's round-A results before round B; v2.4 is fixed by round 12 alone.

## Amendment (2026-11-21, after an independent review of rounds A and B; before any round C judging)

1. **Harmonized strict measure.** Review found that the two round-A judges applied the brief's citation rule differently (one graded tense/absolutive headwords ACCEPTABLE, the other CORRECT). `summarize.py` now also reports `harmonized`: a CORRECT verdict counts ACCEPTABLE when the analysis's lemma is a DPD tense, absolutive, or gerund headword (aor, abs, ger, fut, opt, imp, cond, perf, imperf, inf) that DPD does not also list as an indeclinable. The recorded verdicts are unchanged. Both figures are reported, and the paper uses the harmonized one as the strict figure.
2. **Validation.** `summarize.py` rejects missing, duplicate, or invalid verdicts, and requires the re-judged round to cover exactly its changed and drift items.
3. **Round C (lemmatizer v2.5, the final version).**
   - `round_prep.py <repo> <v2.5 commit> round_c 20261232 20261233` lists the sampled items whose analysis differs from v2.3, plus 50 unchanged drift items.
   - A fresh judge with the same brief judges them.
   - Round B (v2.4) is kept as recorded; it is not reused for v2.5.

## Amendment 2 (2026-11-21, after round C and an independent review of it)

The harmonized measure now also applies the citation rule to each component of a split token, as the brief's component standard requires (previously only the top-level lemma was tested). On the current verdict files this changes no item in any round (the same five items are harmonized), so no reported figure moves. The number generator now passes its own DPD database to `compute()` and hashes every `round_*_judged_*.csv` the reader consumes.
