#!/usr/bin/env python3
"""Precision checks for the v2.2 context rules: draw N random tokens the rule
changed (from data/lemmatized) and print them in context for judging.

  sati -> santa (locative absolute) : word 'sati' with lemma 'santa'
  te   -> tvaṃ  (2nd person)        : word 'te'   with lemma 'tvaṃ'

Usage: python3 scripts/context_rule_sample_v22.py RULE SEED [N]
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEM = ROOT / "data" / "lemmatized"
RULES = {"sati": ("sati", "santa"), "te": ("te", "tvaṃ")}


def segments(data):
    yield from data.get("segments", [])
    for key in ("suttas", "items"):
        for item in data.get(key, []):
            yield from item.get("segments", [])


def main():
    rule, seed = sys.argv[1], int(sys.argv[2])
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 50
    word, lemma = RULES[rule]
    hits = []
    for f in sorted(LEM.rglob("*.json")):
        if f.name.startswith("_"):
            continue
        for seg in segments(json.loads(f.read_text(encoding="utf-8"))):
            toks = seg["tokens"]
            for i, t in enumerate(toks):
                if t["word"] == word and t.get("lemma") == lemma:
                    ctx = " ".join(x["word"] for x in toks[max(0, i - 7):i]) + f" [{word}] " + \
                        " ".join(x["word"] for x in toks[i + 1:i + 7])
                    hits.append((seg["id"], ctx))
    print(f"# rule {rule}: {len(hits)} tokens changed; sample of {n}, seed {seed}")
    for k, (sid, ctx) in enumerate(random.Random(seed).sample(hits, min(n, len(hits))), 1):
        print(f"{k}\t{sid}\t{ctx}")


if __name__ == "__main__":
    main()
