# Tables (recomputed by summarize.py)

## Part 1: precision

Judged entries: 240

| stratum | pool | n | CORRECT | 95% CI | PARTLY | 95% CI | WRONG | 95% CI | category right |
|---|---|---|---|---|---|---|---|---|---|
| DN | 39,172 | 30 | 24 (80.0%) | 62.7-90.5 | 4 (13.3%) | 5.3-29.7 | 2 (6.7%) | 1.8-21.3 | 27/30 (90.0%) |
| MN | 50,832 | 30 | 26 (86.7%) | 70.3-94.7 | 3 (10.0%) | 3.5-25.6 | 1 (3.3%) | 0.6-16.7 | 29/30 (96.7%) |
| SN | 84,257 | 30 | 27 (90.0%) | 74.4-96.5 | 2 (6.7%) | 1.8-21.3 | 1 (3.3%) | 0.6-16.7 | 29/30 (96.7%) |
| AN | 68,690 | 30 | 27 (90.0%) | 74.4-96.5 | 3 (10.0%) | 3.5-25.6 | 0 (0.0%) | 0.0-11.4 | 30/30 (100.0%) |
| Vinaya | 103,308 | 30 | 28 (93.3%) | 78.7-98.2 | 2 (6.7%) | 1.8-21.3 | 0 (0.0%) | 0.0-11.4 | 30/30 (100.0%) |
| KN | 134,948 | 30 | 27 (90.0%) | 74.4-96.5 | 2 (6.7%) | 1.8-21.3 | 1 (3.3%) | 0.6-16.7 | 28/30 (93.3%) |
| Abhidhamma-final | 26,994 | 30 | 28 (93.3%) | 78.7-98.2 | 2 (6.7%) | 1.8-21.3 | 0 (0.0%) | 0.0-11.4 | 28/30 (93.3%) |
| Abhidhamma-provisional | 183,101 | 30 | 7 (23.3%) | 11.8-40.9 | 4 (13.3%) | 5.3-29.7 | 19 (63.3%) | 45.5-78.1 | 10/30 (33.3%) |

### Headline (pool-share weighted, Abhidhamma-provisional excluded; stratified Wilson with Kish effective n)

| measure | weighted % | 95% CI | n_eff |
|---|---|---|---|
| CORRECT | 89.8 | 84.5-93.4 | 180 |
| CORRECT or PARTLY | 97.7 | 94.3-99.1 | 174 |
| WRONG | 2.3 | 0.9-5.7 | 174 |
| category right | 96.2 | 92.2-98.2 | 173 |
| CORRECT, sensitivity (fragment=yes counted as PARTLY) | 74.3 | 67.3-80.1 | 176 |

Fragment entries (fragment=yes) per stratum, total / of which CORRECT: DN 7/4, MN 10/6, SN 6/6, AN 3/2, Vinaya 10/8, KN 4/3, Abhidhamma-final 1/1, Abhidhamma-provisional 2/0.

Unweighted pooled CORRECT over the headline strata: 187/210 = 89.0% (84.1-92.6).

### Category accuracy by stored category (all strata)

| category | n | right | % |
|---|---|---|---|
| addition | 12 | 10 | 83.3 |
| lexical | 35 | 30 | 85.7 |
| morphological | 7 | 6 | 85.7 |
| omission | 12 | 11 | 91.7 |
| orthographic | 34 | 33 | 97.1 |
| peyyala | 67 | 48 | 71.6 |
| word_division | 73 | 73 | 100.0 |

### Verdict by stored category (all strata)

| category | n | CORRECT | PARTLY | WRONG |
|---|---|---|---|---|
| addition | 12 | 10 | 0 | 2 |
| lexical | 35 | 27 | 6 | 2 |
| morphological | 7 | 6 | 0 | 1 |
| omission | 12 | 10 | 1 | 1 |
| orthographic | 34 | 33 | 1 | 0 |
| peyyala | 67 | 37 | 12 | 18 |
| word_division | 73 | 71 | 2 | 0 |

### Non-CORRECT entries

| id | text | entry | category | verdict | cat right | fragment | reason |
|---|---|---|---|---|---|---|---|
| DN-02 | dn29 | 911 | addition | WRONG | no | no | Ce is aligned to the next formula item ('evampi kho ... abyākataṃ na hoti', the na-hoti question) whereas at Ee's place (the hoti item) Ce reads 'abyākataṃ kho āvuso bhagavatā hoti' like Ee, so the Ce addition is spurious. |
| DN-03 | dn34 | 124 | peyyala | PARTLY | yes | yes | Expansion fragments staggered across witnesses: M/Be/Se '…pe…' (after 'dhamme kaṅkhati vicikicchati') grouped with Ce 'Puna' from a different item (Ce's saṅghe item); differences real but misgrouped. |
| DN-04 | dn3 | 614 | peyyala | PARTLY | yes | yes | Expansion interleaved across witnesses: M/Be 'upekkhako' (3rd jhāna) grouped with Ce 'kho' (nīvaraṇa simile), and M's 1st-3rd jhāna expansion placed before Ee 'paṭhamajjhānaṃ', which is then paired with M's 'tatiyaṃ jhānaṃ'. |
| DN-11 | dn7 | 101 | word_division | PARTLY | yes | yes | M/Be sarīran’ti vā (word division) and Se omission are right, but Ce is staggered across its repeated paragraph: the span is Ce's 'taṃ jīvaṃ taṃ sarīranti'vā', not the 'aññaṃ ... sarīranti'vāti' at Ee's place. |
| DN-22 | dn16 | 2731 | addition | WRONG | no | no | Spurious addition: 'sāvako' is in Ee's compound 'Tathāgata-sāvako'; the real difference is Tathāgata-sāvako vs 'tathāgatassa sāvako' (compound vs genitive phrase), split here into a lexical entry plus a false addition. |
| DN-23 | dn30 | 811 | lexical | PARTLY | no | no | M/Be 'Bahuvividhā gihīnaṃ' right, but Ce 'Bahuvividhāni gihīnamarahāni' is split across this and the next entry, so Ce's gihīnaṃ is misgrouped; Ce's real difference (bahuvividhāni for bahuvividha) is an ending, not lexical. |
| MN-15 | mn38 | 37 | peyyala | PARTLY | yes | yes | Expansion staggered across witnesses: M/Be/Ce 'desitaṃ' grouped with Se 'saṃsarati' (Se's expansion was shifted into the preceding entry), so Se is misgrouped. |
| MN-19 | mn12 | 173 | lexical | WRONG | no | yes | Se abbreviates the formula ('ime vata …pe… pajānāti'); its 'pajānāti' (end of the yathākammūpage phrase) is paired with Ee 'upapannā', a spurious lexical variant inside Se's peyyāla omission run. |
| MN-23 | mn72 | 238 | lexical | PARTLY | yes | yes | Se uppajjati (lexical) right, but Ce is misaligned: its 'upapajjatīti' is from the first limb of its written-out tetralemma, while at Ee's 'neva upapajjati' Ce reads like Ee. |
| MN-25 | mn1 | 172 | peyyala | PARTLY | yes | yes | M/Be/Se expansion fragment right, but Ce's written-out text is interleaved at other entries ('Khayā rāgassa', 'vītarāgattā') from a different paragraph, so Ce is misgrouped with Ee here. |
| SN-03 | sn24_96 | 104 | lexical | WRONG | no | no | Ce 'sukhaṃ' comes from 'dukkhaṃ vā taṃ sukhaṃ vāti' in a drifted Ce expansion block, not a parallel of Ee 'oḷārikaṃ vā sukhumaṃ vā'; spurious lexical variant. |
| SN-06 | sn43_12 | 319 | peyyala | PARTLY | yes | no | Se lacking the …pe… is real, but Ce 'pacchā' is from the end-of-sutta exhortation in a drifted Ce block, misaligned with Ee's marker. |
| SN-28 | sn51_30 | 3 | word_division | PARTLY | yes | no | Ee ekam antaṃ vs ekamantaṃ is right, but Ce's token is the 'ekamantaṃ' of its expanded 'ekamantaṃ nisīdiṃsu' rather than the parallel 'Ekamantaṃ nisinne' two words later. |
| AN-07 | an8_73 | 130 | lexical | PARTLY | yes | no | Se 'yo cāyaṃ' against Ee 'Yo ca khvāyaṃ' is real (Se lacks kho), but Ee 'ca' is split into a separate Se omission (entry 129) although Se's cāyaṃ contains it. |
| AN-13 | an10_70 | 23 | lexical | PARTLY | yes | no | saṃsagga vs saṃsaṭṭha is a real lexical variant, but Ee 'ca' is left out of the unit although the others' 'asaṃsaṭṭhakathañca' contains it, producing a spurious omission at entry 24. |
| AN-17 | an10_22 | 50 | peyyala | PARTLY | yes | yes | Ce's expansion of 'Yam p' Ānanda …pe…' is placed before Ee 'yathābhūtaṃ pajānāti' (shifted by the repeated phrase), so Ce 'Yampanānanda' is separated from Ee 'Yam p' Ānanda' and entry 51 pairs Ee's Yam/idam block with Ce's idam text only. |
| Vinaya-01 | suttavibhanga1 | 1281 | peyyala | PARTLY | yes | yes | Se's expansion vadati (where Ee abbreviates) is right, but Ce's vadati is its final 'vadati viññāpeti' of a differently arranged list, misgrouped with Se here while Se's viññāpeti falls in a later entry. |
| Vinaya-15 | mahavagga | 21816 | peyyala | PARTLY | yes | yes | M/Be write out what Ee abbreviates, but Ce's differently ordered expansion is interleaved with theirs, so Ce's dhammapatirūpakena (from 'paṭippassaddhaṃ dhammapatirūpakena vaggehi') is grouped with M/Be's from a different phrase. |
| KN-14 | mnd | 13866 | omission | WRONG | no | no | M/Be/Ce do not omit rūpaṃ vedanā saññā: they write the list as one compound rūpavedanāsaññāsaṅkhāraviññāṇā, which the next entry pairs with saṃkhārā alone; this is a compounding (word-division/morphological) difference, misdescribed as an omission. |
| KN-20 | ps | 16770 | peyyala | PARTLY | yes | yes | Ce's 'kho pana' is real Ce text in its written-out run, but it comes from a different sentence (taṃ kho pana dhammacakkaṃ appativattiyaṃ ...) that is forced against Ee's 'taṃ dhammaṃ pavattetīti', so the surrounding Ce alignment is wrong. |
| KN-29 | ja | 20060 | orthographic | PARTLY | no | no | Alignment right, but Ce vadaññu against vadaññū is a word-final vowel-length difference, which §5 excludes from the orthographic folds (bhikkhu/bhikkhū is its morphological example), so 'orthographic' is the wrong category. |
| Abhidhamma-final-07 | abhidhamma/dhatukatha | 4512 | lexical | PARTLY | no | no | Alignment right (Ee dhammā-Sāsavā c'eva against dhammā sāsavehi ceva), but sāsavā / sāsavehi is the same stem with a different ending, so morphological, not lexical. |
| Abhidhamma-final-30 | abhidhamma/dhatukatha | 3138 | peyyala | PARTLY | no | no | M/Be/Ce/Se add the particle ca after saṃkilesikehi, correctly placed, but this is a plain particle addition, not an expansion of Ee's …pe… (which stands earlier for dhammehi ye dhammā), so the category should be addition. |
| Abhidhamma-provisional-01 | abhidhamma/patthana | 99189 | peyyala | WRONG | no | yes | Inside Ee's final Parāmāsavippayutta-parāmaṭṭha-duka sentence, M's paccayavasena (a far later section) and Se's rūpāvacaradukakusalattike sit at unrelated places, with Be/Ce at yet another (sanidassana) passage: drift at the end of the PTS Dukapaṭṭhāna. |
| Abhidhamma-provisional-03 | abhidhamma/patthana | 24453 | peyyala | WRONG | no | no | The added Appamāṇo comes from M's Parittattika kamma-paccaya text but is set inside Ee's Parittārammaṇattika ārammaṇa passage (after cetopariyañāṇaṃ paccavekkhanti): wrong section. |
| Abhidhamma-provisional-04 | abhidhamma/patthana | 11408 | peyyala | WRONG | no | no | The omission of khandhe (Ee's Vedanāttika pañhāvāra: sukhāya vedanāya sampayutte khandhe ārabbha) is spurious: every witness is located in count tables (paccanīyānuloma gaṇanā) at different places. |
| Abhidhamma-provisional-05 | abhidhamma/patthana | 60827 | peyyala | WRONG | no | no | M/Be's …pe… comes from the Cittasahabhū-duka, while Ee here is the Parāmāsa-duka hetu passage (khandhānaṃ …pe… ca rūpānaṃ); Ce/Se sit at yet another place: drift. |
| Abhidhamma-provisional-07 | abhidhamma/patthana | 68702 | peyyala | WRONG | no | no | Kileso ca nokileso ca (Kilesa-duka, atthi-paccaya) is set inside Ee's Parāmāsa-duka hetu-paccaya sentence; misaligned. |
| Abhidhamma-provisional-08 | abhidhamma/patthana | 31661 | omission | PARTLY | yes | no | Ee's count list transposes na aññamaññe ekaṃ, which M/Be/Se have earlier (recorded as an addition at entry 31657), so their omission here is real; but Ce is matched to its own copy in M's order, not to this position. |
| Abhidhamma-provisional-10 | abhidhamma/patthana | 14352 | peyyala | WRONG | no | no | M/Be's …pe… (before domanassaṃ uppajjati) is not at Ee's place (kāyāyatanaṃ kāyaviññāṇassa vatthu upādiṇṇupādāniyānaṃ, purejāta), and Ce/Se are in the Vipākattika: misaligned. |
| Abhidhamma-provisional-11 | abhidhamma/patthana | 82525 | peyyala | WRONG | no | no | kamme nava vipāke nava (a Sappaṭigha-duka count) is set inside Ee's Parāmāsavippayutta-duka sentence (ca rūpaṃ [] dve); end-of-Ee drift. |
| Abhidhamma-provisional-12 | abhidhamma/yamaka | 42243 | morphological | WRONG | no | no | Ee's indriye (paccanīka: cakkhuñca indriye ca ṭhapetvā) is set against M's anuloma Yā upekkhā indriyaṃ, a different passage, and Ce's empty reading sits elsewhere again. |
| Abhidhamma-provisional-13 | abhidhamma/yamaka | 38906 | peyyala | WRONG | no | no | Ee's puggala-section words (Aggamaggasamaṅgīnaṃ … no ca tesaṃ …pe… itaresaṃ, followed by Yattha) are set against a block of M's later puggalokāsa section (with tattha), so the long expansion is misplaced. |
| Abhidhamma-provisional-14 | abhidhamma/yamaka | 55514 | peyyala | PARTLY | yes | no | M/Be/Se vā in Yo vā pana is a correct expansion of Ee's Yo …pe…, but Ce is located a clause earlier and grouped with Ee as lacking it, though Ce has Yo vā pana. |
| Abhidhamma-provisional-15 | abhidhamma/patthana | 36160 | lexical | PARTLY | no | no | Ee …pe… ca …pe… ca …pe… ca is correctly set against sanidassanañca anidassanañca cittasamuṭṭhānañca, but Ce's cittasamu is a truncated word (an abbreviation by the method), not a lexical variant, so the primary category should be peyyala. |
| Abhidhamma-provisional-16 | abhidhamma/patthana | 96255 | peyyala | WRONG | no | yes | M's nava avigate and Se's reading come from far-later count sections, and Be/Ce are at still other places, all set inside Ee's final Parāmāsavippayutta-duka sentence; drift. |
| Abhidhamma-provisional-17 | abhidhamma/patthana | 89054 | peyyala | WRONG | no | no | avigate nava (an Anidassana count from another part of the Paṭṭhāna) is set inside Ee's final Parāmāsavippayutta-duka sentence; not at this place. |
| Abhidhamma-provisional-18 | abhidhamma/patthana | 78931 | peyyala | WRONG | no | no | The Vipākadhamma-pada text (Hetuṃ vipākadhammadhammaṃ paṭicca …) is set inside Ee's Parāmāsavippayutta-duka sentence; end-of-Ee drift. |
| Abhidhamma-provisional-19 | abhidhamma/yamaka | 42218 | peyyala | PARTLY | yes | no | Somanassaṃ is real text Ee abbreviates, but it is placed after Ee's Upekkhā indriyan ti (which is mis-paired with Sukhaṃ in entry 42213) instead of before it: the expansion fragment is at the wrong base span. |
| Abhidhamma-provisional-20 | abhidhamma/patthana | 17569 | peyyala | WRONG | no | no | Ee's …pe… after the Upādiṇṇattika purejāta sentence is set against M's …pe… in the Pītittika (pītisahagatañca sukhasahagatañca), a different tika. |
| Abhidhamma-provisional-21 | abhidhamma/patthana | 94444 | peyyala | WRONG | no | no | Nahetuñceva naahetukañca naakusalaṃ dhammaṃ paṭicca … (a Hetu-duka passage elsewhere in the Paṭṭhāna) is set inside Ee's final Parāmāsavippayutta-duka sentence; end-of-Ee drift. |
| Abhidhamma-provisional-22 | abhidhamma/yamaka | 51493 | peyyala | WRONG | no | no | The run of Ee words that all witnesses supposedly lack (… uppajjissati no ca … ñāṇena uppajjantānaṃ) is spurious: M/Be/Se are in an upekkhindriya/jīvitindriya passage and Ce elsewhere, so Ee's clause has no aligned parallel. |
| Abhidhamma-provisional-23 | abhidhamma/patthana | 85663 | peyyala | WRONG | no | no | M/Be/Ce's Hetuyā (Upekkhāsahagata-duka counts) is set inside Ee's Parāmāsavippayutta-duka sentence (ca rūpaṃ dve []), and Se is in yet another passage. |
| Abhidhamma-provisional-26 | abhidhamma/yamaka | 47137 | peyyala | WRONG | no | no | M/Be/Se's added upekkhindriyañca uppajjissati itthindriyañca uppajjissati … includes words Ee has right after (…pe… ca …pe… somanassind uppajjissati), so Ee's words are pushed onto later M text; Ce is located in a different clause. |
| Abhidhamma-provisional-27 | abhidhamma/patthana | 76805 | peyyala | WRONG | no | no | kammapaccayena (from the Arūpāvacara-duka kamma-paccaya text) is set at Ee's Imaṃ [] dukaṃ parāmāsadukasadisaṃ, an unrelated place. |
| Abhidhamma-provisional-29 | abhidhamma/patthana | 21777 | peyyala | WRONG | no | no | ācayagāmī dhammo (from the Ācayagāmittika paccaya text) is set inside Ee's Parittattika heading list (Paritta mahaggata [] appamāṇa); wrong section. |

## Part 2: recall

Judged positions: 140

| stratum | base tokens | weight | positions | with diff | diff % (95% CI) | covered | covered & correct | recall (95% CI) |
|---|---|---|---|---|---|---|---|---|
| DN | 146,909 | 0.080 | 20 | 10 | 50.0 (29.9-70.1) | 10 | 6 | 60.0 (31.3-83.2) |
| MN | 230,009 | 0.126 | 20 | 8 | 40.0 (21.9-61.3) | 8 | 8 | 100.0 (67.6-100.0) |
| SN | 259,049 | 0.142 | 20 | 11 | 55.0 (34.2-74.2) | 11 | 9 | 81.8 (52.3-94.9) |
| AN | 312,505 | 0.171 | 20 | 7 | 35.0 (18.1-56.7) | 7 | 7 | 100.0 (64.6-100.0) |
| Vinaya | 326,039 | 0.179 | 20 | 10 | 50.0 (29.9-70.1) | 10 | 10 | 100.0 (72.2-100.0) |
| KN | 447,497 | 0.245 | 20 | 9 | 45.0 (25.8-65.8) | 9 | 7 | 77.8 (45.3-93.7) |
| Abhidhamma-final | 103,902 | 0.057 | 20 | 8 | 40.0 (21.9-61.3) | 8 | 6 | 75.0 (40.9-92.9) |

Weighted recall (base-token weights, combined ratio estimator): **86.6%** (stratified bootstrap 95% CI 77.2-94.6).
Unweighted pooled recall: 53/63 = 84.1% (Wilson 73.2-91.1).
Weighted share of base words where some non-suspect witness differs: 45.1% (bootstrap 95% CI 36.4-54.1).

### Misses and mistreated differences

| id | text | base_index | word | covered | covered_by | heading_wrong | reason |
|---|---|---|---|---|---|---|---|
| P-DN-09 | dn22 | 748 | patissati-mattāya | yes | 157 |  | M/Be/Se lack the word because they abbreviate the refrain (…pe… at #151); entry is cat=omission though flagged expansion, while earlier entries of the same run are peyyala, so the category is wrong. |
| P-DN-11 | dn23 | 1226 | sammā-diṭṭhī | yes | 330 |  | Ce sammādiṭṭhi (final ī/i) recorded, but labelled orthographic; method §5 excludes word-final vowel length from the spelling folds (bhikkhu/bhikkhū is morphological). |
| P-DN-13 | dn25 | 879 | abbhokāsiko | yes | 182 |  | M/Be/Se abbhokāsikopi word division recorded, but Ce reading 'abbhokāsiko C pi' contains a stray 'C' markup token and makes the entry lexical; Ce actually agrees with Ee. |
| P-DN-18 | dn30 | 1819 | ti | yes | 598;599 | no | M/Ce/Se attach ti (with vikkamo lexical) and are recorded, but Ce's reading absorbs its heading Subumacchavilakkhaṇaṃ while Be's same heading is the separate heading addition #599 (staggered). |
| P-SN-07 | sn22_86 | 503 | bhante | yes | 168 |  | M/Be/Se have an extra question (Taṃ kiṃ maññasi anurādha rūpaṃ vedanā saññā saṅkhārā viññāṇaṃ tathāgato…) and lack Ee's 'Aññatra viññāṇā' question; it is split into a peyyāla-labelled addition (#168, not an expansion of an Ee abbreviation) plus spurious lexical/morphological pairings saṅkhārā/Aññatra, viññāṇaṃ/viññāṇā (#169-170). |
| P-SN-11 | sn35_32 | 143 | ti | yes | 74 |  | M/Be/Se vā”ti word division recorded, but Ce is misaligned into the kāya/phoṭṭhabba repetitions (its true parallel 'aniccaṃ vā ti' is ~110 words earlier and agrees with Ee), giving a spurious weak-paired lexical reading that sets the entry category. |
| P-KN-05 | kn/ja | 30070 | trāhmaṇā | yes | 11726 |  | M/Be/Se brāhmaṇā is recorded as lexical, but Ce, which also reads brāhmaṇā here, is misaligned and recorded as an omission (a spurious Ce omission run #11724-11727). |
| P-KN-10 | kn/ps | 29033 | ñāṇāni | yes | 8819 | no | End-title Vodānañāṇaniddeso catuttho after the word is recorded for M (heading, correctly), but Be has the same title and is listed as lacking it, its words instead staggered into #8820 (weak lexical vs Bhāṇavāraṃ) and #8821. |
| P-Abhidhamma-final-03 | abhidhamma/kathavatthu | 16100 | samannāgato | yes | 4169 |  | Ee lacks samannāgato ekadesaṃ ariyakantehi sīlehi (all others have the full formula); the gap entry #4169 records only part of it, and the rest is scattered as a spurious Ee na omission (#4168), a weak lexical ti/sīlehi (#4170), and a mislabelled peyyala (#4171, Ee has no abbreviation). |
| P-Abhidhamma-final-18 | abhidhamma/kathavatthu | 83248 | Ñāṇakathā | yes | 21961;21962 | no | End-title correctly flagged as heading and readings right (Be/Ce lack it; M adds niṭṭhitā, Se nirayapālakathā), but it is labelled peyyala-expansion although no witness abbreviates the title (the shared …pe… before it does not vary); it is a title omission/addition. |

Positions covered by a heading entry: 4 (heading_wrong=yes: 0: )
