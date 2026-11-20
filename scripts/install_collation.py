#!/usr/bin/env python3
"""Install a collation run into data/collation without touching the curated
files there.

The run directory holds the per-text *_collation.json files and each
collection's _collation_summary.json. data/collation/_apparatus_status.json
(the reviewed per-book status) is curated by hand and is never taken from a
run directory: an earlier install copied a whole run directory over
data/collation and brought back a stale status file, so every Abhidhamma
critical file said 'provisional'. Any status file found in the run directory
is reported and ignored.

Usage: python scripts/install_collation.py RUN_DIR
"""
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEST = REPO / "data" / "collation"
KEEP = {"_apparatus_status.json"}


def install(run_dir: Path, dest: Path = DEST) -> int:
    for f in run_dir.glob("*status*.json"):
        print(f"ignored {f} (the status file is curated in {dest})", file=sys.stderr)
    n = 0
    for coll in sorted(p for p in run_dir.iterdir() if p.is_dir()):
        out = dest / coll.name
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        for f in coll.glob("*.json"):
            shutil.copy2(f, out / f.name)
            n += 1
    for f in dest.glob("*.json"):
        if f.name not in KEEP and f.name != "_stats.json" and f.name.startswith("_"):
            f.unlink()
    return n


if __name__ == "__main__":
    print(f"installed {install(Path(sys.argv[1]))} files into {DEST}")
