"""Precision of the final evaluation (v6) by entry length (Reviewer 1: failure by length).

Reads judgements.csv (verdicts unchanged) and the released entries at the freeze;
writes length_breakdown.json. Length = the longest reading of the entry in words
(base included), so a one-word substitution is 1 and a written-out formula is long.
Unweighted counts over the headline strata (Abhidhamma-provisional left out).

Usage: python3 length_breakdown.py [~/pali-canon-integration]
"""
import csv, json, sys
from collections import defaultdict
from pathlib import Path

repo = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "pali-canon-integration").expanduser()
crit = {}
for p in (repo / "data" / "critical").rglob("*_critical.json"):
    tid = p.name[: -len("_critical.json")]
    crit[tid] = p
    crit[f"{p.parent.name}/{tid}"] = p
here = Path(__file__).parent
BINS = [("One", 1, 1), ("TwoThree", 2, 3), ("FourPlus", 4, 10**9)]
cache, out = {}, defaultdict(lambda: {"n": 0, "correct": 0, "partly": 0, "wrong": 0})
for r in csv.DictReader((here / "judgements.csv").open(encoding="utf-8")):
    if r["stratum"] == "Abhidhamma-provisional":
        continue
    if r["text_id"] not in cache:
        cache[r["text_id"]] = json.loads(crit[r["text_id"]].read_text(encoding="utf-8"))["apparatus"]
    e = cache[r["text_id"]][int(r["entry_index"])]
    n = max(len(rd["text"].split()) for rd in e["readings"])
    b = next(name for name, lo, hi in BINS if lo <= max(n, 1) <= hi)
    o = out[b]
    o["n"] += 1
    o[{"CORRECT": "correct", "PARTLY": "partly", "WRONG": "wrong"}[r["verdict"]]] += 1
res = {"bins": {name: {"min_words": lo, "max_words": None if hi == 10**9 else hi, **out[name]} for name, lo, hi in BINS},
       "scope": "headline strata, unweighted", "corpus": str(repo)}
(here / "length_breakdown.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
print(json.dumps(res, indent=1))
