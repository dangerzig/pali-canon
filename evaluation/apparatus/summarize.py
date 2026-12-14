"""Recompute every table from judgements.csv and positions.csv -> tables.md.

Precision CIs: Wilson 95% per stratum. Weighted headline (pool-share weights,
Abhidhamma-provisional left out): weighted proportion p = sum w_s p_s with
stratified variance V = sum w_s^2 p_s(1-p_s)/n_s; the interval is a Wilson
interval at p with effective sample size n_eff = p(1-p)/V (Kish), n_eff =
total n when V = 0.
v6: also a sensitivity headline with every fragment=yes entry counted as PARTLY.
Recall: per stratum covered-and-correct / positions with a real diff (Wilson);
pooled recall = sum_s w_s d_s r_s / sum_s w_s d_s with w_s = the stratum's
share of headline base tokens and d_s its diff share (combined ratio
estimator); 95% CI from a stratified bootstrap (20,000 resamples, seed 1).
"""
import csv, json, math, random
from pathlib import Path
OUT = Path(__file__).resolve().parent
Z = 1.959964
STRATA = ["DN", "MN", "SN", "AN", "Vinaya", "KN", "Abhidhamma-final", "Abhidhamma-provisional"]
HEAD = STRATA[:-1]


def wilson(k, n, z=Z):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0, c - h), min(1, c + h)


def weighted(props, ns, ws):
    W = sum(ws)
    ws = [w / W for w in ws]
    p = sum(w * q for w, q in zip(ws, props))
    V = sum(w * w * q * (1 - q) / n for w, q, n in zip(ws, props, ns))
    neff = p * (1 - p) / V if V > 0 else sum(ns)
    _, lo, hi = wilson(p * neff, neff)
    return p, lo, hi, neff


def pct(x):
    return f"{100 * x:.1f}"


def main():
    meta = json.loads((OUT / "sample_apparatus.json").read_text())
    pool = meta["pool_sizes"]
    J = list(csv.DictReader(open(OUT / "judgements.csv", newline="")))
    L = ["# Tables (recomputed by summarize.py)", ""]
    L += ["## Part 1: precision", "", f"Judged entries: {len(J)}", "",
          "| stratum | pool | n | CORRECT | 95% CI | PARTLY | 95% CI | WRONG | 95% CI | category right |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    per = {}
    for s in STRATA:
        R = [r for r in J if r["stratum"] == s]
        n = len(R)
        c = {v: sum(r["verdict"] == v for r in R) for v in ("CORRECT", "PARTLY", "WRONG")}
        cr = sum(r["category_right"] == "yes" for r in R)
        per[s] = (n, c, cr)
        cells = []
        for v in ("CORRECT", "PARTLY", "WRONG"):
            p, lo, hi = wilson(c[v], n)
            cells += [f"{c[v]} ({pct(p)}%)", f"{pct(lo)}-{pct(hi)}"]
        L.append(f"| {s} | {pool[s]:,} | {n} | " + " | ".join(cells) + f" | {cr}/{n} ({pct(cr / n) if n else 'nan'}%) |")
    L += ["", "### Headline (pool-share weighted, Abhidhamma-provisional excluded; stratified Wilson with Kish effective n)", "",
          "| measure | weighted % | 95% CI | n_eff |", "|---|---|---|---|"]
    hs = [s for s in HEAD if per[s][0]]
    ws = [pool[s] for s in hs]
    ns = [per[s][0] for s in hs]
    for label, f in (("CORRECT", lambda s: per[s][1]["CORRECT"]), ("CORRECT or PARTLY", lambda s: per[s][1]["CORRECT"] + per[s][1]["PARTLY"]),
                     ("WRONG", lambda s: per[s][1]["WRONG"]), ("category right", lambda s: per[s][2])):
        p, lo, hi, ne = weighted([f(s) / per[s][0] for s in hs], ns, ws)
        L.append(f"| {label} | {pct(p)} | {pct(lo)}-{pct(hi)} | {ne:.0f} |")
    # v6 fragment sensitivity: every fragment=yes entry counted as PARTLY
    def frag_correct(s):
        return sum(r["verdict"] == "CORRECT" and r.get("fragment") != "yes" for r in J if r["stratum"] == s)
    p, lo, hi, ne = weighted([frag_correct(s) / per[s][0] for s in hs], ns, ws)
    L.append(f"| CORRECT, sensitivity (fragment=yes counted as PARTLY) | {pct(p)} | {pct(lo)}-{pct(hi)} | {ne:.0f} |")
    nf = {s: sum(r.get("fragment") == "yes" for r in J if r["stratum"] == s) for s in STRATA}
    nfc = {s: sum(r.get("fragment") == "yes" and r["verdict"] == "CORRECT" for r in J if r["stratum"] == s) for s in STRATA}
    L += ["", "Fragment entries (fragment=yes) per stratum, total / of which CORRECT: "
          + ", ".join(f"{s} {nf[s]}/{nfc[s]}" for s in STRATA) + "."]
    # unweighted pooled for reference
    tot = sum(ns); k = sum(per[s][1]["CORRECT"] for s in hs)
    p, lo, hi = wilson(k, tot)
    L += ["", f"Unweighted pooled CORRECT over the headline strata: {k}/{tot} = {pct(p)}% ({pct(lo)}-{pct(hi)}).", ""]
    # category accuracy by category
    L += ["### Category accuracy by stored category (all strata)", "", "| category | n | right | % |", "|---|---|---|---|"]
    for cat in sorted({r["category"] for r in J}):
        R = [r for r in J if r["category"] == cat]
        k = sum(r["category_right"] == "yes" for r in R)
        L.append(f"| {cat} | {len(R)} | {k} | {pct(k / len(R))} |")
    L += ["", "### Verdict by stored category (all strata)", "", "| category | n | CORRECT | PARTLY | WRONG |", "|---|---|---|---|---|"]
    for cat in sorted({r["category"] for r in J}):
        R = [r for r in J if r["category"] == cat]
        L.append(f"| {cat} | {len(R)} | " + " | ".join(str(sum(r['verdict'] == v for r in R)) for v in ("CORRECT", "PARTLY", "WRONG")) + " |")
    typ = OUT / "typology.csv"
    if typ.exists():
        T = {r["id"]: r["type"] for r in csv.DictReader(open(typ, newline=""))}
        groups = {}
        for r in J:
            if r["verdict"] != "CORRECT" or r["category_right"] != "yes":
                groups.setdefault(T.get(r["id"], "unclassified"), []).append(f"{r['id']} ({r['verdict']})")
        L += ["", "### Error typology (non-CORRECT or category wrong)", "", "| type | n | ids |", "|---|---|---|"]
        for t, ids in sorted(groups.items(), key=lambda x: -len(x[1])):
            L.append(f"| {t} | {len(ids)} | {', '.join(ids)} |")
    L += ["", "### Non-CORRECT entries", "", "| id | text | entry | category | verdict | cat right | fragment | reason |", "|---|---|---|---|---|---|---|---|"]
    for r in J:
        if r["verdict"] != "CORRECT" or r["category_right"] != "yes":
            L.append(f"| {r['id']} | {r['text_id']} | {r['entry_index']} | {r['category']} | {r['verdict']} | {r['category_right']} | {r.get('fragment', '')} | {r['reason'].replace('|', '/')} |")

    # ---------- Part 2
    pm = json.loads((OUT / "sample_positions.json").read_text())
    bt = pm["base_tokens"]
    P = list(csv.DictReader(open(OUT / "positions.csv", newline="")))
    L += ["", "## Part 2: recall", "", f"Judged positions: {len(P)}", "",
          "| stratum | base tokens | weight | positions | with diff | diff % (95% CI) | covered | covered & correct | recall (95% CI) |",
          "|---|---|---|---|---|---|---|---|---|"]
    S = {}
    Wt = sum(bt.values())
    for s in bt:
        R = [r for r in P if r["stratum"] == s]
        D = [r for r in R if r["diff"] == "yes"]
        cov = sum(r["covered"] == "yes" for r in D)
        ok = sum(r["treated_ok"] == "yes" for r in D)
        S[s] = (len(R), len(D), ok)
        pd_, lo, hi = wilson(len(D), len(R)) if R else (float("nan"),) * 3
        rc = wilson(ok, len(D)) if D else (float("nan"),) * 3
        L.append(f"| {s} | {bt[s]:,} | {bt[s] / Wt:.3f} | {len(R)} | {len(D)} | {pct(pd_)} ({pct(lo)}-{pct(hi)}) | {cov} | {ok} | "
                 + (f"{pct(rc[0])} ({pct(rc[1])}-{pct(rc[2])})" if D else "n/a") + " |")

    def est(data):
        num = sum(bt[s] / Wt * (d[2] / d[0]) for s, d in data.items() if d[0])
        den = sum(bt[s] / Wt * (d[1] / d[0]) for s, d in data.items() if d[0])
        return (num / den if den else float("nan")), den
    r_hat, d_hat = est(S)
    rng = random.Random(1)
    byS = {s: [r for r in P if r["stratum"] == s] for s in bt}
    rs, ds = [], []
    for _ in range(20000):
        data = {}
        for s, R in byS.items():
            if not R:
                continue
            B = [rng.choice(R) for _ in R]
            D = [r for r in B if r["diff"] == "yes"]
            data[s] = (len(B), len(D), sum(r["treated_ok"] == "yes" for r in D))
        a, b = est(data)
        if not math.isnan(a):
            rs.append(a)
        ds.append(b)
    rs.sort(); ds.sort()
    q = lambda v, x: v[int(x * (len(v) - 1))]
    D_all = [r for r in P if r["diff"] == "yes"]
    ok_all = sum(r["treated_ok"] == "yes" for r in D_all)
    pu = wilson(ok_all, len(D_all)) if D_all else (float("nan"),) * 3
    L += ["", f"Weighted recall (base-token weights, combined ratio estimator): **{pct(r_hat)}%** "
          f"(stratified bootstrap 95% CI {pct(q(rs, .025))}-{pct(q(rs, .975))}).",
          f"Unweighted pooled recall: {ok_all}/{len(D_all)} = {pct(pu[0])}% (Wilson {pct(pu[1])}-{pct(pu[2])}).",
          f"Weighted share of base words where some non-suspect witness differs: {pct(d_hat)}% "
          f"(bootstrap 95% CI {pct(q(ds, .025))}-{pct(q(ds, .975))}).", "",
          "### Misses and mistreated differences", "", "| id | text | base_index | word | covered | covered_by | heading_wrong | reason |", "|---|---|---|---|---|---|---|---|"]
    for r in D_all:
        if r["treated_ok"] != "yes":
            L.append(f"| {r['id']} | {r['text_id']} | {r['base_index']} | {r['base_word']} | {r['covered']} | {r['covered_by']} | {r['heading_wrong']} | {r['reason'].replace('|', '/')} |")
    H = [r for r in P if r["heading_wrong"] in ("yes", "no")]
    L += ["", f"Positions covered by a heading entry: {len(H)} (heading_wrong=yes: {sum(r['heading_wrong'] == 'yes' for r in H)}: "
          + ", ".join(r["id"] for r in H if r["heading_wrong"] == "yes") + ")"]
    (OUT / "tables.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
