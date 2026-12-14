#!/usr/bin/env python3
"""Step 7: dump disagreements (corpus lemma != gold) with context to CSV for
manual error categorization. Same held-out guard as score.py.

    python3 scripts/07_errors.py --corpus ~/pali-canon/data/lemmatized --label v1

Writes errors_<label>.csv. The `category` column is left blank. Draft categories:
  wrong DPD reading   corpus chose another of DPD's readings for the form
  convention          same word, different citation convention (verb stem, -in/-a
                      stems, pronoun base, plural headword, spelling variant)
  form-headword       corpus gives a DPD form headword (bhikkhave) or the gold is one
  compound/sandhi split  corpus split or did not split the token as DPD reads it
  gold error          the DPD example or its headword assignment is wrong
  matching error      the gold item is aligned to the wrong token or passage
"""
import argparse, csv, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import ROOT, V1_CORPUS
import score

CATEGORIES = ["wrong DPD reading", "convention", "form-headword", "compound/sandhi split",
              "gold error", "matching error"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--final-heldout-run", action="store_true")
    a = ap.parse_args()
    corpus = Path(a.corpus).expanduser().resolve()
    if (corpus != V1_CORPUS.resolve() or "pali-canon-v2" in str(corpus)) and not a.final_heldout_run:
        sys.exit("Refusing: held-out gold set; development runs on v1 only.")
    res = score.evaluate(corpus)
    bad = [r for r in res if r["norm"] is False]   # primary metric (PREREGISTRATION.md)
    out = ROOT / f"errors_{a.label}.csv"
    cols = ["item_id", "kind", "collection", "source", "seg_id", "corpus_word", "dpd_bold",
            "comp_idx", "corpus_components", "gold_raw", "gold_mapped", "pred", "pred_pos",
            "dpd_pos", "dpd_candidates", "ambiguous", "gold_form_headword", "lenient_match",
            "gold_norm", "strict_match", "in_dn14",
            "status", "dpd_example", "corpus_context", "category", "notes"]
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in sorted(bad, key=lambda r: (r["collection"], r["item_id"])):
            ex = re.sub(r"</?b>", lambda m: "[[" if m.group(0) == "<b>" else "]]", r["example"] or "")
            w.writerow([r["item_id"], r["kind"], r["collection"], r["source"], r["seg_id"],
                        r["corpus_word"], r["bold"], r["comp_idx"],
                        " + ".join(c or "?" for c in (r.get("corpus_components") or [])),
                        r["gold_raw"], r["gold_mapped"], r["pred"] or "(none: split)", r.get("pred_pos"),
                        r["pos"], "; ".join(r.get("cand_mapped") or []), r["ambiguous"],
                        r["form_headword"], r["lenient"], r.get("gold_norm"), r.get("correct"), (r["seg_id"] or "").startswith("dn14:"), r["status"],
                        ex.replace("\n", " / "), r["window_text"], "", ""])
    print(f"{len(bad):,} disagreements -> {out}")
    print("categories (blank for now):", "; ".join(CATEGORIES))


if __name__ == "__main__":
    main()
