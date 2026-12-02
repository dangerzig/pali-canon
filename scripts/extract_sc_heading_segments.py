#!/usr/bin/env python3
"""List the SuttaCentral (Mahāsaṅgīti) segments that are headings or uddāna,
from the bilara-data HTML templates (html/pli/ms/...).

A segment is a heading segment if its template (or an element it sits in) is:
  - inside <header> (division, subdivision, vagga, collection, kaṇḍa, nipāta
    list items and the sutta title);
  - an <h1>..<h6> (sutta-title, range-title, inserted-heading, plain);
  - a paragraph of class endsutta, endvagga, endsection, endkanda, endbook,
    end, uddana-intro, uddana, or namo;
  - inside a blockquote of class uddanagatha or vagguddanagatha, or a section
    or div of class uddana.
Writes data/sc-markup/heading_segments.json: {"source": ..., "segments": [...]}.
The collation reads it (collation_core.load_heading_segments) to flag
headings and uddāna by markup, projected through the alignment to the other
witnesses; the title-word list is kept only as a fallback.
"""
import argparse
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_HTML = Path(os.environ.get(
    "BILARA_HTML_DIR", os.path.expanduser("~/pali-canon/data/bilara-data/html/pli/ms")))
OUT = REPO / "data" / "sc-markup" / "heading_segments.json"

P_CLASSES = {"endsutta", "endvagga", "endsection", "endkanda", "endbook", "end",
             "uddana-intro", "uddana", "namo"}
BLOCK_CLASSES = {"uddanagatha", "vagguddanagatha", "uddana"}
_ANY_TAG_RE = re.compile(r"<(/?)(blockquote|section|div|header)\b(?:[^>]*?class='([^']+)')?")


def heading_segments(template: dict) -> list:
    out = []
    in_header = False
    block = None   # (tag, depth) of an open uddāna block
    for seg, html in template.items():
        heading = in_header or block is not None
        if re.search(r"<h[1-6]\b", html) or "<header" in html:
            heading = True
        for m in re.finditer(r"<p\b[^>]*?class='([^']+)'", html):
            if set(m.group(1).split()) & P_CLASSES:
                heading = True
        # one pass over the block tags in order, so that an uddāna block opened
        # inside another section counts only its own nesting
        for m in _ANY_TAG_RE.finditer(html):
            close, tag, cls = m.group(1) == "/", m.group(2), m.group(3) or ""
            if tag == "header":
                in_header = not close
            elif block is None:
                if not close and set(cls.split()) & BLOCK_CLASSES:
                    block = [tag, 1]
                    heading = True
            elif tag == block[0]:
                block[1] += -1 if close else 1
                if block[1] == 0:
                    block = None
        if heading:
            out.append(seg)
    return out


def bilara_commit(path: Path):
    """The bilara-data commit the files were read from (None if not a git clone)."""
    import subprocess
    r = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--html-dir", type=Path, default=DEFAULT_HTML)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    segs = []
    files = sorted(a.html_dir.rglob("*_html.json"))
    for f in files:
        segs.extend(heading_segments(json.loads(f.read_text(encoding="utf-8"))))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"source": "bilara-data html/pli/ms",
                                 "bilara_commit": bilara_commit(a.html_dir), "files": len(files),
                                 "segments": sorted(set(segs))}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(set(segs))} heading segments from {len(files)} templates -> {a.out}")


if __name__ == "__main__":
    main()
