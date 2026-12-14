#!/usr/bin/env python3
"""Step 6: draw 30 random matched items (seed 20261119) for a side-by-side
hand check of DPD sentence vs corpus segment. Prints them; the verdicts are
recorded by hand in the project notes."""
import json, random, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import ROOT, CACHE, load_jsonl

res = {r["item_id"]: r for r in load_jsonl(CACHE / "results_v1.jsonl")}
items = sorted(res)
rng = random.Random(20261119)
for n, iid in enumerate(rng.sample(items, 30), 1):
    r = res[iid]
    ex = re.sub(r"</?b>", lambda m: "[[" if m.group(0) == "<b>" else "]]", r["example"]).replace("\n", " / ")
    print(f"--- {n}. {iid} {r['source']} -> {r['seg_id']} ({r['kind']}, match={r['how']}, comp={r['comp_idx']})")
    print(f"DPD : {ex}")
    print(f"SC  : {r['window_text']}")
    print(f"form: DPD bold '{r['bold']}' | corpus token '{r['corpus_word']}' | gold {r['gold_raw']} -> {r['gold_mapped']} | v1 {r['pred']} | correct={r['correct']}")
