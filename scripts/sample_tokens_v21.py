#!/usr/bin/env python3
"""Draw a stratified random sample of corpus tokens and show each token's
analysis in v2 (commit 1189d1186) and in the working tree (v2.1), for judging.

Strata as in the code review's sample check: 9 DN, 9 MN, 9 SN, 9 AN, 8 KN,
8 Vinaya, 8 Abhidhamma tokens (60). Tokens are drawn uniformly within each
collection. The seed is fixed per run and printed.

Usage: python3 scripts/sample_tokens_v21.py SEED [BASE_COMMIT] > sample.tsv
(BASE_COMMIT defaults to 1189d1186, frozen v2; use 8162992da for v2.1.)
"""
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEM = ROOT / "data" / "lemmatized"
V2_COMMIT = "1189d1186"
STRATA = [("dn", 9), ("mn", 9), ("sn", 9), ("an", 9), ("kn", 8), ("vinaya", 8), ("abhidhamma", 8)]


def segments(data):
    for s in data.get("segments", []):
        yield s
    for key in ("suttas", "items"):
        for item in data.get(key, []):
            yield from item.get("segments", [])


def describe(t):
    if t.get("lemma"):
        out = f"{t['lemma']} ({t.get('pos', '')})"
    elif t.get("components"):
        out = " + ".join(f"{c.get('lemma', c.get('word', '?'))} ({c.get('pos', '')})"
                         for c in t["components"])
    else:
        out = "(unresolved)"
    if t.get("lemma_alternatives"):
        out += " alt: " + ", ".join(t["lemma_alternatives"])
    return out


def main():
    seed = int(sys.argv[1])
    base = sys.argv[2] if len(sys.argv) > 2 else V2_COMMIT
    rng = random.Random(seed)
    print(f"# seed {seed}; base {base}")
    print("n\tcollection\tsegment\tcontext\tform\tbase\tworking tree")
    n = 0
    for coll, k in STRATA:
        files = sorted(f for f in (LEM / coll).glob("*.json") if not f.name.startswith("_"))
        index = []  # (file, segment idx, token idx)
        cache = {}
        for f in files:
            data = json.loads(f.read_text(encoding="utf-8"))
            cache[f] = list(segments(data))
            for si, seg in enumerate(cache[f]):
                index.extend((f, si, ti) for ti in range(len(seg["tokens"])))
        for f, si, ti in sorted(rng.sample(index, k), key=lambda x: (str(x[0]), x[1], x[2])):
            seg = cache[f][si]
            rel = f.relative_to(ROOT)
            old = json.loads(subprocess.run(["git", "-C", str(ROOT), "show", f"{base}:{rel}"],
                                            check=True, capture_output=True).stdout)
            old_seg = list(segments(old))[si]
            assert old_seg["id"] == seg["id"]
            toks = seg["tokens"]
            ctx = " ".join(t["word"] for t in toks[max(0, ti - 5):ti]) + " [" + toks[ti]["word"] + "] " \
                + " ".join(t["word"] for t in toks[ti + 1:ti + 6])
            n += 1
            print(f"{n}\t{coll}\t{seg['id']}\t{ctx}\t{toks[ti]['word']}\t"
                  f"{describe(old_seg['tokens'][ti])}\t{describe(toks[ti])}")


if __name__ == "__main__":
    main()
