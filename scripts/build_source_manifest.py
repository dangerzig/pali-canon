#!/usr/bin/env python3
"""Machine-readable provenance manifest for every source under data/.

Writes data/sources/manifest.json: one record per source directory with
the edition, who digitized it, where it came from (URL), when we got it
(the documented download date if one is recorded; otherwise the date the
files were first committed to git, or their file dates, labelled as such),
whether the files are tracked in git, and a SHA-256 checksum and size for
every file. It records facts for the licensing notice and a later fetch
script; it asserts no licence (see the licensing audit) and removes nothing.

Checksums are computed incrementally: results are saved after each source
and a source whose files are unchanged (same size and mtime) is skipped on
the next run.

Usage: python scripts/build_source_manifest.py [--force] [source_id ...]
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPO_DATA = ROOT / "data"
OUT = DATA / "sources" / "manifest.json"
CACHE = Path.home() / '.cache' / 'pali-canon' / 'manifest-cache.json'  # checksums of git clones

GRETIL_BASE = "https://gretil.sub.uni-goettingen.de/gretil/2_pali/"

SOURCES = [
    {"id": "suttacentral-ms", "path": "suttacentral-ms",
     "edition": "Mahāsaṅgīti Tipiṭaka Buddhavasse 2500 (World Tipiṭaka Edition), root text as published by SuttaCentral",
     "digitizer": "SuttaCentral (bilara-data, root/pli/ms)",
     "url": "https://github.com/suttacentral/bilara-data/tree/published/root/pli/ms",
     "role": "witness 'sc' (via data/canonical, data/sc-parsed)"},
    {"id": "bilara-data", "path": "bilara-data",
     "edition": "SuttaCentral bilara-data (full clone)",
     "digitizer": "SuttaCentral",
     "url": "https://github.com/suttacentral/bilara-data",
     "role": "source of suttacentral-ms and sc-parsed; not distributed (gitignored)",
     "git_clone": True},
    {"id": "sc-markup", "path": "sc-markup",
     "edition": "SuttaCentral HTML templates and PTS references (bilara-data html/pli/ms, reference/pli/ms), "
                "extracted: heading/uddāna segment ids and PTS page references",
     "digitizer": "SuttaCentral; extracted by scripts/extract_sc_heading_segments.py and extract_sc_pts_refs.py",
     "url": "https://github.com/suttacentral/bilara-data",
     "role": "heading/uddāna flags (heading_by 'markup') and Jātaka page citations in the collation",
     "derived_from": "bilara-data"},
    {"id": "gretil-pts", "path": "gretil-pts",
     "edition": "Pali Text Society editions (various editors, 1877-1949), GRETIL digitization (input by the Dhammakaya Foundation, 1989-1996)",
     "digitizer": "Dhammakaya Foundation / GRETIL (Göttingen)",
     "url": GRETIL_BASE + "1_tipit/",
     "role": "witness 'gretil' (PTS), via data/gretil-parsed",
     "per_file_version": "GRETIL-Version date printed in each file"},
    {"id": "vri-raw", "path": "vri-raw",
     "edition": "Chaṭṭha Saṅgāyana Tipiṭaka, version 4 (CST4), Roman script",
     "digitizer": "Vipassana Research Institute",
     "url": "https://github.com/dangerzig/tipitaka (vri-raw), from https://github.com/VipassanaTech/tipitaka-xml",
     "role": "witness 'vri', via data/vri-parsed; three hand corrections listed in vri-raw/README.txt"},
    {"id": "data-raw", "path": "data-raw",
     "edition": "CST4 mūla text files (R package tipitaka data-raw) and A.P. Buddhadatta, Concise Pāli-English Dictionary (pali-eng.txt)",
     "digitizer": "Vipassana Research Institute; dictionary digital text of unrecorded origin",
     "url": "https://github.com/dangerzig/tipitaka/tree/main/data-raw",
     "role": "R package inputs; not a collation witness"},
    {"id": "bjt-raw", "path": "bjt-raw",
     "edition": "Buddha Jayanti Tripiṭaka (Sri Lanka), SLTP electronic text",
     "digitizer": "Sri Lanka Tripitaka Project",
     "url": "https://www.accesstoinsight.org/tipitaka/sltp/ (Sutta Piṭaka); agamarama.com (Vinaya, Abhidhamma; exact URLs not recorded)",
     "role": "witness 'bjt', via data/bjt-parsed; not distributed (gitignored)"},
    {"id": "thai-raw", "path": "thai-raw",
     "edition": "Pāli Tipiṭaka, Syāmaraṭṭha (Royal Thai) edition, 45 vols, Thai script",
     "digitizer": "E-Tipitaka project (pali.sqlite from the E-Tipitaka application)",
     "url": "not recorded (E-Tipitaka application database)",
     "role": "witness 'thai', via data/thai-parsed (romanized by src/parse_thai.py); not distributed (gitignored)"},
    {"id": "dpd", "path": "dpd",
     "edition": "Digital Pāḷi Dictionary database (dpd.db; dpd-v0.3.20260202.db kept for comparison)",
     "digitizer": "Bodhirasa Bhikkhu",
     "url": "https://github.com/digitalpalidictionary/dpd-db/releases",
     "role": "lemmatization and word validation; dpd.db not distributed (gitignored), sandhi_rules.tsv tracked"},
    {"id": "dppn", "path": "dppn",
     "edition": "G.P. Malalasekera, Dictionary of Pāli Proper Names, online edition",
     "digitizer": "Bhikkhu Pesala / Association for Insight Meditation",
     "url": "https://www.aimwell.org/DPPN/",
     "role": "proper-name list (data/dppn/proper_names.json); HTML gitignored"},
    {"id": "pts-text", "path": "pts-text",
     "edition": "Raw OCR of scanned printed PTS volumes",
     "digitizer": "this project (OCR of data/pts-pdf scans)",
     "url": "scans: not recorded",
     "role": "not a collation witness"},
    {"id": "pts-pdf", "path": "pts-pdf",
     "edition": "Scans of printed PTS volumes (20 PDFs)",
     "digitizer": "unrecorded",
     "url": "not recorded",
     "role": "OCR input; not distributed (gitignored)"},
    {"id": "pts-keyed", "path": "pts-keyed",
     "edition": "Keyed transcriptions of the PTS editions (complete canon incl. Nidd I-II), Milindapañha, Samantapāsādikā, Visuddhimagga",
     "digitizer": "unrecorded ('E-texts' bundle)",
     "url": "not recorded; local README: 'E-texts' bundle downloaded 2026-09-14",
     "documented_download_date": "2026-09-14",
     "role": "not used by the published pipeline (untracked)"},
    {"id": "budsir-canon", "path": "budsir-canon",
     "edition": "Syāmaraṭṭha edition, romanized (BUDSIR, Mahidol University)",
     "digitizer": "Mahidol University (BUDSIR)",
     "url": "not recorded; local README: 'E-texts' bundle downloaded 2026-09-14",
     "documented_download_date": "2026-09-14",
     "role": "not used by the published pipeline (untracked)"},
    {"id": "budsir-comm", "path": "budsir-comm",
     "edition": "Thai-edition commentaries, romanized (BUDSIR)",
     "digitizer": "Mahidol University (BUDSIR)",
     "url": "not recorded; 'E-texts' bundle downloaded 2026-09-14",
     "documented_download_date": "2026-09-14",
     "role": "not used by the published pipeline (untracked)"},
    {"id": "cscd-extra", "path": "cscd-extra",
     "edition": "CSCD romanized texts not in vri-raw",
     "digitizer": "Vipassana Research Institute",
     "url": "not recorded; 'E-texts' bundle downloaded 2026-09-14",
     "documented_download_date": "2026-09-14",
     "role": "not used by the published pipeline (untracked)"},
    {"id": "gretil-extra", "path": "gretil-extra",
     "edition": "GRETIL Pāli non-canonical texts (2_parcan, 3_chron, 4_comm, 6_suanco, 9_phil)",
     "digitizer": "GRETIL",
     "url": GRETIL_BASE + " (mirror in the 'E-texts' bundle downloaded 2026-09-14)",
     "documented_download_date": "2026-09-14",
     "role": "not used by the published pipeline (untracked)"},
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT)] + list(args), capture_output=True, text=True).stdout


def first_commit_date(rel: str) -> str | None:
    out = git('log', '--diff-filter=A', '--format=%cs', '--', f'data/{rel}').split()
    return out[-1] if out else None


def tracked_files(rel: str) -> set:
    return set(git('ls-files', f'data/{rel}').split('\n')) - {''}


def gretil_version(path: Path) -> str | None:
    try:
        head = path.read_bytes()[:20000].decode('utf-8', 'ignore')
    except OSError:
        return None
    m = re.search(r'GRETIL-Version vom ([\d\.]+)', head)
    return m.group(1) if m else None


def describe(src: dict, old: dict | None, force: bool) -> dict:
    base = (DATA / src['path']).resolve()
    rec = {k: v for k, v in src.items() if k != 'git_clone'}
    if not base.exists():
        rec['present'] = False
        return rec
    rec['present'] = True
    # whether the source is in this checkout (the release tree) or only in the
    # data directory the manifest was built from (untracked sources)
    rec['present_in_checkout'] = (REPO_DATA / src['path']).exists()
    rec['data_root'] = str(DATA)
    tracked = tracked_files(src['path'])
    old_files = {f[0]: f for f in ((old or {}).get('files') or (old or {}).get('_cache') or [])
                 if isinstance(f, list)}
    files = []   # [path relative to the source dir, bytes, sha256, mtime, tracked]
    for p in sorted(base.rglob('*')):
        relp = p.relative_to(base)
        if not p.is_file() or '.git' in relp.parts:
            continue
        rel = str(relp)
        st = p.stat()
        prev = old_files.get(rel)
        if prev and not force and prev[1] == st.st_size and prev[3] == int(st.st_mtime):
            files.append(prev)
            continue
        files.append([rel, st.st_size, sha256(p), int(st.st_mtime),
                      f"data/{src['path']}/{rel}" in tracked])
    rec['n_files'] = len(files)
    rec['bytes'] = sum(f[1] for f in files)
    rec['tracked_in_git'] = sum(1 for f in files if f[4])
    # one digest over all files (sha256 of the sorted "path sha256" lines)
    rec['tree_sha256'] = hashlib.sha256('\n'.join(
        f'{f[0]} {f[2]}' for f in sorted(files)).encode()).hexdigest()
    if src['id'] == 'gretil-pts':
        rec['gretil_versions'] = {f[0]: v for f in files
                                  if (v := gretil_version(base / f[0]))}
    if src.get('git_clone'):
        rec['files_note'] = 'per-file list omitted for a git clone: see git_commit and tree_sha256'
        rec['_cache'] = files
    else:
        rec['files_columns'] = ['path', 'bytes', 'sha256', 'mtime', 'tracked_in_git']
        rec['files'] = files
    fc = first_commit_date(src['path'])
    if src.get('documented_download_date'):
        rec['download_date'] = src['documented_download_date']
        rec['download_date_basis'] = 'documented in the local README'
    elif fc:
        rec['download_date'] = fc
        rec['download_date_basis'] = 'first git commit of these files (download date not recorded; no later than this)'
    else:
        newest = max((f[3] for f in files), default=None)
        oldest = min((f[3] for f in files), default=None)
        if oldest:
            rec['download_date'] = dt.date.fromtimestamp(oldest).isoformat()
            rec['download_date_basis'] = ('earliest file modification time (download date not recorded); '
                                          f'latest {dt.date.fromtimestamp(newest).isoformat()}')
    if src.get('derived_from'):
        rec['bilara_commits'] = {f[0]: json.loads((base / f[0]).read_text()).get('bilara_commit')
                                 for f in files if f[0].endswith('.json')}
    if src.get('git_clone') and (base / '.git').exists():
        log = subprocess.run(['git', '-C', str(base), 'log', '-1', '--format=%H %cs'],
                             capture_output=True, text=True).stdout.split()
        if log:
            rec['git_commit'], rec['git_commit_date'] = log[0], log[1]
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--data', help='read source files from this data/ directory '
                    '(e.g. the main checkout, which holds the untracked sources)')
    ap.add_argument('ids', nargs='*')
    a = ap.parse_args()
    global DATA
    if a.data:
        DATA = Path(a.data)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    man = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    for k, v in man.get('sources', {}).items():
        if k in cache:
            v['_cache'] = cache[k]
    man.setdefault('description', __doc__.strip().split('\n\n')[1])
    man.pop('data_root', None)
    man['data_root_note'] = ("each source records the data_root it was read from; present_in_checkout "
                             "says whether it is in this repository checkout (the others are untracked "
                             "inputs not needed to rebuild the collation, the critical files, or the "
                             "lemmatizer)")
    man.setdefault('sources', {})
    for src in SOURCES:
        if a.ids and src['id'] not in a.ids:
            continue
        rec = describe(src, man['sources'].get(src['id']), a.force)
        man['sources'][src['id']] = rec
        man['generated'] = dt.datetime.now().isoformat(timespec='seconds')
        out = {**man, 'sources': {k: {kk: vv for kk, vv in v.items() if kk != '_cache'}
                                  for k, v in man['sources'].items()}}
        OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
        CACHE.write_text(json.dumps({k: v.get('_cache') for k, v in man['sources'].items()
                                     if v.get('_cache')}))
        print(f"{src['id']}: {rec.get('n_files', 0)} files, {rec.get('bytes', 0) / 1e6:.1f} MB"
              + ('' if rec['present'] else ' (absent)'), flush=True)


if __name__ == '__main__':
    sys.exit(main())
