#!/usr/bin/env python3
"""PTS page references of SuttaCentral segments (bilara-data reference/pli/ms),
for the texts whose GRETIL edition has no page markers (the Jātaka verses) or
lacks them where a text begins (the Therī-apadāna). Writes
data/sc-markup/pts_refs.json: {"refs": {segment_id: [volume, page]}, "bilara_commit": ...} for the segments
that carry a 'pts-vp-pli<vol>.<page>' reference."""
import argparse
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT = Path(os.environ.get("BILARA_REFERENCE_DIR",
                              os.path.expanduser("~/pali-canon/data/bilara-data/reference/pli/ms")))
OUT = REPO / "data" / "sc-markup" / "pts_refs.json"
TEXTS = ("sutta/kn/ja", "sutta/kn/tha-ap", "sutta/kn/thi-ap")
_REF = re.compile(r"pts-vp-pli(\d+)\.(\d+)")


def bilara_commit(path: Path):
    """The bilara-data commit the files were read from (None if not a git clone)."""
    import subprocess
    r = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reference-dir", type=Path, default=DEFAULT)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    out = {}
    for t in TEXTS:
        for f in sorted((a.reference_dir / t).rglob("*_reference.json")):
            for seg, refs in json.loads(f.read_text(encoding="utf-8")).items():
                m = _REF.search(refs)
                if m:
                    out[seg] = [int(m.group(1)), int(m.group(2))]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"source": "bilara-data reference/pli/ms",
                                 "bilara_commit": bilara_commit(a.reference_dir), "refs": out},
                                ensure_ascii=False, sort_keys=True), encoding="utf-8")
    print(f"{len(out)} segments with PTS references -> {a.out}")


if __name__ == "__main__":
    main()
