"""Mechanical audit of the judges' `fragment` flags (added after the second independent code review).

The v6 brief defines a single-witness fragment as ONE witness's expansion or
addition split over consecutive entries. Judges also flagged entries outside that
definition: several witnesses sharing the written-out words, or an omission run.
This script checks each fragment=yes row against the released entry:

  single-witness  <=>  the readings that carry words differing from Ee (other than
                       a bare peyyāla marker) are carried by exactly one witness,
                       no witness has an empty (omission) reading, and that witness
                       does not omit Ee text in the entry before or after (an omission
                       run with a spurious pairing inside is not an expansion; added
                       after the third independent code review, for MN-19).

This is a screening filter on the sampled entry and its two neighbours, not a full
re-adjudication; the judges' verdicts and recorded flags are kept unchanged.

It leaves judgements.csv unchanged. The audited flag goes to fragment_audit.csv,
with the reason. The verdicts and the recorded flags are kept as they are, and the
numbers generator reports the sensitivity both ways.

Usage: python3 fragment_audit.py [~/pali-canon-integration]
"""
import csv
import json
import re
import sys
from pathlib import Path

repo = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "pali-canon-integration").expanduser()
crit = {}
for p in (repo / "data" / "critical").rglob("*_critical.json"):
    tid = p.name[: -len("_critical.json")]
    crit[tid] = p
    crit[f"{p.parent.name}/{tid}"] = p   # text ids may carry their collection
MARKER = re.compile(r"^[\s…\.]*(pe|la|pa)?[\s…\.]*$", re.IGNORECASE)
here = Path(__file__).parent
cache = {}
out = []
for r in csv.DictReader((here / "judgements.csv").open(encoding="utf-8")):
    if r["fragment"] != "yes":
        continue
    if r["text_id"] not in cache:
        cache[r["text_id"]] = json.loads(crit[r["text_id"]].read_text(encoding="utf-8"))["apparatus"]
    e = cache[r["text_id"]][int(r["entry_index"])]
    word_wits, omit_wits = set(), set()
    for rd in e["readings"]:
        if rd.get("base") or rd.get("heading"):
            continue
        wits = {w for w in rd["wits"] if w != "pts"}
        if not rd["text"].strip():
            omit_wits |= wits
        elif not MARKER.match(rd["text"]):
            word_wits |= wits
    app = cache[r["text_id"]]
    i = int(r["entry_index"])

    def omits(entry, w):
        return any(w in rd["wits"] and not rd["text"].strip() and not rd.get("base")
                   for rd in entry["readings"]) and any(rd.get("base") and rd["text"].strip() for rd in entry["readings"])
    if omit_wits:
        ok, why = False, f"omission by {sorted(omit_wits)}"
    elif len(word_wits) == 1:
        w = next(iter(word_wits))
        nb = [j for j in (i - 1, i + 1) if 0 <= j < len(app) and omits(app[j], w)]
        if nb:
            ok, why = False, f"words carried by {w} only, but {w} omits Ee text in neighbouring entry {nb[0]} (omission run)"
        else:
            ok, why = True, f"words carried by {w} only"
    else:
        ok, why = False, f"words shared by {sorted(word_wits)}"
    out.append({"id": r["id"], "text_id": r["text_id"], "entry_index": r["entry_index"],
                "verdict": r["verdict"], "fragment_recorded": "yes",
                "fragment_audited": "yes" if ok else "no", "reason": why})
with (here / "fragment_audit.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0]))
    w.writeheader()
    w.writerows(out)
n_no = sum(o["fragment_audited"] == "no" for o in out)
print(f"{len(out)} fragment=yes rows; {n_no} outside the single-witness definition")
print("outside, CORRECT:", sorted(o["id"] for o in out if o["fragment_audited"] == "no" and o["verdict"] == "CORRECT"))
