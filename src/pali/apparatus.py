"""Read, format, and export the critical apparatus (schema v2).

The apparatus lives in data/critical/<collection>/<id>_critical.json (see
docs/critical_edition_schema.md). This module provides:

- ``load_critical(data_dir, collection, text_id)``: one edition.
- ``iter_entries(data_dir, collections=None)``: every apparatus entry, with ids.
- ``apparatus_rows(...)`` / ``export_apparatus_csv(...)``: long format, one row per
  reading per entry (tidy data for R, e.g. the tipitaka.critical package).
- ``export_apparatus_stats_csv(...)``: counts by collection x witness x category.
- ``note_for_witness_text(entry, lemma_witness)``: a conventional apparatus note
  ("lemma] reading sigla; om. sigla") relative to the witness whose text is printed.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator, Optional

SIGLA = {"pts": "Ee", "sc": "M", "vri": "Be", "bjt": "Ce", "thai": "Se"}
COLLECTIONS = ("dn", "mn", "sn", "an", "kn", "vinaya", "abhidhamma")
CATEGORY_ABBREV = {"orthographic": "orth.", "word_division": "div.", "morphological": "morph.",
                   "lexical": "lex.", "omission": "om.", "addition": "add.", "peyyala": "pey."}


def load_critical(data_dir: Path, collection: str, text_id: str) -> Optional[dict]:
    f = Path(data_dir) / "critical" / collection / f"{text_id}_critical.json"
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def iter_editions(data_dir: Path, collections: Optional[Iterable[str]] = None) -> Iterator[dict]:
    root = Path(data_dir) / "critical"
    for coll in collections or COLLECTIONS:
        d = root / coll
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*_critical.json")):
            ed = json.loads(f.read_text(encoding="utf-8"))
            if ed.get("schema_version") == 2:
                yield ed


def iter_entries(data_dir: Path, collections=None) -> Iterator[tuple]:
    """(edition, entry) for every apparatus entry."""
    for ed in iter_editions(data_dir, collections):
        for e in ed["apparatus"]:
            yield ed, e


def _sig(wits) -> str:
    return " ".join(SIGLA.get(w, w) for w in wits)


APPARATUS_COLUMNS = ["collection", "text_id", "entry", "pts_start", "pts_end", "pts_page",
                     "sc_segment", "base", "entry_category", "reading", "witnesses",
                     "is_base", "category", "features", "singular", "weak_pairing",
                     "similarity", "dpd"]


def apparatus_rows(data_dir: Path, collections=None) -> Iterator[dict]:
    """Long format: one row per distinct reading of every apparatus entry."""
    for ed, e in iter_entries(data_dir, collections):
        for r in e["readings"]:
            yield {
                "collection": ed["collection"], "text_id": ed["id"], "entry": e["n"],
                "pts_start": e["pts"][0], "pts_end": e["pts"][1],
                "pts_page": e.get("page", ""), "sc_segment": e.get("sc_seg", ""),
                "base": e["base"], "entry_category": e["category"],
                "reading": r["text"], "witnesses": _sig(r["wits"]),
                "is_base": bool(r.get("base")), "category": r.get("category", ""),
                "features": ";".join(r.get("features", [])),
                "singular": bool(r.get("singular")), "weak_pairing": bool(r.get("weak_pairing")),
                "similarity": r.get("sim", ""),
                "dpd": ";".join("" if x is None else x for x in r.get("dpd", [])),
            }


def export_apparatus_csv(data_dir: Path, output_path: str, collections=None) -> int:
    """Write the long-format apparatus CSV; returns the number of rows."""
    n = 0
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=APPARATUS_COLUMNS)
        w.writeheader()
        for row in apparatus_rows(data_dir, collections):
            w.writerow(row)
            n += 1
    return n


def export_apparatus_stats_csv(data_dir: Path, output_path: str, collections=None) -> int:
    """Counts by collection x witness x category (reading relative to the Ee base;
    'agrees_with_base' counts entries where the witness has the base reading)."""
    counts = Counter()
    for ed in iter_editions(data_dir, collections):
        for w, c in ed["stats"]["readings_by_witness"].items():
            for cat, n in c.items():
                counts[(ed["collection"], SIGLA.get(w, w), cat)] += n
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["collection", "witness", "category", "n"])
        for (coll, w, cat), n in sorted(counts.items()):
            wr.writerow([coll, w, cat, n])
    return len(counts)


def note_for_witness_text(entry: dict, lemma_witness: str = "sc", with_category: bool = False,
                          preceding: str = "", lemma_text: Optional[str] = None,
                          include_lemma: bool = True) -> str:
    """Conventional apparatus note relative to the printed witness.

    The lemma is the printed witness's reading; the other readings follow with
    their sigla ("om." for an empty reading). If the printed witness has no
    text here (others add), the note is anchored on the preceding word:
    "post X add. reading sigla".
    """
    lemma = next((r for r in entry["readings"] if lemma_witness in r["wits"]), None)
    if lemma is None:
        return ""
    parts = []
    for r in entry["readings"]:
        if r is lemma or (not lemma["text"] and not r["text"]):
            continue
        tag = ""
        if with_category:
            cats = (_witness_categories(r) if lemma.get("base")
                    else (_category_against(lemma, r, lemma_witness) or "").split("/"))
            cats = [c for c in cats if c]
            tag = f" [{'/'.join(CATEGORY_ABBREV.get(c, c) for c in cats)}]" if cats else ""
        if r["text"]:
            parts.append(f"{r['text']} {_sig(r['wits'])}{tag}")
        else:
            parts.append(f"om. {_sig(r['wits'])}{tag}")
    body = "; ".join(parts)
    if not lemma["text"]:
        return f"post {preceding} add. {body}" if preceding else f"add. {body}"
    if not include_lemma:  # e.g. reledmac prints "lemma ]" itself
        return body
    return f"{lemma_text or lemma['text']}] {body}"


def _witness_categories(r: dict) -> list:
    """The stored categories of reading `r` (relative to Ee) for its witnesses,
    in order and without repeats, as the collation's statistics count them
    (collation_core.witness_category): peyyala for a witness whose words are an
    abbreviation effect ('expansion_wits'), nothing for a boundary slip."""
    exp = set(r.get("expansion_wits") or ())
    slip = set(r.get("slip_wits") or ())
    out = []
    for w in r.get("wits", []):
        if r.get("boundary_slip") or w in slip:
            continue
        c = "peyyala" if w in exp else r.get("category")
        if c and c not in out:
            out.append(c)
    return out


def _category_against(lemma: dict, r: dict, lemma_witness: str = "sc") -> Optional[str]:
    """Category(ies) of reading `r` relative to the printed reading `lemma`.

    Stored categories describe each reading against Ee, the base of the
    collation; when another witness's text is printed, the difference between
    its reading and `r` is classified afresh, witness by witness, with the
    collation's own rules. Where one side has no text and the other side's words
    are an abbreviation effect for its witness (peyyala), the difference is
    peyyala, as the collation records it; two written-out texts are compared as
    texts. Without the collation code (an installed package ships only `pali`),
    no category is given rather than a wrong one. Several categories are joined
    with '/'."""
    import sys
    src = str(Path(__file__).resolve().parent.parent)
    if src not in sys.path:
        sys.path.insert(0, src)
    try:
        from collation_core import classify_reading, tokenize_witness
    except ImportError:
        return None
    if r.get("boundary_slip") or lemma.get("boundary_slip") or lemma_witness in (lemma.get("slip_wits") or ()):
        return None
    keys = lambda t: tuple(tokenize_witness(t or "", "sc").keys)
    lemma_exp = lemma_witness in (lemma.get("expansion_wits") or ())
    exp = set(r.get("expansion_wits") or ())
    slip = set(r.get("slip_wits") or ())
    cats = []
    # The collation classified the printed reading against Ee in context (an
    # abbreviated formula, say); against Ee's own reading that classification
    # is used, seen from the other side.
    flip = {"addition": "omission", "omission": "addition"}
    for w in r.get("wits", []):
        if w in slip:
            continue
        if r.get("base") and lemma.get("category"):
            c = "peyyala" if lemma_exp else flip.get(lemma["category"], lemma["category"])
            if c not in cats:
                cats.append(c)
            continue
        lemma_pey = lemma_exp or lemma.get("category") == "peyyala"
        r_pey = w in exp or r.get("category") == "peyyala"
        if (not r.get("text") and (lemma_pey or w in exp)) or (not lemma.get("text") and (r_pey or lemma_pey)):
            c = "peyyala"
        else:
            # two written-out texts: compared as texts (no truncation shortcut,
            # which needs the context the collator had)
            c, _ = classify_reading(keys(lemma.get("text")), keys(r.get("text")), allow_truncation=False)
        if c and c not in cats:
            cats.append(c)
    return "/".join(cats) if cats else None
