#!/usr/bin/env python3
"""Changes for lemmatizer v2.4 (ROUND12), token by token.

Compares the v2.3 corpus (git archive d95d9e81d data/lemmatized, extracted to
work/lemmatizer_v2/v23_data/) with data/lemmatized and attributes every
changed token to one v2.4 rule:

  assu       bare assu, or assū before the quotative (rule "assu")
  agent      a free -tā form now an agent noun in -tar (rule "agent")
  verbforms  ehi (free or as a split part), a free -ehi now a verb, or a split
             whose -nti/-ntī part before iti is now a verb (rule "verbforms")
  nana       a split now na + na + X, or a token whose old lemma or component
             was the prefix entry na 4 (rule "nana")
  names      a free token now a DPD proper name ("name of ...") (rule "names")
  variants   a lemma or component lemma now the canonical spelling of a group
             that contains the old spelling; or a reading choice that moved
             because the group's merged mass changed the prior table
             (variants_prior; checked by re-running the v2.4 rules with the
             v2.3 prior table, see --check-priors)
  other      anything else (must be 0)

Writes work/lemmatizer_v2/r12_changes.tsv (every change with its rule) and
prints the counts. With GROUP:N:SEED arguments it also writes a random sample
of N changed tokens of that group to docs/lemmatizer_v24_precision_GROUP_seedSEED.tsv
(with a 'judgement' column to fill in by hand).

Usage: PYTHONPATH=src python3 scripts/round12_changes.py [names:40:SEED ...]
"""
import io
import json
import random
import re
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lemmatize_canon import DPD_DB, VARIANT_GROUPS_FILE, NAME_MEANING  # noqa: E402

BASE = "d95d9e81d"
OLD = ROOT / "work" / "lemmatizer_v2" / "v23_data" / "data" / "lemmatized"
NEW = ROOT / "data" / "lemmatized"
OUT = ROOT / "work" / "lemmatizer_v2" / "r12_changes.tsv"
QUOTE = ("ti", "tī", "iti")


def segments(d):
    yield from d.get("segments", [])
    for k in ("suttas", "items"):
        for it in d.get(k, []):
            yield from it.get("segments", [])


def lemmas(t):
    """(lemma, pos) pairs of a token: the free lemma or each component."""
    if t.get("sandhi"):
        return [(c.get("lemma"), c.get("pos")) for c in t.get("components") or []]
    return [(t.get("lemma"), t.get("pos"))]


def show(t):
    if t.get("sandhi"):
        return "+".join(t["sandhi"]) + " [" + ", ".join(
            f"{c.get('lemma')}/{c.get('pos')}" for c in t.get("components") or []) + "]"
    return f"{t.get('lemma')}/{t.get('pos')}"


def main():
    if not OLD.exists():
        dest = OLD.parent.parent
        dest.mkdir(parents=True, exist_ok=True)
        blob = subprocess.run(["git", "-C", str(ROOT), "archive", BASE, "data/lemmatized"],
                              check=True, capture_output=True).stdout
        tarfile.open(fileobj=io.BytesIO(blob)).extractall(dest, filter="data")
    groups = json.load(open(VARIANT_GROUPS_FILE, encoding="utf-8"))["groups"]
    to_canon = defaultdict(set)   # non-canonical spelling -> canonicals
    members = set()
    for g in groups:
        for m in g["members"]:
            members.add(m["lemma"])
            if m["lemma"] != g["canonical"]:
                to_canon[m["lemma"]].add(g["canonical"])
    import sqlite3
    con = sqlite3.connect(DPD_DB)
    name_lemmas = set()
    for l1, m1, m2 in con.execute("SELECT lemma_1, meaning_1, meaning_2 FROM dpd_headwords"):
        if NAME_MEANING.search(m1 or m2 or ""):
            name_lemmas.add(re.sub(r"\s+\d+(\.\d+)?$", "", l1))
    rows, total = [], 0
    for f in sorted(NEW.rglob("*.json")):
        if f.name.startswith("_"):
            continue
        new = list(segments(json.loads(f.read_text(encoding="utf-8"))))
        old = list(segments(json.loads((OLD / f.relative_to(NEW)).read_text(encoding="utf-8"))))
        for sn, so in zip(new, old):
            assert sn["id"] == so["id"]
            toks = sn["tokens"]
            for i, (a, b) in enumerate(zip(so["tokens"], toks)):
                total += 1
                if lemmas(a) == lemmas(b) and (a.get("sandhi") or []) == (b.get("sandhi") or []):
                    continue
                w = b["word"]
                nxt = toks[i + 1]["word"] if i + 1 < len(toks) else ""
                la, lb = lemmas(a), lemmas(b)
                if w == "assu" or (w == "assū" and nxt in QUOTE):
                    k = "assu"
                elif not b.get("sandhi") and w.endswith("tā") and (b.get("lemma") or "").endswith("tar"):
                    k = "agent"
                elif (w == "ehi" or "ehi" in (b.get("sandhi") or []) or "ehi" in (a.get("sandhi") or [])
                      or (not b.get("sandhi") and re.search(r"eh[iī]$", w) and b.get("pos") == "pr"
                          and a.get("pos") not in ("pr", "aor", "fut", "opt", "imp"))
                      or (b.get("sandhi") and any(re.search(r"nt[iī]$", p) for p in b["sandhi"])
                          and "iti" in b["sandhi"])):
                    k = "verbforms"
                elif ((b.get("sandhi") or [])[:2] == ["na", "na"]
                      or ("na", "masc") in la):
                    k = "nana"
                elif len(la) == len(lb) and all(x == y or (x[0] in to_canon and y[0] in to_canon[x[0]])
                                                for x, y in zip(la, lb)):
                    k = "variants"
                elif (not b.get("sandhi") and b.get("lemma") in name_lemmas
                      and a.get("lemma") not in name_lemmas):
                    k = "names"
                elif any(x[0] in members or y[0] in members for x, y in zip(la, lb) if x != y):
                    k = "variants_prior"
                else:
                    k = "other"
                ctx = (" ".join(t["word"] for t in toks[max(0, i - 6):i]) + " [" + w + "] "
                       + " ".join(t["word"] for t in toks[i + 1:i + 6]))
                rows.append((k, sn["id"], w, show(a), show(b), ctx))
    with open(OUT, "w", encoding="utf-8") as o:
        o.write("rule\tsegment\tform\tv2.3\tv2.4\tcontext\n")
        for r in rows:
            o.write("\t".join(r) + "\n")
    c = Counter(r[0] for r in rows)
    print(f"total tokens {total:,}; changed {len(rows):,}")
    for k in ("variants", "variants_prior", "names", "agent", "verbforms", "assu", "nana", "other"):
        types = len({r[2] for r in rows if r[0] == k})
        print(f"  {k}: {c[k]:,} tokens, {types:,} types")
    for arg in sys.argv[1:]:
        g, n, seed = arg.split(":")
        pool = [r for r in rows if r[0] == g]
        sample = sorted(random.Random(int(seed)).sample(pool, min(int(n), len(pool))),
                        key=lambda r: r[1])
        path = ROOT / "docs" / f"lemmatizer_v24_precision_{g}_seed{seed}.tsv"
        with open(path, "w", encoding="utf-8") as o:
            o.write(f"# rule {g}; {len(sample)} of {len(pool)} changed tokens; seed {seed}\n")
            o.write("n\tsegment\tform\tv2.3\tv2.4\tcontext\tjudgement\n")
            for j, r in enumerate(sample, 1):
                o.write(f"{j}\t{r[1]}\t{r[2]}\t{r[3]}\t{r[4]}\t{r[5]}\t\n")
        print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
