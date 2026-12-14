# Pre-registered scoring protocol for the single held-out v2 run

Written 2026-11-19, BEFORE any v2 output has been scored. Once the hashes below are
recorded, nothing in this protocol, gold_items.jsonl, or score.py may change.

## Test set
gold_items.jsonl (DPD v0.4.20261026 example_1/example_2; version DOI 10.5281/zenodo.23659255).
Items located in DN 14 (v2 development data) are EXCLUDED from all headline figures.
Results including them are reported once, as a footnote.

## Corpus scored
The frozen, merged corpus (lemmatizer-v2 rules run on the integrated pipeline-fixes data),
run exactly once with --final-heldout-run. The v1 scores from the same scorer serve as the baseline.

## Primary metric
Whole-token lemma accuracy, CONVENTION-NORMALIZED:
- A gold headword that DPD's own grammar field defines as a form of another headword
  ("aor of X", "abl of X", "voc pl of X", ...) is mapped to X. This applies the corpus convention,
  documented before the test set existed, and is the "convention-relaxed" mapping in score.py.
- DPD "ti 2" (abbr. of iti) maps to iti.
Reported raw, with a bootstrap 95% CI (resampling headwords), and post-stratified by form frequency.

## Key secondary
The same metric on the DPD-ambiguous subset (the direct test of disambiguation).

## Also reported, for transparency
Strict (unnormalized) accuracy, component accuracy, lemma+POS accuracy, per-collection
breakdowns, and the post-stratified-by-ambiguity estimate. The token-frequency-weighted
figure goes in an appendix only (unstable: dominated by a few forms).

## Failure handling
Items unaligned in v2 because tokenization changed are counted and reported. If they
exceed 1% of scorable items, both the count and the scores with unaligned items treated
as wrong are reported. No rule in the lemmatizer is changed in response to this run.

## Frozen

Frozen 2026-11-19 15:25 PST (2026-11-19T23:25:02Z). SHA-256, computed before this section was appended:

| file | sha256 |
|---|---|
| gold_items.jsonl | 47af3c05e78701b3d1023447dc3425c2a6ca7168e44197a236ba4956c52dec42 |
| scripts/score.py | 6c2f79c607470a3f02f2325ab4210d26fd8b56406765397d447b70287a248093 |
| scripts/gd_common.py | ead35ab39afc59f72dae9fca04ae5930b05f592f33236153363b155a0fb13805 |
| PREREGISTRATION.md (before this section) | 07ff3b50d3c3d33efaa54366528f9e2f3fb6c1299f5cb5ddb62fbc157272793c |
| cache/corpus_strata.json (read by score.py for post-stratification) | ec7789981649ccd748c6bae30ab44cf8025209a6fc75e781716008893c088b88 |
| scripts/03_gold.py (built gold_items.jsonl) | 27ae7d9db6024e67e55ec1feb315e1ed1932725f41f3251c94613597060ab9d5 |

Operational definition of the primary metric, as implemented in the frozen score.py: a whole-token prediction is correct if it equals `gold_mapped` (homonym number stripped; "!" form headwords resolved) or `gold_norm` (the base lemma that DPD's grammar field names for tense headwords, POS aor/fut/opt/imperf/cond/perf/imp, and for indeclinables with "<case> of X"; "ti 2" -> iti). That is the "convention-relaxed" mapping, accepting either lemma. Requiring the base lemma alone is reported as a secondary row ("normalized gold only"). Participles, absolutives, and other "<x> of y" headwords outside those POS are NOT remapped; they are lemmas in the corpus convention.

Baseline (v1, `scores_v1.md`, DN 14 excluded): primary 93.6% [93.3, 93.9], post-stratified 85.4% [82.7, 87.9], n = 42,329; key secondary 58.4% [56.7, 60.1], post-stratified 61.4% [57.5, 65.1], n = 4,721. Unaligned: 0.

Held-out run: `python3 scripts/score.py --corpus <frozen corpus> --label v2 --final-heldout-run`, once. Verify the hashes first with `shasum -a 256` on the files above.

## Post-review rescore (declared 2026-11-20T17:04:14Z, before running it)

A code review after the single held-out run found systematic lemmatizer bugs unrelated to this gold set:
- first-listed DPD splits taken blindly;
- `no` always → ahaṃ;
- overrides not applied inside compounds;
- letter, ending, and root candidates inside components;
- the copula lemmatized as attā.

Who saw what (corrected 2026-11-20 after the second independent code review; the earlier wording said that no reviewer saw gold, which was false):
- Two reviewers were given access to gold-dpd to audit it: a contamination-and-reproducibility reviewer and the first independent code review. Both audited gold items and recomputed scores (the first by rerunning the frozen scorer; the second with its own independent checker, which did not import score.py), so they saw gold items, predictions, and scores. (Wording corrected 2026-11-21 after the third independent code review.) Their reports state findings about the scorer and protocol (the accept-either metric; post-stratification), plus code-path checks for contamination. Their lemmatizer findings (for example, the copula as attā) are stated as corpus-wide rules with corpus examples.
- The lemmatizer code reviewers and every fixing agent were barred from gold-dpd. Each fix was a general rule taken from a consolidated fix list, which contains no gold items or error lists.
- So the v2.1 fixes were not tuned on gold items, but they were chosen by people who had seen reports written by gold-aware reviewers. The paper must say this rather than claim that everyone involved was blind to the gold. The fixed lemmatizer is v2.1 (pali-canon lemmatizer-v2 8162992da; merged into revision-integration c93bf0708; data/lemmatized tree sha 970ca907…).

This section declares ONE further scoring run:
- label v21;
- the frozen scorer, gold, and rules (hashes above, unchanged);
- corpus ~/pali-canon-integration/data/lemmatized at c93bf0708.

The paper reports BOTH:
- the pre-registered single run (v2, scores_v2.md), as the held-out result;
- this post-review run, labelled as such.

No rule or gold change accompanies it, and there will be no further runs.
