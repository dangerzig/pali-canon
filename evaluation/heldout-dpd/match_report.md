# DPD examples: match to the v1 corpus

66,449 example slots (DPD v0.4.20261026, example_1 + example_2).

Classes: **a** whole-token match; **b1** bolded span is one sandhi/compound component of a corpus token (component matched); **b2** bolded span is part of a corpus token but no component matches (token unsplit or split differently); **c** not found; **x** out of scope.

## Out of scope (x)

| reason | n |
|---|---:|
| multi-word or sandhi headword | 1,840 |
| unmappable: no source given | 1,712 |
| multi-word or idiom headword | 1,078 |
| unmappable: Kaccāyana grammar | 895 |
| commentary: aṭṭhakathā on MN | 834 |
| commentary: aṭṭhakathā on DHP | 770 |
| commentary: aṭṭhakathā on DN | 676 |
| commentary: aṭṭhakathā on JA | 587 |
| commentary: aṭṭhakathā on AN | 472 |
| commentary: aṭṭhakathā on VIN | 438 |
| commentary: aṭṭhakathā on SN | 326 |
| unmappable: Visuddhimagga (not in corpus) | 261 |
| unmappable: Bālāvatāra grammar | 148 |
| commentary: aṭṭhakathā on UD | 118 |
| commentary: aṭṭhakathā on SNP | 106 |
| commentary: aṭṭhakathā on TH | 88 |
| commentary: aṭṭhakathā on CP | 84 |
| no bolded form | 81 |
| commentary: aṭṭhakathā on APA | 52 |
| commentary: aṭṭhakathā on ITI | 47 |
| commentary: aṭṭhakathā on VV | 45 |
| commentary: aṭṭhakathā on PM | 35 |
| commentary: aṭṭhakathā on KHP | 31 |
| unmappable: devotional text | 26 |
| commentary: aṭṭhakathā on PV | 23 |
| commentary: aṭṭhakathā on KP | 18 |
| commentary: aṭṭhakathā on THI | 18 |
| commentary: ṭīkā on DN | 16 |
| commentary: aṭṭhakathā on VISM | 14 |
| unmappable: Padarūpasiddhi grammar | 13 |
| commentary: aṭṭhakathā on BV | 12 |
| commentary: aṭṭhakathā on NP | 12 |
| unmappable: Saddanīti grammar | 9 |
| unmappable: post-canonical Abhidhamma text | 8 |
| commentary: anuṭīkā on DN | 8 |
| commentary: ṭīkā on SN | 7 |
| commentary: aṭṭhakathā on ADh | 7 |
| commentary: aṭṭhakathā on DhS | 6 |
| commentary: ṭīkā on MN | 6 |
| unmappable: Abhidhānappadīpikā (lexicon) | 5 |
| commentary: ṭīkā on AP | 5 |
| unmappable: Kathāvatthu commentary | 4 |
| commentary: ṭīkā on AN | 4 |
| commentary: ṭīkā on VIN | 2 |
| commentary: aṭṭhakathā on DPH | 2 |
| unmappable: traditional verse | 1 |
| commentary: ṭīkā on VV | 1 |
| unmappable: grammar (taddhita examples; Payogasiddhi?) | 1 |
| commentary: ṭīkā on KV | 1 |
| commentary: aṭṭhakathā on VIBH | 1 |
| commentary: ṭīkā on VA | 1 |
| unmappable: Pātimokkha preliminaries (pubbakicca) | 1 |

## In scope: 55,493 items

| collection | n | a | b1 | b2 | c | % scorable (a+b1) |
|---|---:|---:|---:|---:|---:|---:|
| DN | 5,829 | 4,539 | 200 | 582 | 508 | 81.3 |
| MN | 11,388 | 8,672 | 443 | 1,410 | 863 | 80.0 |
| SN | 8,804 | 7,026 | 381 | 968 | 429 | 84.1 |
| AN | 9,512 | 7,371 | 377 | 1,166 | 598 | 81.5 |
| KN | 14,296 | 10,659 | 1,068 | 1,825 | 744 | 82.0 |
| Vinaya | 5,569 | 4,180 | 182 | 739 | 468 | 78.3 |
| Abhidhamma | 95 | 72 | 6 | 9 | 8 | 82.1 |
| **all** | 55,493 | 42,519 | 2,657 | 6,699 | 3,618 | 81.4 |

## By source abbreviation

| abbrev | text | n | a | b1 | b2 | c |
|---|---|---:|---:|---:|---:|---:|
| MN | Majjhimanikāya | 11,388 | 8,672 | 443 | 1,410 | 863 |
| AN | Aṅguttaranikāya | 9,512 | 7,371 | 377 | 1,166 | 598 |
| SN | Saṃyuttanikāya | 8,804 | 7,026 | 381 | 968 | 429 |
| DN | Dīghanikāya | 5,829 | 4,539 | 200 | 582 | 508 |
| VIN | Vinaya | 5,498 | 4,128 | 180 | 737 | 453 |
| SNP | Suttanipāta | 3,762 | 2,850 | 284 | 435 | 193 |
| TH | Theragāthā | 2,353 | 1,737 | 140 | 362 | 114 |
| DHP | Dhammapada | 2,309 | 1,687 | 179 | 340 | 103 |
| THI | Therīgāthā | 1,347 | 928 | 91 | 230 | 98 |
| JA | Jātaka (verses) | 1,109 | 849 | 111 | 97 | 52 |
| UD | Udāna | 743 | 588 | 21 | 98 | 36 |
| APA | Therāpadāna | 468 | 359 | 38 | 50 | 21 |
| ITI | Itivuttaka | 461 | 351 | 35 | 52 | 23 |
| MIL | Milindapañha | 421 | 300 | 61 | 51 | 9 |
| NIDD | Niddesa | 411 | 306 | 23 | 36 | 46 |
| VV | Vimānavatthu | 171 | 140 | 13 | 7 | 11 |
| BV | Buddhavaṃsa | 169 | 126 | 25 | 16 | 2 |
| KHP | Khuddakapāṭha | 168 | 118 | 13 | 22 | 15 |
| PV | Petavatthu | 137 | 113 | 8 | 11 | 5 |
| API | Therī-apadāna | 80 | 50 | 13 | 9 | 8 |
| PM | Paṭisambhidāmagga | 74 | 58 | 5 | 6 | 5 |
| BHI | Vinaya (Bhikkhunīvibhaṅga) | 71 | 52 | 2 | 2 | 15 |
| CP | Cariyāpiṭaka | 68 | 59 | 6 | 2 | 1 |
| VIBH | Vibhaṅga | 47 | 39 | 0 | 4 | 4 |
| NP | Nettippakaraṇa | 24 | 20 | 2 | 1 | 1 |
| DhS | Dhammasaṅgaṇī | 23 | 13 | 3 | 5 | 2 |
| PTP | Peṭakopadesa | 21 | 20 | 0 | 0 | 1 |
| KV | Kathāvatthu | 16 | 15 | 1 | 0 | 0 |
| PP | Puggalapaññatti | 5 | 4 | 0 | 0 | 1 |
| DHS | Dhammasaṅgaṇī | 4 | 1 | 2 | 0 | 1 |

## Match type within a / b

| class | how | n |
|---|---|---:|
| a | exact | 42,223 |
| a | fuzzy | 296 |
| b1 | joined | 2,321 |
| b1 | joined-fuzzy | 15 |
| b1 | substring | 321 |
| b2 | joined | 6,252 |
| b2 | joined-fuzzy | 44 |
| b2 | substring | 403 |

## Not found (c): reasons

| reason | n |
|---|---:|
| sentence found, form not found | 2,803 |
| sentence not found | 724 |
| bold spans several corpus tokens | 71 |
| no candidate segment | 20 |

## Unmappable source abbreviations (not canonical texts in the corpus)

| abbrev | n | reason |
|---|---:|---|
| (empty) | 1,712 | unmappable: no source given |
| kacc | 895 | unmappable: Kaccāyana grammar |
| MNa | 834 | commentary: aṭṭhakathā on MN |
| DHPa | 770 | commentary: aṭṭhakathā on DHP |
| DNa | 676 | commentary: aṭṭhakathā on DN |
| JAa | 587 | commentary: aṭṭhakathā on JA |
| ANa | 472 | commentary: aṭṭhakathā on AN |
| VINa | 438 | commentary: aṭṭhakathā on VIN |
| SNa | 326 | commentary: aṭṭhakathā on SN |
| VISM | 261 | unmappable: Visuddhimagga (not in corpus) |
| b | 148 | unmappable: Bālāvatāra grammar |
| UDa | 118 | commentary: aṭṭhakathā on UD |
| SNPa | 106 | commentary: aṭṭhakathā on SNP |
| THa | 88 | commentary: aṭṭhakathā on TH |
| CPa | 84 | commentary: aṭṭhakathā on CP |
| APAa | 52 | commentary: aṭṭhakathā on APA |
| ITIa | 47 | commentary: aṭṭhakathā on ITI |
| VVa | 45 | commentary: aṭṭhakathā on VV |
| PMa | 35 | commentary: aṭṭhakathā on PM |
| KHPa | 31 | commentary: aṭṭhakathā on KHP |
| buddhavandana | 26 | unmappable: devotional text |
| PVa | 23 | commentary: aṭṭhakathā on PV |
| KPa | 18 | commentary: aṭṭhakathā on KP |
| THIa | 18 | commentary: aṭṭhakathā on THI |
| DNt | 16 | commentary: ṭīkā on DN |
| VISMa | 14 | commentary: aṭṭhakathā on VISM |
| padar | 13 | unmappable: Padarūpasiddhi grammar |
| BVa | 12 | commentary: aṭṭhakathā on BV |
| NPa | 12 | commentary: aṭṭhakathā on NP |
| saddan | 9 | unmappable: Saddanīti grammar |
| ADhM | 8 | unmappable: post-canonical Abhidhamma text |
| DNnt | 8 | commentary: anuṭīkā on DN |
| SNt | 7 | commentary: ṭīkā on SN |
| ADha | 7 | commentary: aṭṭhakathā on ADh |
| DhSa | 6 | commentary: aṭṭhakathā on DhS |
| MNt | 6 | commentary: ṭīkā on MN |
| AP | 5 | unmappable: Abhidhānappadīpikā (lexicon) |
| APt | 5 | commentary: ṭīkā on AP |
| KVA | 4 | unmappable: Kathāvatthu commentary |
| ANt | 4 | commentary: ṭīkā on AN |
| VINt | 2 | commentary: ṭīkā on VIN |
| DPHa | 2 | commentary: aṭṭhakathā on DPH |
| Trad | 1 | unmappable: traditional verse |
| VVt | 1 | commentary: ṭīkā on VV |
| PRS | 1 | unmappable: grammar (taddhita examples; Payogasiddhi?) |
| KVt | 1 | commentary: ṭīkā on KV |
| VIBHa | 1 | commentary: aṭṭhakathā on VIBH |
| VAt | 1 | commentary: ṭīkā on VA |
| PAT | 1 | unmappable: Pātimokkha preliminaries (pubbakicca) |

Whole-token items whose gold headword is a DPD form headword: 1,413. Whole-token items whose form is DPD-ambiguous (mapped): 4,751 (11.2%). Gold headword listed in DPD's lookup for the form: 97.1%. Items whose example has several different bolded forms (first used): 1,182.
