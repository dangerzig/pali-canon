"""Every per-text witness file the collator reads must exist in the repo.

Before 2026-11 the Thai per-text files for DN, MN, KN and Abhidhamma were
missing (only the volume files were tracked), so a fresh run of
collate_nikaya.py silently dropped Thai for those collections.
"""
from pathlib import Path

import pytest

import collate_nikaya as cn

DATA = Path(__file__).parent.parent / "data"
THAI = DATA / "thai-parsed"

pytestmark = [pytest.mark.corpus,
              pytest.mark.skipif(not THAI.exists(), reason="Thai parsed data absent")]


@pytest.mark.parametrize("coll, n", [("dn", 34), ("mn", 152)])
def test_thai_dn_mn_per_sutta_files(coll, n):
    missing = [i for i in range(1, n + 1) if not (THAI / coll / f"{coll}{i}.json").exists()]
    assert not missing, f"Thai {coll} files missing: {missing}"


def test_thai_kn_files():
    names = [t[4] for t in cn.KN_TEXTS if t[4]]
    missing = [n for n in names if not (THAI / "kn" / f"{n}.json").exists()]
    assert not missing, missing


@pytest.mark.parametrize("table, sub", [(cn.VINAYA_TEXTS, "vinaya"),
                                        (cn.ABHIDHAMMA_TEXTS, "abhidhamma")])
def test_thai_book_files(table, sub):
    missing = []
    for row in table:
        names = row[5] if isinstance(row[5], list) else [row[5]]
        missing += [n for n in names if n and not (THAI / sub / f"{n}.json").exists()]
    assert not missing, missing


def test_thai_suttavibhanga_in_pts_division():
    """Thai Sv II starts with the Pācittiya, like PTS Vin IV (fix 2026-11)."""
    import json
    sv1 = json.loads((THAI / "vinaya" / "suttavibhanga1.json").read_text())["text"]
    sv2 = json.loads((THAI / "vinaya" / "suttavibhanga2.json").read_text())["text"]
    assert sv2.startswith("pācittiyakaṇḍaṃ")
    assert "nissaggiyakaṇḍaṃ niṭṭhitaṃ" in sv1[-300:]
