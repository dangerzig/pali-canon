"""Weighted accuracy of the random-token lemma evaluation (PROTOCOL.md).

  python3 summarize.py round_a          # v2.3 baseline
  python3 summarize.py round_b          # v2.4: round-A verdicts for unchanged items

Writes summary_<round>.json. compute() is also imported by the paper-number
generator, which recomputes the figures from the verdict files rather than trusting
a saved summary.

Validation (rejects, never falls back): every sampled item has exactly one round-A
verdict; for round B, every changed and every drift item has exactly one round-B
verdict and no other item has one; verdicts are CORRECT, ACCEPTABLE, or WRONG.

Measures:
  correct     the judges' recorded CORRECT verdicts;
  harmonized  CORRECT after applying the brief's citation rule uniformly: a CORRECT
              verdict on an analysis whose lemma, or any component's lemma, is a DPD
              tense, absolutive, or gerund headword (pos aor, abs, ger, fut, opt, imp, cond, perf, imperf, inf; the
              brief cites verbs by the present) counts ACCEPTABLE, unless DPD also lists
              that lemma as an indeclinable (a postposition such as arabbha 'concerning').
              Added after review found the two judges applied this rule differently;
  acceptable  CORRECT or ACCEPTABLE (unaffected by the harmonization).
Weighted figure: stratum shares from strata.json, normal interval from per-stratum
binomial variances (Agresti-Coull adjusted); Wilson intervals per stratum.
"""
import csv, json, math, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DPD = Path.home() / "pali-canon-integration" / "data" / "dpd" / "dpd.db"
GRADES = {"CORRECT", "ACCEPTABLE", "WRONG"}
TENSE = {"aor", "abs", "ger", "fut", "opt", "imp", "cond", "perf", "imperf", "inf"}


def _read(files):
    out = {}
    for f in files:
        for r in csv.DictReader(f.open(encoding="utf-8")):
            if r["item"] in out:
                raise SystemExit(f"duplicate verdict for {r['item']} in {f.name}")
            if r["verdict"] not in GRADES:
                raise SystemExit(f"bad verdict {r['verdict']!r} for {r['item']} in {f.name}")
            out[r["item"]] = r["verdict"]
    return out


def _tense_headword(lemma, pos, db):
    if pos not in TENSE or not lemma:
        return False
    rows = db.execute("select pos from dpd_headwords where lemma_1=? or lemma_1 like ?", (lemma, lemma + " %")).fetchall()
    poss = {p for (p,) in rows}
    return pos in poss and "ind" not in poss


def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def compute(rnd, here=HERE, dpd=DPD):
    items = {json.loads(l)["item"]: json.loads(l) for l in (here / "sample.jsonl").open(encoding="utf-8")}
    pop = json.loads((here / "strata.json").read_text())["population"]
    A = _read(sorted(here.glob("round_a_judged_*.csv")))
    if set(A) != set(items):
        raise SystemExit(f"round A incomplete or extra: missing {sorted(set(items) - set(A))[:5]}, extra {sorted(set(A) - set(items))[:5]}")
    V = dict(A)
    analysis = {i: it["analysis"] for i, it in items.items()}
    if rnd != "round_a":
        changed = json.loads((here / f"{rnd}_changed.json").read_text())
        drift = json.loads((here / f"{rnd}_drift.json").read_text())
        B = _read(sorted(here.glob(f"{rnd}_judged_*.csv")))
        if set(B) != set(changed) | set(drift):
            raise SystemExit(f"round B verdicts must cover exactly the changed and drift items: missing "
                             f"{sorted((set(changed) | set(drift)) - set(B))}, extra {sorted(set(B) - (set(changed) | set(drift)))}")
        for i in changed:
            V[i] = B[i]
        new = {json.loads(l)["item"]: json.loads(l)["analysis"] for l in (here / f"{rnd}_input.jsonl").open(encoding="utf-8")}
        for i in changed:
            analysis[i] = new[i]
    db = sqlite3.connect(f"file:{dpd}?mode=ro", uri=True)
    def tense(a):
        parts = [a] + [c for c in a.get("components") or [] if isinstance(c, dict)]
        return any(_tense_headword(x.get("lemma"), x.get("pos"), db) for x in parts)
    H = {i: ("ACCEPTABLE" if v == "CORRECT" and tense(analysis[i]) else v) for i, v in V.items()}
    out = {"round": rnd, "strata": {}, "weighted": {}, "harmonized_items": sorted(i for i in V if V[i] != H[i])}
    W = sum(pop.values())
    for measure, src, ok in (("correct", V, {"CORRECT"}), ("harmonized", H, {"CORRECT"}),
                             ("acceptable", V, {"CORRECT", "ACCEPTABLE"})):
        est = var = 0.0
        for s in pop:
            vs = [src[i] for i in items if items[i]["stratum"] == s]
            n, k = len(vs), sum(v in ok for v in vs)
            w = pop[s] / W
            pa = (k + 2) / (n + 4)
            est += w * k / n; var += w * w * pa * (1 - pa) / (n + 4)
            lo, hi = wilson(k, n)
            out["strata"].setdefault(s, {})[measure] = {"k": k, "n": n, "pct": 100 * k / n, "lo": 100 * lo, "hi": 100 * hi}
        se = math.sqrt(var)
        out["weighted"][measure] = {"pct": 100 * est, "lo": 100 * max(0, est - 1.96 * se), "hi": 100 * min(1, est + 1.96 * se)}
    return out


if __name__ == "__main__":
    rnd = sys.argv[1]
    out = compute(rnd)
    (HERE / f"summary_{rnd}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["weighted"], indent=1), out["harmonized_items"])
