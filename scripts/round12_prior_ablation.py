#!/usr/bin/env python3
"""Attribute v2.4 knock-on changes (tokens whose reading moved only because
the prior table was re-estimated) to the type-level rule that moved the prior.

Three type-level v2.4 rules change the EM candidate sets, and so the priors:
variants (merged spellings), verbforms (the ehi override anchors eti), and
nana (the prefix entry na 4 is demoted). For each, this script estimates the
prior table with that rule switched off (work/lemmatizer_v2/priors_v24_minus_<rule>.json,
kept as a checkpoint and reused on restart) and re-lemmatizes every changed
type of work/lemmatizer_v2/r12_changes.tsv in the groups variants_prior and
other with the full v2.4 rules but that table. A token whose analysis then
returns to its v2.3 analysis is attributed to the rule. Writes
work/lemmatizer_v2/r12_prior_attribution.tsv and prints the counts.

Usage: PYTHONPATH=src python3 scripts/round12_prior_ablation.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lemmatize_canon import (Lemmatizer, V24_RULES, build_prior_table,  # noqa: E402
                             write_prior_table, load_lemma_priors)

WORK = ROOT / "work" / "lemmatizer_v2"
RULES = ("variants", "verbforms", "nana")


def show(t):
    if t.sandhi:
        return "+".join(t.sandhi) + " [" + ", ".join(
            f"{c.get('lemma')}/{c.get('pos')}" for c in t.components or []) + "]"
    return f"{t.lemma}/{t.pos}"


def main():
    tables = {}
    for r in RULES:
        path = WORK / f"priors_v24_minus_{r}.json"
        if not path.exists():
            print("estimating priors without", r, flush=True)
            write_prior_table(build_prior_table(V24_RULES - {r}), path)
        tables[r] = load_lemma_priors(path)
    rows = [l.rstrip("\n").split("\t") for l in open(WORK / "r12_changes.tsv", encoding="utf-8")][1:]
    todo = [r for r in rows if r[0] in ("variants_prior", "other")]
    lems = {r: Lemmatizer(rules=V24_RULES, priors=tables[r]) for r in RULES}
    out, counts = [], Counter()
    for rule, seg, form, old, new, ctx in todo:
        got = "unattributed"
        for r in RULES:
            if show(lems[r].lookup_word(form)) == old:
                got = r
                break
        counts[(rule, got)] += 1
        out.append((rule, got, seg, form, old, new, ctx))
    with open(WORK / "r12_prior_attribution.tsv", "w", encoding="utf-8") as o:
        o.write("group\tprior_moved_by\tsegment\tform\tv2.3\tv2.4\tcontext\n")
        for x in out:
            o.write("\t".join(x) + "\n")
    for k, n in sorted(counts.items()):
        print(k, n)


if __name__ == "__main__":
    main()
