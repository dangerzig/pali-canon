"""Round B inputs (PROTOCOL.md): sampled items whose analysis changed from v2.3 to v2.4,
plus 50 unchanged items (seed 20261230) as a judge-drift check. Reads data/lemmatized at
the v2.4 commit via git show (nothing is checked out).

  python3 round_b_prep.py ~/pali-canon-integration <v2.4 commit>
"""
import json, random, subprocess, sys
from pathlib import Path

repo, commit = Path(sys.argv[1]).expanduser(), sys.argv[2]
here = Path(__file__).resolve().parent
items = [json.loads(l) for l in (here / "sample.jsonl").open(encoding="utf-8")]
cache = {}


def segs(f):
    if f not in cache:
        d = json.loads(subprocess.run(["git", "-C", str(repo), "show", f"{commit}:data/lemmatized/{f}"],
                                      check=True, capture_output=True).stdout)
        out = []
        def walk(x):
            if isinstance(x, dict):
                if isinstance(x.get("tokens"), list):
                    out.append(x)
                for k, v in x.items():
                    if k != "tokens":
                        walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(d)
        cache[f] = out
    return cache[f]


changed, new = [], {}
for it in items:
    t = segs(it["file"])[it["seg_index"]]["tokens"][it["tok_index"]]
    assert t["word"] == it["word"], it["item"]
    a = {k: t.get(k) for k in ("lemma", "pos", "root", "components", "lemma_alternatives") if t.get(k) is not None}
    if a != it["analysis"]:
        changed.append(it["item"]); new[it["item"]] = a
unchanged = sorted(i["item"] for i in items if i["item"] not in new)
drift = sorted(random.Random(20261230).sample(unchanged, 50))
(here / "round_b_changed.json").write_text(json.dumps(sorted(changed), indent=1) + "\n")
(here / "round_b_drift.json").write_text(json.dumps(drift, indent=1) + "\n")
byid = {i["item"]: i for i in items}
judge = sorted(changed) + drift
random.Random(20261231).shuffle(judge)
with (here / "round_b_input.jsonl").open("w", encoding="utf-8") as f:
    for i in judge:
        it = byid[i]
        f.write(json.dumps({"item": i, "word": it["word"], "segment_text": it["segment_text"], "context": it["context"],
                            "analysis": new.get(i, it["analysis"])}, ensure_ascii=False) + "\n")
print(len(changed), "changed;", len(drift), "drift;", len(judge), "to judge")
