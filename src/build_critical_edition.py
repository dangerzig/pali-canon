#!/usr/bin/env python3
"""Assemble apparatus-bearing critical editions from collation output (schema v2).

Reads the per-text collation files under data/collation/ (schema
``collation/2``, written by collate_nikaya.py / collation_core.py) and writes
data/critical/<collection>/<id>_critical.json (schema version 2, documented in
docs/critical_edition_schema.md). Each file is a descriptive critical apparatus
on the PTS (Ee) base text: every variation unit where the witnesses differ, with
every distinct reading, the witnesses attesting it, a descriptive category, and
neutral annotations (DPD attestation, singular reading, pairing similarity). No
reading is selected or rejected.

Run:  PYTHONPATH=src python src/build_critical_edition.py [--only dn1 ...]
"""
import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import collation_core as core

REPO_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PALI_DATA_DIR", REPO_DIR / "data"))
COLLATION_DIR = DATA_DIR / "collation"
CRITICAL_DIR = DATA_DIR / "critical"

SCHEMA_VERSION = 2
WITNESS_KEYS = core.WITNESSES
WITNESS_LABELS = {"pts": "PTS (Ee)", "sc": "Mahāsaṅgīti (M)", "vri": "VRI (Be)",
                  "bjt": "BJT (Ce)", "thai": "Thai (Se)"}

logger = logging.getLogger(__name__)


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO_DIR))
    except ValueError:
        return str(path)


def apparatus_status(collection: str, text_id: str = None) -> str:
    """'provisional' or 'final' from data/collation/_apparatus_status.json, else
    'final'. Keys are a collection ('abhidhamma') or one text in it
    ('abhidhamma/patthana'); a text's own entry overrides its collection's."""
    f = COLLATION_DIR / "_apparatus_status.json"
    if not f.exists():
        return "final"
    status = json.loads(f.read_text())
    if text_id and f"{collection}/{text_id}" in status:
        return status[f"{collection}/{text_id}"].get("status", "final")
    return status.get(collection, {}).get("status", "final")


def build_sutta_critical(collation: dict, edition_id: str, source_path: Path,
                         dpd_source: Optional[str], generated_at: str) -> dict:
    """Build the critical-edition dict for one text from its collation (schema v2)."""
    if collation.get("schema") != "collation/2":
        raise ValueError(f"{source_path}: not a collation/2 file; re-run collate_nikaya.py")
    apparatus = collation.get("apparatus", [])
    witnesses = collation["witnesses"]
    return {
        "id": edition_id,
        "schema_version": SCHEMA_VERSION,
        "collection": collation.get("collection"),
        "base": collation.get("base", "pts"),
        "apparatus_status": apparatus_status(collation.get("collection"), collation.get("id")),
        "excluded_from_stats": collation.get("excluded_from_stats"),
        "witnesses": witnesses,
        "sigla": {w: core.SIGLA[w] for w in witnesses},
        "witness_names": {w: core.WITNESS_NAMES[w] for w in witnesses},
        "word_counts": collation.get("word_counts", {}),
        "suspect_witnesses": collation.get("suspect_witnesses",
                                           core.suspect_witnesses(collation.get("alignment", {}))),
        "categories": list(core.CATEGORIES),
        "apparatus_count": len(apparatus),
        "apparatus": apparatus,
        "stats": collation.get("stats"),
        "alignment_quality": {w: {k: v for k, v in d.items()
                                  if k in ("identical_rate", "low_similarity_pairs",
                                           "unanchored_base_tokens")}
                              for w, d in collation.get("alignment", {}).items()},
        "provenance": {
            "generated_at": generated_at,
            "builder": "build_critical_edition.py",
            "collation_source": _rel(source_path),
            "collation_algorithm_version": collation.get("algorithm_version"),
            "dpd_source": dpd_source,
        },
    }


def _dpd_source() -> Optional[str]:
    try:
        from collate_nikaya import get_dpd_validation_source
        return get_dpd_validation_source()
    except Exception:
        return None


def _dump(obj: dict, path: Path) -> None:
    from collate_nikaya import dump_collation
    dump_collation(obj, path)


def build(collations: Optional[list] = None, write_summary: bool = True) -> int:
    """Build critical editions for all (or selected) collation files.

    Returns the number of critical files written. Stale critical files (texts
    no longer collated) are removed when building everything.
    """
    generated_at = datetime.now(timezone.utc).isoformat()
    dpd_source = _dpd_source()
    written = 0
    by_coll: dict = {}
    for coll_dir in sorted(d for d in COLLATION_DIR.iterdir() if d.is_dir()):
        out_dir = CRITICAL_DIR / coll_dir.name
        n_here = app_here = 0
        built = set()
        for coll_file in sorted(coll_dir.glob("*_collation.json")):
            if coll_file.name.startswith("_"):
                continue
            edition_id = coll_file.name.replace("_collation.json", "")
            if collations and edition_id not in collations:
                continue
            collation = json.loads(coll_file.read_text(encoding="utf-8"))
            if collation.get("schema") != "collation/2":
                logger.warning("skipping %s (old schema)", coll_file)
                continue
            edition = build_sutta_critical(collation, edition_id, coll_file, dpd_source, generated_at)
            out_dir.mkdir(parents=True, exist_ok=True)
            _dump(edition, out_dir / f"{edition_id}_critical.json")
            built.add(edition_id)
            written += 1
            n_here += 1
            app_here += edition["apparatus_count"]
        if not collations and out_dir.exists():
            for old in out_dir.glob("*_critical.json"):
                if old.name.replace("_critical.json", "") not in built:
                    old.unlink()
        if n_here:
            by_coll[coll_dir.name] = {"editions": n_here, "apparatus_entries": app_here}
            logger.info("Built %s critical editions for %s (%s apparatus entries)",
                        n_here, coll_dir.name, app_here)
    if write_summary and not collations:
        summary = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": generated_at,
            "builder": "build_critical_edition.py",
            "collation_algorithm_version": core.ALGORITHM_VERSION,
            "dpd_source": dpd_source,
            "total_editions": written,
            "total_apparatus_entries": sum(v["apparatus_entries"] for v in by_coll.values()),
            "by_collection": by_coll,
        }
        CRITICAL_DIR.mkdir(parents=True, exist_ok=True)
        (CRITICAL_DIR / "_critical_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return written


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description="Build critical-apparatus editions (schema v2)")
    parser.add_argument("--only", nargs="*", help="Only these edition ids (e.g. dn1)")
    args = parser.parse_args()
    n = build(collations=args.only)
    print(f"Wrote {n} critical editions to {CRITICAL_DIR}")


if __name__ == "__main__":
    main()
