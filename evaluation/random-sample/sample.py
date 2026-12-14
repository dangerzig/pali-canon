"""Draw the random-token lemma evaluation sample (see PROTOCOL.md).

Population: every non-editorial token of data/lemmatized at the given checkout.
Two strata: tokens carrying lemma_alternatives (DPD-ambiguous after the v2 rules)
and the rest. Simple random sample within each stratum, seed fixed.
Writes sample.jsonl (one item per token, with its corpus analysis and +-2 segments
of context) and strata.json (stratum sizes = weights).

  python3 sample.py ~/pali-canon-integration
"""
import json, random, sys
from pathlib import Path

SEED = 20261229
N = {"ambiguous": 300, "unambiguous": 200}
repo = Path(sys.argv[1]).expanduser()
lem = repo / "data" / "lemmatized"
here = Path(__file__).resolve().parent

files = sorted(p for p in lem.rglob("*.json") if p.name != "_stats.json")
pop = {"ambiguous": [], "unambiguous": []}
for p in files:
    d = json.loads(p.read_text(encoding="utf-8"))
    segs = []
    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("tokens"), list):
                segs.append(x)
            for k, v in x.items():
                if k != "tokens":
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(d)
    for si, s in enumerate(segs):
        for ti, t in enumerate(s["tokens"]):
            if t.get("editorial"):
                continue
            key = (str(p.relative_to(lem)), si, ti)
            pop["ambiguous" if t.get("lemma_alternatives") else "unambiguous"].append(key)

rng = random.Random(SEED)
cache = {}
def segs_of(f):
    if f not in cache:
        d = json.loads((lem / f).read_text(encoding="utf-8"))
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

items = []
for stratum, n in N.items():
    for k, (f, si, ti) in enumerate(sorted(rng.sample(pop[stratum], n))):
        segs = segs_of(f)
        s, t = segs[si], segs[si]["tokens"][ti]
        ctx = [{"id": segs[j].get("id"), "pali": segs[j].get("pali")} for j in range(max(0, si - 2), min(len(segs), si + 3))]
        items.append({"item": f"{stratum[0].upper()}-{k+1:03d}", "stratum": stratum, "file": f, "seg_index": si,
                      "tok_index": ti, "seg_id": s.get("id"), "word": t.get("word"), "position_in_segment": ti + 1,
                      "segment_text": s.get("pali"), "context": ctx, "analysis": {k2: t.get(k2) for k2 in
                      ("lemma", "pos", "root", "components", "lemma_alternatives") if t.get(k2) is not None}})
rng.shuffle(items)
with (here / "sample.jsonl").open("w", encoding="utf-8") as fh:
    for it in items:
        fh.write(json.dumps(it, ensure_ascii=False) + "\n")
(here / "strata.json").write_text(json.dumps({"seed": SEED, "n": N, "population": {k: len(v) for k, v in pop.items()},
                                              "corpus": str(repo)}, indent=1) + "\n", encoding="utf-8")
print({k: len(v) for k, v in pop.items()}, len(items))
