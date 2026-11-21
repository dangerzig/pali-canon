#!/usr/bin/env python3
"""Changes for lemmatizer v2.5, token by token, attributed by ablation.

Reads the token dumps of scripts/v25_runs.py (work/lemmatizer_v2/v25/runs/)
and the v2.3 dump (work/lemmatizer_v2/r12/v23.tsv, from the d95d9e81d
corpus). A token's analysis is its lemma, pos, sandhi split, and component
lemmas/pos.

v2.4 -> v2.5: a changed token is attributed to each v2.5 rule whose
switching off ("off_<rule>" run) gives back its v2.4 analysis; for the
variant redesign, switching off means the v2.4 design (merged readings and
priors) with the other v2.5 rules on. A token no single switch restores is
"interaction".

v2.3 -> v2.5: likewise with each rule family switched off ("fam_<family>":
the v2.4 rule and its v2.5 refinement; verbforms and nana with their own
re-estimated priors).

The variant respelling is checked to be pure: every token where v2.5 differs
from v2.5 without variant groups ("fam_variants") must differ only by lemma
spellings that the respelling map takes one to the other (same pos, same
split, same number of parts).

Writes docs/lemmatizer_v25_all_changes.tsv (v2.4 -> v2.5) and
work/lemmatizer_v2/v25/changes_v23_v25.tsv, and a JSON summary
work/lemmatizer_v2/v25/changes_summary.json for the report. With
NAME:N:SEED[:base] arguments it writes a random sample of N changed tokens
attributed to NAME (base v24, default, or v23) to
docs/lemmatizer_v25_precision_NAME_BASE_seedSEED.tsv, with a 'judgement' column.

Usage: PYTHONPATH=src python3 scripts/v25_changes.py [NAME:N:SEED[:v23] ...]
"""
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lemmatize_canon import Lemmatizer, spelling_fold  # noqa: E402

V25 = ROOT / "work" / "lemmatizer_v2" / "v25"
RUNS = V25 / "runs"
V23 = ROOT / "work" / "lemmatizer_v2" / "r12" / "v23.tsv"
V25_RULE_RUNS = ["respell", "variant_identity", "names_agree", "agent_subject",
                 "imperative_noun", "assu_context"]
FAMILIES = ["variants", "names", "agent", "verbforms", "assu", "nana"]


def parse(line):
    """(key, word, analysis, display) of a dump line."""
    r = line.rstrip("\n").split("\t")
    sig = (r[4], r[5], r[6], r[7])
    disp = (f"{r[6]} [{r[7].replace('+', ', ')}]" if r[6] else f"{r[4]}/{r[5]}")
    return (r[0], r[1], int(r[2])), r[3], sig, disp


def v23_in_run_order():
    """The v2.3 dump re-ordered file by file into the order of the runs
    (kept as work/lemmatizer_v2/v25/v23_run_order.tsv)."""
    out = V25 / "v23_run_order.tsv"
    if out.exists():
        return out
    by_file, order = defaultdict(list), []
    with open(V23, encoding="utf-8") as f:
        for line in f:
            by_file[line.split("\t", 1)[0]].append(line)
    with open(RUNS / "v25.tsv", encoding="utf-8") as f:
        for line in f:
            name = line.split("\t", 1)[0]
            if not order or order[-1] != name:
                order.append(name)
    tmp = out.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as o:
        for name in order:
            o.writelines(by_file[name])
    tmp.rename(out)
    return out


def stream(paths):
    """Lines of several dumps in lockstep, parsed; keys must agree."""
    files = [open(p, encoding="utf-8") for p in paths]
    try:
        for lines in zip(*files):
            rows = [parse(x) for x in lines]
            assert all(r[0] == rows[0][0] for r in rows), rows[0][0]
            yield rows
    finally:
        for f in files:
            f.close()


def contexts(keys):
    """Context strings (6 words either side) of the given keys, from v2.5."""
    want = defaultdict(set)
    for k in keys:
        want[(k[0], k[1])].add(k[2])
    seg_words, cur, words, out = {}, None, [], {}

    def flush():
        if cur in want:
            for i in want[cur]:
                out[(cur[0], cur[1], i)] = (" ".join(words[max(0, i - 6):i]) + " [" + words[i]
                                            + "] " + " ".join(words[i + 1:i + 7]))
    with open(RUNS / "v25.tsv", encoding="utf-8") as f:
        for line in f:
            r = line.split("\t", 4)
            seg = (r[0], r[1])
            if seg != cur:
                flush()
                cur, words = seg, []
            words.append(r[3])
    flush()
    return out


def folded(sig):
    """An analysis with every lemma spelling-folded: two analyses that are
    equal folded differ only in how a lemma is spelled."""
    lemma, pos, sandhi, comps = sig
    parts = []
    for c in comps.split("+") if comps else []:
        l, _, p = c.rpartition("/")
        parts.append((spelling_fold(l), p))
    return spelling_fold(lemma), pos, sandhi, tuple(parts)


def is_respelling(a, b, rmap):
    """b is a with some lemmas respelled by the map (same pos and split)."""
    (la, pa, sa, ca), (lb, pb, sb, cb) = a, b
    if pa != pb or sa != sb:
        return False
    if la != lb and rmap.get((la, pa)) != lb:
        return False
    xa, xb = (ca.split("+") if ca else []), (cb.split("+") if cb else [])
    if len(xa) != len(xb):
        return False
    for x, y in zip(xa, xb):
        if x != y:
            (lx, _, px), (ly, _, py) = x.rpartition("/"), y.rpartition("/")
            if px != py or rmap.get((lx, px)) != ly:
                return False
    return True


def main():
    with Lemmatizer() as lem:
        rmap = dict(lem.respell_map)
    names = (["v25", "v24", "v23"] + [f"off_{r}" for r in V25_RULE_RUNS]
             + [f"fam_{r}" for r in FAMILIES])
    paths = [RUNS / "v25.tsv", RUNS / "v24.tsv", v23_in_run_order()] + \
        [RUNS / f"{n}.tsv" for n in names[3:]]
    n_off = len(V25_RULE_RUNS)
    rows = {"v24": [], "v23": []}
    pure_count, impure = 0, []
    for rs in stream(paths):
        key, word = rs[0][0], rs[0][1]
        a25, a24, a23 = rs[0][2], rs[1][2], rs[2][2]
        offs = {r: rs[3 + j][2] for j, r in enumerate(V25_RULE_RUNS)}
        fams = {r: rs[3 + n_off + j][2] for j, r in enumerate(FAMILIES)}
        plain = fams["variants"]
        if a25 != plain:
            if is_respelling(plain, a25, rmap):
                pure_count += 1
            else:
                impure.append([*key, rs[0][3], rs[3 + n_off][3]])
        if a25 != a24:
            by = [r for r in V25_RULE_RUNS if offs[r] == a24]
            a = "+".join(by) if by else "interaction"
            sub = ""
            if set(by) & {"respell", "variant_identity"}:
                sub = ("spelling only" if folded(a24) == folded(a25)
                       else "reading changed (v2.4 knock-on undone)")
            rows["v24"].append((a, sub, key, word, rs[1][3], rs[0][3]))
        if a25 != a23:
            by = [r for r in FAMILIES if fams[r] == a23]
            rows["v23"].append(("+".join(by) if by else "interaction", "", key, word,
                                rs[2][3], rs[0][3]))
    summary = {"respell_purity": {"tokens_respelled": pure_count + len(impure),
                                  "not_pure": len(impure), "examples_not_pure": impure[:20]}}
    print(f"respelling: {pure_count + len(impure):,} tokens differ from v2.5 without variant "
          f"groups; {len(impure)} not pure respellings")
    ctx = contexts([r[2] for b in rows.values() for r in b])
    rows = {b: [(*r, ctx[r[2]]) for r in rs] for b, rs in rows.items()}
    for base_name, out in rows.items():
        c = Counter(r[0] for r in out)
        types = defaultdict(set)
        for r in out:
            types[r[0]].add(r[3])
        summary[f"changes_{base_name}"] = {
            "total": len(out), "types": len({r[3] for r in out}),
            "by_rule": {k: [n, len(types[k])] for k, n in c.most_common()},
            "sub": dict(Counter(f"{r[0]}: {r[1]}" for r in out if r[1])),
            "top": {k: [[f, n, o, nw] for (f, o, nw), n in
                        Counter((r[3], r[4], r[5]) for r in out if r[0] == k).most_common(25)]
                    for k in c}}
        print(f"{base_name} -> v2.5: {len(out):,} tokens changed, {summary[f'changes_{base_name}']['types']:,} types")
        for k, n in c.most_common():
            print(f"  {k}: {n:,} tokens, {len(types[k]):,} types")
        for k, n in summary[f"changes_{base_name}"]["sub"].items():
            print(f"    {k}: {n:,}")
    path = ROOT / "docs" / "lemmatizer_v25_all_changes.tsv"
    with open(path, "w", encoding="utf-8") as o:
        o.write("rule\tkind\tfile\tsegment\tindex\tform\tv2.4\tv2.5\tcontext\n")
        for a, sub, k, w, old, new, cx in rows["v24"]:
            o.write("\t".join([a, sub, k[0], k[1], str(k[2]), w, old, new, cx]) + "\n")
    with open(V25 / "changes_v23_v25.tsv", "w", encoding="utf-8") as o:
        o.write("family\tfile\tsegment\tindex\tform\tv2.3\tv2.5\tcontext\n")
        for a, _sub, k, w, old, new, cx in rows["v23"]:
            o.write("\t".join([a, k[0], k[1], str(k[2]), w, old, new, cx]) + "\n")
    (V25 / "changes_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    for arg in sys.argv[1:]:
        name, n, seed, *rest = arg.split(":")
        base = rest[0] if rest else "v24"
        pool = [r for r in rows[base] if r[0] == name]
        sample = random.Random(int(seed)).sample(pool, min(int(n), len(pool)))
        p = ROOT / "docs" / f"lemmatizer_v25_precision_{name}_{base}_seed{seed}.tsv"
        with open(p, "w", encoding="utf-8") as o:
            o.write(f"# rule {name}; {len(sample)} of {len(pool)} tokens changed {base} -> v2.5; "
                    f"seed {seed}\n")
            o.write(f"n\tsegment\tform\t{base}\tv2.5\tcontext\tjudgement\n")
            for j, r in enumerate(sorted(sample, key=lambda r: r[2]), 1):
                o.write(f"{j}\t{r[2][1]}\t{r[3]}\t{r[4]}\t{r[5]}\t{r[6]}\t\n")
        print("wrote", p.relative_to(ROOT))


_V24MAP = None


def _v24_map():
    """(lemma, pos) -> canonical under the v2.4 table (for comparing v2.4's
    merged spellings with v2.5's respellings)."""
    global _V24MAP
    if _V24MAP is None:
        from lemmatize_canon import V24_RULES, VARIANT_GROUPS_FILE, load_respell_map
        with Lemmatizer(rules=V24_RULES, priors={}) as lem:
            _V24MAP = load_respell_map(lem.conn, VARIANT_GROUPS_FILE)[0]
    return _V24MAP


if __name__ == "__main__":
    main()
