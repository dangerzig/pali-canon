# Error analysis of v21 disagreements (sample of 200)

Source: `sample_v21.csv` (200 seeded random disagreements). Per-row judgments: `judged_v21.csv`. One category per row, plus whether the corpus lemma is acceptable in context (`corpus_right`).

## Counts by category

| category | n |
|---|---|
| homonym | 64 |
| form_headword | 55 |
| other | 44 |
| stem_or_gender | 25 |
| segmentation | 12 |
| gold_error | 0 |
| matching_error | 0 |
| **total** | **200** |

`other` is almost entirely orthographic: 37 spelling variants of one word (ṃ/ṅ, single/double consonant, vowel length: *saṃkilesa*/*saṅkilesa*, *paṭinissajati*/*paṭinissajjati*, *thīnamiddha*/*thinamiddha*) and 3 conjugation variants of one verb (*samiñjati*/*samiñjeti*, *gantheti*/*ganthati*, *pahiṇāti*/*pahiṇati*). The other 4 rows: a suffix variant (*amūlaka*/*amūlika*), a text variant (*dhatānaṃ*/*dhātānaṃ*), a lemma left in its metrically lengthened form (*ramatī*), and two similar formations (*antagata*/*antaga*).

## Category × mech_class

| category | dpd_reading | not_a_reading | not_in_lookup | segmentation |
|---|---|---|---|---|
| homonym | 60 | 1 | 3 | 0 |
| form_headword | 46 | 8 | 1 | 0 |
| other | 7 | 37 | 0 | 0 |
| stem_or_gender | 24 | 1 | 0 | 0 |
| segmentation | 0 | 0 | 0 | 12 |
| **total** | 137 | 47 | 4 | 12 |

## corpus_right

| corpus_right | n |
|---|---|
| yes | 76 |
| arguable | 50 |
| no | 74 |

By category: homonym 57 no / 7 arguable / 0 yes; form_headword 13 yes / 31 arguable / 11 no; other 41 yes / 3 arguable; stem_or_gender 19 yes / 6 arguable; segmentation 3 yes / 3 arguable / 6 no.

## Examples

**homonym**
- 76211.2: *tisso* is the name Tissa (*āyasmā tisso*); the corpus chose the numeral *ti* (fem. *tisso*).
- 32155.1: *rañño dasseyyuṃ* "they would show to the king" is *dasseti*; the corpus chose *dassati*.
- 49779.1: *sampajānamusā bhāsitā hoti* is the agent noun *bhāsitar*; the corpus chose the pp *bhāsita*. The same agent-noun-vs-participle confusion recurs with *rakkhitā*, *pavesetā*, *vassitā*, *paṭicchādetā*.

**form_headword**
- 47770.1: *phusantaṃ*. The gold is the participle headword *phusanta*, the corpus gives the base verb *phusati* (17 such participle cases, mostly arguable).
- 89086.1: *āpādentī'ti* is finite 3pl *āpādenti* + *ti*. The corpus chose the participle headword *āpādenta*, which is wrong (6 such finite+*ti* cases).
- 61388.1: *sahatthā*. The gold is the noun *sahattha*, the corpus gives the indeclinable headword *sahatthā*; both are defensible.

**stem_or_gender**
- 24411.2: fem. *gabbhinī* vs. *gabbhī*.
- 21214.2: *kāyasakkhi* vs. *kāyasakkhī* (final vowel length).
- 62526.1: plural headword *sāriputtamoggallānā* vs. the singular stem.

**segmentation**
- 44770.2: *passasāmī* split into *passati* + *sāmī* instead of *passasati* (wrong).
- 71661.1: *sandhūmāyanti* split into *siyā* + *dhūmāyati* (wrong).
- 73954.1: DPD sandhi headword *sukhamanveti*; the corpus split it into *sukha* + *anveti*, which is arguably better.

**other**
- 61556.1: *saṃkilesa* vs. *saṅkilesa* (spelling only).
- 31516.1: *thīnamiddha* vs. *thinamiddha* (the corpus text has short *i*).
- 59836.1: *samiñjati* vs. *samiñjeti* (conjugation variants of one verb).

**gold_error, matching_error**: none assigned. In every row, `corpus_context` contains the example's word in the same use. A few gold items are doubtful but were not confident enough to call errors: 13221.1 *āhareyya* (optative of *āharati* fits as well as *āhareti*), 38820.1 (the `gold_norm` *nāseti* for *nessati* looks wrong, though `gold_mapped` is fine), and 34978.2 (*dhammiyā kathāya* fits fem. *dhammī*).

## What the errors are mostly about

About two-fifths of the disagreements (76 of 200) are not errors in the corpus at all, and another quarter (50) are defensible. Nearly all of the 44 `other` rows are spelling or conjugation variants of the same word: the corpus edition (Mahāsaṅgīti) spells it differently from the DPD example (*saṅ-*/*saṃ-*, *-jj-*/*-j-*, *i*/*ī*), and the lemmatizer picks the headword matching its own text. Most `stem_or_gender` rows also point the user to the right word in a different citation form. The `form_headword` rows mostly reflect DPD's habit of giving participles, absolutives, and inflected indeclinables (*phusanta*, *laddhāna*, *sahatthā*) their own headwords, where the corpus gives the base lemma or the reverse. These are mostly defensible. The real errors are concentrated in `homonym` (64 rows, 57 clearly wrong), mostly among DPD's competing readings (`dpd_reading`). Three recurring patterns stand out:
- proper names read as common words (*Tissa*, *Sukkā*, *Channa*, *Bhaggā*, *Jentā*);
- agent nouns in *-tā hoti* read as past participles;
- imperatives or optatives read as nouns, and causatives read as simple verbs (*khamehi*, *okāsehī*, *vissajjethā*, *parivattetha*).

Two smaller wrong groups follow the same pattern: finite verbs followed by *'ti* misread as present participles, and a few wrong sandhi splits.
