#!/usr/bin/env python3
"""Fetch the source editions that this repository does not redistribute.

The released repository contains our code, our annotations, and parsed or
derived data whose terms allow redistribution (see LICENSE-DATA.md). The raw
source texts are retrieved from their distributors with this script, at
pinned versions, and every file is checked against the SHA-256 checksums in
data/sources/manifest.json:

  sc       SuttaCentral bilara-data (Mahasangiti root text and HTML markup),
           git commit 884ae1ff, into data/bilara-data and data/suttacentral-ms
  gretil   GRETIL's Pali archive (PTS editions as digitized by the Dhammakaya
           Foundation), gretil/2_pali.zip, into data/gretil-pts
  vri      VRI Chattha Sangayana text files as packaged in the R package
           tipitaka (github.com/dangerzig/tipitaka, commit 21bb445), with two
           documented corrections (scripts/patches/vri-corrections.patch),
           into data/vri-raw
  thai     The E-Tipitaka database of the Thai Royal Edition is not
           downloadable from a stable URL; the script says where to put it,
           checks it, and rebuilds data/thai-parsed with src/parse_thai.py

Usage:  python scripts/fetch_sources.py [sc] [gretil] [vri] [thai]   (default: all)
        python scripts/fetch_sources.py --data-dir /tmp/test gretil  (fetch elsewhere)

Each step is skipped when its files are already present and verified, so an
interrupted run can simply be repeated.
"""
import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "sources" / "manifest.json"

BILARA_URL = "https://github.com/suttacentral/bilara-data.git"
BILARA_COMMIT = "884ae1ff107924f9e430cd6fd8b0571353f87542"
GRETIL_ZIP_URL = "https://gretil.sub.uni-goettingen.de/gretil/2_pali.zip"
GRETIL_ZIP_SHA256 = "c334e2718a6a19a0222fab431494c19164bdbb71a3dbe6744675b4d0f502897f"
TIPITAKA_URL = "https://github.com/dangerzig/tipitaka.git"
TIPITAKA_COMMIT = "21bb445cabc301226b1cb51ef320054835a6effb"
GRETIL_FILES = ROOT / "data" / "sources" / "gretil_files.json"  # our file name -> member of 2_pali.zip


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def manifest_files(source_id: str) -> dict:
    """{relative path: sha256} recorded for a source."""
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    sources = m["sources"]
    for s in (sources.values() if isinstance(sources, dict) else sources):
        if s["id"] == source_id:
            files = s["files"]
            if isinstance(files, str):
                files = json.loads(files.replace("'", '"').replace("True", "true").replace("False", "false"))
            return {f[0]: f[2] for f in files}
    raise KeyError(source_id)


def verify(source_id: str, target: Path, only=None) -> tuple:
    """(ok, missing, mismatched) against the manifest; `only` limits the paths."""
    want = manifest_files(source_id)
    ok, missing, bad = 0, [], []
    for rel, digest in want.items():
        if (only is not None and not only(rel)) or Path(rel).name.startswith("."):
            continue
        p = target / rel
        if not p.exists():
            missing.append(rel)
        elif sha256(p) != digest:
            bad.append(rel)
        else:
            ok += 1
    return ok, missing, bad


def report(name, res):
    ok, missing, bad = res
    print(f"  {name}: {ok} files verified, {len(missing)} missing, {len(bad)} differ")
    for r in (missing + bad)[:10]:
        print(f"    {r}")
    return not missing and not bad


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def fetch_sc(data: Path):
    print("SuttaCentral bilara-data @", BILARA_COMMIT[:9])
    repo = data / "bilara-data"
    if not (repo / ".git").exists():
        run(["git", "clone", "--filter=blob:none", "--no-checkout", BILARA_URL, str(repo)])
    run(["git", "-C", str(repo), "sparse-checkout", "set", "root/pli/ms", "html/pli/ms"])
    run(["git", "-C", str(repo), "checkout", "-q", BILARA_COMMIT])
    dest = data / "suttacentral-ms" / "root" / "pli" / "ms" / "sutta"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(repo / "root" / "pli" / "ms" / "sutta", dest)
    return report("suttacentral-ms", verify("suttacentral-ms", data / "suttacentral-ms",
                                            only=lambda r: r.startswith("root/")))


def fetch_gretil(data: Path):
    print("GRETIL Pali archive")
    dest = data / "gretil-pts"
    dest.mkdir(parents=True, exist_ok=True)
    z = dest / "gretil_pali_complete.zip"
    if not z.exists():
        with urllib.request.urlopen(GRETIL_ZIP_URL) as r:
            z.write_bytes(r.read())
    if sha256(z) != GRETIL_ZIP_SHA256:
        print("  warning: GRETIL's archive has changed since the version used; checking files individually")
    members = json.loads(GRETIL_FILES.read_text(encoding="utf-8"))
    with zipfile.ZipFile(z) as zf:
        for name, member in members.items():
            (dest / name).write_bytes(zf.read(member))
    return report("gretil-pts", verify("gretil-pts", dest, only=lambda r: r in members or r == z.name))


def fetch_vri(data: Path):
    print("VRI text files @", TIPITAKA_COMMIT[:9])
    dest = data / "vri-raw"
    with tempfile.TemporaryDirectory() as tmp:
        run(["git", "clone", "-q", TIPITAKA_URL, tmp])
        run(["git", "-C", tmp, "checkout", "-q", TIPITAKA_COMMIT])
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(Path(tmp) / "vri-raw", dest)
    run(["patch", "-s", "-p1", "-d", str(dest), "-i", str(ROOT / "scripts" / "patches" / "vri-corrections.patch")])
    return report("vri-raw", verify("vri-raw", dest, only=lambda r: r != "README.txt"))


def fetch_thai(data: Path):
    print("Thai Royal Edition (E-Tipitaka)")
    db = data / "thai-raw" / "pali.sqlite"
    if not db.exists():
        print(f"  Copy pali.sqlite from the E-Tipitaka application (Sutee Sudprasert) to {db}, then rerun.")
        return False
    ok = report("thai-raw", verify("thai-raw", data / "thai-raw"))
    if ok and data == ROOT / "data":
        run([sys.executable, str(ROOT / "src" / "parse_thai.py")])
    return ok


STEPS = {"sc": fetch_sc, "gretil": fetch_gretil, "vri": fetch_vri, "thai": fetch_thai}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("steps", nargs="*", help="sc, gretil, vri, thai (default: all)")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    a = ap.parse_args()
    steps = a.steps or list(STEPS)
    bad = [s for s in steps if s not in STEPS]
    if bad:
        sys.exit(f"unknown step(s): {bad}; choose from {list(STEPS)}")
    a.data_dir.mkdir(parents=True, exist_ok=True)
    results = {s: STEPS[s](a.data_dir) for s in steps}
    print("done:", ", ".join(f"{s} {'ok' if r else 'INCOMPLETE'}" for s, r in results.items()))
    sys.exit(0 if all(results.values()) else 1)


if __name__ == "__main__":
    main()
