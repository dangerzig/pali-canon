#!/usr/bin/env python3
"""Step 2: locate every DPD example in the lemmatized corpus (v1 = development).

Input : cache/dpd_examples_raw.jsonl (01_extract.py)
Output: cache/matched.jsonl, one line per example slot, appended as it goes;
        on restart, items already written are skipped (checkpointing).

Classes
  a  whole-token match (the bolded form is a corpus token)
  b  the bolded span is part of a corpus token (compound / sandhi component);
     comp_idx is set when it matches one of the token's sandhi parts
  c  not found (reason in `reason`)
  x  out of scope (no bold, non-canonical source, multi-word lemma); reason given

The match records file, segment id, token index and the token word, so any
corpus with the same tokens can be scored (score.py checks the word).
"""
import json, math, pickle, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import SOURCE_GROUPS
from gd_common import (CACHE, V1_CORPUS, key, letters, classify_source, cited_unit,
                       corpus_files, iter_units, load_jsonl, clean_lemma, VOWELS)

RAW = CACHE / "dpd_examples_raw.jsonl"
OUT = CACHE / "matched.jsonl"
IDX = CACHE / "v1_index"
CORPUS = V1_CORPUS          # the matcher is developed on v1 only
WIN = 2                     # segments either side of a centre segment
FREQ_CAP = 3000             # words more frequent than this don't seed candidates


# ---------------------------------------------------------------- corpus index
def file_index(path):
    rel = path.relative_to(CORPUS)
    pk = IDX / (str(rel).replace("/", "__") + ".pkl")
    if pk.exists():
        return pickle.load(open(pk, "rb"))
    data = json.load(open(path))
    segs = []
    for unit_id, segments in iter_units(data):
        for s in segments:
            toks = []
            for t in s.get("tokens", []):
                toks.append((t.get("word", ""), key(t.get("word", "")),
                             tuple(key(p) for p in t.get("sandhi", []) or [])))
            segs.append({"unit": unit_id, "id": s["id"], "pali": s.get("pali", ""), "toks": toks})
    out = {"file": str(rel), "segs": segs}
    IDX.mkdir(parents=True, exist_ok=True)
    tmp = pk.with_suffix(".tmp"); pickle.dump(out, open(tmp, "wb")); tmp.rename(pk)
    return out


class Group:
    def __init__(self, patterns):
        self.segs = []          # flat: dict + 'file' + 'fidx'
        for f in corpus_files(CORPUS, patterns):
            fi = file_index(f)
            base = len(self.segs)
            for i, s in enumerate(fi["segs"]):
                s = dict(s); s["file"] = fi["file"]; s["pos"] = base + i
                self.segs.append(s)
        self.inv = defaultdict(list)
        self.freq = Counter()
        for i, s in enumerate(self.segs):
            ks = set(k for _, k, _ in s["toks"])
            s["kset"] = ks
            for k in ks:
                self.inv[k].append(i)
            for _, k, _ in s["toks"]:
                self.freq[k] += 1

    def window(self, i):
        f = self.segs[i]["file"]
        lo, hi = max(0, i - WIN), min(len(self.segs), i + WIN + 1)
        return [j for j in range(lo, hi) if self.segs[j]["file"] == f]


GROUP_CACHE = {}


def get_group(patterns):
    k = tuple(patterns)
    if k not in GROUP_CACHE:
        GROUP_CACHE.clear()          # keep memory bounded: one group at a time
        GROUP_CACHE[k] = Group(patterns)
    return GROUP_CACHE[k]


# ---------------------------------------------------------------- example parse
BOLD = re.compile(r"<b>(.*?)</b>", re.S)
WORDCH = re.compile(r"[\w'’\-]", re.U)


def parse_example(ex):
    """-> dict(bolds, bold, joined, joined_noti, left, right, words)."""
    ex = ex.replace("\r", "")
    spans = [m for m in BOLD.finditer(ex)]
    bolds = [m.group(1) for m in spans]
    if not spans:
        return None
    m = spans[0]
    # expand the first bold span to the whole orthographic word around it
    plain_before = BOLD.sub(lambda mm: mm.group(1), ex[:m.start()])
    plain_after = BOLD.sub(lambda mm: mm.group(1), ex[m.end():])
    lb = re.search(r"[\w'’\-]*$", plain_before).group(0)
    ra = re.match(r"[\w'’\-]*", plain_after).group(0)
    joined_raw = lb + m.group(1) + ra
    bold_raw = m.group(1)
    def strip_ti(w):
        # quotative 'ti / 'nti written as a clitic; SC/corpus tokenizes it apart
        return re.sub(r"['’](ti|tī)$", "", w)
    joined_noti = strip_ti(joined_raw)
    bold_noti = strip_ti(bold_raw)
    plain = BOLD.sub(lambda mm: mm.group(1), ex)
    words = []
    for w in re.findall(r"[\w'’\-]+", plain):
        if re.search(r"['’]ti$", w):
            words.append(strip_ti(w)); words.append("ti")
        else:
            words.append(w)
    left = re.findall(r"[\w'’\-]+", plain_before[: len(plain_before) - len(lb)])
    right = re.findall(r"[\w'’\-]+", plain_after[len(ra):])
    return {"bolds": bolds, "bold_raw": bold_raw, "bold": bold_noti, "joined_raw": joined_raw,
            "joined": joined_noti, "words": words,
            "left": strip_ti(left[-1]) if left else "", "right": strip_ti(right[0]) if right else "",
            "bold_is_partial": key(bold_noti) != key(joined_noti),
            "multi_bold_distinct": len(set(key(b) for b in bolds)) > 1}


LOOSE_LEN = str.maketrans("āīū", "aiu")
DOUBLE = re.compile(r"([kgcjṭḍtdpbmnṇñyrlvsḷ])\1")


def loose(w):
    """Spelling-variant key: vowel length ignored, doubled consonants single."""
    return DOUBLE.sub(r"\1", w.translate(LOOSE_LEN))


def edit1(a, b):
    """True if a and b are the same word up to vowel length and consonant
    gemination (ajjhūpagato ~ ajjhupagato, appaṭikkūle ~ appaṭikūle).
    Deliberately NOT a generic edit distance: adhantaṃ must not match dhantaṃ."""
    if a == b:
        return True
    return min(len(a), len(b)) >= 4 and loose(a) == loose(b)


# ---------------------------------------------------------------- matching
def locate(item, p, grp, cited):
    E = [key(w) for w in p["words"]]
    E = [k for k in E if k]
    Eset = set(E)
    bk, jk = key(p["bold"]), key(p["joined"])
    # seed: segments containing the bold/joined form, plus the rarest example words
    seeds = defaultdict(float)
    present = [k for k in Eset if grp.freq.get(k, 0) > 0]
    present.sort(key=lambda k: grp.freq[k])
    for k in present:
        if grp.freq[k] > FREQ_CAP and len(seeds) > 0:
            break
        for i in grp.inv[k]:
            seeds[i] += 1.0
    for k in (bk, jk):
        for i in grp.inv.get(k, []):
            seeds[i] += 0.5
    if not seeds:
        return None
    # window score for the best seeded centres
    acc = defaultdict(float)
    for i, v in seeds.items():
        for j in grp.window(i):
            acc[j] += v
    top = sorted(acc.items(), key=lambda kv: -kv[1])[:40]
    scored = []
    for c, _ in top:
        win = grp.window(c)
        ks = set().union(*(grp.segs[j]["kset"] for j in win))
        ov = len(Eset & ks) / max(1, len(Eset))
        unit = grp.segs[c]["unit"] or grp.segs[c]["id"].split(":")[0]
        bonus = 0.02 if cited and (unit == cited or unit.split("-")[0] == cited) else 0.0
        scored.append((ov + bonus, ov, c, win))
    scored.sort(key=lambda t: (-t[0], t[2]))
    return scored


def find_token(p, grp, win):
    """Find the bolded form among the tokens of a window -> (cls, j, ti, comp, how)."""
    bk, jk = key(p["bold"]), key(p["joined"])
    lk, rk = key(p["left"]), key(p["right"])
    cands = []
    for j in win:
        toks = grp.segs[j]["toks"]
        for ti, (w, k, parts) in enumerate(toks):
            prevk = toks[ti - 1][1] if ti > 0 else (grp.segs[j - 1]["toks"][-1][1] if j - 1 in win and grp.segs[j - 1]["toks"] else "")
            nextk = toks[ti + 1][1] if ti + 1 < len(toks) else ""
            ctx = int(bool(lk) and prevk == lk) + int(bool(rk) and nextk == rk)
            how = None
            if k == bk:
                how = ("a", None, "exact")
            elif k == jk and p["bold_is_partial"]:
                how = ("b", None, "joined")
            elif edit1(k, bk):
                how = ("a", None, "fuzzy")
            elif p["bold_is_partial"] and edit1(k, jk):
                how = ("b", None, "joined-fuzzy")
            elif len(bk) >= 3 and bk in k and len(k) > len(bk):
                how = ("b", None, "substring")
            if how is None:
                continue
            cls, comp, h = how
            if cls == "b" and parts:
                for pi, pk in enumerate(parts):
                    if pk == bk or edit1(pk, bk):
                        comp = pi; break
            rank = {"exact": 0, "joined": 1, "fuzzy": 2, "joined-fuzzy": 3, "substring": 4}[h]
            cands.append((rank, -ctx, j, ti, cls, comp, h, w))
    if not cands:
        return None
    cands.sort()
    r = cands[0]
    return {"cls": r[4], "seg_pos": r[2], "tok_idx": r[3], "comp_idx": r[5], "how": r[6],
            "word": r[7], "ctx_hits": -r[1]}


def multi_token(p, grp, win):
    """Bold spans more than one corpus token (corpus splits a CST compound)."""
    bk = key(p["bold"])
    for j in win:
        ks = [k for _, k, _ in grp.segs[j]["toks"]]
        for a in range(len(ks)):
            s = ks[a]
            for b in range(a + 1, min(a + 4, len(ks))):
                s += ks[b]
                if s == bk:
                    return j, a, b
    return None


def process(item):
    rec = {k: item[k] for k in ("item_id", "hw_id", "slot", "lemma_1", "pos", "grammar", "stem",
                                "source", "sutta", "example")}
    pref, status, info = classify_source(item["source"])
    rec["src_prefix"] = pref
    if status != "canon":
        rec.update(cls="x", reason=f"{status}: {info}")
        return rec, None
    p = parse_example(item["example"])
    if p is None:
        rec.update(cls="x", reason="no bolded form")
        return rec, None
    rec.update(bold=p["bold"], bold_raw=p["bold_raw"], joined=p["joined"],
               bold_is_partial=p["bold_is_partial"], multi_bold_distinct=p["multi_bold_distinct"],
               n_bold=len(p["bolds"]))
    if " " in clean_lemma(item["lemma_1"]) or item["pos"] in ("idiom", "sandhi"):
        rec.update(cls="x", reason=f"multi-word or {item['pos']} headword")
        return rec, None
    return rec, p


MIN_OV = 0.6


def match_one(rec, p, patterns):
    grp = get_group(patterns)
    scored = locate(rec, p, grp, cited_unit(rec["source"]))
    if not scored:
        rec.update(cls="c", reason="no candidate segment"); return rec
    nwords = len(set(key(w) for w in p["words"] if key(w)))
    thr = MIN_OV if nwords >= 3 else 0.99
    hits, spans = [], []
    rank = {"exact": 0, "joined": 1, "fuzzy": 2, "joined-fuzzy": 3, "substring": 4}
    for order, (tot, ov, c, win) in enumerate(scored[:8]):
        if ov < thr:
            break
        hit = find_token(p, grp, win)
        if hit:
            hits.append((rank[hit["how"]], -round(ov, 2), order, hit, ov, win))
        else:
            mt = multi_token(p, grp, win)
            if mt:
                spans.append((ov, mt))
    if hits:
        hits.sort(key=lambda h: h[:3])
        _, _, _, hit, ov, win = hits[0]
        s = grp.segs[hit["seg_pos"]]
        rec.update(cls=hit["cls"], how=hit["how"], comp_idx=hit["comp_idx"],
                   file=s["file"], seg_id=s["id"], tok_idx=hit["tok_idx"],
                   corpus_word=hit["word"], overlap=round(ov, 3), ctx_hits=hit["ctx_hits"],
                   window_ids=[grp.segs[j]["id"] for j in win],
                   window_text=" | ".join(grp.segs[j]["pali"] for j in win),
                   cited_unit_hit=bool(cited_unit(rec["source"]) and
                                       (s["unit"] or "").split("-")[0] == cited_unit(rec["source"])),
                   sandhi_parts=list(s["toks"][hit["tok_idx"]][2]) or None)
        if hit["cls"] == "b" and hit["comp_idx"] is None:
            rec["reason"] = "partial; no matching sandhi component"
        return rec
    if spans:
        ov, (j, a, b) = spans[0]
        rec.update(cls="c", reason="bold spans several corpus tokens", file=grp.segs[j]["file"],
                   seg_id=grp.segs[j]["id"], overlap=round(ov, 3),
                   corpus_word=" ".join(grp.segs[j]["toks"][t][0] for t in range(a, b + 1)))
        return rec
    best = scored[0]
    rec.update(cls="c", overlap=round(best[1], 3),
               reason=("sentence found, form not found" if best[1] >= (MIN_OV if nwords >= 3 else 0.99)
                       else "sentence not found"),
               near_seg=grp.segs[best[2]]["id"])
    return rec


def main():
    items = load_jsonl(RAW)
    done = set()
    if OUT.exists():
        for l in open(OUT):
            try:
                done.add(json.loads(l)["item_id"])
            except Exception:
                pass          # a torn last line from an interrupted run
        # rewrite without a torn tail
        good = [l for l in open(OUT) if l.strip().endswith("}")]
        open(OUT, "w").writelines(good)
    print(f"{len(items)} items, {len(done)} already done", flush=True)
    todo = defaultdict(list)
    with open(OUT, "a") as out:
        for it in items:
            if it["item_id"] in done:
                continue
            rec, p = process(it)
            if p is None:
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                continue
            from gd_common import SOURCE_GROUPS
            todo[tuple(SOURCE_GROUPS[rec["src_prefix"]])].append((rec, p))
        out.flush()
        for patterns, lst in sorted(todo.items(), key=lambda kv: kv[0]):
            t0 = time.time()
            get_group(list(patterns))
            print(f"group {patterns}: {len(lst)} items (index {time.time()-t0:.0f}s)", flush=True)
            for n, (rec, p) in enumerate(lst):
                out.write(json.dumps(match_one(rec, p, list(patterns)), ensure_ascii=False) + "\n")
                if n % 500 == 0:
                    out.flush()
            out.flush()
            print(f"  done in {time.time()-t0:.0f}s", flush=True)
    print("finished")


if __name__ == "__main__":
    main()
