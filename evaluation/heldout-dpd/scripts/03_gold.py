#!/usr/bin/env python3
"""Step 3: map each DPD gold lemma into the corpus convention; attach DPD
lookup ambiguity. Writes gold_items.jsonl (all items, every class).

gold_raw     DPD lemma_1 as given (e.g. "anubyañjanaso 1")
gold_clean   homonym number stripped ("anubyañjanaso")
gold_mapped  corpus convention: a form headword (stem starting "!", grammar
             "<x> of <y>") resolves to the lemma it is a form of (bhikkhave ->
             bhikkhu); a short list of lemma merges agreed for the corpus is
             applied (CONVENTION_MERGES). Otherwise = gold_clean.

The resolution follows the published description of lemmatizer v2's Rule 1
(target named by the first "of X", or "of na X" -> a-/an-X, else "from X",
else stem + pattern; prefer non-form headwords, same POS, verbal -> pr). It is
a re-implementation; no lemmatizer code is imported.

gold_norm    PRIMARY gold (PREREGISTRATION.md): gold_alt where defined, else
             gold_mapped.
gold_alt     convention normalization: "ti 2" -> iti, and tense headwords (DPD lists many aorists
             etc. as headwords, "aor of karoti") and adverbial indeclinables
             ("ind, adv, abl sg of ya") resolved to their base lemma.

Ambiguity: the DPD lookup row for the form (the corpus token word for whole
tokens, the bolded DPD spelling for components) lists headwords; the form is
ambiguous if those give more than one distinct candidate lemma (homonym
numbers collapsed). Computed both on clean lemmas (raw) and after form
resolution (mapped); `ambiguous` = mapped.
"""
import json, re, sqlite3, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import (CACHE, ROOT, DPD_DB, clean_lemma, letters, load_jsonl,
                       collection_of)

MATCHED = CACHE / "matched.jsonl"
HW = CACHE / "dpd_headwords_min.jsonl"
LOOKUP_CACHE = CACHE / "lookup_cache.json"
OUT = ROOT / "gold_items.jsonl"

# Corpus-wide lemma merges (convention, decided by Dan Zigmond, 2026-11-19).
CONVENTION_MERGES = {"chandas": "chanda"}

VERBAL_POS = {"pr", "aor", "fut", "perf", "imperf", "imp", "opt", "cond"}
FORM_OF = re.compile(r"\bof\s+([^\s,;()]+)")
FORM_FROM = re.compile(r"\bfrom\s+([^\s,;()]+)")
DIG = re.compile(r"\d+$")

hw = {}
by_lemma = defaultdict(list)
for r in load_jsonl(HW):
    hw[r["id"]] = r
    by_lemma[clean_lemma(r["lemma_1"])].append(r["id"])


def is_form(r):
    return (r.get("stem") or "").startswith("!")


def targets(r):
    g = r.get("grammar") or ""
    out = []
    m = FORM_OF.search(g)
    if m:
        t = m.group(1)
        if t == "na":
            n = re.search(r"\bof\s+na\s+([^\s,;()]+)", g)
            if n:
                b = n.group(1)
                out += (["an" + b] if b[0] in "aāiīuūeo" else ["a" + b, "a" + b[0] + b])
        else:
            out.append(t)
    else:
        m = FORM_FROM.search(g)
        if m:
            out.append(m.group(1))
    stem, words = r.get("stem") or "", (r.get("pattern") or "").split()
    if stem.startswith("!") and words:
        end = DIG.sub("", words[0])
        sp = end if stem == "!*" else stem[1:] + end
        if sp and sp not in out:
            out.append(sp)
    return out


_res = {}


def resolve(hid, depth=0):
    """Headword ids a form headword is a form of ([] if not resolvable)."""
    if hid in _res:
        return _res[hid]
    r = hw.get(hid); result = []
    for t in (targets(r) if r else []):
        if result:
            break
        cands = [hw[i] for i in by_lemma.get(t, []) if i != hid]
        lem = [c for c in cands if not is_form(c)]
        if lem:
            same = [c for c in lem if c["pos"] == r["pos"]]
            verbal = [c for c in lem if r["pos"] in VERBAL_POS and c["pos"] in VERBAL_POS]
            verbal = [c for c in verbal if c["pos"] == "pr"] or verbal
            result = [c["id"] for c in (same or verbal or lem)]
        elif depth < 3:
            for c in cands:
                for x in resolve(c["id"], depth + 1):
                    if x not in result:
                        result.append(x)
    _res[hid] = result
    return result


TENSE_POS = {"aor", "fut", "opt", "imperf", "cond", "perf", "imp"}


def alt_lemma(hid):
    """Convention sensitivity only (not the gold): a tense headword ("aor of
    karoti") or an adverbial indeclinable ("ind, adv, abl sg of ya") resolved
    through its grammar to the base lemma. None if not applicable."""
    r = hw[hid]
    if r["lemma_1"] == "ti 2":          # "ind, in comps, abbrev of iti" (PREREGISTRATION.md)
        return "iti"
    if is_form(r) or not (r["pos"] in TENSE_POS or r["pos"] == "ind"):
        return None
    m = FORM_OF.search(r.get("grammar") or "")
    if not m or m.group(1) == "na":
        return None
    cands = [hw[i] for i in by_lemma.get(m.group(1), []) if i != hid and not is_form(hw[i])]
    if not cands:
        return None
    if r["pos"] in TENSE_POS:
        cands = [c for c in cands if c["pos"] == "pr"] or cands
    return CONVENTION_MERGES.get(clean_lemma(cands[0]["lemma_1"]), clean_lemma(cands[0]["lemma_1"]))


def mapped_lemmas(hid):
    """Corpus-convention lemma(s) for one headword id (first = preferred)."""
    r = hw[hid]
    ids = resolve(hid) if is_form(r) else []
    lems = [clean_lemma(hw[i]["lemma_1"]) for i in ids] or [clean_lemma(r["lemma_1"])]
    lems = [CONVENTION_MERGES.get(l, l) for l in lems]
    return list(dict.fromkeys(lems))


def lookup_rows(forms):
    cache = json.load(open(LOOKUP_CACHE)) if LOOKUP_CACHE.exists() else {}
    need = [f for f in set(forms) if f and f not in cache]
    if need:
        con = sqlite3.connect(f"file:{DPD_DB}?mode=ro", uri=True)
        for i in range(0, len(need), 500):
            chunk = need[i:i + 500]
            q = ",".join("?" * len(chunk))
            got = {k: json.loads(h) if h else [] for k, h in con.execute(
                f"select lookup_key, headwords from lookup where lookup_key in ({q})", chunk)}
            for f in chunk:
                cache[f] = got.get(f, [])
        tmp = LOOKUP_CACHE.with_suffix(".tmp")
        json.dump(cache, open(tmp, "w"), ensure_ascii=False); tmp.rename(LOOKUP_CACHE)
    return cache


def main():
    items = load_jsonl(MATCHED)
    def form_of(it):
        if it.get("cls") == "a":
            return letters(it["corpus_word"]) if it.get("corpus_word") else letters(it.get("bold", ""))
        return letters(it.get("bold", ""))
    look = lookup_rows([form_of(it) for it in items if it.get("cls") in ("a", "b")])
    n_form = 0
    with open(OUT.with_suffix(".tmp"), "w") as f:
        for it in sorted(items, key=lambda d: (d["hw_id"], d["slot"])):
            r = hw[it["hw_id"]]
            it["gold_raw"] = it["lemma_1"]
            it["gold_clean"] = clean_lemma(it["lemma_1"])
            ml = mapped_lemmas(it["hw_id"])
            it["gold_mapped"] = ml[0]
            it["gold_mapped_all"] = ml
            it["form_headword"] = is_form(r)
            rid = (resolve(it["hw_id"]) if is_form(r) else []) or [it["hw_id"]]
            it["gold_mapped_pos"] = hw[rid[0]]["pos"]
            it["gold_alt"] = alt_lemma(it["hw_id"])
            # PREREGISTRATION.md primary gold: convention-normalized
            it["gold_norm"] = it["gold_alt"] or it["gold_mapped"]
            n_form += is_form(r)
            it["collection"] = collection_of(it.get("src_prefix", ""))
            if it.get("cls") in ("a", "b"):
                form = form_of(it)
                ids = look.get(form, [])
                raw = list(dict.fromkeys(clean_lemma(hw[i]["lemma_1"]) for i in ids if i in hw))
                mp = list(dict.fromkeys(l for i in ids if i in hw for l in mapped_lemmas(i)))
                it.update(lookup_form=form, dpd_headword_ids=ids, cand_raw=raw, cand_mapped=mp,
                          ambiguous_raw=len(raw) > 1, ambiguous=len(mp) > 1,
                          gold_in_lookup=it["hw_id"] in ids, in_lookup=bool(ids))
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    OUT.with_suffix(".tmp").rename(OUT)
    print(f"wrote {len(items)} items; {n_form} on form headwords")


if __name__ == "__main__":
    main()
