#!/usr/bin/env python3
"""Counts per match class, per collection and per source abbreviation -> match_report.md."""
import sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import ROOT, load_jsonl, SOURCE_NAMES

items = load_jsonl(ROOT / "gold_items.jsonl")
def cls(d):
    if d["cls"] == "b":
        return "b1" if d.get("comp_idx") is not None else "b2"
    return d["cls"]
L = ["# DPD examples: match to the v1 corpus\n",
     f"{len(items):,} example slots (DPD v0.4.20261026, example_1 + example_2).\n",
     "Classes: **a** whole-token match; **b1** bolded span is one sandhi/compound component of a "
     "corpus token (component matched); **b2** bolded span is part of a corpus token but no "
     "component matches (token unsplit or split differently); **c** not found; **x** out of scope.\n"]
L.append("## Out of scope (x)\n\n| reason | n |\n|---|---:|")
for r, n in Counter(d["reason"] for d in items if d["cls"] == "x").most_common():
    L.append(f"| {r} | {n:,} |")
ins = [d for d in items if d["cls"] != "x"]
L.append(f"\n## In scope: {len(ins):,} items\n")
L.append("| collection | n | a | b1 | b2 | c | % scorable (a+b1) |\n|---|---:|---:|---:|---:|---:|---:|")
tot = Counter()
for c in ["DN", "MN", "SN", "AN", "KN", "Vinaya", "Abhidhamma"]:
    k = Counter(cls(d) for d in ins if d["collection"] == c); n = sum(k.values()); tot += k
    L.append(f"| {c} | {n:,} | {k['a']:,} | {k['b1']:,} | {k['b2']:,} | {k['c']:,} | {100*(k['a']+k['b1'])/n:.1f} |")
n = sum(tot.values())
L.append(f"| **all** | {n:,} | {tot['a']:,} | {tot['b1']:,} | {tot['b2']:,} | {tot['c']:,} | {100*(tot['a']+tot['b1'])/n:.1f} |")
L.append("\n## By source abbreviation\n\n| abbrev | text | n | a | b1 | b2 | c |\n|---|---|---:|---:|---:|---:|---:|")
by = defaultdict(Counter)
for d in ins: by[d["src_prefix"]][cls(d)] += 1
for p, k in sorted(by.items(), key=lambda kv: -sum(kv[1].values())):
    L.append(f"| {p} | {SOURCE_NAMES.get(p,'')} | {sum(k.values()):,} | {k['a']:,} | {k['b1']:,} | {k['b2']:,} | {k['c']:,} |")
L.append("\n## Match type within a / b\n\n| class | how | n |\n|---|---|---:|")
for (c, h), n in sorted(Counter((cls(d), d.get("how")) for d in ins if d["cls"] in "ab").items()):
    L.append(f"| {c} | {h} | {n:,} |")
L.append("\n## Not found (c): reasons\n\n| reason | n |\n|---|---:|")
for r, n in Counter(d.get("reason") for d in ins if d["cls"] == "c").most_common():
    L.append(f"| {r} | {n:,} |")
L.append("\n## Unmappable source abbreviations (not canonical texts in the corpus)\n\n| abbrev | n | reason |\n|---|---:|---|")
un = Counter((d["src_prefix"], d["reason"]) for d in items if d["cls"] == "x" and not d["reason"].startswith(("no bold", "multi")))
for (p, r), n in sorted(un.items(), key=lambda kv: -kv[1]):
    L.append(f"| {p or '(empty)'} | {n:,} | {r} |")
amb = [d for d in items if d["cls"] == "a"]
L.append(f"\nWhole-token items whose gold headword is a DPD form headword: {sum(d['form_headword'] for d in amb):,}. "
         f"Whole-token items whose form is DPD-ambiguous (mapped): {sum(bool(d.get('ambiguous')) for d in amb):,} "
         f"({100*sum(bool(d.get('ambiguous')) for d in amb)/len(amb):.1f}%). "
         f"Gold headword listed in DPD's lookup for the form: {100*sum(bool(d.get('gold_in_lookup')) for d in amb)/len(amb):.1f}%. "
         f"Items whose example has several different bolded forms (first used): {sum(bool(d.get('multi_bold_distinct')) for d in ins):,}.")
(ROOT / "match_report.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
