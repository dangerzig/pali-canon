#!/usr/bin/env python3
"""Corpus statistics of the five-witness collation (the numbers the paper cites).

Reads every data/collation/<collection>/<id>_collation.json (schema collation/2)
and writes one JSON with, for each scope (collection, 'pitaka:<name>', ALL):

- texts, base (Ee) tokens, variation units, apparatus entries;
- entries by primary category;
- readings by witness × category (each non-base witness's reading in each entry,
  relative to the Ee base; 'agrees_with_base' when it has the Ee reading);
- singular readings by witness × category;
- tokens added / Ee tokens omitted, by witness;
- weak lexical pairings by witness;
- DPD attestation of readings by category (all tokens in DPD vs not);
- alignment quality by witness: token-weighted identical rate, and the texts
  where a witness is suspect: identical rate below --suspect (default 0.10), or
  below 0.25 while M reaches 0.45 (relative screen, core.suspect_witnesses),
  i.e. the witness file is probably a different text (mapping problem, not
  variation).

Texts marked excluded_from_stats by the collator (the Cullaniddesa: GRETIL has Part I
only) are listed and left out. Boundary slips (readings caused by where a unit boundary
falls) are not counted; their number is reported. Readings merged from several
witnesses with the same text keep each witness's status: witnesses in 'expansion_wits'
count as peyyāla and witnesses in 'slip_wits' are not counted (core.witness_category).

Every count is given twice: 'all', and 'reliable', which leaves out a witness's
readings in the texts where that witness is suspect.

Usage: python scripts/collation_stats.py [--collation-dir DIR] [--out FILE] [--suspect 0.10]
Default output: <collation-dir>/_stats.json
"""
import argparse
import json
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
import collation_core as core  # noqa: E402

PITAKA = {"dn": "sutta", "mn": "sutta", "sn": "sutta", "an": "sutta", "kn": "sutta",
          "vinaya": "vinaya", "abhidhamma": "abhidhamma"}
COLLECTIONS = tuple(PITAKA)


def _new_scope():
    return {
        "texts": 0, "heading_entries": 0, "boundary_slips_suppressed": 0, "boundary_slip_readings_flagged": 0,
        "base_tokens": 0, "units": 0, "varying_units": 0, "entries": 0,
        "entries_by_category": Counter(),
        "readings_by_witness": defaultdict(Counter),
        "singular_readings": defaultdict(Counter),
        "tokens_by_witness": defaultdict(Counter),
        "weak_pairings": Counter(),
        "dpd_by_category": defaultdict(Counter),
        "alignment": defaultdict(Counter),
    }


def _dpd_class(r):
    d = r.get("dpd")
    if not d:
        return None
    return "all_in_dpd" if all(x is not None for x in d) else "not_all_in_dpd"


def _add_text(scope, d, suspect_wits):
    st = d["stats"]
    scope["texts"] += 1
    scope["boundary_slips_suppressed"] += st.get("boundary_slips_suppressed", 0)
    scope["boundary_slip_readings_flagged"] += st.get("boundary_slip_readings_flagged", 0)
    for k in ("base_tokens", "units", "varying_units"):
        scope[k] += st[k]
    for e in d["apparatus"]:
        if e.get("heading"):            # titles, vagga and uddāna names: not variants
            scope["heading_entries"] += 1
            continue
        # an entry counts as 'reliable' if any non-suspect non-base witness differs from Ee there
        rel_cats = []
        for r in e["readings"]:
            wits = [w for w in r["wits"] if w != "pts" and w not in suspect_wits]
            if r.get("boundary_slip") or r.get("heading"):
                continue
            if r.get("base"):
                for w in wits:
                    scope["readings_by_witness"][w]["agrees_with_base"] += 1
                if r.get("singular") and "pts" in r["wits"]:
                    scope["singular_readings"]["pts"]["base_reading"] += 1
                continue
            # per-witness category: a merged reading keeps each witness's
            # status (expansion_wits count as peyyāla, slip_wits not at all)
            wcats = {w: core.witness_category(r, w) for w in wits}
            wits = [w for w in wits if wcats[w]]
            for w in wits:
                cat = wcats[w]
                scope["readings_by_witness"][w][cat] += 1
                if cat == "omission":
                    scope["tokens_by_witness"][w]["omitted_base_tokens"] += e["pts"][1] - e["pts"][0]
                elif cat == "addition":
                    scope["tokens_by_witness"][w]["added_tokens"] += len(r["text"].split())
                if r.get("weak_pairing"):
                    scope["weak_pairings"][w] += 1
            if wits:
                cat = core._primary([wcats[w] for w in wits])
                rel_cats.append(cat)
                if r.get("singular"):
                    scope["singular_readings"][wits[0]][cat] += 1
                dc = _dpd_class(r)
                if dc:
                    scope["dpd_by_category"][cat][dc] += 1
        if rel_cats:
            scope["entries"] += 1
            # the released-data rule (method doc §5, collation_core._primary): the
            # most significant non-peyyāla category, peyyāla only if nothing else
            scope["entries_by_category"][core._primary(rel_cats)] += 1
    for w, a in d["alignment"].items():
        scope["alignment"][w]["texts"] += 1
        scope["alignment"][w]["base_tokens"] += st["base_tokens"]
        scope["alignment"][w]["identical"] += a["identical"]
        if w in suspect_wits:
            scope["alignment"][w]["suspect_texts"] += 1
            scope["alignment"][w]["suspect_base_tokens"] += st["base_tokens"]


def _finish(scope):
    out = dict(scope)
    out["entries_by_category"] = {c: scope["entries_by_category"].get(c, 0) for c in core.CATEGORIES}
    for k in ("readings_by_witness", "singular_readings", "tokens_by_witness", "dpd_by_category"):
        out[k] = {w: dict(c) for w, c in sorted(scope[k].items())}
    out["weak_pairings"] = dict(scope["weak_pairings"])
    # Peyyāla (abbreviation against written-out text) is reported separately;
    # variant totals exclude it.
    out["peyyala_entries"] = out["entries_by_category"].get("peyyala", 0)
    out["variant_entries"] = scope["entries"] - out["peyyala_entries"]
    out["variant_readings_by_witness"] = {
        w: sum(n for c, n in cnt.items() if c not in ("agrees_with_base", "peyyala"))
        for w, cnt in out["readings_by_witness"].items()}
    al = {}
    for w, c in scope["alignment"].items():
        al[w] = dict(c)
        al[w]["identical_rate"] = round(c["identical"] / c["base_tokens"], 4) if c["base_tokens"] else 0.0
    out["alignment"] = al
    out["per_1000_base_tokens"] = {
        w: {cat: round(1000 * n / scope["base_tokens"], 2) for cat, n in c.items()}
        for w, c in out["readings_by_witness"].items()} if scope["base_tokens"] else {}
    return out


def git_commit():
    try:
        return subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip() or None
    except OSError:
        return None


def provenance() -> dict:
    """Inputs that are not in git: the SuttaCentral markup files (with the
    bilara-data commit they were read from) and their checksums."""
    import hashlib
    out = {}
    for f in sorted((REPO / "data" / "sc-markup").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        out[f"data/sc-markup/{f.name}"] = {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                                           "bilara_commit": d.get("bilara_commit")}
    return out


def compute(collation_dir: Path, suspect: float = 0.10) -> dict:
    scopes = {"all": defaultdict(_new_scope), "reliable": defaultdict(_new_scope),
              "headline": defaultdict(_new_scope)}
    status_file = collation_dir / "_apparatus_status.json"
    status = json.loads(status_file.read_text()) if status_file.exists() else {}
    def is_provisional(coll, text_id):
        v = status.get(f"{coll}/{text_id}", status.get(coll, {}))
        return v.get("status") == "provisional"
    suspect_list = []
    excluded = []
    versions = set()
    for coll in COLLECTIONS:
        for f in sorted((collation_dir / coll).glob("*_collation.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("schema") != "collation/2":
                continue
            versions.add(d.get("algorithm_version"))
            if d.get("excluded_from_stats"):
                excluded.append({"collection": coll, "id": d["id"], "reason": d["excluded_from_stats"]})
                continue
            reasons = core.suspect_witnesses(d["alignment"], absolute=suspect)
            sus = set(reasons)
            for w in sorted(sus):
                suspect_list.append({"collection": coll, "id": d["id"], "witness": w,
                                     "siglum": core.SIGLA[w], "identical_rate": d["alignment"][w]["identical_rate"],
                                     "reason": reasons[w],
                                     "base_tokens": d["stats"]["base_tokens"]})
            for name, susp in (("all", set()), ("reliable", sus), ("headline", sus)):
                if name == "headline" and is_provisional(coll, d["id"]):
                    continue
                for sc in (coll, f"pitaka:{PITAKA[coll]}", "ALL"):
                    _add_text(scopes[name][sc], d, susp)
    return {
        "schema": "collation-stats/1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_commit(),
        "provenance": provenance(),
        "collation_dir": str(collation_dir),
        "algorithm_versions": sorted(v for v in versions if v),
        "base": "pts",
        "sigla": core.SIGLA,
        "categories": list(core.CATEGORIES),
        "suspect_threshold": suspect,
        "suspect_mappings": suspect_list,
        "excluded_texts": excluded,
        "apparatus_status": status,
        "headline_note": "scope 'headline' = reliable witness-text pairs, provisional collections and texts (books) left out",
        "scopes": {name: {k: _finish(v) for k, v in sc.items()} for name, sc in scopes.items()},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--collation-dir", type=Path, default=REPO / "data" / "collation")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--suspect", type=float, default=0.10)
    args = ap.parse_args(argv)
    res = compute(args.collation_dir, args.suspect)
    out = args.out or args.collation_dir / "_stats.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    a = res["scopes"]["all"].get("ALL")
    if a:
        print(f"{a['texts']} texts, {a['base_tokens']:,} Ee tokens, {a['entries']:,} entries "
              f"({a['variant_entries']:,} variants + {a['peyyala_entries']:,} peyyāla)")
        print("entries by category:", a["entries_by_category"])
    print(f"suspect witness-text mappings (< {args.suspect}): {len(res['suspect_mappings'])}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
