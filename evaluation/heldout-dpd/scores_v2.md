# DPD-example gold: scores for v2

Corpus: `~/pali-canon-integration/data/lemmatized`  
Protocol: `PREREGISTRATION.md`. Gold: `gold_items.jsonl` (DPD v0.4.20261026 examples, version DOI 10.5281/zenodo.23659255). Primary metric: whole-token lemma accuracy, convention-normalized (homonym numbers stripped; form headwords resolved; tense headwords and adverbial indeclinables may resolve to the base lemma DPD's grammar names, i.e. either the DPD headword or that base lemma is accepted; ti 2 -> iti). Items in DN 14 (v2 development data) are excluded from all rows except the footnote. 95% CIs: percentile bootstrap over DPD headwords, 2,000 resamples, seed 20261217. Post-stratified = reweighted to the corpus distribution of form frequency (`cache/corpus_strata.json`).

Item status: component/ok 2,657, token/ok 42,401, token/over-split 118  
Unaligned (tokenization changed): 0 of 45,176 scorable items (0.00%); 1% rule not triggered.

## Headline (DN 14 excluded)

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| **Primary**: whole tokens, convention-normalized | 42,329 | 95.0 | [94.8, 95.3] | 91.3 | [89.0, 93.3] |
| **Key secondary**: DPD-ambiguous whole tokens, convention-normalized | 4,721 | 66.7 | [65.1, 68.2] | 73.8 | [70.2, 77.2] |

Footnote (DN 14 included):

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| whole tokens, convention-normalized, incl. DN 14 | 42,519 | 95.0 | [94.8, 95.3] | 91.3 | [89.1, 93.3] |
| DPD-ambiguous whole tokens, convention-normalized, incl. DN 14 | 4,751 | 66.7 | [65.1, 68.3] | 73.8 | [70.3, 77.3] |

DN 14 items: 190 whole tokens, 3 components.

## Also reported (DN 14 excluded)

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| whole tokens, strict (DPD headwords, form headwords resolved only) | 42,329 | 93.9 | [93.6, 94.1] | 88.1 | [85.7, 90.4] |
| DPD-ambiguous whole tokens, strict | 4,721 | 56.6 | [55.0, 58.4] | 64.7 | [60.8, 68.3] |
| whole tokens, normalized gold only (base lemma required where DPD grammar names one) | 42,329 | 91.8 | [91.5, 92.1] | 87.8 | [85.6, 89.9] |
| DPD-ambiguous whole tokens, normalized gold only | 4,721 | 59.0 | [57.3, 60.7] | 66.6 | [62.9, 70.0] |
| whole tokens, lenient (strict, or raw DPD headword) | 42,329 | 93.9 | [93.7, 94.2] | 88.4 | [85.9, 90.6] |
| whole tokens, unambiguous forms, convention-normalized | 37,608 | 98.6 | [98.5, 98.7] | 99.0 | [98.7, 99.3] |
| whole tokens, lemma and DPD POS both correct (strict gold) | 42,329 | 90.8 | [90.5, 91.1] | 83.5 | [80.9, 85.8] |
| whole tokens, orthography-tolerant (strict gold) | 42,329 | 96.0 | [95.8, 96.2] | 89.8 | [87.4, 92.1] |
| whole tokens, exact form match only, convention-normalized | 42,036 | 95.6 | [95.4, 95.8] | 91.6 | [89.4, 93.7] |
| components, convention-normalized | 2,654 | 94.1 | [93.2, 95.0] | 84.4 | [69.8, 95.1] |
| components, strict | 2,654 | 93.1 | [92.2, 94.1] | 79.7 | [64.8, 91.0] |
| components, DPD-ambiguous, convention-normalized | 189 | 63.0 | [55.6, 70.5] | 61.2 | [38.3, 82.9] |

Whole tokens, convention-normalized, post-stratified to the corpus ambiguity share (23.4% of corpus tokens ambiguous): 42,329 items; 91.1% [90.7, 91.5]


### By collection (whole tokens, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 4,349 | 94.1 | [93.4, 94.8] |
| MN | 8,672 | 94.9 | [94.4, 95.4] |
| SN | 7,026 | 95.1 | [94.6, 95.7] |
| AN | 7,371 | 95.7 | [95.2, 96.2] |
| KN | 10,659 | 94.4 | [94.0, 94.9] |
| Vinaya | 4,180 | 96.3 | [95.7, 97.0] |
| Abhidhamma | 72 | 95.8 | [91.7, 100.0] |

### By collection (components, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 197 | 93.4 | [89.8, 96.5] |
| MN | 443 | 94.4 | [92.1, 96.4] |
| SN | 381 | 94.8 | [92.3, 96.9] |
| AN | 377 | 93.4 | [90.7, 95.8] |
| KN | 1,068 | 93.9 | [92.4, 95.3] |
| Vinaya | 182 | 95.1 | [91.8, 97.8] |
| Abhidhamma | 6 | 100.0 | [100.0, 100.0] |

### By collection, DPD-ambiguous whole tokens, convention-normalized

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 470 | 61.3 | [56.9, 65.8] |
| MN | 946 | 67.2 | [64.0, 70.5] |
| SN | 752 | 69.1 | [65.8, 72.4] |
| AN | 703 | 66.4 | [62.8, 69.9] |
| KN | 1,455 | 66.0 | [63.4, 68.6] |
| Vinaya | 390 | 70.5 | [65.4, 75.5] |
| Abhidhamma | 5 | 60.0 | [20.0, 100.0] |

### By DPD part of speech (whole tokens, convention-normalized; POS with n >= 100, rest pooled)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| adj | 11,472 | 97.2 | [96.9, 97.5] |
| masc | 8,043 | 94.5 | [94.0, 95.1] |
| nt | 5,011 | 96.6 | [96.0, 97.1] |
| pr | 3,980 | 94.0 | [93.2, 94.7] |
| fem | 3,353 | 91.7 | [90.6, 92.7] |
| pp | 2,140 | 94.9 | [93.7, 95.9] |
| ind | 1,906 | 93.9 | [92.5, 95.2] |
| prp | 1,404 | 88.2 | [86.4, 90.1] |
| aor | 1,304 | 96.2 | [95.1, 97.2] |
| abs | 1,108 | 98.3 | [97.3, 99.1] |
| ptp | 684 | 96.8 | [95.4, 98.1] |
| pron | 489 | 93.5 | [90.4, 96.3] |
| ger | 398 | 88.9 | [85.2, 92.3] |
| inf | 353 | 98.6 | [97.2, 99.7] |
| opt | 181 | 80.1 | [72.8, 87.3] |
| card | 158 | 95.6 | [91.6, 98.7] |
| fut | 140 | 86.4 | [80.1, 92.2] |
| other | 205 | 86.3 | [80.3, 92.0] |

### Ambiguity and gold type (whole tokens, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DPD-ambiguous (after form resolution) | 4,721 | 66.7 | [65.1, 68.2] |
| unambiguous | 37,608 | 98.6 | [98.5, 98.7] |
| ambiguous on raw DPD headwords | 5,589 | 71.8 | [70.4, 73.2] |
| form not in DPD lookup | 733 | 86.6 | [84.2, 89.1] |
| gold is a DPD form headword | 1,403 | 91.7 | [89.9, 93.5] |
| gold changed by convention normalization | 1,926 | 96.1 | [95.1, 97.1] |

## Appendix: token-frequency weighted (unstable; dominated by a few forms)

| set | n | accuracy % | 95% CI |
|---|---:|---:|---|
| whole tokens, convention-normalized, weighted by corpus frequency of the form | 42,329 | 91.1 | [87.7, 94.0] |
