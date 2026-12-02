"""Provenance manifest of the data sources (scripts/build_source_manifest.py)."""
import json
from pathlib import Path

import pytest

MAN = Path(__file__).parent.parent / "data" / "sources" / "manifest.json"


@pytest.mark.corpus
@pytest.mark.skipif(not MAN.exists(), reason="manifest absent")
def test_manifest_covers_every_witness_source():
    m = json.loads(MAN.read_text())["sources"]
    for sid in ("suttacentral-ms", "gretil-pts", "vri-raw", "bjt-raw", "thai-raw", "dpd"):
        rec = m[sid]
        assert rec["edition"] and rec["url"] and rec["digitizer"], sid
        if rec.get("present"):
            assert rec["n_files"] > 0 and len(rec["tree_sha256"]) == 64, sid
            assert rec.get("download_date"), sid
            for f in rec.get("files", []):
                assert len(f[2]) == 64, (sid, f[0])
