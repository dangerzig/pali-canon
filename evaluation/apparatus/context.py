"""Rebuild every witness's token stream with the repo's own loaders, cleaning,
and tokenizer (read-only use of ~/pali-canon-integration), and print context.

Streams are cached (pickle) in cache/ (gitignored)."""
import json, pickle, sys, os
from pathlib import Path
REPO = Path.home() / "pali-canon-integration"
sys.path.insert(0, str(REPO / "src"))
os.chdir(REPO)
import collate_nikaya as cn  # noqa
import collation_core as core  # noqa
CACHE = Path(__file__).resolve().parent / "cache"
CACHE.mkdir(exist_ok=True)
SIG = {"pts": "Ee", "sc": "M", "vri": "Be", "bjt": "Ce", "thai": "Se"}

_crit = {}
def critical(coll, tid):
    k = (coll, tid)
    if k not in _crit:
        _crit[k] = json.loads((REPO / f"data/critical/{coll}/{tid}_critical.json").read_text())
    return _crit[k]

def _load_data(coll, tid):
    if coll in cn.UNIT_COLLECTIONS:
        col = json.loads((REPO / f"data/collation/{coll}/{tid}_collation.json").read_text())
        unit = col.get("unit") or tid.replace("_", ".")
        data = cn.load_unit(coll, unit)
        prefix, first_page = cn._unit_page_start(coll, unit)
        if first_page is not None:
            data["gretil"] = dict(data["gretil"], text=cn._sentinel(first_page) + data["gretil"]["text"])
        return data
    for t in {"kn": cn.KN_TEXTS, "vinaya": cn.VINAYA_TEXTS, "abhidhamma": cn.ABHIDHAMMA_TEXTS}[coll]:
        if t[0] == tid:
            if coll == "kn":
                return cn.load_text_data_kn(*t)
            if coll == "vinaya":
                return cn._reorder_sc(cn.load_text_data_vinaya(*t))
            return cn._reorder_sc(cn.load_text_data_abhidhamma(*t))
    raise KeyError(tid)

_mem = {}
def streams(coll, tid):
    """{witness: (surface list, keys list)}"""
    k = (coll, tid)
    if k in _mem:
        return _mem[k]
    f = CACHE / f"{coll}__{tid}.pkl"
    if f.exists():
        s = pickle.loads(f.read_bytes())
    else:
        data = cn._marked(_load_data(coll, tid))
        s = {}
        for lk, v in data.items():
            if lk in cn.LOADER_TO_WITNESS:
                t = core.tokenize_witness(v.get("text", ""), cn.LOADER_TO_WITNESS[lk])
                s[cn.LOADER_TO_WITNESS[lk]] = (list(t.surface), list(t.keys))
        f.write_bytes(pickle.dumps(s))
    _mem[k] = s
    return s

def check_counts(coll, tid):
    d = critical(coll, tid); s = streams(coll, tid)
    return {w: (len(s[w][0]) if w in s else None, n) for w, n in d["word_counts"].items()}

def fmt(toks, lo, hi, n=15):
    a = max(0, lo - n); b = min(len(toks), hi + n)
    return " ".join(toks[a:lo]) + " [[" + " ".join(toks[lo:hi]) + "]] " + " ".join(toks[hi:b])

def show_entry(coll, tid, idx, n=15):
    d = critical(coll, tid); s = streams(coll, tid)
    e = d["apparatus"][idx]
    out = [f"== {coll}/{tid} #{idx} n={e.get('n')} pts={e['pts']} cat={e['category']} cats={e['categories']} heading={e.get('heading')} page={e.get('page')} seg={e.get('sc_seg')} suspect={list(d.get('suspect_witnesses',{}))}"]
    for r in e["readings"]:
        extra = {k: v for k, v in r.items() if k not in ("text", "wits", "dpd")}
        out.append(f"   R: {r['text']!r} {[SIG[w] for w in r['wits']]} {extra}")
    lo, hi = e["pts"]
    out.append(f"  Ee: {fmt(s['pts'][0], lo, hi, n)}")
    for w, (a, b) in e["loc"].items():
        out.append(f"  {SIG[w]}: {fmt(s[w][0], a, b, n)}")
    return "\n".join(out)

if __name__ == "__main__":
    coll, tid = sys.argv[1], sys.argv[2]
    print(check_counts(coll, tid))
    for i in sys.argv[3:]:
        print(show_entry(coll, tid, int(i)))
