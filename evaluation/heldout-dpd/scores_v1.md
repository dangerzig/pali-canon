# DPD-example gold: scores for v1

Corpus: `~/pali-canon/data/lemmatized`  
Protocol: `PREREGISTRATION.md`. Gold: `gold_items.jsonl` (DPD v0.4.20261026 examples, version DOI 10.5281/zenodo.23659255). Primary metric: whole-token lemma accuracy, convention-normalized (homonym numbers stripped; form headwords resolved; tense headwords and adverbial indeclinables may resolve to the base lemma DPD's grammar names, i.e. either the DPD headword or that base lemma is accepted; ti 2 -> iti). Items in DN 14 (v2 development data) are excluded from all rows except the footnote. 95% CIs: percentile bootstrap over DPD headwords, 2,000 resamples, seed 20261217. Post-stratified = reweighted to the corpus distribution of form frequency (`cache/corpus_strata.json`).

Item status: component/ok 2,657, token/ok 42,401, token/over-split 118  
Unaligned (tokenization changed): 0 of 45,176 scorable items (0.00%); 1% rule not triggered.

## Headline (DN 14 excluded)

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| **Primary**: whole tokens, convention-normalized | 42,329 | 93.6 | [93.3, 93.9] | 85.4 | [82.7, 87.9] |
| **Key secondary**: DPD-ambiguous whole tokens, convention-normalized | 4,721 | 58.4 | [56.7, 60.1] | 61.4 | [57.5, 65.1] |

Footnote (DN 14 included):

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| whole tokens, convention-normalized, incl. DN 14 | 42,519 | 93.6 | [93.3, 93.8] | 85.3 | [82.5, 87.9] |
| DPD-ambiguous whole tokens, convention-normalized, incl. DN 14 | 4,751 | 58.4 | [56.7, 60.1] | 61.3 | [57.3, 65.1] |

DN 14 items: 190 whole tokens, 3 components.

## Also reported (DN 14 excluded)

| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |
|---|---:|---:|---|---:|---|
| whole tokens, strict (DPD headwords, form headwords resolved only) | 42,329 | 91.8 | [91.5, 92.1] | 81.0 | [78.1, 83.6] |
| DPD-ambiguous whole tokens, strict | 4,721 | 42.9 | [41.2, 44.6] | 46.8 | [42.7, 50.6] |
| whole tokens, normalized gold only (base lemma required where DPD grammar names one) | 42,329 | 91.0 | [90.7, 91.3] | 83.1 | [80.4, 85.7] |
| DPD-ambiguous whole tokens, normalized gold only | 4,721 | 56.3 | [54.6, 58.0] | 59.9 | [56.0, 63.7] |
| whole tokens, lenient (strict, or raw DPD headword) | 42,329 | 92.4 | [92.1, 92.7] | 82.5 | [79.9, 85.0] |
| whole tokens, unambiguous forms, convention-normalized | 37,608 | 98.0 | [97.9, 98.2] | 96.7 | [94.5, 98.2] |
| whole tokens, lemma and DPD POS both correct (strict gold) | 42,329 | 88.5 | [88.2, 88.9] | 75.6 | [72.8, 78.3] |
| whole tokens, orthography-tolerant (strict gold) | 42,329 | 94.6 | [94.4, 94.9] | 85.3 | [82.7, 87.8] |
| whole tokens, exact form match only, convention-normalized | 42,036 | 94.2 | [93.9, 94.4] | 85.7 | [83.0, 88.2] |
| components, convention-normalized | 2,654 | 92.8 | [91.7, 93.7] | 84.6 | [74.0, 91.6] |
| components, strict | 2,654 | 91.1 | [90.0, 92.2] | 78.3 | [65.9, 87.2] |
| components, DPD-ambiguous, convention-normalized | 189 | 51.9 | [44.2, 58.9] | 62.0 | [37.5, 80.0] |

Whole tokens, convention-normalized, post-stratified to the corpus ambiguity share (23.4% of corpus tokens ambiguous): 42,329 items; 88.7% [88.3, 89.2]


### By collection (whole tokens, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 4,349 | 93.6 | [92.9, 94.3] |
| MN | 8,672 | 93.9 | [93.4, 94.4] |
| SN | 7,026 | 93.3 | [92.7, 93.9] |
| AN | 7,371 | 94.9 | [94.4, 95.4] |
| KN | 10,659 | 91.9 | [91.3, 92.5] |
| Vinaya | 4,180 | 95.3 | [94.6, 96.0] |
| Abhidhamma | 72 | 97.2 | [93.1, 100.0] |

### By collection (components, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 197 | 92.9 | [88.9, 96.4] |
| MN | 443 | 93.0 | [90.5, 95.3] |
| SN | 381 | 92.7 | [89.9, 95.3] |
| AN | 377 | 93.1 | [90.2, 95.7] |
| KN | 1,068 | 92.4 | [90.6, 94.1] |
| Vinaya | 182 | 93.4 | [89.6, 96.7] |
| Abhidhamma | 6 | 100.0 | [100.0, 100.0] |

### By collection, DPD-ambiguous whole tokens, convention-normalized

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DN | 470 | 59.6 | [54.9, 63.9] |
| MN | 946 | 60.9 | [57.6, 64.0] |
| SN | 752 | 57.3 | [53.5, 60.8] |
| AN | 703 | 60.5 | [56.7, 64.0] |
| KN | 1,455 | 55.2 | [52.4, 58.0] |
| Vinaya | 390 | 61.3 | [55.8, 66.8] |
| Abhidhamma | 5 | 80.0 | [40.0, 100.0] |

### By DPD part of speech (whole tokens, convention-normalized; POS with n >= 100, rest pooled)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| adj | 11,472 | 97.5 | [97.1, 97.8] |
| masc | 8,043 | 94.3 | [93.6, 94.9] |
| nt | 5,011 | 97.6 | [97.2, 98.1] |
| pr | 3,980 | 91.7 | [90.8, 92.6] |
| fem | 3,353 | 83.7 | [82.3, 85.1] |
| pp | 2,140 | 96.1 | [95.1, 96.9] |
| ind | 1,906 | 88.1 | [86.3, 89.9] |
| prp | 1,404 | 84.0 | [81.9, 86.3] |
| aor | 1,304 | 93.2 | [91.6, 94.6] |
| abs | 1,108 | 97.7 | [96.5, 98.7] |
| ptp | 684 | 97.1 | [95.7, 98.3] |
| pron | 489 | 80.4 | [75.6, 85.1] |
| ger | 398 | 84.7 | [80.0, 88.7] |
| inf | 353 | 98.6 | [97.2, 99.7] |
| opt | 181 | 70.7 | [62.0, 78.5] |
| card | 158 | 88.0 | [81.3, 93.8] |
| fut | 140 | 87.1 | [81.3, 92.8] |
| other | 205 | 80.5 | [74.0, 86.6] |

### Ambiguity and gold type (whole tokens, convention-normalized)

| group | n | accuracy % | 95% CI |
|---|---:|---:|---|
| DPD-ambiguous (after form resolution) | 4,721 | 58.4 | [56.7, 60.1] |
| unambiguous | 37,608 | 98.0 | [97.9, 98.2] |
| ambiguous on raw DPD headwords | 5,589 | 62.8 | [61.4, 64.2] |
| form not in DPD lookup | 733 | 85.5 | [82.8, 88.1] |
| gold is a DPD form headword | 1,403 | 66.2 | [63.2, 69.4] |
| gold changed by convention normalization | 1,926 | 95.5 | [94.4, 96.5] |

## Appendix: token-frequency weighted (unstable; dominated by a few forms)

| set | n | accuracy % | 95% CI |
|---|---:|---:|---|
| whole tokens, convention-normalized, weighted by corpus frequency of the form | 42,329 | 80.1 | [73.7, 85.7] |
