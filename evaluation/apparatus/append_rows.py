"""Append judged rows to a parts CSV, skipping ids already present.
Usage: python append_rows.py parts/FILE.csv judgements|positions < rows.jsonl"""
import csv, json, sys
from pathlib import Path
COLS = {"judgements": ["id", "stratum", "text_id", "entry_index", "category", "verdict", "category_right", "fragment", "reason"],
        "positions": ["id", "stratum", "text_id", "base_index", "base_word", "diff", "covered", "covered_by",
                      "heading_wrong", "treated_ok", "reason"]}
p = Path(sys.argv[1]); cols = COLS[sys.argv[2]]
have = set()
if p.exists():
    with open(p, newline="") as f:
        have = {r["id"] for r in csv.DictReader(f)}
new = not p.exists()
n = 0
with open(p, "a", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    if new:
        w.writeheader()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if r["id"] in have:
            continue
        w.writerow({c: r.get(c, "") for c in cols}); have.add(r["id"]); n += 1
print(f"appended {n}; total {len(have)}")
