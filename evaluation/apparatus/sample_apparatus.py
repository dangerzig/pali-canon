"""Part 1 sample: 30 apparatus entries per stratum, deterministic.

Pools follow the headline rule of scripts/collation_stats.py: skip excluded
texts and heading entries; keep an entry only if at least one non-base reading
(not boundary_slip / heading) is attested by a non-PTS witness that is not
suspect for the text. Pool sizes are checked against data/collation/_stats.json.
"""
import json, random, sys
from pathlib import Path
REPO = Path.home() / "pali-canon-integration"
sys.path.insert(0, str(REPO / "src"))
import collation_core as core  # noqa
OUT = Path(__file__).resolve().parent
STRATA = ["DN", "MN", "SN", "AN", "Vinaya", "KN", "Abhidhamma-final", "Abhidhamma-provisional"]
COLL = {"DN": "dn", "MN": "mn", "SN": "sn", "AN": "an", "Vinaya": "vinaya", "KN": "kn"}
N = 30


def keep(e, sus):
    if e.get("heading"):
        return False
    for r in e["readings"]:
        if r.get("base") or r.get("boundary_slip") or r.get("heading"):
            continue
        if any(w != "pts" and w not in sus for w in r["wits"]):
            return True
    return False


def suspects(d):
    # same screen as collation_stats.compute (absolute 0.10, relative rule)
    col = json.loads((REPO / f"data/collation/{d['collection']}/{d['id']}_collation.json").read_text())
    s = set(core.suspect_witnesses(col["alignment"], absolute=0.10))
    assert s == set(d.get("suspect_witnesses") or {}), (d["id"], s, d.get("suspect_witnesses"))
    return s


def pools():
    P = {s: [] for s in STRATA}
    base_tokens = {s: 0 for s in STRATA}
    for coll in ["dn", "mn", "sn", "an", "kn", "vinaya", "abhidhamma"]:
        for f in sorted((REPO / "data/critical" / coll).glob("*_critical.json")):
            d = json.loads(f.read_text())
            if d.get("excluded_from_stats"):
                continue
            if coll == "abhidhamma":
                st = "Abhidhamma-final" if d["apparatus_status"] == "final" else "Abhidhamma-provisional"
            else:
                st = [k for k, v in COLL.items() if v == coll][0]
            sus = suspects(d)
            base_tokens[st] += d["stats"]["base_tokens"]
            for i, e in enumerate(d["apparatus"]):
                if keep(e, sus):
                    P[st].append((coll, d["id"], i))
    return P, base_tokens


def verify(P):
    S = json.loads((REPO / "data/collation/_stats.json").read_text())["scopes"]
    exp = {s: S["headline"][COLL[s]]["entries"] for s in COLL}
    exp["Abhidhamma-final"] = S["headline"]["abhidhamma"]["entries"]
    exp["Abhidhamma-provisional"] = S["reliable"]["abhidhamma"]["entries"] - S["headline"]["abhidhamma"]["entries"]
    return {s: (len(P[s]), exp[s], len(P[s]) == exp[s]) for s in STRATA}


if __name__ == "__main__":
    P, bt = pools()
    ver = verify(P)
    rng = random.Random(20261224)
    rows = []
    for s in STRATA:
        for k, (coll, tid, i) in enumerate(rng.sample(P[s], N)):
            rows.append({"id": f"{s}-{k+1:02d}", "stratum": s, "collection": coll, "text_id": tid, "entry_index": i})
    (OUT / "sample_apparatus.json").write_text(json.dumps(
        {"seed": 20261224, "pool_sizes": {s: len(P[s]) for s in STRATA}, "pool_check": ver,
         "base_tokens": bt, "sample": rows}, ensure_ascii=False, indent=1))
    for s in STRATA:
        print(s, ver[s])
