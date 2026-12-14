#!/usr/bin/env python3
"""Step 5: how representative is the DPD-example sample of corpus tokens?

Compares the scorable whole-token gold items with the v1 corpus (token words
only; the corpus lemma/POS fields are v1 predictions and are used only for
the POS comparison, labelled as such). Writes representativeness.md.
"""
import json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import ROOT, CACHE, V1_CORPUS, letters, iter_units, load_jsonl
import importlib.util
spec = importlib.util.spec_from_file_location("g3", Path(__file__).resolve().parent / "03_gold.py")
g3 = importlib.util.module_from_spec(spec); spec.loader.exec_module(g3)
import score

BINS = [(1, 1), (2, 9), (10, 99), (100, 999), (1000, 9999), (10000, 10**9)]


def binname(lo, hi):
    return f"{lo:,}" if lo == hi else (f"{lo:,}+" if hi >= 10**9 else f"{lo:,}-{hi:,}")


def main():
    freq = score.word_freq(V1_CORPUS)
    coll_tok, pos_tok = Counter(), Counter()
    for f in sorted(V1_CORPUS.glob("*/*.json")):
        top = f.parent.name
        coll = {"dn": "DN", "mn": "MN", "sn": "SN", "an": "AN", "kn": "KN",
                "vinaya": "Vinaya", "abhidhamma": "Abhidhamma"}[top]
        for _, segs in iter_units(json.load(open(f))):
            for s in segs:
                for t in s.get("tokens", []):
                    coll_tok[coll] += 1
                    pos_tok[t.get("pos") or "(split)"] += 1
    total = sum(freq.values())
    gold = [g for g in load_jsonl(ROOT / "gold_items.jsonl") if g.get("cls") == "a"]
    gforms = [letters(g["corpus_word"]) for g in gold]
    # ambiguity of every corpus type (mapped definition, as in 03_gold.py)
    look = g3.lookup_rows(list(freq))
    def amb(form):
        ids = look.get(form, [])
        return len(set(l for i in ids if i in g3.hw for l in g3.mapped_lemmas(i))) > 1
    amb_tok = sum(c for w, c in freq.items() if amb(w))
    inlook_tok = sum(c for w, c in freq.items() if look.get(w))
    L = ["# Representativeness of the DPD-example gold sample\n",
         f"Corpus: v1 `{V1_CORPUS}` ({total:,} tokens, {len(freq):,} word types). "
         f"Gold: {len(gold):,} whole-token items ({len(set(gforms)):,} distinct forms, "
         f"{len(set(g['hw_id'] for g in gold)):,} DPD headwords).\n"]
    L.append("## Corpus frequency of the gold forms\n")
    L.append("| corpus frequency of the form | % of gold items | % of corpus tokens | % of corpus types |")
    L.append("|---|---:|---:|---:|")
    for lo, hi in BINS:
        gi = sum(1 for w in gforms if lo <= freq.get(w, 0) <= hi)
        ct = sum(c for c in freq.values() if lo <= c <= hi)
        cy = sum(1 for c in freq.values() if lo <= c <= hi)
        L.append(f"| {binname(lo, hi)} | {100*gi/len(gforms):.1f} | {100*ct/total:.1f} | {100*cy/len(freq):.1f} |")
    gfs = sorted(freq.get(w, 0) for w in gforms)
    toks_sorted = sorted(freq.values())
    # token-weighted median corpus frequency
    acc, med_tok = 0, None
    for c in toks_sorted:
        acc += c
        if acc >= total / 2:
            med_tok = c; break
    L.append(f"\nMedian corpus frequency of a gold item's form: {gfs[len(gfs)//2]:,}. "
             f"Median frequency of the form of a random corpus token: {med_tok:,}.\n")
    gset = set(gforms)
    cov = sum(c for w, c in freq.items() if w in gset)
    L.append(f"Corpus tokens whose word form occurs among the gold items: {100*cov/total:.1f}%.\n")
    # top-frequency forms
    top100 = [w for w, _ in freq.most_common(100)]
    top100_tok = sum(freq[w] for w in top100)
    L.append(f"The 100 most frequent forms make up {100*top100_tok/total:.1f}% of corpus tokens; "
             f"{sum(1 for w in top100 if w in gset)} of them occur in the gold set, as "
             f"{sum(1 for w in gforms if w in set(top100))} gold items "
             f"({100*sum(1 for w in gforms if w in set(top100))/len(gforms):.1f}%).\n")
    L.append("## DPD ambiguity\n")
    ga = sum(1 for g in gold if g.get("ambiguous"))
    L.append(f"| | gold items | corpus tokens |\n|---|---:|---:|")
    L.append(f"| form has >1 candidate lemma in DPD (after form resolution) | {100*ga/len(gold):.1f}% | {100*amb_tok/total:.1f}% |")
    L.append(f"| form found in the DPD lookup | {100*sum(1 for g in gold if g.get('in_lookup'))/len(gold):.1f}% | {100*inlook_tok/total:.1f}% |\n")
    L.append("## Collection\n")
    gc = Counter(g["collection"] for g in gold)
    L.append("| collection | % of gold items | % of corpus tokens |\n|---|---:|---:|")
    for c in ["DN", "MN", "SN", "AN", "KN", "Vinaya", "Abhidhamma"]:
        L.append(f"| {c} | {100*gc[c]/len(gold):.1f} | {100*coll_tok[c]/total:.1f} |")
    L.append("\n## Part of speech\n")
    L.append("Gold: DPD's POS of the gold headword. Corpus: the POS of the v1 lemma "
             "(a prediction, so only indicative).\n")
    gp = Counter(g["pos"] for g in gold)
    L.append("| POS | % of gold items | % of corpus tokens (v1) |\n|---|---:|---:|")
    for p, _ in (gp + pos_tok).most_common(18):
        L.append(f"| {p} | {100*gp[p]/len(gold):.1f} | {100*pos_tok[p]/total:.1f} |")
    strata = {"bins": [[lo, hi, sum(c for c in freq.values() if lo <= c <= hi) / total] for lo, hi in BINS],
              "ambiguous_token_share": amb_tok / total,
              "ambiguous_forms": sorted(w for w in freq if amb(w))}
    json.dump(strata, open(CACHE / "corpus_strata.json", "w"), ensure_ascii=False)
    (ROOT / "representativeness.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
