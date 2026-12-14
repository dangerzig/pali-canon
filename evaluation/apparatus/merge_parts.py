"""Merge parts/*.csv into judgements.csv and positions.csv in sample order."""
import csv, json
from pathlib import Path
OUT = Path(__file__).resolve().parent
# v6: judgements carry a `fragment` column (yes/no) after category_right.
COLS = {"judgements": ["id", "stratum", "text_id", "entry_index", "category", "verdict", "category_right", "fragment", "reason"],
        "positions": ["id", "stratum", "text_id", "base_index", "base_word", "diff", "covered", "covered_by",
                      "heading_wrong", "treated_ok", "reason"]}
for kind, sample in (("judgements", "sample_apparatus.json"), ("positions", "sample_positions.json")):
    rows, cols = {}, None
    for p in sorted((OUT / "parts").glob(f"{kind}_*.csv")):
        with open(p, newline="") as f:
            r = csv.DictReader(f); cols = r.fieldnames
            for x in r:
                rows[x["id"]] = x
    order = [s["id"] for s in json.loads((OUT / sample).read_text())["sample"]]
    if cols is None:
        continue
    assert list(cols) == COLS[kind], (kind, cols)
    bad = [i for i, x in rows.items() if kind == "judgements" and x["fragment"] not in ("yes", "no")]
    if bad:
        print(kind, "rows with fragment not yes/no:", bad)
    with open(OUT / f"{kind}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for i in order:
            if i in rows:
                w.writerow(rows[i])
    print(kind, len(rows), "of", len(order))
