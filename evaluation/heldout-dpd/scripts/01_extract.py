#!/usr/bin/env python3
"""Step 1: extract every (headword, example, source) pair from DPD.

Writes cache/dpd_examples_raw.jsonl (one line per example slot) and
cache/dpd_headwords_min.jsonl (id, lemma_1, pos, grammar, stem, pattern) for
the lemma mapping. Deterministic (ordered by id, slot). Skips if outputs exist.
"""
import json, re, sqlite3, sys
from pathlib import Path

DB = Path.home() / "pali-canon/data/dpd/dpd.db"
OUT = Path(__file__).resolve().parent.parent / "cache"
RAW = OUT / "dpd_examples_raw.jsonl"
HW = OUT / "dpd_headwords_min.jsonl"

if RAW.exists() and HW.exists() and "--force" not in sys.argv:
    print("exists, skipping"); sys.exit(0)

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
ver = con.execute("select value from db_info where key='dpd_release_version'").fetchone()[0]
print("DPD", ver)
rows = con.execute("""select id, lemma_1, pos, grammar, stem, pattern, meaning_1,
    source_1, sutta_1, example_1, source_2, sutta_2, example_2
    from dpd_headwords order by id""").fetchall()
tmp = RAW.with_suffix(".tmp"); tmph = HW.with_suffix(".tmp")
n = 0
with open(tmp, "w") as f, open(tmph, "w") as g:
    for r in rows:
        g.write(json.dumps({k: r[k] for k in ("id", "lemma_1", "pos", "grammar", "stem", "pattern")},
                           ensure_ascii=False) + "\n")
        for slot in (1, 2):
            ex = r[f"example_{slot}"]
            if not ex:
                continue
            f.write(json.dumps({
                "item_id": f"{r['id']}.{slot}", "hw_id": r["id"], "slot": slot,
                "lemma_1": r["lemma_1"], "pos": r["pos"], "grammar": r["grammar"],
                "stem": r["stem"], "meaning_1": r["meaning_1"],
                "source": r[f"source_{slot}"], "sutta": r[f"sutta_{slot}"],
                "example": ex, "dpd_version": ver}, ensure_ascii=False) + "\n")
            n += 1
tmp.rename(RAW); tmph.rename(HW)
print("examples", n)
