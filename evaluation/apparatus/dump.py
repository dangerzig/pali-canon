"""Write the context files the judge reads (ctx/), and check rebuilt streams
against word_counts for every text touched."""
import json, sys
from pathlib import Path
import context as C
OUT = Path(__file__).resolve().parent
(OUT / "ctx").mkdir(exist_ok=True)
N = 15
import os
CHECK = os.environ.get("CHECK")
if CHECK: (OUT / "ctx_check").mkdir(exist_ok=True)

def win(toks, lo, hi):
    a = max(0, lo - N); b = min(len(toks), hi + N)
    return " ".join(toks[a:lo]) + " [[" + " ".join(toks[lo:hi]) + "]] " + " ".join(toks[hi:b])

def compact_entry(coll, tid, idx):
    d = C.critical(coll, tid); s = C.streams(coll, tid)
    e = d["apparatus"][idx]
    sus = list(d.get("suspect_witnesses") or {})
    L = [f"#{idx} pts={e['pts']} cat={e['category']} cats={e['categories']} page={e.get('page')} seg={e.get('sc_seg')}" + (f" SUSPECT={sus}" if sus else "")]
    for r in e["readings"]:
        ex = {k: v for k, v in r.items() if k not in ("text", "wits", "dpd", "base")}
        L.append(f"  R{'*' if r.get('base') else ' '} {r['text']!r} {'/'.join(C.SIG[w] for w in r['wits'])} {ex if ex else ''}")
    lo, hi = e["pts"]
    seen = {}
    L.append(f"  Ee: {win(s['pts'][0], lo, hi)}")
    seen[win(s['pts'][1], lo, hi)] = "Ee"
    for w, (a, b) in e["loc"].items():
        kk = win(s[w][1], a, b)
        if kk in seen:
            L.append(f"  {C.SIG[w]}: = {seen[kk]}")
        else:
            seen[kk] = C.SIG[w]
            L.append(f"  {C.SIG[w]}: {win(s[w][0], a, b)}")
    return "\n".join(L)

def map_position(coll, tid, b):
    """Witness token index aligned with base token b, by the apparatus: the
    entry spanning b, else the offset from the last entry ending at or before b."""
    d = C.critical(coll, tid)
    cover, prev = [], None
    for i, e in enumerate(d["apparatus"]):
        lo, hi = e["pts"]
        if lo <= b < hi:
            cover.append(i)
        elif lo == hi == b or lo == hi == b + 1:
            cover.append(i)          # addition adjacent to the word (listed, flagged)
        if hi <= b and (lo < hi or lo <= b):
            prev = i
    return cover, prev

def position_block(coll, tid, b):
    d = C.critical(coll, tid); s = C.streams(coll, tid)
    cover, prev = map_position(coll, tid, b)
    sus = list(d.get("suspect_witnesses") or {})
    L = [f"base_index={b} base_word={s['pts'][0][b]!r} wits={d['witnesses']}" + (f" SUSPECT={sus}" if sus else "")]
    for i in cover:
        L.append("  COVER " + compact_entry(coll, tid, i).replace("\n", "\n  "))
    L.append(f"  Ee: {win(s['pts'][0], b, b+1)}")
    seen = {win(s['pts'][1], b, b+1): "Ee"}
    real_cover = [i for i in cover if d['apparatus'][i]['pts'][0] <= b < d['apparatus'][i]['pts'][1]]
    for w in d["witnesses"]:
        if w == "pts":
            continue
        if real_cover:
            a, c = d["apparatus"][real_cover[0]]["loc"][w]
        else:
            # furthest witness position implied by any entry ending at or before b
            # (several additions can share one base gap; their spans differ)
            ends = [e["pts"][1] for e in d["apparatus"] if e["pts"][1] <= b]
            if ends:
                hi = max(ends)
                a = max(e["loc"][w][1] for e in d["apparatus"] if e["pts"][1] == hi and w in e["loc"]) + (b - hi)
            else:
                a = b
            c = a + 1
        kk = win(s[w][1], a, c)
        flag = "" if real_cover or (a < len(s[w][1]) and s[w][1][a] == s['pts'][1][b]) else "  <<MAPPED WORD NOT IDENTICAL>>"
        if kk in seen and not flag:
            L.append(f"  {C.SIG[w]}: = {seen[kk]}")
        else:
            seen[kk] = C.SIG[w]
            L.append(f"  {C.SIG[w]}: {win(s[w][0], a, c)}{flag}")
    return "\n".join(L)

if __name__ == "__main__":
    A = json.loads((OUT / "sample_apparatus.json").read_text())["sample"]
    P = json.loads((OUT / "sample_positions.json").read_text())["sample"]
    texts = sorted({(r["collection"], r["text_id"]) for r in A + P})
    bad = {}
    for coll, tid in texts:
        cc = C.check_counts(coll, tid)
        if any(a != b for a, b in cc.values()):
            bad[f"{coll}/{tid}"] = cc
    (OUT / "stream_check.json").write_text(json.dumps({"texts": len(texts), "mismatches": bad}, indent=1))
    print("texts", len(texts), "mismatches", bad)
    by = {}
    for r in A:
        by.setdefault(r["stratum"], []).append(f"### {r['id']} {r['collection']}/{r['text_id']}\n" + compact_entry(r["collection"], r["text_id"], r["entry_index"]))
    for st, blocks in by.items():
        (OUT / "ctx" / f"apparatus_{st}.txt").write_text("\n\n".join(blocks) + "\n")
    by = {}
    for r in P:
        by.setdefault(r["stratum"], []).append(f"### {r['id']} {r['collection']}/{r['text_id']}\n" + position_block(r["collection"], r["text_id"], r["base_index"]))
    for st, blocks in by.items():
        (OUT / "ctx" / f"positions_{st}.txt" if not CHECK else OUT / "ctx_check" / f"positions_{st}.txt").write_text("\n\n".join(blocks) + "\n")
