#!/usr/bin/env python3
"""Build data/lemmatizer/lemma_variant_groups.json (lemmatizer v2.4 "variants").

DPD often has two full headwords for one word, spelled two ways and not
linked as variants (thīnamiddha / thinamiddha, saṃkilesa / saṅkilesa,
paṭinissajati / paṭinissajjati). This script links every pair of DPD
headwords that variant_pair_reason (src/lemmatize_canon.py) accepts: same
part of speech, lemmas (homonym numbers stripped) one spelling fold apart
(nasal before a consonant, vowel length, gemination, or ḷ/l), compatible
roots, and overlapping meanings. Linked headwords form groups (connected
components); a group must contain at least two spellings. Form headwords
(stem "!") and non-words (letters, roots, suffixes, ...) are left out.

The canonical spelling of a group is the one with the larger corpus mass,
the sum of two v2.3 counts: text_mass, the corpus tokens (free words and the
parts of sandhi and compound splits) spelled as one of the DPD inflections of
that spelling's headwords in the group and of no other member's (itthiyā is
a form of both itthi and itthī), i.e. how often the text itself uses the
spelling; and lemma_mass, the tokens (free and components) v2.3 gave that
lemma and the group's part of speech, i.e. how the corpus already names the
word (this settles i/ī stems such as hirī/hiri, whose forms all coincide).
text_mass is 0 for a spelling whose v2.3 tokens are mostly another part of
speech (kula "family" nt beside kula 4, a monk's name, masc). Ties go to DPD's order (the lowest headword id). A member is
merged into the canonical spelling only if the homonym guard allows it (see
main). The mass is
taken from the v2.3 corpus (commit d95d9e81d), so the table does not depend
on its own effect.

v2.5 ("respell" rule) adds the identity guard of variant_pair_reason
(identity=True): headwords with DPD constructions must be built from the same
letters up to the folds (visabhāgabādha, visabhāga + bādha, is not
visabhāgābādha, visabhāga + ābādha), and the meanings must share a word other
than a generic gloss word ("various", "kinds", ...). That table is written to
data/lemmatizer/lemma_variant_groups_v25.json; --v24 rebuilds the v2.4 table
(data/lemmatizer/lemma_variant_groups.json) without the guard.

Usage: python3 scripts/build_lemma_variant_groups.py [--v24]
"""
import io
import json
import sqlite3
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lemmatize_canon import (DPD_DB, VARIANT_EXCLUDED_POS, VARIANT_GROUPS_FILE,  # noqa: E402
                             VARIANT_GROUPS_V25_FILE,
                             READING_OVERRIDES, clean_lemma, fold_gemination, fold_l,
                             fold_length, fold_nasal, variant_pair_reason)

MASS_COMMIT = "d95d9e81d"
MASS_DIR = ROOT / "work" / "lemmatizer_v2" / "v23_data"


def segments(data):
    yield from data.get("segments", [])
    for key in ("suttas", "items"):
        for item in data.get(key, []):
            yield from item.get("segments", [])


def surface_counts() -> tuple:
    """From the v2.3 corpus: tokens per spelling (free words and the parts of
    sandhi/compound splits), and tokens per (lemma, pos) (free and components)."""
    lem = MASS_DIR / "data" / "lemmatized"
    if not lem.exists():
        MASS_DIR.mkdir(parents=True, exist_ok=True)
        blob = subprocess.run(["git", "-C", str(ROOT), "archive", MASS_COMMIT, "data/lemmatized"],
                              check=True, capture_output=True).stdout
        tarfile.open(fileobj=io.BytesIO(blob)).extractall(MASS_DIR, filter="data")
    counts, lemmas = Counter(), Counter()
    for f in sorted(lem.rglob("*.json")):
        if f.name.startswith("_"):
            continue
        for seg in segments(json.loads(f.read_text(encoding="utf-8"))):
            for t in seg["tokens"]:
                if t.get("sandhi"):
                    counts.update(t["sandhi"])
                else:
                    counts[t["word"]] += 1
                if t.get("lemma"):
                    lemmas[(t["lemma"], t.get("pos") or "")] += 1
                for c in t.get("components") or []:
                    if c.get("lemma"):
                        lemmas[(c["lemma"], c.get("pos") or "")] += 1
    return counts, lemmas


def main():
    # v2.4 table (no identity guard) with --v24, else the v2.5 table.
    v24 = "--v24" in sys.argv[1:]
    out_file = VARIANT_GROUPS_FILE if v24 else VARIANT_GROUPS_V25_FILE
    con = sqlite3.connect(DPD_DB)
    con.row_factory = sqlite3.Row
    dpd_version = con.execute(
        "SELECT value FROM db_info WHERE key = 'dpd_release_version'").fetchone()[0]
    # Override words keep their documented handling (va: eva/iva/vā).
    overridden = set(READING_OVERRIDES) | {v[0] for v in READING_OVERRIDES.values()}
    heads = []
    for r in con.execute("SELECT id, lemma_1, pos, meaning_1, meaning_2, stem, root_key, "
                         "root_sign, construction FROM dpd_headwords ORDER BY id"):
        if r["pos"] in VARIANT_EXCLUDED_POS or (r["stem"] or "").startswith("!"):
            continue
        lemma = clean_lemma(r["lemma_1"])
        if lemma in overridden:
            continue
        heads.append({"id": r["id"], "lemma": lemma, "pos": r["pos"],
                      "meaning": r["meaning_1"] or r["meaning_2"] or "",
                      "root_key": r["root_key"], "root_sign": r["root_sign"],
                      "construction": r["construction"]})
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # Candidate pairs: headwords of one pos whose lemmas agree under a fold.
    pairs = set()
    for fold in (fold_nasal, fold_length, fold_gemination, fold_l):
        buckets = defaultdict(list)
        for h in heads:
            buckets[(fold(h["lemma"]), h["pos"])].append(h)
        for hs in buckets.values():
            if len({h["lemma"] for h in hs}) < 2:
                continue
            for i, a in enumerate(hs):
                for b in hs[i + 1:]:
                    if a["lemma"] != b["lemma"]:
                        pairs.add((a["id"], b["id"]) if a["id"] < b["id"] else (b["id"], a["id"]))
    by_id = {h["id"]: h for h in heads}
    links = 0
    for a, b in sorted(pairs):
        if variant_pair_reason(by_id[a], by_id[b], identity=not v24) is None:
            parent[find(a)] = find(b)
            links += 1
    comps = defaultdict(list)
    for x in list(parent):
        comps[find(x)].append(x)
    surface, lemma_mass = surface_counts()
    lemma_by_spelling = defaultdict(dict)
    for (l, p), n in lemma_mass.items():
        lemma_by_spelling[l][(l, p)] = n

    def mostly_other_pos(lemma, pos):
        """v2.3 gave this spelling more tokens of other parts of speech than
        of pos (pāda: masc, not nt; kula "family": nt, not the masc name)."""
        other = sum(n for (l, p), n in lemma_by_spelling.get(lemma, {}).items() if p != pos)
        return other > lemma_mass[(lemma, pos)]
    inflections = {r["id"]: set((r["inflections"] or "").split(",")) - {""}
                   for r in con.execute("SELECT id, inflections FROM dpd_headwords")}

    def mass_of(ids, others):
        """Tokens spelled as an inflection of these headwords and of no other
        member of the group (itthiyā is a form of both itthi and itthī)."""
        forms = set().union(*(inflections.get(i, set()) for i in ids))
        other = set().union(*(inflections.get(i, set()) for i in others)) if others else set()
        return sum(surface[f] for f in forms - other)
    groups = []
    for ids in comps.values():
        ids = sorted(ids)
        spellings = {}
        for i in ids:
            spellings.setdefault(by_id[i]["lemma"], []).append(i)
        if len(spellings) < 2:
            continue
        pos = by_id[ids[0]]["pos"]
        members = []
        for l, hs in sorted(spellings.items(), key=lambda kv: kv[1][0]):
            # The text's spelling is evidence only for a spelling that is
            # mainly this word (kulla, the monk's name, is not outweighed by
            # the forms of kula "family").
            text = (0 if mostly_other_pos(l, pos)
                    else mass_of(hs, [i for i in ids if i not in hs]))
            members.append({"lemma": l, "ids": hs, "text_mass": text,
                            "lemma_mass": lemma_mass[(l, pos)],
                            "mass": text + lemma_mass[(l, pos)]})
        canonical = max(members, key=lambda m: (m["mass"], -m["ids"][0]))["lemma"]
        groups.append({"canonical": canonical, "pos": pos,
                       "mass": sum(m["mass"] for m in members), "members": members})
    # Homonym guard: if S keeps other DPD headwords (not merged into C), S
    # stays a lemma for them, and because priors are kept per lemma S's forms
    # then compete between S and C. That is harmless when the merged part of
    # S is its main use (saṃkilesa 1 -> saṅkilesa beside the rare saṃkilesa 2
    # "darkening"), harmful when most of S's v2.3 tokens are another part of
    # speech (pāda 7 "foot" nt -> pada beside pāda 1 masc "foot"; sammāsati adj
    # -> sammāsatī beside sammāsati fem "right mindfulness"). So S is held
    # apart when its v2.3 tokens of other parts of speech outnumber those of
    # the group's part of speech.
    spelled = defaultdict(set)
    for h in heads:
        spelled[h["lemma"]].add(h["id"])
    merged_ids = defaultdict(set)
    for g in groups:
        for m in g["members"]:
            if m["lemma"] != g["canonical"]:
                merged_ids[(m["lemma"], g["canonical"])].update(m["ids"])
    for g in groups:
        for m in g["members"]:
            key = (m["lemma"], g["canonical"])
            m["merged"] = (m["lemma"] == g["canonical"]
                           or spelled[m["lemma"]] <= merged_ids[key]
                           or not mostly_other_pos(m["lemma"], g["pos"]))
    groups.sort(key=lambda g: (g["canonical"], g["pos"], g["members"][0]["ids"][0]))
    payload = {
        "description": ("Spelling-variant DPD headwords grouped as one lemma (lemmatizer v2.4 "
                        "rule 'variants'); built by scripts/build_lemma_variant_groups.py. "
                        "members: each spelling's DPD headword ids and its corpus mass = "
                        "text_mass (v2.3 tokens and split parts spelled as an inflection of "
                        "this member only) + lemma_mass (v2.3 tokens with this lemma and pos); "
                        "canonical: the spelling with the larger mass (ties: DPD order); merged: false "
                        "if the homonym guard keeps the spelling apart (see the script)."),
        "dpd_version": dpd_version,
        "mass_source": f"data/lemmatized at {MASS_COMMIT} (v2.3)",
        "candidate_pairs": len(pairs),
        "linked_pairs": links,
        "groups_count": len(groups),
        "headwords": sum(len(m["ids"]) for g in groups for m in g["members"]),
        "groups": groups,
    }
    if not v24:
        payload["description"] = payload["description"].replace(
            "(lemmatizer v2.4 rule 'variants')",
            "(lemmatizer v2.5 rule 'respell'; pairs also pass the identity guard: "
            "same construction letters, a shared non-generic gloss word)")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1, ensure_ascii=False)
        f.write("\n")
    minority = sum(m["mass"] for g in groups for m in g["members"]
                   if m["lemma"] != g["canonical"] and m["merged"])
    held = sum(1 for g in groups for m in g["members"] if not m["merged"])
    payload["held_members"] = held
    print(f"{len(groups):,} groups, {payload['headwords']:,} headwords, {links:,} links of "
          f"{len(pairs):,} candidate pairs; {held} members held by the homonym guard; "
          f"{minority:,} v2.3 tokens spelled as merged non-canonical members")


if __name__ == "__main__":
    main()
