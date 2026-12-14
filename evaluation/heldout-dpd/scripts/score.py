#!/usr/bin/env python3
"""Step 4: score a lemmatized corpus against the DPD-example gold set.

    python3 scripts/score.py --corpus ~/pali-canon/data/lemmatized --label v1

Reads gold_items.jsonl; writes scores_<label>.md and cache/results_<label>.jsonl.

Scored items
  whole tokens  class a: gold = gold_mapped; prediction = the token's lemma
                (a token the corpus split into components has no lemma and
                counts as wrong, "over-split")
  components    class b with a matched sandhi part: prediction = that
                component's lemma
PRIMARY (PREREGISTRATION.md): convention-normalized accuracy = the
"convention-relaxed" mapping: pred is correct if it equals gold_mapped (form
headwords resolved) or gold_norm (tense headwords and adverbial indeclinables
mapped to the base lemma their DPD grammar names; "ti 2" -> iti), whole tokens, items in
DN 14 EXCLUDED, reported raw and post-stratified by form frequency. Key
secondary: the same on the DPD-ambiguous subset. Transparency rows: strict
(pred == gold_mapped), accept-either, lenient, components, lemma+POS,
collections, post-stratified by ambiguity; token-frequency weighting in an
appendix. Unaligned items (tokenization changed) are counted; if they exceed
1% of scorable items, scores with unaligned items counted wrong are added.

CIs: percentile bootstrap, 2,000 resamples, resampling DPD headwords
(the one or two examples of a headword move together), seed 20261217.

HELD-OUT RULE (LRE revision, 2026-11-19): this gold set is the blind test for
lemmatizer v2. Run on v1 for development only. Scoring any other corpus needs
--final-heldout-run, to be used exactly once, after the v2 freeze.
"""
import argparse, json, random, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gd_common import ROOT, CACHE, V1_CORPUS, letters, iter_units, load_jsonl

GOLD = ROOT / "gold_items.jsonl"
SEED, B = 20261217, 2000


def load_corpus(corpus, files):
    segs = {}
    for rel in sorted(files):
        data = json.load(open(Path(corpus) / rel))
        for _, segments in iter_units(data):
            for s in segments:
                segs[(rel, s["id"])] = s.get("tokens", [])
    return segs


def word_freq(corpus):
    """Token counts of word forms over the whole corpus (cached per corpus)."""
    tag = str(Path(corpus).resolve()).replace("/", "_")
    cf = CACHE / f"wordfreq{tag}.json"
    if cf.exists():
        return Counter(json.load(open(cf)))
    c = Counter()
    for f in sorted(Path(corpus).glob("*/*.json")):
        for _, segments in iter_units(json.load(open(f))):
            for s in segments:
                for t in s.get("tokens", []):
                    c[letters(t.get("word", ""))] += 1
    json.dump(c, open(cf, "w"), ensure_ascii=False)
    return c


def evaluate(corpus):
    gold = [g for g in load_jsonl(GOLD)
            if g.get("cls") == "a" or (g.get("cls") == "b" and g.get("comp_idx") is not None)]
    segs = load_corpus(corpus, {g["file"] for g in gold})
    out = []
    for g in gold:
        toks = segs.get((g["file"], g["seg_id"]))
        r = {k: g.get(k) for k in ("item_id", "hw_id", "cls", "collection", "src_prefix", "source",
                                    "pos", "gold_raw", "gold_clean", "gold_mapped", "gold_mapped_all",
                                    "ambiguous", "ambiguous_raw", "gold_mapped_pos", "gold_alt", "gold_norm", "form_headword", "cand_mapped",
                                    "corpus_word", "bold", "comp_idx", "file", "seg_id", "tok_idx",
                                    "example", "window_text", "lookup_form", "in_lookup", "how")}
        r["kind"] = "token" if g["cls"] == "a" else "component"
        t = None
        if toks is not None:
            i = g["tok_idx"]
            if i < len(toks) and letters(toks[i].get("word", "")) == letters(g["corpus_word"]):
                t = toks[i]
            else:   # token positions shifted: nearest token with the same word
                same = [j for j, x in enumerate(toks) if letters(x.get("word", "")) == letters(g["corpus_word"])]
                if same:
                    t = toks[min(same, key=lambda j: abs(j - i))]
        if t is None:
            r.update(status="unaligned", pred=None, correct=None, lenient=None, ortho=None, correct_pos=None, relaxed=None, norm=None, norm_only=None)
            out.append(r); continue
        if r["kind"] == "token":
            pred = t.get("lemma")
            r["status"] = "ok" if pred else "over-split"
        else:
            comps, parts = t.get("components") or [], t.get("sandhi") or []
            if comps and len(comps) == len(parts) and g["comp_idx"] < len(comps):
                pred = comps[g["comp_idx"]].get("lemma"); r["status"] = "ok"
            else:
                pred = None; r["status"] = "component-unaligned"
        r["pred"] = pred
        r["pred_pos"] = (t.get("pos") if r["kind"] == "token" else
                         ((t.get("components") or [{}])[g["comp_idx"]].get("pos")
                          if r["status"] == "ok" else None))
        r["corpus_components"] = [c.get("lemma") for c in (t.get("components") or [])] or None
        if r["status"] == "component-unaligned":
            r["correct"] = r["lenient"] = r["ortho"] = r["correct_pos"] = r["relaxed"] = r["norm"] = r["norm_only"] = None
        else:
            r["correct"] = pred == g["gold_mapped"]
            r["lenient"] = pred in set([g["gold_clean"]] + list(g.get("gold_mapped_all") or []))
            r["relaxed"] = pred in {g["gold_mapped"], g.get("gold_alt")}
            # PRIMARY: the convention-relaxed mapping (gold_mapped or gold_norm accepted)
            r["norm"] = pred in {g["gold_mapped"], g["gold_norm"]}
            r["norm_only"] = pred == g["gold_norm"]
            r["correct_pos"] = r["correct"] and r["pred_pos"] == g.get("gold_mapped_pos")
            # orthography-tolerant: ṃ/ṅ/ñ/n/m before consonants, vowel length, gemination
            r["ortho"] = bool(pred) and ortho(pred) == ortho(g["gold_mapped"])
        out.append(r)
    return out


def ortho(w):
    from gd_common import key
    import re as _re
    return _re.sub(r"([^aiueoM])\1", r"\1", key(w).translate(str.maketrans("āīū", "aiu")))


def boot(rows, field="correct", weight=None):
    """Point estimate + 95% CI, clustered on headword (numpy for speed)."""
    import numpy as np
    rows = [r for r in rows if r[field] is not None]
    if not rows:
        return None
    num, den = defaultdict(float), defaultdict(float)
    for r in rows:
        w = weight(r) if weight else 1.0
        num[r["hw_id"]] += w * r[field]; den[r["hw_id"]] += w
    keys = sorted(num)
    N = np.array([num[k] for k in keys]); D = np.array([den[k] for k in keys])
    p = N.sum() / D.sum()
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(keys), size=(B, len(keys)))
    bs = np.sort(N[idx].sum(1) / D[idx].sum(1))
    return len(rows), p, bs[int(0.025 * B)], bs[int(0.975 * B) - 1]


def fmt(x):
    if x is None:
        return "n/a | | "
    n, p, lo, hi = x
    return f"{n:,} | {100*p:.1f} | [{100*lo:.1f}, {100*hi:.1f}]"


def table(title, groups, rows, field="correct"):
    lines = [f"\n### {title}\n", "| group | n | accuracy % | 95% CI |", "|---|---:|---:|---|"]
    for name, sel in groups:
        lines.append(f"| {name} | {fmt(boot([r for r in rows if sel(r)], field))} |")
    return "\n".join(lines)


DN14 = "dn14:"
UNALIGNED = ("unaligned", "component-unaligned")


def report(res, label, corpus, freq):
    # unaligned items: count, and the 1% rule (PREREGISTRATION.md)
    n_unal = sum(r["status"] in UNALIGNED for r in res)
    rule = n_unal > 0.01 * len(res)
    for r in res:
        r["norm_unal_wrong"] = 0 if r["status"] in UNALIGNED else r["norm"]
    in14 = lambda r: (r["seg_id"] or "").startswith(DN14)
    tok_all = [r for r in res if r["kind"] == "token"]
    comp_all = [r for r in res if r["kind"] == "component"]
    tok = [r for r in tok_all if not in14(r)]
    comp = [r for r in comp_all if not in14(r)]
    amb = [r for r in tok if r["ambiguous"]]
    S = json.load(open(CACHE / "corpus_strata.json"))
    def fbin(r):
        f = freq.get(letters(r["corpus_word"]), 0)
        for i, (lo, hi, _) in enumerate(S["bins"]):
            if lo <= f <= hi:
                return i
        return 0
    def pstrat(rows):
        nb = Counter(fbin(r) for r in rows)
        return lambda r: S["bins"][fbin(r)][2] / nb[fbin(r)]
    def row(name, rows, field="norm"):
        return (f"| {name} | {fmt(boot(rows, field))} | "
                f"{fmt(boot(rows, field, weight=pstrat(rows))).split(' | ', 1)[1]} |")
    st = Counter((r["kind"], r["status"]) for r in res)
    L = [f"# DPD-example gold: scores for {label}\n",
         f"Corpus: `{corpus}`  ",
         "Protocol: `PREREGISTRATION.md`. Gold: `gold_items.jsonl` (DPD v0.4.20261026 examples, "
         "version DOI 10.5281/zenodo.23659255). Primary metric: whole-token lemma accuracy, "
         "convention-normalized (homonym numbers stripped; form headwords resolved; tense headwords "
         "and adverbial indeclinables may resolve to the base lemma DPD's grammar names, i.e. either the "
         "DPD headword or that base lemma is accepted; ti 2 -> iti). "
         f"Items in DN 14 (v2 development data) are excluded from all rows except the footnote. "
         f"95% CIs: percentile bootstrap over DPD headwords, {B:,} resamples, seed {SEED}. "
         "Post-stratified = reweighted to the corpus distribution of form frequency "
         "(`cache/corpus_strata.json`).\n",
         "Item status: " + ", ".join(f"{k[0]}/{k[1]} {v:,}" for k, v in sorted(st.items())) + "  ",
         f"Unaligned (tokenization changed): {n_unal:,} of {len(res):,} scorable items "
         f"({100*n_unal/len(res):.2f}%); 1% rule {'TRIGGERED' if rule else 'not triggered'}.\n"]
    H = "| set | n | accuracy % | 95% CI | post-stratified % | 95% CI |\n|---|---:|---:|---|---:|---|"
    L.append("## Headline (DN 14 excluded)\n")
    L.append(H)
    L.append(row("**Primary**: whole tokens, convention-normalized", tok))
    L.append(row("**Key secondary**: DPD-ambiguous whole tokens, convention-normalized", amb))
    if rule:
        L.append(row("primary, unaligned counted wrong", tok, "norm_unal_wrong"))
        L.append(row("key secondary, unaligned counted wrong", amb, "norm_unal_wrong"))
    L.append("\nFootnote (DN 14 included):\n")
    L.append(H)
    L.append(row("whole tokens, convention-normalized, incl. DN 14", tok_all))
    L.append(row("DPD-ambiguous whole tokens, convention-normalized, incl. DN 14",
                 [r for r in tok_all if r["ambiguous"]]))
    L.append(f"\nDN 14 items: {len(tok_all)-len(tok):,} whole tokens, {len(comp_all)-len(comp):,} components.\n")
    L.append("## Also reported (DN 14 excluded)\n")
    L.append(H)
    L.append(row("whole tokens, strict (DPD headwords, form headwords resolved only)", tok, "correct"))
    L.append(row("DPD-ambiguous whole tokens, strict", amb, "correct"))
    L.append(row("whole tokens, normalized gold only (base lemma required where DPD grammar names one)", tok, "norm_only"))
    L.append(row("DPD-ambiguous whole tokens, normalized gold only", amb, "norm_only"))
    L.append(row("whole tokens, lenient (strict, or raw DPD headword)", tok, "lenient"))
    L.append(row("whole tokens, unambiguous forms, convention-normalized",
                 [r for r in tok if r["ambiguous"] is False]))
    L.append(row("whole tokens, lemma and DPD POS both correct (strict gold)", tok, "correct_pos"))
    L.append(row("whole tokens, orthography-tolerant (strict gold)", tok, "ortho"))
    L.append(row("whole tokens, exact form match only, convention-normalized",
                 [r for r in tok if r["how"] == "exact"]))
    L.append(row("components, convention-normalized", comp))
    L.append(row("components, strict", comp, "correct"))
    L.append(row("components, DPD-ambiguous, convention-normalized", [r for r in comp if r["ambiguous"]]))
    sh = S["ambiguous_token_share"]
    na = Counter(bool(r["ambiguous"]) for r in tok)
    L.append(f"\nWhole tokens, convention-normalized, post-stratified to the corpus ambiguity share "
             f"({100*sh:.1f}% of corpus tokens ambiguous): "
             f"{fmt(boot(tok, 'norm', weight=lambda r: (sh if r['ambiguous'] else 1 - sh) / na[bool(r['ambiguous'])])).replace(' | ', ' items; ', 1).replace(' | ', '% ')}\n")
    colls = ["DN", "MN", "SN", "AN", "KN", "Vinaya", "Abhidhamma"]
    for name, rows in (("whole tokens", tok), ("components", comp)):
        L.append(table(f"By collection ({name}, convention-normalized)",
                       [(c, lambda r, c=c: r["collection"] == c) for c in colls], rows, "norm"))
    L.append(table("By collection, DPD-ambiguous whole tokens, convention-normalized",
                   [(c, lambda r, c=c: r["collection"] == c) for c in colls], amb, "norm"))
    pc = Counter(r["pos"] for r in tok)
    L.append(table("By DPD part of speech (whole tokens, convention-normalized; POS with n >= 100, rest pooled)",
                   [(p, lambda r, p=p: r["pos"] == p) for p, n in pc.most_common() if n >= 100] +
                   [("other", lambda r: pc[r["pos"]] < 100)], tok, "norm"))
    L.append(table("Ambiguity and gold type (whole tokens, convention-normalized)", [
        ("DPD-ambiguous (after form resolution)", lambda r: r["ambiguous"] is True),
        ("unambiguous", lambda r: r["ambiguous"] is False),
        ("ambiguous on raw DPD headwords", lambda r: r["ambiguous_raw"] is True),
        ("form not in DPD lookup", lambda r: r["in_lookup"] is False),
        ("gold is a DPD form headword", lambda r: r["form_headword"] is True),
        ("gold changed by convention normalization", lambda r: r["gold_norm"] != r["gold_mapped"])], tok, "norm"))
    L.append("\n## Appendix: token-frequency weighted (unstable; dominated by a few forms)\n")
    L.append("| set | n | accuracy % | 95% CI |\n|---|---:|---:|---|")
    L.append(f"| whole tokens, convention-normalized, weighted by corpus frequency of the form | "
             f"{fmt(boot(tok, 'norm', weight=lambda r: freq.get(letters(r['corpus_word']), 1)))} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--final-heldout-run", action="store_true")
    a = ap.parse_args()
    corpus = Path(a.corpus).expanduser().resolve()
    if corpus != V1_CORPUS.resolve() and not a.final_heldout_run:
        sys.exit("Refusing: this gold set is held out. Only v1 (~/pali-canon/data/lemmatized) "
                 "may be scored during development. Use --final-heldout-run once, after the freeze.")
    if "pali-canon-v2" in str(corpus) and not a.final_heldout_run:
        sys.exit("Refusing to score lemmatizer-v2 output.")
    res = evaluate(corpus)
    freq = word_freq(corpus)
    with open(CACHE / f"results_{a.label}.jsonl", "w") as f:
        for r in res:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    md = report(res, a.label, corpus, freq)
    (ROOT / f"scores_{a.label}.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
