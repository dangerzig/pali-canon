# DPD-example gold: scores for v21

Corpus: `~/pali-canon-integration/data/lemmatized`  
Protocol: `PREREGISTRATION.md`. Gold: `gold_items.jsonl` (DPD v0.4.20261026 examples, version DOI 10.5281/zenodo.23659255). Primary metric: whole-token lemma accuracy, convention-normalized (homonym numbers stripped; form headwords resolved; tense headwords and adverbial indeclinables may resolve to the base lemma DPD's grammar names, i.e. either the DPD headword or that base lemma is accepted; ti 2 -> iti). Items in DN 14 (v2 development data) are excluded from all rows except the footnote. 95% CIs: percentile bootstrap over DPD headwords, 2,000 resamples, seed 20261217. Post-stratified = reweighted to the corpus distribution of form frequency (`cache/corpus_strata.json`).

Item status: component/component-unaligned 5, component/ok 2,652, token/ok 42,418, token/over-split 101  
Unaligned (tokenization changed): 5 of 45,176 scorable items (0.01%); 1% rule not triggered.

## Headline (DN 14 excluded)

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| **Primary**: whole tokens, convention-normalized | 42,329 | 95.1 | [94.8, 95.3] | 91.1 | [88.9, 93.3] |
| **Key secondary**: DPD-ambiguous whole tokens, convention-normalized | 4,721 | 67.0 | [65.4, 68.6] | 73.6 | [69.8, 77.1] |

Footnote (DN 14 included):

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| whole tokens, convention-normalized, incl. DN 14 | 42,519 | 95.1 | [94.8, 95.3] | 91.1 | [88.8, 93.3] |
| DPD-ambiguous whole tokens, convention-normalized, incl. DN 14 | 4,751 | 66.9 | [65.3, 68.5] | 73.6 | [69.8, 77.3] |

DN 14 items: 190 whole tokens, 3 components.

## Also reported (DN 14 excluded)

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| whole tokens, strict (DPD headwords, form headwords resolved only) | 42,329 | 93.9 | [93.7, 94.2] | 87.9 | [85.3, 90.4] |
| DPD-ambiguous whole tokens, strict | 4,721 | 56.9 | [55.3, 58.6] | 64.5 | [60.6, 68.2] |
| whole tokens, normalized gold only (base lemma required where DPD grammar names one) | 42,329 | 91.9 | [91.5, 92.1] | 87.6 | [85.3, 89.8] |
| DPD-ambiguous whole tokens, normalized gold only | 4,721 | 59.2 | [57.6, 60.9] | 66.3 | [62.6, 70.0] |
| whole tokens, lenient (strict, or raw DPD headword) | 42,329 | 94.0 | [93.7, 94.2] | 89.7 | [87.5, 91.8] |
| whole tokens, unambiguous forms, convention-normalized | 37,608 | 98.6 | [98.5, 98.7] | 99.1 | [98.8, 99.3] |
| whole tokens, lemma and DPD POS both correct (strict gold) | 42,329 | 90.8 | [90.5, 91.1] | 83.3 | [80.7, 85.9] |
| whole tokens, orthography-tolerant (strict gold) | 42,329 | 96.0 | [95.8, 96.2] | 89.6 | [87.0, 92.1] |
| whole tokens, exact form match only, convention-normalized | 42,036 | 95.7 | [95.5, 95.9] | 91.5 | [89.2, 93.6] |
| components, convention-normalized | 2,649 | 94.3 | [93.4, 95.3] | 90.9 | [82.8, 96.5] |
| components, strict | 2,649 | 93.4 | [92.4, 94.4] | 85.8 | [76.1, 93.5] |
| components, DPD-ambiguous, convention-normalized | 188 | 66.0 | [58.8, 73.2] | 74.8 | [54.9, 89.2] |

Whole tokens, convention-normalized, post-stratified to the corpus ambiguity share (23.4% of corpus tokens ambiguous): 42,329 items; 91.2% [90.8, 91.6]


### By collection (whole tokens, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 4,349 | 94.1 | [93.4, 94.8] |
| MN | 8,672 | 95.0 | [94.5, 95.4] |
| SN | 7,026 | 95.2 | [94.7, 95.7] |
| AN | 7,371 | 95.8 | [95.3, 96.2] |
| KN | 10,659 | 94.5 | [94.0, 94.9] |
| Vinaya | 4,180 | 96.4 | [95.7, 97.0] |
| Abhidhamma | 72 | 95.8 | [91.7, 100.0] |

### By collection (components, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 197 | 93.4 | [89.8, 96.5] |
| MN | 443 | 94.6 | [92.4, 96.6] |
| SN | 379 | 95.0 | [92.8, 97.1] |
| AN | 376 | 93.6 | [90.7, 96.0] |
| KN | 1,066 | 94.2 | [92.7, 95.6] |
| Vinaya | 182 | 95.6 | [92.4, 98.4] |
| Abhidhamma | 6 | 100.0 | [100.0, 100.0] |

### By collection, DPD-ambiguous whole tokens, convention-normalized

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 470 | 61.3 | [56.9, 65.7] |
| MN | 946 | 67.5 | [64.4, 70.6] |
| SN | 752 | 69.3 | [65.9, 72.6] |
| AN | 703 | 66.9 | [63.3, 70.4] |
| KN | 1,455 | 66.1 | [63.6, 68.7] |
| Vinaya | 390 | 71.3 | [66.1, 76.3] |
| Abhidhamma | 5 | 60.0 | [20.0, 100.0] |

### By DPD part of speech (whole tokens, convention-normalized; POS with n >= 100, rest pooled)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| adj | 11,472 | 97.2 | [96.9, 97.6] |
| masc | 8,043 | 94.5 | [94.0, 95.1] |
| nt | 5,011 | 96.6 | [96.0, 97.1] |
| pr | 3,980 | 94.1 | [93.3, 94.8] |
| fem | 3,353 | 91.7 | [90.6, 92.8] |
| pp | 2,140 | 95.0 | [93.9, 96.0] |
| ind | 1,906 | 94.4 | [93.2, 95.7] |
| prp | 1,404 | 88.2 | [86.4, 90.1] |
| aor | 1,304 | 96.2 | [95.1, 97.2] |
| abs | 1,108 | 98.3 | [97.3, 99.1] |
| ptp | 684 | 96.8 | [95.4, 98.1] |
| pron | 489 | 92.6 | [89.3, 95.4] |
| ger | 398 | 88.9 | [85.2, 92.3] |
| inf | 353 | 98.6 | [97.2, 99.7] |
| opt | 181 | 80.1 | [72.8, 87.3] |
| card | 158 | 96.8 | [93.8, 99.4] |
| fut | 140 | 86.4 | [80.1, 92.2] |
| other | 205 | 86.3 | [80.3, 92.0] |

### Ambiguity and gold type (whole tokens, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DPD-ambiguous (after form resolution) | 4,721 | 67.0 | [65.4, 68.6] |
| unambiguous | 37,608 | 98.6 | [98.5, 98.7] |
| ambiguous on raw DPD headwords | 5,589 | 72.0 | [70.6, 73.4] |
| form not in DPD lookup | 733 | 86.6 | [84.2, 89.1] |
| gold is a DPD form headword | 1,403 | 91.5 | [89.6, 93.3] |
| gold changed by convention normalization | 1,926 | 96.3 | [95.3, 97.2] |

## Appendix: token-frequency weighted (unstable; dominated by a few forms)

| set | n | accuracy % | 95% CI |
|---|---:|---:|---|
| whole tokens, convention-normalized, weighted by corpus frequency of the form | 42,329 | 91.1 | [87.7, 94.1] |
