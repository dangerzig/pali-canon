#!/usr/bin/env python3
"""Lemmatize the whole canon under several rule sets (lemmatizer v2.5 change
attribution) and dump every token to a TSV, one file per configuration.

Each configuration is the v2.5 rules with one rule (or one family of rules)
switched off, run with the prior table that rule set would estimate. A change
between two versions is attributed to a rule when switching that rule off
restores the old analysis (scripts/v25_changes.py). Outputs go to
work/lemmatizer_v2/v25/runs/<name>.tsv (columns: file, segment, index, word,
lemma, pos, sandhi, components, alternatives); a finished file is kept and
skipped on a rerun, so the script resumes after an interruption. Prior tables
estimated here are kept as work/lemmatizer_v2/v25/priors_<name>.json.

Usage: PYTHONPATH=src python3 scripts/v25_runs.py [name ...]   (default: all)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lemmatize_canon import (ALL_COLLECTIONS, CANONICAL_DIR, NESTED_KEYS,  # noqa: E402
                             V24_RULES, V25_RULES, Lemmatizer, _lemmatize_segments,
                             build_prior_table, load_lemma_priors, write_prior_table)

WORK = ROOT / "work" / "lemmatizer_v2"
OUT = WORK / "v25" / "runs"
V25 = V25_RULES
NO_VARIANTS = V25 - {"respell", "variant_identity"}
# name: (rules, prior table: "v24" | "v25" | "estimate")
CONFIGS = {
    "v25": (V25, "v25"),
    "v24": (V24_RULES, "v24"),
    # each v2.5 rule switched off (v2.4 -> v2.5 attribution)
    "off_respell": (NO_VARIANTS | {"variants"}, "v24"),
    "off_variant_identity": (V25 - {"variant_identity"}, "v25"),
    "off_names_agree": (V25 - {"names_agree"}, "v25"),
    "off_agent_subject": (V25 - {"agent_subject"}, "v25"),
    "off_imperative_noun": (V25 - {"imperative_noun"}, "v25"),
    "off_assu_context": (V25 - {"assu_context"}, "v25"),
    # each rule family switched off (v2.3 -> v2.5 attribution)
    "fam_variants": (NO_VARIANTS, "v25"),
    "fam_names": (V25 - {"names", "names_agree"}, "v25"),
    "fam_agent": (V25 - {"agent", "agent_subject"}, "v25"),
    "fam_verbforms": (V25 - {"verbforms", "imperative_noun"}, "estimate"),
    "fam_assu": (V25 - {"assu", "assu_context"}, "v25"),
    "fam_nana": (V25 - {"nana"}, "estimate"),
}


def priors_for(name, rules, kind):
    if kind == "v24":
        return load_lemma_priors(WORK / "priors_v24.json")
    path = WORK / "v25" / ("priors_v25.json" if kind == "v25" else f"priors_{name}.json")
    if not path.exists():
        print("estimating priors for", name, flush=True)
        write_prior_table(build_prior_table(rules if kind == "estimate" else V25), path)
    return load_lemma_priors(path)


def run(name):
    out = OUT / f"{name}.tsv"
    if out.exists():
        print("done already:", name)
        return
    rules, kind = CONFIGS[name]
    priors = priors_for(name, rules, kind)
    tmp = out.with_suffix(".tmp")
    with Lemmatizer(rules=rules, priors=priors) as lem, open(tmp, "w", encoding="utf-8") as o:
        for coll in ALL_COLLECTIONS:
            for path in sorted(f for f in (CANONICAL_DIR / coll).glob("*.json")
                               if not f.name.startswith("_")):
                data = json.loads(path.read_text(encoding="utf-8"))
                key = NESTED_KEYS.get(coll)
                lists = ([data.get("segments", [])] if key is None
                         else [it.get("segments", []) for it in data.get(key, [])])
                rel = f"{coll}/{path.name}"
                for segs in lists:
                    for s in _lemmatize_segments(segs, lem):
                        for i, t in enumerate(s["tokens"]):
                            comps = t.get("components") or []
                            o.write("\t".join([
                                rel, s["id"], str(i), t["word"], t.get("lemma") or "",
                                t.get("pos") or "", "+".join(t.get("sandhi") or []),
                                "+".join(f"{c.get('lemma') or c.get('word')}/{c.get('pos') or ''}"
                                         for c in comps),
                                ",".join(t.get("lemma_alternatives") or [])]) + "\n")
    tmp.rename(out)
    print("wrote", out.relative_to(ROOT), flush=True)


if __name__ == "__main__":
    for n in sys.argv[1:] or CONFIGS:
        run(n)
