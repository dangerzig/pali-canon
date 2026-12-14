"""Check: which pooled entries fail the current collation_stats rule
(per-witness category via core.witness_category), and is any sampled?"""
import json, sys
from pathlib import Path
import sample_apparatus as SA
core = SA.core
REPO = SA.REPO

def keep_stats(e, sus):
    if e.get("heading"):
        return False
    for r in e["readings"]:
        if r.get("base") or r.get("boundary_slip") or r.get("heading"):
            continue
        wits = [w for w in r["wits"] if w != "pts" and w not in sus]
        if any(core.witness_category(r, w) for w in wits):
            return True
    return False

P, _ = SA.pools()
S = json.loads((SA.OUT / "sample_apparatus.json").read_text())["sample"]
samp = {(r["collection"], r["text_id"], r["entry_index"]) for r in S}
odd = []
cache = {}
for st, L in P.items():
    for coll, tid, i in L:
        if (coll, tid) not in cache:
            d = json.loads((REPO / f"data/critical/{coll}/{tid}_critical.json").read_text())
            cache.clear(); cache[(coll, tid)] = d
        d = cache[(coll, tid)]
        if not keep_stats(d["apparatus"][i], set(d.get("suspect_witnesses") or {})):
            odd.append((st, coll, tid, i))
out = {"n_pool_not_in_stats_rule": len(odd), "entries": odd, "sampled": [o for o in odd if o[1:] in samp]}
(SA.OUT / "pool_diff_check.json").write_text(json.dumps(out, indent=1))
print(out["n_pool_not_in_stats_rule"], out["sampled"])
