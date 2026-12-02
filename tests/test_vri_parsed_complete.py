"""Every canonical VRI mūla file in data/vri-raw has an up-to-date parsed counterpart.

Regression (2026-11-20): abh03m9.mul.txt (Paṭṭhāna, third part, dukapaṭṭhāna) was
committed empty in v1 and silently skipped by parse_vri_complete.py; when the raw
file was restored (297e062f4) it was never parsed, so the Paṭṭhāna was collated
without it. vin02m2/vin02m3 were likewise replaced in vri-raw (footnote apparatus
removed) without re-parsing.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
RAW = ROOT / "data" / "vri-raw"
PARSED = ROOT / "data" / "vri-parsed"
# canonical mūla files: Vinaya (vin), Sutta (s01-s05), Abhidhamma (abh);
# e*.mul.txt are extra-canonical texts not used by the collator
CANONICAL = ("vin", "s0", "abh")


def _raw_files():
    if not RAW.exists():
        pytest.skip("no vri-raw")
    return sorted(f for f in RAW.glob("*.mul.txt") if f.name.startswith(CANONICAL))


def test_every_raw_mula_file_is_parsed():
    parsed = {p.name[:-5] for p in PARSED.rglob("*.json")}
    missing = [f.name for f in _raw_files() if f.stat().st_size and f.stem not in parsed]
    assert not missing, missing


def test_no_raw_mula_file_is_empty():
    empty = [f.name for f in _raw_files() if f.stat().st_size == 0]
    assert not empty, empty


@pytest.mark.parametrize("sub,prefix", [("vinaya", "vin"), ("abhidhamma", "abh")])
def test_book_level_parsed_files_match_raw(sub, prefix):
    import parse_vri_complete as pv
    stale = []
    for f in _raw_files():
        if not f.name.startswith(prefix):
            continue
        out = PARSED / sub / f"{f.stem}.json"
        if out.exists() and json.loads(out.read_text(encoding="utf-8"))["text"] != pv.parse_vri_file(f)["text"]:
            stale.append(f.name)
    assert not stale, stale
