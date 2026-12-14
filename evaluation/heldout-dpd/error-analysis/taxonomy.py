"""Error analysis of the declared post-review run (v2.1, scores_v21.md).

Analysis only: reads cache/results_v21.jsonl, which the frozen scorer wrote in the
one declared post-review run. It scores nothing and changes nothing; the lemmatizer
is frozen (lre-freeze-2026-11-20-final2), so no rule can follow from it.

Scope: whole-token items outside DN 14 that are wrong under the primary metric.
Mechanical class of each disagreement:
  segmentation   the corpus split the token (status over-split) where DPD reads one word
  not_in_lookup  the form is absent from DPD's lookup table (fallback analysis)
  dpd_reading    the gold headword is one of DPD's readings of the form; the corpus chose another
  not_a_reading  the form is in DPD's lookup, but the gold headword is not among its readings

Writes taxonomy_v21.json (counts) and sample_v21.csv (a seeded random sample of
disagreements for the model-judged categorization in judged_v21.csv).
"""
import csv, json, random
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "cache" / "results_v21.jsonl"
SEED, N_SAMPLE = 20261228, 200

rows = [json.loads(l) for l in RES.open(encoding="utf-8")]
tok = [r for r in rows if r["kind"] == "token" and not (r["seg_id"] or "").startswith("dn14:")]
bad = [r for r in tok if r["norm"] is False]

def mech(r):
    if r["status"] != "ok":
        return "segmentation"
    if not r["in_lookup"]:
        return "not_in_lookup"
    gold = {r["gold_mapped"], r.get("gold_norm")} - {None}
    if gold & set(r.get("cand_mapped") or []):
        return "dpd_reading"
    return "not_a_reading"

cls = Counter(mech(r) for r in bad)
amb = Counter(mech(r) for r in bad if r["ambiguous"])
out = {"items": len(tok), "errors": len(bad), "by_class": dict(cls),
       "by_class_ambiguous": dict(amb), "errors_ambiguous": sum(1 for r in bad if r["ambiguous"]),
       "seed": SEED, "sample_n": N_SAMPLE, "source": str(RES.name)}
(HERE / "taxonomy_v21.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

rng = random.Random(SEED)
sample = rng.sample(sorted(bad, key=lambda r: r["item_id"]), N_SAMPLE)
cols = ["item_id", "collection", "source", "seg_id", "mech_class", "corpus_word", "gold_mapped",
        "gold_norm", "pred", "pred_pos", "pos", "dpd_candidates", "ambiguous", "form_headword",
        "status", "corpus_components", "dpd_example", "corpus_context"]
with (HERE / "sample_v21.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(cols)
    for r in sample:
        w.writerow([r["item_id"], r["collection"], r["source"], r["seg_id"], mech(r), r["corpus_word"],
                    r["gold_mapped"], r.get("gold_norm"), r.get("pred") or "(split)", r.get("pred_pos"),
                    r["pos"], "; ".join(r.get("cand_mapped") or []), r["ambiguous"], r["form_headword"],
                    r["status"], " + ".join(c or "?" for c in (r.get("corpus_components") or [])),
                    (r.get("example") or "").replace("\n", " / "), r.get("window_text")])
print(json.dumps(out, indent=1))
