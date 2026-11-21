#!/usr/bin/env python3
"""Precision samples for the v2.5 variant respelling.

groups: N random groups of data/lemmatizer/lemma_variant_groups_v25.json that
        respell something (a merged non-canonical member), with each member's
        DPD meaning, for judging whether the spellings are one word.
tokens: N random tokens that the respelling changes (tokens where the v2.5
        corpus differs from v2.5 without variant groups,
        work/lemmatizer_v2/v25/runs/fam_variants.tsv), with context.
Writes docs/lemmatizer_v25_precision_variant_{groups,tokens}_seedSEED.tsv.

Usage: PYTHONPATH=src python3 scripts/v25_variant_samples.py groups:40:SEED tokens:40:SEED
"""
import json
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lemmatize_canon import DPD_DB, VARIANT_GROUPS_V25_FILE  # noqa: E402

RUNS = ROOT / "work" / "lemmatizer_v2" / "v25" / "runs"


def groups(n, seed):
    gs = [g for g in json.loads(VARIANT_GROUPS_V25_FILE.read_text(encoding="utf-8"))["groups"]
          if any(m["lemma"] != g["canonical"] and m.get("merged", True) for m in g["members"])]
    con = sqlite3.connect(DPD_DB)
    sample = sorted(random.Random(seed).sample(gs, n), key=lambda g: g["canonical"])
    path = ROOT / "docs" / f"lemmatizer_v25_precision_variant_groups_seed{seed}.tsv"
    with open(path, "w", encoding="utf-8") as o:
        o.write(f"# {n} of {len(gs)} respelling groups (v2.5 table); seed {seed}\n")
        o.write("n\tcanonical\tpos\tmembers (lemma: meaning)\tjudgement\n")
        for j, g in enumerate(sample, 1):
            ms = []
            for m in g["members"]:
                r = con.execute("SELECT meaning_1, meaning_2 FROM dpd_headwords WHERE id = ?",
                                (m["ids"][0],)).fetchone()
                ms.append(f"{m['lemma']}{'' if m.get('merged', True) else ' (held)'}: "
                          f"{(r[0] or r[1] or '')[:60]}")
            o.write(f"{j}\t{g['canonical']}\t{g['pos']}\t{' | '.join(ms)}\t\n")
    print("wrote", path.relative_to(ROOT))


def tokens(n, seed):
    pool, segs = [], {}
    with open(RUNS / "v25.tsv", encoding="utf-8") as a, \
            open(RUNS / "fam_variants.tsv", encoding="utf-8") as b:
        for la, lb in zip(a, b):
            ra, rb = la.rstrip("\n").split("\t"), lb.rstrip("\n").split("\t")
            segs.setdefault(ra[1], []).append(ra[3])
            if ra[4:8] != rb[4:8]:
                pool.append((ra[1], int(ra[2]), ra[3], "/".join(rb[4:6]) + " " + rb[7],
                             "/".join(ra[4:6]) + " " + ra[7]))
    sample = sorted(random.Random(seed).sample(pool, n))
    path = ROOT / "docs" / f"lemmatizer_v25_precision_variant_tokens_seed{seed}.tsv"
    with open(path, "w", encoding="utf-8") as o:
        o.write(f"# {n} of {len(pool)} tokens respelled (v2.5 vs v2.5 without variant groups); "
                f"seed {seed}\n")
        o.write("n\tsegment\tform\tunmerged\tv2.5\tcontext\tjudgement\n")
        for j, (s, i, w, old, new) in enumerate(sample, 1):
            ws = segs[s]
            ctx = " ".join(ws[max(0, i - 6):i]) + f" [{w}] " + " ".join(ws[i + 1:i + 7])
            o.write(f"{j}\t{s}\t{w}\t{old}\t{new}\t{ctx}\t\n")
    print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        kind, n, seed = arg.split(":")
        {"groups": groups, "tokens": tokens}[kind](int(n), int(seed))
