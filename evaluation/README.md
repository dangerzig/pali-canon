# Evaluation data

The samples, judge briefs, verdicts, scripts, and score reports behind the
evaluations reported in "A Lemmatized Corpus of the Pāli Canon with Critical
Apparatus" (Section 4 and Online Resource 1). Each folder is the evaluation's
working folder as it was used, with the omissions and edits listed at the end.

## `heldout-dpd/`: held-out lemma evaluation

The test set is the Digital Pāli Dictionary's (DPD's) example sentences, each a
human judgment by DPD's editor that a word in context belongs to a headword.

- `PREREGISTRATION.md`: the protocol, frozen before the single run of v2,
  including the declared rescore (v2.1) and who saw what.
- `gold_items.jsonl.gz`: every DPD example considered, with its mapping to a
  gold lemma and, where it could not be used, the reason.
- `scripts/`: extraction (`01_extract.py`), matching to the corpus
  (`02_match.py`), the gold set (`03_gold.py`), reports (`04`–`07`), and the
  frozen scorer (`score.py`).
- `scores_v1.md`, `scores_v2.md`, `scores_v21.md`: the score reports, with
  every metric, breakdown, and interval; `match_report.md` and
  `representativeness.md`: how the examples were located and how they differ
  from the corpus.
- `error-analysis/`: the sample of v2.1 errors, the language-model judge's
  categories and verdicts, and the taxonomy script.

The test set is closed: only v1, v2, and v2.1 were scored on it. Later
lemmatizer versions were not.

## `random-sample/`: lemma accuracy on ordinary text

- `PROTOCOL.md` and `judge_brief.txt`: the protocol and the judges' brief.
- `sample.py`, `strata.json`, `sample.jsonl`: the stratified sample of 500
  tokens from v2.3.
- `round_a_*`: the first round, divided between two judges; `round_b_*` and
  `round_c_*`: the re-judging after v2.4 and v2.5 of the tokens whose analysis
  changed, with unchanged control tokens (`*_drift.json`).
- `summarize.py` and `summary_round_*.json`: the weighted estimates.

## `apparatus/`: apparatus evaluation

- `judge_brief.txt`: the brief for the final, blind evaluation (the sixth).
- `sample_apparatus.py`, `sample_positions.py`, and their `.json` outputs: the
  stratified samples of apparatus entries (precision) and of Ee word positions
  (recall).
- `ctx/`: the context windows the judges saw, with the text of all five
  editions; `dump.py` and `context.py` build them from the released data.
- `judgements.csv` (entries) and `positions.csv` (positions): the verdicts;
  `parts/`: the same verdicts as returned by each judge.
- `fragment_audit.py`, `fragment_audit.csv`, `length_breakdown.py`,
  `length_breakdown.json`: the sensitivity analyses reported in Online
  Resource 1; `summarize.py`, `tables.md`, and `report.md`: the summary.
- `development/v1` to `development/v5`: the verdicts of the five development
  evaluations that preceded it.

## How the paper's numbers are made

Every number in the paper is computed from these files and the corpus by the
paper's number generator, which records the checksum of each input file.

## Judges

Where the files say "judge", the judge was an instance of a language model
(Claude Opus 5.5) working from the written brief in the folder, not a human
expert. The held-out test set is the exception: its gold lemmas are the DPD
editor's.

## Omissions and edits

- Cached working files (`cache/` folders) are omitted; the scripts rebuild them.
- The scripts are unchanged apart from two comments (see the next item). They refer to local checkouts of this repository
  (for example `~/pali-canon` or `~/pali-canon-integration`, a working copy used
  during the revision) and may need their paths adjusted.
- In the judge briefs and reports, paths to the author's private project
  folders are replaced by bracketed descriptions (for example, "[the project's
  notes folder]"), and references to private review files (in the reports and in
  comments in `fragment_audit.py` and `06_handcheck_sample.py`) are replaced by
  a description of the review. Nothing else was changed.

## Licences

| Folder | Licence | Why |
|---|---|---|
| `heldout-dpd/` (data) | CC BY-NC-SA 4.0 | Derived from DPD's examples and headwords, licensed CC BY-NC-SA 4.0 |
| `random-sample/` (data) | CC BY-NC-SA 4.0 | Contains the corpus's lemma annotations (derived from DPD) and the Mahāsaṅgīti text (public domain) |
| `apparatus/` (data) | CC BY-SA 4.0, except third-party readings | Contains apparatus entries and edition text as in `data/critical/`; the readings and text of the Chaṭṭha Saṅgāyana (VRI) and the Thai Royal Edition remain subject to their sources' terms (see `LICENSE-DATA.md`) |
| `*.py` in every folder | MIT | Our software |
| `*.md`, `*.txt` written by us | CC BY 4.0 | Our writing |
