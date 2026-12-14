"""Part 2 sample: 20 Ee base-token positions per headline stratum, uniform
over the base tokens of headline-scope texts (excluded texts and provisional
books left out). Deterministic: random.Random(20261225)."""
import json, random
from pathlib import Path
REPO = Path.home() / "pali-canon-integration"
OUT = Path(__file__).resolve().parent
STRATA = {"DN": "dn", "MN": "mn", "SN": "sn", "AN": "an", "Vinaya": "vinaya", "KN": "kn", "Abhidhamma-final": "abhidhamma"}
N = 20

if __name__ == "__main__":
    rng = random.Random(20261225)
    rows, totals = [], {}
    for s, coll in STRATA.items():
        texts = []
        for f in sorted((REPO / "data/critical" / coll).glob("*_critical.json")):
            d = json.loads(f.read_text())
            if d.get("excluded_from_stats") or d["apparatus_status"] != "final":
                continue
            texts.append((d["id"], d["stats"]["base_tokens"]))
        total = sum(n for _, n in texts)
        totals[s] = total
        for k, g in enumerate(sorted(rng.sample(range(total), N))):
            acc = 0
            for tid, n in texts:
                if g < acc + n:
                    rows.append({"id": f"P-{s}-{k+1:02d}", "stratum": s, "collection": coll, "text_id": tid, "base_index": g - acc})
                    break
                acc += n
    (OUT / "sample_positions.json").write_text(json.dumps({"seed": 20261225, "base_tokens": totals, "sample": rows}, indent=1))
    print(totals)
