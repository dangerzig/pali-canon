"""Multi-witness collation core: tokenization, alignment, variation units, classification.

This module replaces the PTS-pivot difflib collation of earlier releases. It is
pure Python, deterministic, and has no data dependencies except the optional DPD
annotation (see ``DpdAnnotator``). The method is documented for the paper in
``docs/collation_method.md``; the output schema in ``docs/critical_edition_schema.md``.

Overview
--------
1. **Tokenization** (``tokenize_witness``). A token is a maximal run of Pāli
   letters. Hyphens inside a word (PTS compound hyphens) and quotation marks
   between letters with no space (SC/VRI ``bhikkhusatehī”ti``) do not break a
   token. Only *encoding* differences are folded in the comparison key: letter
   case, Unicode composition, and ``ṁ``/``ŋ`` (transliteration schemes for the same
   letter ṃ). Every other difference between witnesses is kept and recorded.
   The surface form (with case, hyphens, apostrophes) is kept for display.
   Peyyāla (abbreviation) markers written ``…pe…``, ``-pe-``, ``.pe.``, ``…la…``,
   ``…pa…``, ``[pe`` become one canonical marker token ``pe``. PTS page markers
   (``\\x00PB<label>\\x00`` sentinels inserted by the loaders) are recorded as
   metadata on the following token, never as tokens.
2. **Pairwise alignment** (``align_pair``) of the base witness with each other
   witness: exact anchors first (common prefix/suffix, then tokens and token
   k-grams that are unique in both ranges, chained by longest increasing
   subsequence, recursively), then a Needleman-Wunsch alignment inside every
   remaining differing block, scored by orthography-aware character similarity,
   with 2:1, 3:1, 1:2 and 1:3 merges when the joined and split readings are
   equal up to orthography and vowel sandhi at the junction (word division).
3. **Variation units** (``build_units``): base tokens are grouped so that every
   witness's merges fall inside one unit; witness tokens with no base partner
   are kept as addition units at their gap, and additions of several witnesses
   at the same gap are aligned with each other. Every token of every witness
   belongs to exactly one unit. A witness with no token in a unit has an empty
   reading (omission); a witness that does not exist for the text is ``None``
   and never counts as agreeing.
4. **Classification** (``classify_reading``) of every reading against the base
   reading, by fixed operational rules: orthographic, word_division,
   morphological, lexical, omission, addition, peyyala. Non-evaluative: no
   reading is called an error, and none is preferred.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

ALGORITHM_VERSION = "2.9.6"

# Internal witness keys, in display order. The base (lemma) witness is 'pts'.
WITNESSES = ("pts", "sc", "vri", "bjt", "thai")
SIGLA = {"pts": "Ee", "sc": "M", "vri": "Be", "bjt": "Ce", "thai": "Se"}
WITNESS_NAMES = {
    "pts": "PTS edition (Ee), GRETIL digitization",
    "sc": "Mahāsaṅgīti Tipiṭaka (M), SuttaCentral root text",
    "vri": "Chaṭṭha Saṅgāyana (Be), VRI CST",
    "bjt": "Buddha Jayanti Tripiṭaka (Ce)",
    "thai": "Syāmaraṭṭhassa Tepiṭakaṃ (Se), BUDSIR digitization",
}

CATEGORIES = ("orthographic", "word_division", "morphological", "lexical",
              "omission", "addition", "peyyala")
# Primary category of an apparatus entry = the highest-ranked category among its
# readings (most substantive first).
PRECEDENCE = ("lexical", "morphological", "omission", "addition", "peyyala",
              "word_division", "orthographic")
_RANK = {c: i for i, c in enumerate(PRECEDENCE)}

PEYYALA_TOKEN = "pe"

# ---------------------------------------------------------------------------
# Tokenization
# ---------------------------------------------------------------------------

_L = "a-zA-ZāīūṭḍṇṅñṃṁḷŋĀĪŪṬḌṆṄÑṂṀḶ"
_QUOTE = "'’‘\"“”`"
_VOWELS = "aāiīuūeo"
PAGE_SENTINEL_RE = re.compile(r"\x00PB([^\x00]*)\x00")
# Abbreviation markers: …pe…, ...pe..., -pe-, .pe., …la…, …pa…, [pe, [pe]
_PEYYALA_RE = re.compile(
    r"(?:…|\.\.\.|\.|-)\s?(?:pe|la|pa)\s?(?:…|\.\.\.|\.|-)"
    r"|\[\s*pe\s*\.?\s*\]?"
    r"|…\s?(?:pe|la|pa)\b|\b(?:pe|la|pa)\s?…",
    re.IGNORECASE)
_TOKEN_RE = re.compile(
    rf"\x00PB(?P<pb>[^\x00]*)\x00"
    rf"|\x01(?P<pe>[^\x01]*)\x01"
    rf"|(?P<lel>(?<![^\s])['’](?=[{_L}]))?(?P<w>[{_L}]+(?:(?:-|[{_QUOTE}]+)[{_L}]+)*)(?P<el>['’];?(?=\s|$))?")

FLAG_ELIDED = 1      # PTS elision mark after the token (yev' assa)
FLAG_PEYYALA = 2     # canonical abbreviation marker


@dataclass
class Tokens:
    """A witness's token stream."""
    keys: list            # comparison keys (lowercase, ṁ/ŋ->ṃ, no hyphens/quotes)
    surface: list         # display forms
    flags: list           # bit flags per token
    page_breaks: list = field(default_factory=list)  # [(token_index, label)]
    offsets: Optional[list] = None  # [(start, end)] char spans in the input (if requested)

    def __len__(self):
        return len(self.keys)


def encoding_key(word: str) -> str:
    """Comparison key: folds only encoding differences (case, ṁ/ŋ, hyphen, quotes)."""
    w = unicodedata.normalize("NFC", word).lower()
    w = w.replace("ṁ", "ṃ").replace("ŋ", "ṃ")
    w = re.sub(rf"[-{_QUOTE}]", "", w)
    return w


def _substitute_peyyala(text: str, track: bool):
    """Replace abbreviation markers by \\x01marker\\x01; optionally map positions back."""
    if not track:
        return _PEYYALA_RE.sub(lambda m: " \x01" + m.group(0).strip() + "\x01 ", text), None, None
    out, ms, me, last = [], [], [], 0
    for m in _PEYYALA_RE.finditer(text):
        out.append(text[last:m.start()])
        ms.extend(range(last, m.start()))
        me.extend(range(last, m.start()))
        rep = " \x01" + m.group(0).strip() + "\x01 "
        out.append(rep)
        ms.extend([m.start()] * len(rep))
        me.extend([m.end() - 1] * len(rep))
        last = m.end()
    out.append(text[last:])
    ms.extend(range(last, len(text)))
    me.extend(range(last, len(text)))
    return "".join(out), ms, me


def tokenize_witness(text: str, witness: str = "", offsets: bool = False) -> Tokens:
    """Tokenize one witness's cleaned text (see module docstring).

    With offsets=True, also record each token's (start, end) span in the
    NFC-normalized input text (used to typeset the apparatus on a witness text).
    """
    text = unicodedata.normalize("NFC", text or "")
    # control characters other than the page sentinel \x00 are not text (a stray
    # \x01 would otherwise open a marker group and swallow the rest of the text)
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    sub, ms, me = _substitute_peyyala(text, offsets)
    keys, surface, flags, pbs = [], [], [], []
    spans = [] if offsets else None
    for m in _TOKEN_RE.finditer(sub):
        if m.group("pb") is not None:
            pbs.append((len(keys), m.group("pb")))
            continue
        if m.group("pe") is not None:
            if keys and flags[-1] & FLAG_PEYYALA and (not pbs or pbs[-1][0] != len(keys)):
                # adjacent markers (e.g. "…pe… …pe…") are one abbreviation
                surface[-1] = surface[-1] + " " + m.group("pe")
                if offsets:
                    spans[-1] = (spans[-1][0], me[m.end() - 1] + 1)
                continue
            keys.append(PEYYALA_TOKEN)
            surface.append(m.group("pe"))
            flags.append(FLAG_PEYYALA)
            if offsets:
                spans.append((ms[m.start()], me[m.end() - 1] + 1))
            continue
        w = m.group("w")
        k = encoding_key(w)
        if not k:
            continue
        f = 0
        if k in ("pa", "la"):          # bare abbreviation words (Ce "pa", PTS "la"): not Pāli words
            k = PEYYALA_TOKEN
        if k == PEYYALA_TOKEN:
            f |= FLAG_PEYYALA
            if keys and flags[-1] & FLAG_PEYYALA and (not pbs or pbs[-1][0] != len(keys)):
                surface[-1] = surface[-1] + " " + w
                if offsets:
                    spans[-1] = (spans[-1][0], me[m.end("w") - 1] + 1)
                continue
        el = m.group("el")
        if el and witness == "pts":
            f |= FLAG_ELIDED
            w = w + el[0]
        if m.group("lel") and witness == "pts":   # initial elision: niggahīto 'si
            f |= FLAG_ELIDED
            w = m.group("lel") + w
        keys.append(k)
        surface.append(w)
        flags.append(f)
        if offsets:
            spans.append((ms[m.start("w")], me[m.end("w") - 1] + 1))
    return Tokens(keys, surface, flags, pbs, spans)


# ---------------------------------------------------------------------------
# Orthographic keys and similarity
# ---------------------------------------------------------------------------

_SHORT = {"ā": "a", "ī": "i", "ū": "u"}


@lru_cache(maxsize=1 << 20)
def ortho_key(k: str) -> str:
    """Fold spelling conventions (one token key, no spaces).

    Folds: (a) nasals: ṃ ṅ ñ ṇ n m before a consonant or word-finally -> 'm', and
    ṃ before a vowel -> 'm' (anusvāra/homorganic nasal conventions, evaṃ/evam,
    saṃgha/saṅgha); (b) vowel length except word-final (word-final length is
    (b) vowel length, also word-finally (udāyi/udāyī; editions differ in final
    length, so it is not taken as an ending); (c) geminate consonants (incl. aspirates,
    kkh/kh); (d) ḷ/l; (e) retroflex/dental ṭ/t, ḍ/d, ṇ/n (paṭhavī/pathavī,
    Pāṭika/Pāthika); (f) vy/by (vyākaroti/byākaroti). Everything else (b/p, d/t,
    jj/ññ, ...) is kept.
    """
    if not k:
        return k
    # a nasal before the same nasal is a geminate (kaṇṇikārā), not assimilation
    k = re.sub(r"([ṃṅñṇnm])(?!\1)(?=[^aāiīuūeo]|$)", "M", k)
    k = k.replace("ṃ", "m").replace("M", "m")
    if len(k) > 1:
        k = re.sub(r"[āīū]", lambda m: _SHORT[m.group(0)], k)
    k = k.replace("ḷ", "l")
    k = k.replace("ṭ", "t").replace("ḍ", "d").replace("ṇ", "n")
    k = k.replace("by", "vy")
    k = re.sub(r"([^aāiīuūeo])\1", r"\1", k)
    return k


# individual folds, used only to name which spelling conventions differ
def _fold_nasal(k):
    k = re.sub(r"([ṃṅñṇnm])(?!\1)(?=[^aāiīuūeo]|$)", "M", k)
    return k.replace("ṃ", "m").replace("M", "m")


def _fold_length(k):
    return re.sub(r"[āīū](?!$)", lambda m: _SHORT[m.group(0)], k) if len(k) > 1 else k


def _fold_gem(k):
    return re.sub(r"([^aāiīuūeo])\1", r"\1", k)


def _fold_l(k):
    return k.replace("ḷ", "l")


def _fold_retroflex(k):
    return k.replace("ṭ", "t").replace("ḍ", "d").replace("ṇ", "n")


def _fold_vb(k):
    return k.replace("by", "vy")


def _fold_final_length(k):
    return re.sub(r"[āīū]$", lambda m: _SHORT[m.group(0)], k) if len(k) > 1 else k


_FOLDS = (("nasal", _fold_nasal), ("vowel_length", _fold_length),
          ("final_vowel_length", _fold_final_length),
          ("gemination", _fold_gem), ("l_retroflex", _fold_l),
          ("retroflex_dental", _fold_retroflex), ("vy_by", _fold_vb))


def ortho_features(x: str, y: str) -> list:
    """Which spelling conventions are needed to make two keys equal."""
    feats = []
    for name, _ in _FOLDS:
        a, b = x, y
        for other, fn in _FOLDS:
            if other != name:
                a, b = fn(a), fn(b)
        if a != b:
            feats.append(name)
    return feats


def _lev(s: str, t: str) -> int:
    if s == t:
        return 0
    if len(s) < len(t):
        s, t = t, s
    if not t:
        return len(s)
    prev = list(range(len(t) + 1))
    for i, cs in enumerate(s, 1):
        cur = [i]
        for j, ct in enumerate(t, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (cs != ct)))
        prev = cur
    return prev[-1]


@lru_cache(maxsize=1 << 20)
def similarity(x: str, y: str) -> float:
    """Character similarity of two token keys in [0, 1], orthography-aware."""
    if x == y:
        return 1.0
    ox, oy = ortho_key(x), ortho_key(y)
    if ox == oy:
        return 0.98
    return 1.0 - _lev(ox, oy) / max(len(ox), len(oy))


_RUN_RE = re.compile(r"[aāiīuūeo]+|[^aāiīuūeo]+")


@lru_cache(maxsize=1 << 18)
def sandhi_equal(split: tuple, joined: tuple) -> bool:
    """True if two token sequences differ only in word division.

    Allowed: different token boundaries, spelling conventions (``ortho_key``),
    and vowel coalescence at a junction (yena āyasmā / yenāyasmā; ca eva / ceva;
    so api / sopi; bhikkhusatehī ti / bhikkhusatehīti). Both sides are folded and
    concatenated; the sequences of consonant and vowel runs must be identical
    except vowel runs that touch a token junction of either side.
    """
    if not split or not joined:
        return False
    if ortho_key("".join(split)) == ortho_key("".join(joined)):
        return True

    def concat(parts):
        out, juncs, pos = [], set(), 0
        for i, p in enumerate(parts):
            o = ortho_key(p)
            out.append(o)
            pos += len(o)
            if i < len(parts) - 1:
                juncs.add(pos)
        return "".join(out), juncs

    a, ja = concat(split)
    b, jb = concat(joined)
    if a == b:
        return True
    ra = [(m.group(0), m.start(), m.end()) for m in _RUN_RE.finditer(a)]
    rb = [(m.group(0), m.start(), m.end()) for m in _RUN_RE.finditer(b)]
    if len(ra) != len(rb):
        return False
    used = set()  # at most one lenient run per junction
    for (x, xs, xe), (y, ys, ye) in zip(ra, rb):
        if x == y:
            continue
        js = [("a", j) for j in ja if xs <= j <= xe] + [("b", j) for j in jb if ys <= j <= ye]
        if not js or any(j in used for j in js):
            return False
        if x[0] in _VOWELS and y[0] in _VOWELS:
            used.update(js)
            continue
        # nasal assimilated at the junction: paṭhamaṃ jhānaṃ / paṭhamajjhānaṃ;
        # an elided final n (n' eva / neva, ten' upasaṃkami / tenupasaṅkami;
        # the fold makes it m); ṃ + y assimilated to ññ (taṃ yev' ettha /
        # taññevettha; ññ folds to ñ) (R3-4)
        if x[0] not in _VOWELS and y[0] not in _VOWELS:
            fx, fy = x.replace("n", "m"), y.replace("n", "m")
            if (x.replace("m", "") == y.replace("m", "") and x.replace("m", "")) or fx == fy \
                    or {fx, fy} == {"my", "ñ"}:
                used.update(js)
                continue
        return False
    return True


# ---------------------------------------------------------------------------
# Pairwise alignment
# ---------------------------------------------------------------------------

GAP = -0.5          # per unpaired token
NW_MAX_CELLS = 250_000
CHUNK = 400         # chunk size for blocks too large for exact DP
KGRAMS = (1, 2, 3, 4, 6, 8, 12, 16)


def _sub_score(x: str, y: str) -> float:
    return 2.0 * similarity(x, y) - 1.0


def _lis(pairs):
    """Longest strictly increasing subsequence on the second element (pairs sorted on first)."""
    if not pairs:
        return []
    tails, tails_idx, prev = [], [], [-1] * len(pairs)
    for idx, (_, j, _) in enumerate(pairs):
        pos = bisect_left(tails, j)
        if pos == len(tails):
            tails.append(j)
            tails_idx.append(idx)
        else:
            tails[pos] = j
            tails_idx[pos] = idx
        prev[idx] = tails_idx[pos - 1] if pos else -1
    out, k = [], tails_idx[-1]
    while k >= 0:
        out.append(pairs[k])
        k = prev[k]
    return out[::-1]


def _unique_anchors(a, a0, a1, b, b0, b1):
    """Anchors (i, j, k): a[i:i+k] == b[j:j+k], the k-gram unique in both ranges."""
    for k in KGRAMS:
        if a1 - a0 < k or b1 - b0 < k:
            return []
        if k == 1:
            ca = Counter(a[a0:a1])
            cb = Counter(b[b0:b1])
            pos_b = {}
            for j in range(b0, b1):
                t = b[j]
                if cb[t] == 1 and ca.get(t) == 1:
                    pos_b[t] = j
            pairs = [(i, pos_b[a[i]], 1) for i in range(a0, a1) if a[i] in pos_b]
        else:
            ga = Counter(tuple(a[i:i + k]) for i in range(a0, a1 - k + 1))
            gb = Counter(tuple(b[j:j + k]) for j in range(b0, b1 - k + 1))
            pos_b = {}
            for j in range(b0, b1 - k + 1):
                g = tuple(b[j:j + k])
                if gb[g] == 1 and ga.get(g) == 1:
                    pos_b[g] = j
            if not pos_b:
                continue
            pairs = []
            for i in range(a0, a1 - k + 1):
                g = tuple(a[i:i + k])
                if g in pos_b:
                    pairs.append((i, pos_b[g], k))
        if not pairs:
            continue
        chain = _lis(pairs)
        # drop overlapping k-gram anchors (keep first)
        out, last_i, last_j = [], -1, -1
        for i, j, kk in chain:
            if i >= last_i and j >= last_j:
                out.append((i, j, kk))
                last_i, last_j = i + kk, j + kk
        if out:
            return out
    return []


FORWARD_WINDOW = 3000


def _forward_anchors(a, a0, a1, b, b0, b1):
    """Monotone anchors for repetitive text: scanning the base, a word k-gram is an
    anchor at its first occurrence in the witness within FORWARD_WINDOW words after
    the current witness position (k = 8, else 5). Sequential repetition (the same
    formula many times in order) is then matched copy by copy."""
    from bisect import bisect_left as _bl
    for k in (8, 5):
        if a1 - a0 < k or b1 - b0 < k:
            continue
        idx = {}
        for j in range(b0, b1 - k + 1):
            idx.setdefault(tuple(b[j:j + k]), []).append(j)
        out, cur, i = [], b0, a0
        while i <= a1 - k:
            poss = idx.get(tuple(a[i:i + k]))
            if poss:
                q = _bl(poss, cur)
                if q < len(poss) and poss[q] <= cur + FORWARD_WINDOW:
                    p = poss[q]
                    out.append((i, p, k))
                    cur = p + k
                    i += k
                    continue
            i += 1
        if out:
            return out
    return []


@lru_cache(maxsize=1 << 18)
def _merge_ok(split: tuple, joined: str) -> bool:
    # quick rejects: same first letter; joined length within the sandhi slack
    if split[0][:1] != joined[:1]:
        return False
    total = sum(len(t) for t in split)
    if abs(total - len(joined)) > 2 * len(split) + 1:
        return False
    return sandhi_equal(split, (joined,))


def _nw(a, a0, a1, b, b0, b1, out):
    """Needleman-Wunsch on a[a0:a1] x b[b0:b1] with merges; appends links to out."""
    A, B = a[a0:a1], b[b0:b1]
    n, m = len(A), len(B)
    NEG = float("-inf")
    S = [[NEG] * (m + 1) for _ in range(n + 1)]
    P = [[None] * (m + 1) for _ in range(n + 1)]
    S[0][0] = 0.0
    for i in range(n + 1):
        Si, Pi = S[i], P[i]
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            best, mv = NEG, None
            if i and j:
                s = S[i - 1][j - 1] + _sub_score(A[i - 1], B[j - 1])
                if s > best:
                    best, mv = s, (1, 1)
            for k in (2, 3, 4, 5):
                if i >= k and j >= 1 and S[i - k][j - 1] > NEG and _merge_ok(tuple(A[i - k:i]), B[j - 1]):
                    s = S[i - k][j - 1] + k * 1.0
                    if s > best:
                        best, mv = s, (k, 1)
                if j >= k and i >= 1 and S[i - 1][j - k] > NEG and _merge_ok(tuple(B[j - k:j]), A[i - 1]):
                    s = S[i - 1][j - k] + k * 1.0
                    if s > best:
                        best, mv = s, (1, k)
            if i:
                s = S[i - 1][j] + GAP
                if s > best:
                    best, mv = s, (1, 0)
            if j:
                s = Si[j - 1] + GAP
                if s > best:
                    best, mv = s, (0, 1)
            Si[j], Pi[j] = best, mv
    links = []
    i, j = n, m
    while i or j:
        di, dj = P[i][j]
        links.append((a0 + i - di, a0 + i, b0 + j - dj, b0 + j))
        i, j = i - di, j - dj
    out.extend(reversed(links))


@dataclass
class PairStats:
    unanchored_tokens: int = 0   # base tokens aligned by the chunked fallback


def align_pair(a: list, b: list, stats: Optional[PairStats] = None) -> list:
    """Align token-key lists a (base) and b (witness).

    Returns a monotone list of links (a0, a1, b0, b1) covering every token of
    both sequences exactly once. Link shapes: 1:1 (pair), k:1 or 1:k with
    k in {2, 3} (word-division merge), 1:0 (base token with no partner), and
    0:1 (witness token with no base partner, at gap a0 == a1).
    """
    out = []
    stack = [("blk", 0, len(a), 0, len(b))]
    while stack:
        t = stack.pop()
        if t[0] == "lnk":
            out.append(t[1])
            continue
        _, a0, a1, b0, b1 = t
        while a0 < a1 and b0 < b1 and a[a0] == b[b0]:
            out.append((a0, a0 + 1, b0, b0 + 1))
            a0 += 1
            b0 += 1
        while a1 > a0 and b1 > b0 and a[a1 - 1] == b[b1 - 1]:
            a1 -= 1
            b1 -= 1
            stack.append(("lnk", (a1, a1 + 1, b1, b1 + 1)))
        if a0 == a1 or b0 == b1:
            for i in range(a0, a1):
                out.append((i, i + 1, b0, b0))
            for j in range(b0, b1):
                out.append((a0, a0, j, j + 1))
            continue
        anchors = _unique_anchors(a, a0, a1, b, b0, b1)
        if anchors:
            tasks, pa, pb = [], a0, b0
            for i, j, k in anchors:
                tasks.append(("blk", pa, i, pb, j))
                for d in range(k):
                    tasks.append(("lnk", (i + d, i + d + 1, j + d, j + d + 1)))
                pa, pb = i + k, j + k
            tasks.append(("blk", pa, a1, pb, b1))
            stack.extend(reversed(tasks))
            continue
        n, m = a1 - a0, b1 - b0
        if n * m <= NW_MAX_CELLS:
            _nw(a, a0, a1, b, b0, b1, out)
            continue
        # Large block with no globally unique anchor (repetitive formulas, as in
        # the Yamaka and Paṭṭhāna): anchor greedily on word 8-grams (then 5-grams)
        # found in the witness at or shortly after the current position.
        fwd = _forward_anchors(a, a0, a1, b, b0, b1)
        if fwd:
            tasks, pa, pb = [], a0, b0
            for i, j, k in fwd:
                tasks.append(("blk", pa, i, pb, j))
                for d in range(k):
                    tasks.append(("lnk", (i + d, i + d + 1, j + d, j + d + 1)))
                pa, pb = i + k, j + k
            tasks.append(("blk", pa, a1, pb, b1))
            stack.extend(reversed(tasks))
            continue
        # Non-corresponding text: chunk proportionally along the diagonal.
        if stats is not None:
            stats.unanchored_tokens += n
        steps = max(1, (max(n, m) + CHUNK - 1) // CHUNK)
        tasks = []
        for s in range(steps):
            ca0 = a0 + n * s // steps
            ca1 = a0 + n * (s + 1) // steps
            cb0 = b0 + m * s // steps
            cb1 = b0 + m * (s + 1) // steps
            tasks.append(("chunk", ca0, ca1, cb0, cb1))
        for _, ca0, ca1, cb0, cb1 in tasks:
            if ca0 == ca1 or cb0 == cb1 or (ca1 - ca0) * (cb1 - cb0) > NW_MAX_CELLS:
                for i in range(ca0, ca1):
                    out.append((i, i + 1, cb0, cb0))
                for j in range(cb0, cb1):
                    out.append((ca1, ca1, j, j + 1))
            else:
                _nw(a, ca0, ca1, b, cb0, cb1, out)
    return out


def unit_anchored_align(h: list, unit_starts: list, w: list, k: int = 6) -> list:
    """Align a witness w with the hub h (M) piecewise between M's text units.

    Each SuttaCentral text unit (segment-id prefix, e.g. ya10.2.1, patthana1.7)
    is located in w by the first word k-gram near its start that occurs exactly
    once in w; the located starts are chained in order (longest increasing
    subsequence), and the usual aligner (align_pair) runs within each pair of
    corresponding units. Returns hub-first links."""
    from collections import Counter as _C
    cnt = _C(tuple(w[j:j + k]) for j in range(len(w) - k + 1))
    pos = {}
    for j in range(len(w) - k + 1):
        g = tuple(w[j:j + k])
        if cnt[g] == 1:
            pos[g] = j
    found = []
    for st in unit_starts:
        for off in range(0, 30):
            hp = st + off
            if hp + k > len(h):
                break
            j = pos.get(tuple(h[hp:hp + k]))
            if j is not None:
                found.append((hp, j, k))
                break
    found.sort()
    chain, last_h, last_w = [], -1, -1
    for hp, wp, kk in _lis(found):
        if hp >= last_h and wp >= last_w:
            chain.append((hp, wp))
            last_h, last_w = hp + k, wp + k
    out, ph, pw = [], 0, 0
    for hp, wp in chain + [(len(h), len(w))]:
        for a0, a1, b0, b1 in align_pair(h[ph:hp], w[pw:wp]):
            out.append((a0 + ph, a1 + ph, b0 + pw, b1 + pw))
        if hp < len(h):
            out.extend((hp + d, hp + d + 1, wp + d, wp + d + 1) for d in range(k))
            ph, pw = hp + k, wp + k
    return out


SUSPECT_ABSOLUTE = 0.10
SUSPECT_RELATIVE = 0.25
SUSPECT_HUB_MIN = 0.45


def suspect_witnesses(alignment: dict, absolute: float = SUSPECT_ABSOLUTE,
                      relative: float = SUSPECT_RELATIVE, hub_min: float = SUSPECT_HUB_MIN) -> dict:
    """Witness texts that are probably the wrong text for the unit, from the
    identity rates with the base: absolute (< 10% identical) or relative (< 25%
    while M reaches 45%, e.g. a Ce unit that holds a written-out peyyāla
    vagga instead of the sutta). Returns {witness: reason}."""
    out = {}
    m = alignment.get("sc", {}).get("identical_rate")
    for w, a in alignment.items():
        r = a["identical_rate"]
        if r < absolute:
            out[w] = f"identical_rate {r} < {absolute}"
        elif w != "sc" and m is not None and r < relative and m >= hub_min:
            out[w] = f"identical_rate {r} < {relative} while M has {m}"
    return out


def paragraph_starts(sc_segments: list) -> list:
    """SC token positions where a new paragraph begins (segment id without its
    last '.n': dn29:12.3 -> dn29:12; pli-tv-bu-vb-pc53:1.21 -> ...pc53:1)."""
    paras = [x.rsplit(".", 1)[0] if "." in x.split(":")[-1] else x for x in sc_segments]
    return [i for i in range(len(paras)) if i == 0 or paras[i] != paras[i - 1]]


def _n_ident(links, bk, wk):
    return sum(1 for a0, a1, b0, b1 in links
               if a1 - a0 == 1 and b1 - b0 == 1 and bk[a0] == wk[b0])


def _low_identity_units(toks, base, links, links_pre, sc_segments, min_tokens=30, margin=0.15):
    """SC text units (segment-id prefixes) where Ce or Se pairs far fewer
    identical words with the base than the unit's median witness does (before
    the paragraph re-anchoring), with the rates before and after it. Units
    where the witness is nearly absent (< 0.1) are mapping problems, not drift,
    and are left out."""
    bk = toks[base].keys
    unit_of = [None] * len(bk)
    for a0, a1, h0, h1 in links["sc"]:
        if a1 > a0 and h1 > h0 and h0 < len(sc_segments):
            u = sc_segments[h0].split(":")[0]
            for a in range(a0, a1):
                unit_of[a] = u
    tot = Counter(u for u in unit_of if u)

    def rates(L, wk):
        c = Counter()
        for a0, a1, b0, b1 in L:
            if a1 - a0 == 1 and b1 - b0 == 1 and bk[a0] == wk[b0] and unit_of[a0]:
                c[unit_of[a0]] += 1
        return c
    now = {w: rates(L, toks[w].keys) for w, L in links.items()}
    pre = {w: rates(links_pre.get(w, L), toks[w].keys) for w, L in links.items()}
    out = []
    for u, n in tot.items():
        if n < min_tokens:
            continue
        r_pre = {w: pre[w][u] / n for w in pre}
        med = sorted(r_pre.values())[len(r_pre) // 2]
        for w in ("bjt", "thai"):
            if w in r_pre and 0.1 <= r_pre[w] < med - margin:
                out.append({"unit": u, "witness": w, "tokens": n, "median": round(med, 3),
                            "before": round(r_pre[w], 3), "after": round(now[w][u] / n, 3)})
    return sorted(out, key=lambda x: x["before"] - x["median"])


DISPLACED_MIN_RUN = 4
# EXPERIMENTAL, OFF since 2.9.1 (round 9, items 8-9). Two extensions of
# repair_displaced were tried and are kept behind these switches:
#  - DISPLACED_SHORT_RUNS: also try base runs of one to three words against a
#    verbatim copy of at least DISPLACED_MIN_LETTERS letters (DN 11
#    'seyyathīdaṃ');
#  - DISPLACED_ADDITIONS: run the repair a second time in the witness's view,
#    for an expansion a witness places at the wrong copy of a formula.
# Ablation on the Kathāvatthu (entries / seconds): both on 23,483 / 89.5;
# no short runs 23,436 / 64.3; no additions 23,488 / 65.9; neither 23,472 /
# 64.5. The witness-view repair fixed none of the four evaluation cases
# (DN 11, DN 14, Vinaya 20 and 23: the misplacements sit among zero-width
# additions against an Ee abbreviation, which this repair does not reach)
# and roughly tripled the Yamaka and Paṭṭhāna runtimes; the short runs added
# entries and cost about 40% runtime. See
# collation-v2-run/round9_ablation.json and collation_method.md §14.
DISPLACED_SHORT_RUNS = False
DISPLACED_MIN_LETTERS = 8
DISPLACED_ADDITIONS = False
DISPLACED_WINDOW = 600


def _insertion_runs(links, min_run):
    """(first link, last link, witness start) of each run of witness-only links
    covering at least min_run witness words."""
    out, q = [], 0
    while q < len(links):
        t = q
        while t < len(links) and links[t][1] == links[t][0] and links[t][3] > links[t][2]:
            t += 1
        if t > q and links[t - 1][3] - links[q][2] >= min_run:
            out.append((q, t - 1, links[q][2]))
        q = max(t, q + 1)
    return out


def repair_displaced(links: list, bk: list, wk: list,
                     min_run: int = DISPLACED_MIN_RUN, window: int = DISPLACED_WINDOW):
    """A run of base words the witness is recorded as omitting, while the
    witness has the words a little way off: an unpaired stretch of the witness
    (repeated formula paired with the wrong copy: sn40.10, Mahāvagga kaṭhina),
    or the same words verbatim, not identically paired (a long repetitive or
    written-out stretch where the global alignment drifted: MN 149 Ce, Kv
    Ce). The stretch from the run to that place is re-aligned on its own
    (between identical pairs on either side) and kept if it pairs more
    identical words. Returns (links, number of repairs)."""
    from bisect import bisect_left as _bl, bisect_right as _br

    def ident(q):
        a0, a1, b0, b1 = links[q]
        return a1 - a0 == 1 and b1 - b0 == 1 and bk[a0] == wk[b0]

    def try_window(i, r, k):
        s_i, e_i = min(i, k), max(r - 1, k)
        s_i = next((q for q in range(s_i - 1, -1, -1) if ident(q) and links[s_i][0] - links[q][0] >= 3), -1)
        e_i = next((q for q in range(e_i + 1, len(links)) if ident(q) and links[q][0] - links[e_i][1] >= 3), len(links))
        bs = links[s_i][1] if s_i >= 0 else 0
        ws = links[s_i][3] if s_i >= 0 else 0
        be = links[e_i][0] if e_i < len(links) else len(bk)
        we = links[e_i][2] if e_i < len(links) else len(wk)
        if be - bs > 3 * window or we - ws > 3 * window or we < ws:
            return None
        old = links[s_i + 1:e_i]
        new = [(x0 + bs, x1 + bs, y0 + ws, y1 + ws) for x0, x1, y0, y1 in align_pair(bk[bs:be], wk[ws:we])]
        if _n_ident(new, bk, wk) > _n_ident(old, bk, wk):
            return s_i, e_i, new
        return None

    repairs, i, ins_runs, ins_y, idw, starts = 0, 0, None, [], None, None
    while i < len(links):
        a0, a1, b0, b1 = links[i]
        # a run of consecutive base-only links
        r = i
        while r < len(links) and links[r][3] == links[r][2] and links[r][1] > links[r][0]:
            r += 1
        short = r > i and links[r - 1][1] - a0 < min_run
        # a short run (one to three words) is skipped unless the experimental
        # DISPLACED_SHORT_RUNS is on, and then tried only against a verbatim
        # copy of at least DISPLACED_MIN_LETTERS letters (DN 11 'seyyathīdaṃ'
        # left out in a deva list, the witness having it 15 words on)
        if r == i or (short and (not DISPLACED_SHORT_RUNS
                                 or len(ortho_key("".join(bk[a0:links[r - 1][1]]))) < DISPLACED_MIN_LETTERS)):
            i = max(r, i + 1)
            continue
        lo, hi = max(0, b0 - window), min(len(wk), b0 + window)
        if ins_runs is None:
            ins_runs = _insertion_runs(links, min_run)
            ins_y = [y for _, _, y in ins_runs]
            idw = {links[q][2] for q in range(len(links)) if ident(q)}
            starts = [ln[2] for ln in links]
        cands = []
        # (a) the nearest unpaired stretch of the witness
        ins = [] if short else [(q, t) for q, t, _ in ins_runs[_bl(ins_y, lo):_bl(ins_y, hi + 1)]]
        if ins:
            kq = min(ins, key=lambda qt: abs(links[qt[0]][2] - b0))
            cands.append(kq[1] if kq[0] > i else kq[0])
        # (b) the run's words verbatim in the witness, not identically paired
        probe = ortho_key("".join(bk[a0:min(a0 + min_run, links[r - 1][1])]))
        chars, owner = [], []
        for t in range(lo, hi):
            o = ortho_key(wk[t])
            chars.append(o)
            owner.extend([t] * len(o))
        wstr, hits, pos = "".join(chars), [], -1
        pos = wstr.find(probe)
        while pos >= 0 and len(hits) < 3:
            j = owner[pos]
            if (pos == 0 or owner[pos - 1] != j) and j not in idw:
                hits.append(j)
            pos = wstr.find(probe, pos + 1)
        for j in sorted(hits, key=lambda x: abs(x - b0)):
            k = max(0, _br(starts, j) - 1)
            if k not in cands:
                cands.append(k)
        done = False
        for k in cands:
            res = try_window(i, r, k)
            if res:
                s_i, e_i, new = res
                links = links[:s_i + 1] + new + links[e_i:]
                repairs += 1
                ins_runs = None
                i = s_i + 1 + len(new)
                done = True
                break
        if not done:
            i = r
    return links, repairs


def merge_best(l1: list, l2: list, bk: list, wk: list):
    """Piecewise best of two base-witness alignments. The identical one-to-one
    pairs that both alignments make cut them into corresponding pieces (each
    covers the same base and witness tokens in both); in each piece the
    alignment with more identical pairs is kept (l1 on ties). Returns
    (links, pieces) where pieces lists (base_start, gain) for pieces from l2."""
    def sync(L):
        return {(a0, b0) for a0, a1, b0, b1 in L
                if a1 - a0 == 1 and b1 - b0 == 1 and bk[a0] == wk[b0]}
    S = sync(l1) & sync(l2)

    def split(L):
        parts, cur = [], []
        for ln in L:
            a0, a1, b0, b1 = ln
            if a1 - a0 == 1 and b1 - b0 == 1 and (a0, b0) in S:
                parts.append(cur)
                parts.append([ln])
                cur = []
            else:
                cur.append(ln)
        parts.append(cur)
        return parts
    p1, p2 = split(l1), split(l2)
    if len(p1) != len(p2):
        return l1, []
    out, taken = [], []
    for x, y in zip(p1, p2):
        gx, gy = _n_ident(x, bk, wk), _n_ident(y, bk, wk)
        if gy > gx:
            out.extend(y)
            start = next((a0 for a0, a1, b0, b1 in y if a1 > a0), y[0][0] if y else 0)
            taken.append((start, gy - gx))
        else:
            out.extend(x)
    return out, taken


def _swap(links):
    return [(b0, b1, a0, a1) for a0, a1, b0, b1 in links]


def compose_links(l_bh: list, l_hw: list, nb: int, nh: int, nw: int) -> list:
    """Base-witness links through a hub witness: base<->hub composed with hub<->witness.

    Used where the base differs structurally from the other witnesses (the PTS
    Abhidhamma abbreviates what M, Be, Ce, and Se write out): the non-base
    witnesses are aligned with the hub (M), which shares their structure, so they
    stay mutually consistent; only base<->hub carries the hard alignment. Returns a
    monotone link list covering every base and witness token once."""
    lo = [-1] * nh
    hi = [-1] * nh
    for h0, h1, w0, w1 in l_hw:
        if h1 > h0 and w1 > w0:
            for h in range(h0, h1):
                lo[h], hi[h] = w0, w1
    out, wc = [], 0
    for a0, a1, h0, h1 in l_bh:
        js = [(lo[h], hi[h]) for h in range(h0, h1) if lo[h] >= 0]
        if js:
            j0, j1 = min(x for x, _ in js), max(y for _, y in js)
            if j0 < wc and out and out[-1][1] == a0 and out[-1][3] > out[-1][2] and a1 > a0:
                # the witness joins this base word with the previous one (a hub merge:
                # M 'satta bojjhaṅgā' / Ce 'sattabojjhaṅgā'): extend the previous link
                pa0, _, pj0, pj1 = out.pop()
                out.append((pa0, a1, pj0, max(pj1, j1)))
                wc = max(wc, j1)
                continue
            j0 = max(j0, wc)
            for j in range(wc, j0):          # witness words before: additions at gap a0
                out.append((a0, a0, j, j + 1))
            if a1 > a0:
                if j1 > j0:
                    out.append((a0, a1, j0, j1))
                else:
                    out.extend((i, i + 1, j0, j0) for i in range(a0, a1))
            else:
                out.extend((a0, a0, j, j + 1) for j in range(j0, j1))
            wc = max(wc, j1)
        else:
            out.extend((i, i + 1, wc, wc) for i in range(a0, a1))
    for j in range(wc, nw):
        out.append((nb, nb, j, j + 1))
    return out


# ---------------------------------------------------------------------------
# Variation units
# ---------------------------------------------------------------------------

@dataclass
class Unit:
    base: tuple                  # (g0, g1) base token span; g0 == g1 for an addition unit
    spans: dict                  # witness -> (lo, hi) token span (lo == hi: empty reading)


def _witness_maps(n, links):
    """Per base token: witness span; per gap p: inserted witness span."""
    lo = [-1] * n
    hi = [-1] * n
    ins = {}
    for a0, a1, b0, b1 in links:
        if a1 > a0:
            if b1 > b0:
                for i in range(a0, a1):
                    lo[i], hi[i] = b0, b1
        elif b1 > b0:
            if a0 in ins:
                ins[a0] = (ins[a0][0], b1)
            else:
                ins[a0] = (b0, b1)
    return lo, hi, ins


def _bstart(n, links, nb):
    """bstart[p] = first witness token index at or after base boundary p."""
    bs = [nb] * (n + 1)
    cur, li = nb, len(links) - 1
    for p in range(n, -1, -1):
        while li >= 0 and links[li][0] >= p:
            cur = min(cur, links[li][2])
            li -= 1
        bs[p] = cur
    return bs


def _align_insertions(ins_by_w, toks):
    """Align additions of several witnesses at one gap; returns columns (dict w -> (lo, hi))."""
    cols = []
    for w, (j0, j1) in ins_by_w:
        seq = list(range(j0, j1))
        if not cols:
            cols = [{w: (j, j + 1)} for j in seq]
            continue
        rep = []
        for c in cols:
            ww = next(iter(c))
            lo, hi = c[ww]
            rep.append(" ".join(toks[ww].keys[lo:hi]))
        wkeys = [toks[w].keys[j] for j in seq]
        new_cols = []
        for c0, c1, d0, d1 in align_pair(rep, wkeys):
            if c1 > c0 and d1 > d0:
                merged = {}
                for c in cols[c0:c1]:
                    for ww, (lo, hi) in c.items():
                        if ww in merged:
                            merged[ww] = (min(merged[ww][0], lo), max(merged[ww][1], hi))
                        else:
                            merged[ww] = (lo, hi)
                merged[w] = (seq[d0], seq[d1 - 1] + 1)
                new_cols.append(merged)
            elif c1 > c0:
                new_cols.extend(cols[c0:c1])
            else:
                new_cols.extend({w: (seq[d], seq[d] + 1)} for d in range(d0, d1))
        cols = new_cols
    # merge adjacent columns attested by the same witness set
    merged_cols = []
    for c in cols:
        if merged_cols and set(merged_cols[-1]) == set(c):
            prev = merged_cols[-1]
            for ww, (lo, hi) in c.items():
                prev[ww] = (prev[ww][0], hi)
        else:
            merged_cols.append(dict(c))
    return merged_cols


def build_units(base: str, toks: dict, links: dict) -> list:
    """Variation units from pairwise base-witness links (see module docstring)."""
    n = len(toks[base])
    others = [w for w in toks if w != base]
    join = bytearray(max(n - 1, 0))
    for w in others:
        for a0, a1, _, _ in links[w]:
            for i in range(a0, a1 - 1):
                join[i] = 1
    maps = {w: _witness_maps(n, links[w]) for w in others}
    bstart = {w: _bstart(n, links[w], len(toks[w])) for w in others}

    units = []
    p = 0
    while p <= n:
        # addition units at gap p (only if p is a unit boundary)
        if p == 0 or p == n or not join[p - 1]:
            at_gap = [(w, maps[w][2][p]) for w in others if p in maps[w][2]]
            if at_gap:
                for col in _align_insertions(at_gap, toks):
                    spans = {base: (p, p)}
                    for w in others:
                        if w in col:
                            spans[w] = col[w]
                        else:
                            j = maps[w][2][p][0] if p in maps[w][2] else bstart[w][p]
                            spans[w] = (j, j)
                    units.append(Unit((p, p), spans))
        if p == n:
            break
        g0 = p
        g1 = p + 1
        while g1 < n and join[g1 - 1]:
            g1 += 1
        spans = {base: (g0, g1)}
        for w in others:
            lo_arr, hi_arr, ins = maps[w]
            lo = hi = None
            for i in range(g0, g1):
                if lo_arr[i] >= 0:
                    lo = lo_arr[i] if lo is None else min(lo, lo_arr[i])
                    hi = hi_arr[i] if hi is None else max(hi, hi_arr[i])
            for q in range(g0 + 1, g1):
                if q in ins:
                    lo = ins[q][0] if lo is None else min(lo, ins[q][0])
                    hi = ins[q][1] if hi is None else max(hi, ins[q][1])
            if lo is None:
                j = bstart[w][g0]
                if g0 in ins:
                    j = ins[g0][1]
                spans[w] = (j, j)
            else:
                spans[w] = (lo, hi)
        units.append(Unit((g0, g1), spans))
        p = g1
    return units


def _window_span(units, i, j, w):
    """A witness's span over units i..j: its non-empty spans must follow each
    other (empty spans carry no position); None if they do not."""
    spans = [units[k].spans[w] for k in range(i, j + 1)]
    full = [sp for sp in spans if sp[1] > sp[0]]
    if not full:
        return (spans[0][0], spans[0][0])
    for a, b in zip(full, full[1:]):
        if b[0] != a[1]:
            return None
    return (full[0][0], full[-1][1])


LINE_MIN_BASE = 3
LINE_MAX_BASE = 12
LINE_MAX_SIM = 0.5          # the run as a whole
LINE_UNIT_MAX_SIM = 0.6     # each substitution in it


def merge_dissimilar_runs(units: list, toks: dict, base: str):
    """A different line or clause aligned word by word (MN 142: Ee 'Sā
    dakkhiṇā n' ev' ubhato visujjhati' against 'Na taṃ dānaṃ vipulapphalanti
    brūmi'): a run of adjacent units in which some witness has other,
    dissimilar words (similarity < 0.5) in at least two units, with no more
    additions or omissions than such substitutions, and whose text as a whole
    is not similar to the base, is one unit, so the line is one reading
    instead of word-level pieces. Runs cover 3 to 12 base words.
    Returns (units, number of merges)."""
    wits = [w for w in (units[0].spans if units else {}) if w != base]

    def keys(w, sp):
        return tuple(toks[w].keys[sp[0]:sp[1]])

    def joined(w, sp):
        return ortho_key("".join(toks[w].keys[sp[0]:sp[1]]))

    out, i, merges = [], 0, 0
    while i < len(units):
        best = None
        for w in wits:
            # units that are substitutions of dissimilar words, with at most one
            # gap (an addition or omission) for every two substitutions
            j, subs, gaps, last_sub = i, 0, 0, None
            while j < len(units) and units[j].base[1] - units[i].base[0] <= LINE_MAX_BASE:
                kb, kw = keys(base, units[j].spans[base]), keys(w, units[j].spans[w])
                if kb == kw:
                    break
                if kb and kw:
                    if similarity(ortho_key("".join(kb)), ortho_key("".join(kw))) >= LINE_UNIT_MAX_SIM:
                        break
                    subs += 1
                    last_sub = j
                else:
                    gaps += 1
                j += 1
            if last_sub is None or subs < 2 or gaps > subs:
                continue
            # a trailing gap belongs to the line only if it is the last unit
            j = j - 1 if j - 1 > last_sub and gaps else last_sub
            if units[j].base[1] - units[i].base[0] < LINE_MIN_BASE:
                continue
            sw = _window_span(units, i, j, w)
            if sw is None:
                continue
            jb = ortho_key("".join(toks[base].keys[units[i].base[0]:units[j].base[1]]))
            if similarity(jb, joined(w, sw)) < LINE_MAX_SIM and (best is None or j > best):
                best = j
        if best is None:
            out.append(units[i])
            i += 1
            continue
        spans = {base: (units[i].base[0], units[best].base[1])}
        ok = True
        for w in wits:
            sp = _window_span(units, i, best, w)
            if sp is None:
                ok = False
                break
            spans[w] = sp
        if not ok:
            out.append(units[i])
            i += 1
            continue
        out.append(Unit((units[i].base[0], units[best].base[1]), spans))
        merges += 1
        i = best + 1
    return out, merges


# round 11 item 4: the word-division guard of merge_staggered applied per
# witness (division_merge_ok); False keeps the 2.9.x guard
DIVISION_GUARD_PER_WITNESS = True
STAGGER_MAX_UNITS = 6
STAGGER_MAX_BASE = 6


def merge_staggered(units: list, toks: dict, base: str,
                    max_units: int = STAGGER_MAX_UNITS, max_base: int = STAGGER_MAX_BASE):
    """Merge runs of adjacent units in which two witnesses have the same text
    over the run but differ unit by unit: the same added (or omitted) words were
    placed at different points for different witnesses (vinaya-02: Ce and Se
    write out the same clause, Ce's copy one unit earlier). After the merge the
    witnesses with identical text share one reading. Runs span at most
    max_units units and max_base base words, and must be contiguous in every
    witness. Returns (units, number of merges)."""
    wits = list(units[0].spans) if units else []
    all_wits = wits

    def division_only(u):
        # a unit in which some witness differs from the base only in word
        # division (avipākan ti / avipākanti): a merge must not swallow it
        # (Kv: a division and a neighbouring omission became one 5-word
        # lexical entry)
        if base not in u.spans:
            return False
        bt = tuple(toks[base].keys[u.spans[base][0]:u.spans[base][1]])
        for w, (lo, hi) in u.spans.items():
            wt = tuple(toks[w].keys[lo:hi])
            if w != base and wt != bt and wt and bt and len(wt) != len(bt) and \
                    ortho_key("".join(wt)) == ortho_key("".join(bt)):
                return True
        return False

    def key(w, lo, hi):
        return ortho_key("".join(toks[w].keys[lo:hi]))

    def div_wits(u):
        # the witnesses that divide differently from the base in unit u
        if base not in u.spans:
            return set()
        bt = tuple(toks[base].keys[u.spans[base][0]:u.spans[base][1]])
        return {w for w, (lo, hi) in u.spans.items()
                if w != base and (wt := tuple(toks[w].keys[lo:hi])) != bt and wt and bt
                and len(wt) != len(bt) and ortho_key("".join(wt)) == ortho_key("".join(bt))}

    def base_equal(w, i, j):
        sp, bs = _window_span(units, i, j, w), _window_span(units, i, j, base)
        if sp is None or bs is None:
            return False
        a, b = tuple(toks[w].keys[sp[0]:sp[1]]), tuple(toks[base].keys[bs[0]:bs[1]])
        return a == b or (bool(a) and bool(b) and sandhi_equal(a, b))

    def division_merge_ok(i, j):
        # round 11, per witness: a merge may cross a division-only unit when it
        # makes another witness, one that differs from the base somewhere in
        # the window, ortho- or sandhi-equal to the base over the window
        # (SN 22.15: M/Be/Se 'aniccaṃ Yadaniccaṃ', Ee 'aniccam yad aniccaṃ'),
        # and every dividing witness keeps a reading sandhi-equal to the base
        # (its division stays a word-division reading, nothing is swallowed)
        divs = {w for k in range(i, j + 1) for w in div_wits(units[k])}
        if not all(base_equal(w, i, j) for w in divs):
            return False
        return any(w != base and w not in divs and base_equal(w, i, j) and any(
                   key(w, *units[k].spans[w]) != key(base, *units[k].spans[base])
                   for k in range(i, j + 1)) for w in all_wits)

    def has_pe(i, j):
        # the division guard does not apply inside a peyyāla window: the
        # merged entry is a peyyāla entry, nothing is swallowed into a lexical
        # one, and stopping there split a written-out formula into fragments
        # with spurious pairings (MN 9 Ce, 2.9.0-2.9.1)
        for w in all_wits:
            sp = _window_span(units, i, j, w)
            if sp and PEYYALA_TOKEN in toks[w].keys[sp[0]:sp[1]]:
                return True
        return False

    def varies(u):
        return len({tuple(toks[w].keys[lo:hi]) for w, (lo, hi) in u.spans.items()}) > 1

    out, i, merges = [], 0, 0
    while i < len(units):
        u = units[i]
        best = None
        blocked = False
        if varies(u):
            for j in range(i + 1, min(i + max_units, len(units))):
                v = units[j]
                if v.base[1] - u.base[0] > max_base:
                    break
                if any(_window_span(units, i, j, w) is None for w in all_wits):
                    break
                if DIVISION_GUARD_PER_WITNESS:
                    # a window that crossed a division-only unit without passing
                    # the guard stays guarded when it later reaches an
                    # abbreviation marker (otherwise the peyyāla exemption would
                    # let it swallow the division: MN 147 'vā ti' in 'vā ti
                    # Aniccaṃ bhante …pe…')
                    if any(division_only(units[k]) for k in range(i, j + 1)):
                        pe = has_pe(i, j)
                        if (not pe or blocked) and not division_merge_ok(i, j):
                            blocked = blocked or not pe
                            continue
                elif (division_only(v) or (j == i + 1 and division_only(u))) and not has_pe(i, j):
                    break
                if not varies(v):
                    continue
                whole = {w: key(w, *_window_span(units, i, j, w)) for w in wits}
                for x in range(len(wits)):
                    for y in range(x + 1, len(wits)):
                        a, b = wits[x], wits[y]
                        if whole[a] == whole[b] and any(
                                key(a, *units[k].spans[a]) != key(b, *units[k].spans[b])
                                for k in range(i, j + 1)):
                            best = j
                            break
                    if best is not None:
                        break
                if best is not None:
                    break
        if best is None:
            out.append(u)
            i += 1
            continue
        v = units[best]
        out.append(Unit((u.base[0], v.base[1]), {w: _window_span(units, i, best, w) for w in all_wits}))
        merges += 1
        i = best + 1
    return out, merges


SPLIT_MIN_SIM = 0.7
SPLIT_MIN_GAIN = 0.15


def merge_split_words(units: list, toks: dict, base: str,
                      min_sim: float = SPLIT_MIN_SIM, min_gain: float = SPLIT_MIN_GAIN):
    """Merge two adjacent units when, for some witness, one of them is a bare
    addition or omission and the other a differing pairing, and the two
    together match the base much better than the pairing alone: a compound
    divided differently or a sandhi (mn81 Ee kāḷāyapabhivattāni / Ce kalāya
    paṭibhastāni; Ee hetu-dhammehi / hetūhi dhammehi; Ee n' atth' ayyo /
    natthāyyā). The merged reading is then classified as one (word division,
    or lexical with the word_division feature) instead of an addition or
    omission plus a weak pairing. Returns (units, number of merges)."""
    wits = [w for w in (units[0].spans if units else {}) if w != base]

    def j(w, sp):
        return ortho_key("".join(toks[w].keys[sp[0]:sp[1]]))

    out, i, merges = [], 0, 0
    while i < len(units):
        u = units[i]
        if i + 1 < len(units):
            v = units[i + 1]
            hit = False
            for w in wits:
                for bare, pair in ((u, v), (v, u)):
                    b_b, w_b = bare.spans[base], bare.spans[w]
                    is_add = b_b[1] == b_b[0] and w_b[1] > w_b[0]
                    is_om = b_b[1] > b_b[0] and w_b[1] == w_b[0]
                    if not (is_add or is_om):
                        continue
                    bp, wp = j(base, pair.spans[base]), j(w, pair.spans[w])
                    if not bp or not wp or bp == wp:
                        continue
                    whole = _window_span(units, i, i + 1, w)
                    if whole is None:
                        continue
                    bw = ortho_key(j(base, u.spans[base]) + j(base, v.spans[base]))
                    ww = j(w, whole)
                    if similarity(bw, ww) >= min_sim and similarity(bw, ww) - similarity(bp, wp) >= min_gain:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                spans = {base: (u.spans[base][0], v.spans[base][1])}
                ok = True
                for w in wits:
                    sp = _window_span(units, i, i + 1, w)
                    if sp is None:
                        ok = False
                        break
                    spans[w] = sp
                if ok:
                    out.append(Unit((u.base[0], v.base[1]), spans))
                    merges += 1
                    i += 2
                    continue
        out.append(u)
        i += 1
    return out, merges


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def _truncated(x: str, y: str) -> bool:
    """One word is the other cut short (an abbreviated word: Ce Paṭṭhāna 'atthi' for
    'atthipaccayena', 'cittasamu' for 'cittasamuṭṭhānaṃ'): a strict prefix of at least
    three letters, with at least five letters missing."""
    s_, l_ = (x, y) if len(x) < len(y) else (y, x)
    return len(s_) >= 3 and len(l_) - len(s_) >= 5 and l_.startswith(s_)


# Inflectional endings (folded as ortho_key folds them: vowel length kept
# word-finally, nasals as 'm'). Morphological = the two words are the same
# stem with (different) endings from this list.
_ENDINGS = sorted(set("""
a ā i ī u ū e o am im um m
ena ehi ebhi asa ssa āya āyo āsu esu ānam inam unam nam smā mhā smim mhi asmā amhā
asmim amhi āni āhi ābhi iyo iyā iyam ito ato uhi ihi uno ino nā to tā tam
assā āyā āsam ānam esam isu usu ihi ubhi
ati anti asi atha āmi āma ate ante eti enti esi etha emi ema oti onti osi otha omi oma
āti ānti i imsu um si sī tha tham imha ittha imsu issati issanti essati essanti ssati
ssanti issāmi essāmi ssāmi issasi eyya eyyum eyyam eyyāsi eyyātha eyyāma eyyāmi
tu antu ntu hi tvā itvā tvāna ya tum itum ta itā itam anto antā antam ento entā entam
māno mānā mānam mānassa ino inā inam ī
""".split()), key=len, reverse=True)


def _light_fold(k: str) -> str:
    """ortho_key without the gemination fold (a doubled letter inside a word
    must not hide a misspelling such as pariññeyayaṃ / pariññeyyaṃ)."""
    k = _fold_nasal(k)
    k = _fold_length(k)
    return _fold_vb(_fold_retroflex(_fold_l(k)))


_ENDINGS_F = sorted({_light_fold(e) if len(e) > 1 else e for e in _ENDINGS}, key=len, reverse=True)


def _stems(w: str) -> set:
    out = {w}
    for e in _ENDINGS_F:
        if w.endswith(e) and len(w) - len(e) >= 2:
            out.add(w[:-len(e)])
    return out


def _morph(x: str, y: str, dpd: bool = False) -> bool:
    """Same stem, different ending: stripping an inflectional ending
    (_ENDINGS) from each word leaves the same stem (compared without the
    gemination fold). Stem-internal spellings (santuṭṭo/santuṭṭho,
    parisandeti/parisanneti) and misspellings (vattababo/vattabbo,
    pariññeyayaṃ/pariññeyyaṃ) are not morphological."""
    if x == y:
        return False
    if dpd:
        # DPD says they are forms of one word; the ending test only checks that
        # the forms share their first letters (not a suppletive or sandhi form)
        return x[:3] == y[:3]
    # stems compared with doubled letters folded (ubbillāvitā / ubbilāvino)
    return bool({_fold_gem(t) for t in _stems(x)} & {_fold_gem(t) for t in _stems(y)})


# Enclitic particles. Attached or dropped, they are not an ending.
_CLITICS_ATTACHED = ("api", "pi", "yeva", "ñeva", "eva", "va", "ca", "ce")
_CLITICS_FREE = _CLITICS_ATTACHED + ("ti", "iti", "hi", "nu", "kho", "su", "tu")
_CLITICS_DPD = ("nu", "su", "tu", "hi", "kho")
_PARTICLE_WORDS = set(_CLITICS_FREE) | {"vā", "na", "no", "mā", "ve", "va", "ce", "ca", "pi", "api", "ti"}
_VOWELS = "aāiīuūeo"


def _stem_key(w: str) -> str:
    """Comparison key of a stem left after removing clitics: folded spelling
    (without the gemination fold, so paṭicca is not paṭic+ca), and a final nasal of any kind
    (ṃ, m, n, ñ: the niggahīta before the clitic) as 'm'."""
    w = re.sub(r"[ṃmnñṅ]$", "m", w)
    return _fold_final_length(_light_fold(w))


def _clitic_parts(keys: tuple) -> list:
    """Possible (stem, clitics) splits of a reading: its letters without the
    enclitic particles at its end, split off sandhi-aware. A free-standing
    particle token (musā ti) is a clitic; an attached one is split off:
    mayampi, tañca, taññeva, taṃyeva, ājānīyeva (ājānīye+va), tasseva;
    quotative ti after a vowel (lengthened: sahetukāti, gacchatīti) or after
    n from the niggahīta (saddhammanti = saddhammaṃ ti). The unsplit reading
    comes first."""
    toks = list(keys)
    cl = []
    while len(toks) > 1 and toks[-1] in _CLITICS_FREE:
        cl.insert(0, toks.pop())
    out, todo = [], [("".join(toks), cl)]
    while todo:
        w, c = todo.pop(0)
        if (w, c) in out:
            continue
        out.append((w, c))
        if len(c) >= 3 or len(w) <= 3:
            continue
        for x in _CLITICS_ATTACHED:
            if w.endswith(x) and len(w) - len(x) >= 3:
                todo.append((w[:-len(x)], [x] + c))
        # ca + eva fused: adhammakammañceva = adhammakammaṃ ca eva
        if w.endswith("ceva") and len(w) > 7:
            todo.append((w[:-4], ["ca", "eva"] + c))
        if len(w) > 4 and re.search(r"(?:[āīūeo]|n)ti$", w):
            todo.append((w[:-2], ["ti"] + c))
        # particles attached only where the DPD analyses the word so (katamannu
        # = katamaṃ + nu): nu, su, tu, hi, kho
        if SPLITS is not None and len(keys) == 1:
            for x in _CLITICS_DPD:
                if w.endswith(x) and len(w) - len(x) >= 3 and any(
                        len(p) == 2 and p[1] == x for p in SPLITS(keys[0])):
                    todo.append((w[:-len(x)], [x] + c))
            # a short stem (up to four letters) with an attached particle where
            # the DPD deconstructor gives that split (yepi = ye + api, meti =
            # me + iti, teva = te + eva, ahudeva = ahu + eva, ceva = ca + eva):
            # the letter rule above needs a stem of three letters and misses
            # the sandhi consonant (R3-2). Longer forms keep the letter rules
            # (jānanti is not jānaṃ + iti)
            if w == keys[0]:
                for p in SPLITS(keys[0]):
                    if len(p) == 2 and 0 < len(p[0]) <= 4 and p[1] in _CLITICS_FREE:
                        todo.append((p[0], [p[1]] + c))
    return out


def _same_stem(a: str, b: str, allow_elision: bool = False) -> bool:
    """Stems equal after the folds (_stem_key), allowing the vowel lost or
    lengthened in clitic sandhi (tassa+eva -> tasseva); with allow_elision
    also a short final syllable lost before the quotative (sakkosi ti ->
    sakko'ti)."""
    a, b = _stem_key(a), _stem_key(b)
    if a == b:
        return True
    s_, l_ = (a, b) if len(a) < len(b) else (b, a)
    if len(l_) - len(s_) == 1 and l_.startswith(s_) and l_[-1] in _VOWELS:
        return True
    return (allow_elision and len(l_) - len(s_) == 2 and l_.startswith(s_)
            and l_[-1] in _VOWELS and l_[-2] not in _VOWELS and len(s_) >= 3)


def _particle_class(base: tuple, rdg: tuple):
    """A particle added, dropped, or exchanged (mayaṃ/mayampi, musā ti/musā,
    saddhammaṃ/saddhammanti, ajānīye ca/ājānīyeva, sahetukā cā/sahetukāti):
    (category, features) or None. Added -> addition, dropped -> omission,
    exchanged -> lexical; the feature 'particle' says the difference is an
    enclitic, not an ending."""
    norm = {"api": "pi", "eva": "va", "yeva": "va", "ñeva": "va", "iti": "ti"}
    found = same = None
    for sb, cb in _clitic_parts(base):
        for sr, cr in _clitic_parts(rdg):
            nb, nr = [norm.get(c, c) for c in cb], [norm.get(c, c) for c in cr]
            if not (cb or cr) or not _same_stem(sb, sr):
                continue
            if nb != nr:
                found = (nb, nr)
                break
            same = True      # the same particle in another sandhi form (taṃ yeva / taññeva)
        if found:
            break
    if not found:
        return ("word_division", ["word_division", "particle"]) if same else None
    # with the DPD: a one-word pair of two forms DPD knows is a particle
    # difference only if DPD analyses the longer form as
    # the shorter one plus a particle (mayampi = mayaṃ + api, saddhammanti =
    # saddhammaṃ + iti); otherwise it is an ending (gacchanti / gacchaṃ)
    if HEADWORDS is not None and len(base) == 1 and len(rdg) == 1:
        hb, hr = HEADWORDS(base[0]), HEADWORDS(rdg[0])
        if hb and hr:
            short, long_ = sorted((base[0], rdg[0]), key=len)
            parts = SPLITS(long_) if SPLITS is not None else ()
            if not any(len(p) == 2 and _stem_key(p[0]) == _stem_key(short) and p[1] in _CLITICS_FREE
                       for p in parts):
                return None
    nb, nr = found
    if nb[:len(nr)] == nr or nb[-len(nr):] == nr or not nr:
        return "omission", ["omission", "particle"]
    if nr[:len(nb)] == nb or nr[-len(nb):] == nb or not nb:
        return "addition", ["addition", "particle"]
    return "lexical", ["lexical", "particle"]


def _sandhi_consonant(x: str, y: str) -> bool:
    """The niggahīta and its sandhi consonant d before a vowel (yad / yaṃ,
    tad / taṃ, etad / etaṃ): one word written in two sandhi forms, not two
    endings (R3-2). (yan / yaṃ is already a nasal spelling.)"""
    if len(x) != len(y) or len(x) < 2 or x[:-1] != y[:-1]:
        return False
    return {x[-1], y[-1]} == {"d", "ṃ"} or {x[-1], y[-1]} == {"d", "m"}


def _soft_key(joined: str) -> str:
    """Joined letters with a final niggahīta dropped (evam eva / evamevaṃ)."""
    return ortho_key(re.sub(r"(?<=[aāiīuūeo])[ṃm]$", "", joined))


def _elided(x: str, y: str) -> bool:
    """One word is the other with its final vowel elided (ām' ayya / āma
    ayya): Pāli words end in a vowel or ṃ, so a key ending in another
    consonant has lost its vowel."""
    s_, l_ = (x, y) if len(x) < len(y) else (y, x)
    return (len(l_) - len(s_) == 1 and l_.startswith(s_) and l_[-1] in _VOWELS
            and s_[-1:] not in _VOWELS + "ṃ" and len(s_) >= 1)


# Morphology from the Digital Pāḷi Dictionary: a callable key -> set of
# headword ids (None if the form is unknown). Set by the collator
# (collate_nikaya.get_dpd); without it the ending list decides.
HEADWORDS = None
SPLITS = None


def _vowel_spelling(x: str, y: str) -> bool:
    """The forms differ only in one vowel e/i or o/u inside the word
    (desissāmi / desessāmi): a spelling of the stem or its formant, not a
    different ending."""
    if len(x) != len(y):
        return False
    diff = [i for i, (a, b) in enumerate(zip(x, y)) if a != b]
    return (len(diff) == 1 and diff[0] < len(x) - 2
            and {x[diff[0]], y[diff[0]]} in ({"e", "i"}, {"o", "u"}))


def _is_morph(x: str, y: str) -> bool:
    """Same word, different ending. With the DPD (HEADWORDS): both forms are
    known inflections sharing a headword; a form DPD does not know
    (paṭicci, a misspelling) is lexical. Without the DPD: the ending test
    (_morph). Stems of fewer than three letters never count."""
    if x == y or _vowel_spelling(x, y):
        return False
    if HEADWORDS is not None:
        if min(len(x), len(y)) < 2:
            return False
        hx, hy = HEADWORDS(x), HEADWORDS(y)
        if not hx or not hy:
            return False
        if min(len(x), len(y)) < 4:
            # short paradigm forms (pronouns yaṃ / ye): one headword, same first
            # letter, and neither a particle (ca / ce, ti / te are not one word)
            if x in _PARTICLE_WORDS or y in _PARTICLE_WORDS:
                return False
            return bool(hx & hy) and x[0] == y[0]
        return bool(hx & hy) and _morph(_light_fold(x), _light_fold(y), dpd=True)
    if min(len(x), len(y)) < 4:
        return False
    return _morph(_light_fold(x), _light_fold(y))


def _classify_around_peyyala(base: tuple, rdg: tuple):
    """A reading pair in which one side abbreviates (contains pe).

    The abbreviation marker and the words the other side writes out in its place
    are not a variant (category peyyala). But the words both sides have are
    compared as usual: the abbreviation must not hide a real difference
    (vacī-saṃkhārā pe / vacīsaṅkhārā ... is orthographic, not peyyāla). The pe
    tokens are removed, the remaining words aligned, and paired words classified;
    unpaired words are the written-out expansion. Returns the most significant
    category among the paired words (feature 'peyyala'), or peyyala if none."""
    B = tuple(t for t in base if t != PEYYALA_TOKEN)
    R = tuple(t for t in rdg if t != PEYYALA_TOKEN)
    if B == R or not B or not R:
        return "peyyala", (["expansion"] if B != R else [])
    worst, feats = None, []
    for a0, a1, b0, b1 in align_pair(list(B), list(R)):
        if a1 == a0 or b1 == b0:
            continue
        c, f = classify_reading(B[a0:a1], R[b0:b1])
        if c is None:
            continue
        jb_, jr_ = "".join(B[a0:a1]), "".join(R[b0:b1])
        if c != "peyyala" and jb_ != jr_ and (jb_.endswith(jr_) or jr_.endswith(jb_)
                                              or jb_.startswith(jr_) or jr_.startswith(jb_)):
            c, f = "peyyala", ["truncation"]   # the word cut by the abbreviation
        for x in [c] + list(f):
            if x not in feats:
                feats.append(x)
        if c == "peyyala":
            continue
        if worst is None or _RANK[c] < _RANK[worst]:
            worst = c
    if worst is None:
        return "peyyala", ["expansion"] + [x for x in feats if x == "truncation"]
    return worst, feats + ["peyyala"]


def classify_reading(base: tuple, rdg: tuple, allow_truncation: bool = True):
    """Classify a reading against the base reading (both tuples of token keys).

    Returns (category, features) or (None, []) if identical. Operational
    definitions (applied in this order):
      addition       base empty, reading not (peyyala if the reading is only a marker)
      omission       reading empty, base not (peyyala if the base is only a marker)
      peyyala        either side contains the abbreviation marker ``pe``
      word_division  same letters, different token boundaries; also allowed:
                     spelling conventions and vowel coalescence at the junction
                     (features name which)
      orthographic   same token boundaries, every token pair equal after the
                     spelling folds of ``ortho_key`` (features name which folds)
      morphological  same stem, different ending (``_morph`` on folded keys)
      lexical        any other difference
    """
    if base == rdg:
        return None, []
    if not base:
        if all(t == PEYYALA_TOKEN for t in rdg):
            return "peyyala", []
        return "addition", (["addition", "peyyala"] if PEYYALA_TOKEN in rdg else [])
    if not rdg:
        if all(t == PEYYALA_TOKEN for t in base):
            return "peyyala", []
        return "omission", (["omission", "peyyala"] if PEYYALA_TOKEN in base else [])
    if PEYYALA_TOKEN in base or PEYYALA_TOKEN in rdg:
        return _classify_around_peyyala(base, rdg)
    jb, jr = "".join(base), "".join(rdg)
    if jb == jr:
        return "word_division", ["word_division"]
    if len(base) == len(rdg) and all(ortho_key(x) == ortho_key(y) for x, y in zip(base, rdg)):
        feats = []
        for x, y in zip(base, rdg):
            if x != y:
                for f in ortho_features(x, y):
                    if f not in feats:
                        feats.append(f)
        return "orthographic", feats
    # the same letters (after the folds, or with sandhi at a junction) are word
    # division or spelling; only then can a particle be added or dropped
    if len(base) != len(rdg):
        if ortho_key(jb) == ortho_key(jr):
            return "word_division", ["word_division", "orthographic"]
        split, joined = (base, rdg) if len(base) > len(rdg) else (rdg, base)
        if sandhi_equal(split, joined):
            feats = ["word_division"]
            if ortho_key(jb) != ortho_key(jr):
                feats.append("sandhi")
            elif jb != jr:
                feats.append("orthographic")
            return "word_division", feats
        if _soft_key(jb) == _soft_key(jr):
            return "word_division", ["word_division", "niggahita"]
    elif ortho_key(jb) == ortho_key(jr):
        return "word_division", ["word_division", "orthographic"]
    pc = _particle_class(base, rdg)
    if pc:
        return pc
    if len(base) == len(rdg):
        worst, feats = None, []
        for x, y in zip(base, rdg):
            if x == y:
                continue
            ox, oy = ortho_key(x), ortho_key(y)
            if ox == oy:
                c = "orthographic"
            elif _elided(x, y):
                c = "word_division"
                if "elision" not in feats:
                    feats.append("elision")
            elif _sandhi_consonant(x, y):
                c = "orthographic"
                if "sandhi" not in feats:
                    feats.append("sandhi")
            elif allow_truncation and _truncated(x, y):
                c = "peyyala"
            elif _particle_class((x,), (y,)):
                c = _particle_class((x,), (y,))[0]
                if "particle" not in feats:
                    feats.append("particle")
            elif _is_morph(x, y):
                c = "morphological"
            else:
                c = "lexical"
            if c not in feats:
                feats.append(c)
            if c == "peyyala":
                continue
            if worst is None or _RANK[c] < _RANK[worst]:
                worst = c
        if worst is None:
            return "peyyala", ["truncation"]
        if "peyyala" in feats:
            feats = [x if x != "peyyala" else "truncation" for x in feats]
        return worst, feats
    c = "morphological" if _is_morph(jb, jr) else "lexical"
    return c, [c, "word_division"]


# ---------------------------------------------------------------------------
# DPD attestation (neutral annotation)
# ---------------------------------------------------------------------------

class DpdAnnotator:
    """Whether a token is a form known to the Digital Pāḷi Dictionary.

    Uses the DPD SQLite database's ``lookup`` table. Values:
      'form'     inflected form of a DPD headword (lookup.headwords non-empty)
      'sandhi'   known only as a sandhi compound (lookup.deconstructor)
      'variant'  listed by DPD only as a variant or spelling of a headword
      None       not in DPD
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"DPD database not found: {self.db_path}")
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT lookup_key, headwords != '' AND headwords != '[]', "
                "deconstructor != '' AND deconstructor != '[]', "
                "(variant != '' AND variant != '[]') OR (spelling != '' AND spelling != '[]') "
                "FROM lookup").fetchall()
            try:
                self.version = conn.execute(
                    "SELECT value FROM db_info WHERE key IN ('dpd_release_version','release_version') "
                    "LIMIT 1").fetchone()
                self.version = self.version[0] if self.version else None
            except sqlite3.Error:
                self.version = None
        finally:
            conn.close()
        self._map = {}
        for key, hw, dec, var in rows:
            k = key.replace("ṁ", "ṃ")
            self._map[k] = "form" if hw else ("sandhi" if dec else ("variant" if var else None))
        if not self._map:
            raise ValueError(f"DPD database {self.db_path} has an empty lookup table")

    def __call__(self, key: str):
        return self._map.get(key)


# ---------------------------------------------------------------------------
# Collation of one text
# ---------------------------------------------------------------------------

def _page_at(page_breaks, idx):
    """Label of the last page break at or before token idx."""
    if not page_breaks:
        return None
    pos = [p for p, _ in page_breaks]
    k = bisect_left(pos, idx + 1) - 1
    return page_breaks[k][1] if k >= 0 else None


def collate_tokens(toks: dict, base: str = "pts", dpd=None, sc_segments=None,
                   page_prefix: str = "", neighbours: Optional[dict] = None,
                   hub: Optional[str] = None, sc_heading=None, dense_abbreviation: bool = False,
                   next_title=None) -> dict:
    """Collate the token streams of the available witnesses.

    toks: witness -> Tokens (only witnesses that exist for this text).
    dpd: optional callable key -> attestation (DpdAnnotator).
    sc_segments: optional list mapping each SC token index to its segment id.
    sc_heading: optional (mask, gaps) from the SC HTML markup: mask[i] True when SC
    token i is in a heading or uddāna segment; gaps the SC token positions where
    an uncollated SC title stood (see _markup_heading).
    neighbours: optional {witness: (prev_tail_keys, next_head_keys)}, the last and
    first words of the neighbouring units in each witness (incl. the base), used
    to recognize unit-boundary slips (see _boundary_slips).
    Returns {'apparatus': [...], 'stats': {...}, 'alignment': {...}}.
    """
    if base not in toks:
        raise ValueError(f"base witness {base!r} missing")
    witnesses = [w for w in WITNESSES if w in toks]
    others = [w for w in witnesses if w != base]
    n = len(toks[base])
    links, diag = {}, {}
    use_hub = hub is not None and hub in toks and hub != base
    unit_starts = None
    if use_hub and hub == "sc" and sc_segments is not None and len(sc_segments) == len(toks[hub]):
        units = [x.split(":")[0] for x in sc_segments]
        unit_starts = [i for i in range(len(units)) if i == 0 or units[i] != units[i - 1]]
    links_pre = {}
    displaced = displaced_add = 0
    para_starts = None
    if sc_segments is not None and "sc" in toks and len(sc_segments) == len(toks["sc"]):
        para_starts = paragraph_starts(sc_segments)
    if use_hub:
        hub_ps = PairStats()
        # base<->hub keeps the global aligner: the PTS edition abbreviates so much
        # that greedy segment anchoring drifts (tested: identity 0.85 -> 0.13)
        l_bh = align_pair(toks[base].keys, toks[hub].keys, hub_ps)
    for w in others:
        ps = PairStats()
        if use_hub and w == hub:
            links[w], ps = l_bh, hub_ps
        elif use_hub:
            hk, wk = toks[hub].keys, toks[w].keys
            l_hw = align_pair(hk, wk, ps)
            if unit_starts:
                # unit-anchored alignment where it pairs more identical words
                # (it repairs Se Yamaka: identity with M 0.54 -> 0.94)
                l_u = unit_anchored_align(hk, unit_starts, wk)

                def _ident(L):
                    return sum(1 for a0, a1, b0, b1 in L if a1 - a0 == 1 and b1 - b0 == 1 and hk[a0] == wk[b0])
                if _ident(l_u) > _ident(l_hw):
                    l_hw = l_u
            links[w] = compose_links(l_bh, l_hw, n, len(toks[hub]), len(toks[w]))
        else:
            links[w] = align_pair(toks[base].keys, toks[w].keys, ps)
        reanchored = {}
        if (w != "sc" and "sc" in toks and base != "sc" and para_starts
                and len(toks[w]) and len(toks["sc"])):
            # drift repair: the witness aligned with M piecewise between M's
            # paragraphs (anchored on SC segment boundaries), composed with
            # base<->M, wherever that pairs more identical words
            bk, wk, hk = toks[base].keys, toks[w].keys, toks["sc"].keys
            l_bm = l_bh if use_hub and hub == "sc" else links.get("sc")
            if l_bm is None:
                l_bm = align_pair(bk, hk)
            cand = compose_links(l_bm, unit_anchored_align(hk, para_starts, wk), n, len(hk), len(wk))
            links_pre[w] = links[w]
            links[w], taken = merge_best(links[w], cand, bk, wk)
            if taken:
                b2m = {}
                for a0, a1, h0, h1 in l_bm:
                    if a1 > a0 and h1 > h0:
                        for a in range(a0, a1):
                            b2m[a] = h0
                for start, gain in taken:
                    h = b2m.get(start)
                    if h is None:
                        h = next((b2m[a] for a in range(start, start + 50) if a in b2m), None)
                    unit = sc_segments[h].split(":")[0] if h is not None and h < len(sc_segments) else "?"
                    reanchored[unit] = reanchored.get(unit, 0) + gain
        links[w], nrep = repair_displaced(links[w], toks[base].keys, toks[w].keys)
        displaced += nrep
        # the same for words the witness adds: seen from the witness, its
        # unpaired words are a run the base 'lacks' here and has verbatim a
        # little way off (an expansion placed at the wrong copy of a formula)
        sw, nrep2 = (repair_displaced(_swap(links[w]), toks[w].keys, toks[base].keys)
                     if DISPLACED_ADDITIONS else (None, 0))
        if nrep2:
            links[w] = _swap(sw)
            displaced_add += nrep2
        identical = pairs = merges = low = 0
        for a0, a1, b0, b1 in links[w]:
            if a1 - a0 == 1 and b1 - b0 == 1:
                pairs += 1
                x, y = toks[base].keys[a0], toks[w].keys[b0]
                if x == y:
                    identical += 1
                elif similarity(x, y) < 0.5:
                    low += 1
            elif a1 > a0 and b1 > b0:
                merges += 1
        deleted = sum(1 for a0, a1, b0, b1 in links[w] if a1 > a0 and b1 == b0)
        inserted = sum(1 for a0, a1, b0, b1 in links[w] if a1 == a0 and b1 > b0)
        diag[w] = {
            "tokens": len(toks[w]),
            "identical_rate": round(identical / n, 4) if n else 0.0,
            "pairs": pairs, "identical": identical, "merges": merges,
            "low_similarity_pairs": low, "base_unpaired": deleted,
            "witness_unpaired": inserted,
            "unanchored_base_tokens": ps.unanchored_tokens,
        }
        if reanchored:
            diag[w]["reanchored_identical_gain"] = sum(reanchored.values())
            diag[w]["reanchored_units"] = dict(sorted(reanchored.items(), key=lambda x: -x[1]))

    low_units = _low_identity_units(toks, base, links, links_pre, sc_segments) \
        if para_starts and "sc" in links else []
    units = build_units(base, toks, links)
    units, staggered = merge_staggered(units, toks, base)
    units, split_words = merge_split_words(units, toks, base)
    units, line_units = merge_dissimilar_runs(units, toks, base)

    apparatus = []
    n_units = len(units)
    varying = 0
    for u in units:
        keys = {w: tuple(toks[w].keys[lo:hi]) for w, (lo, hi) in u.spans.items()}
        if len(set(keys.values())) == 1:
            continue
        varying += 1
        apparatus.append(_entry(u, keys, toks, base, witnesses, dpd, sc_segments,
                                page_prefix))
    _peyyala_runs(apparatus, base)
    truncations_undone = 0 if dense_abbreviation else _truncation_needs_marker(apparatus)
    peyyala_contiguous = _peyyala_contiguous(apparatus, toks, base)
    slips = _boundary_slips(apparatus, n, base, neighbours) if neighbours else []
    apparatus = [e for e in apparatus if not e.get("_slip_only")]
    unit_end = []     # entries after M's last word: per-reading rule (_unit_end_heading)
    for e in apparatus:
        m = _markup_heading(e, sc_heading) if sc_heading is not None else None
        if m == UNIT_END:
            e["_unit_end"] = True
            unit_end.append(e)
        elif m:
            e["heading"] = True
            e["heading_by"] = "markup"
        elif _title_words_apply(e, sc_heading) and _is_heading(e):
            e["heading"] = True
            e["heading_by"] = "title_words"
    # titles at the unit end: M's own heading words there (by the markup), the
    # next unit's title, and the base words of the next-title run
    titles = [_strip_title_ending("".join(r.get("_keys") or ())) for e in unit_end
              for r in e["readings"] if "sc" in r["wits"] and r.get("_keys")]
    if next_title:
        run = _next_title_run(apparatus, n, next_title)
        if run:
            titles.append(_strip_title_ending("".join(next_title)))
            titles.append(_strip_title_ending("".join(
                k for e in reversed(run) for r in e["readings"] if r.get("base")
                for k in (r.get("_keys") or ()))))
        unit_end += [e for e in run if not any(e is x for x in unit_end)]
    # a witness that writes out an abbreviation at the unit end (peyyāla
    # readings there) has its other text there counted as the same expansion
    pey_wits = {w for e in unit_end for r in e["readings"]
                if r.get("category") == "peyyala" and r.get("_keys") for w in r["wits"]}
    # round 11: such text is counted only when it expands text of the unit (most
    # of the witness's unit-end words occur in the base or another witness)
    # (each witness's words before the unit-end entries: its own title or
    # colophon there is no evidence)
    def _cut(w):
        starts = [(e["pts"][0] if w == base else e.get("loc", {}).get(w, (len(toks[w]),))[0])
                  for e in unit_end]
        return min(starts, default=len(toks[w]))
    unit_keys = {w: {ortho_key(k) for k in toks[w].keys[:_cut(w)] if k} for w in witnesses} \
        if unit_end else None
    wit_words = defaultdict(list)
    for e in unit_end:
        for r in e["readings"]:
            keys = r.get("_keys")
            if r.get("base") or r.get("boundary_slip") or not keys or "sc" in r["wits"] \
                    or _unit_end_paratext(keys):
                continue
            if r.get("category") == "peyyala" or set(r["wits"]) <= pey_wits:
                for w in r["wits"]:
                    wit_words[w].extend(keys)
    for e in unit_end:
        e.pop("_unit_end", None)
        if _unit_end_heading(e, titles, pey_wits, unit_keys, wit_words):
            e["heading"] = True
            e["heading_by"] = "markup"
        else:
            e.pop("heading", None)
            e.pop("heading_by", None)
    editorial_notes = _editorial_note_readings(apparatus)
    apparatus = _merge_omission_runs(apparatus, base)
    duplicate_readings = sum(_merge_duplicate_readings(e, len(witnesses)) for e in apparatus)
    for e in apparatus:
        _recategorize_after_merge(e)
    # entries left with no counted reading (all boundary slips) are slips
    slips += [e for e in apparatus if e["category"] is None and not e.get("heading")]
    apparatus = [e for e in apparatus if e["category"] is not None or e.get("heading")]
    for e in apparatus + slips:
        e.pop("_slip_only", None)
        for r in e["readings"]:
            r.pop("_keys", None)
    for i, e in enumerate(apparatus, 1):
        e["n"] = i
    base_gaps = mark_base_gaps(apparatus, base)
    stats = _stats(apparatus, base, witnesses, n, n_units, varying)
    stats["base_gap_entries"] = base_gaps
    stats["boundary_slips_suppressed"] = len(slips)
    stats["editorial_note_readings"] = editorial_notes
    stats["staggered_units_merged"] = staggered
    stats["duplicate_readings_merged"] = duplicate_readings
    stats["peyyala_contiguous_readings"] = peyyala_contiguous
    stats["truncations_without_marker_reclassified"] = truncations_undone
    stats["displaced_formula_repairs"] = displaced
    stats["displaced_addition_repairs"] = displaced_add
    stats["split_word_units_merged"] = split_words
    stats["line_units_merged"] = line_units
    stats["boundary_slip_readings_flagged"] = sum(
        1 for e in apparatus for r in e["readings"] if r.get("boundary_slip"))
    stats["boundary_slip_witnesses_in_merged_readings"] = sum(
        len(r.get("slip_wits") or ()) for e in apparatus for r in e["readings"])
    if low_units:
        stats["low_identity_units"] = low_units
    return {"apparatus": apparatus, "stats": stats, "alignment": diag,
            "witnesses": witnesses, "base": base, "boundary_slips": slips}


def witness_category(r, w):
    """The category of reading `r` for witness `w`: None for the base reading
    and for a boundary-slip witness (not counted), 'peyyala' for a witness in
    'expansion_wits' (the words are an abbreviation effect for it), else the
    reading's category. After the duplicate-reading merge one reading can
    stand for witnesses with different statuses; this is the per-witness view
    that the statistics use."""
    if r.get("base") or r.get("boundary_slip") or w in (r.get("slip_wits") or ()):
        return None
    if w in (r.get("expansion_wits") or ()):
        return "peyyala"
    return r.get("category")


def _per_witness_status(x):
    """{witness: (category, slipped)} of one (possibly already merged) reading."""
    exp = set(x.get("expansion_wits") or ())
    slip = set(x.get("slip_wits") or ())
    return {w: ("peyyala" if w in exp else x.get("category"),
                bool(x.get("boundary_slip")) or w in slip) for w in x["wits"]}


def _merge_duplicate_readings(e, n_av: int) -> int:
    """One reading per text (schema invariant). The peyyāla rules decide per
    witness, so one text can end up in two readings (Ce's 'kho me' an
    expansion, Be's the same words an addition). Their witnesses are merged
    into one reading that keeps each witness's status:

    - 'expansion_wits': witnesses for which the words are a peyyāla effect
      (their own reading was classed peyyala); they count as peyyāla, not
      under the reading's category;
    - 'slip_wits': witnesses for which the reading is a boundary slip (not
      counted); when every witness slipped, the reading is boundary_slip;
    - 'category': the most significant non-peyyāla category of the counted
      (non-slip) witnesses, as for entries; peyyala if they are all
      abbreviation effects.

    A non-base reading with the base text joins the base reading. Returns the
    number of readings merged."""
    by_text, out, merged = {}, [], 0
    status = {}
    for r in e["readings"]:
        t = r["text"]
        if t in by_text:
            keep = by_text[t]
            merged += 1
            if keep.get("base"):
                keep["wits"] = sorted(set(keep["wits"]) | set(r["wits"]), key=WITNESSES.index)
                continue
            st = status.setdefault(id(keep), _per_witness_status(keep))
            st.update(_per_witness_status(r))
            feats = []
            for x in (keep, r):
                for f in (x.get("features") or []):
                    if f not in feats:
                        feats.append(f)
            if feats:
                keep["features"] = feats
            keep["wits"] = sorted(set(keep["wits"]) | set(r["wits"]), key=WITNESSES.index)
            # the same words at the same place: a heading for one witness is a
            # heading for all
            if r.get("heading"):
                keep["heading"] = True
            counted = [c for c, sl in st.values() if c and not sl]
            keep["category"] = _primary(counted) or _primary([c for c, _ in st.values() if c])
            slipped = [w for w, (_, sl) in st.items() if sl]
            for k in ("boundary_slip", "slip_wits", "expansion_wits"):
                keep.pop(k, None)
            if slipped and len(slipped) == len(st):
                keep["boundary_slip"] = True
            elif slipped:
                keep["slip_wits"] = sorted(slipped, key=WITNESSES.index)
            if keep["category"] != "peyyala":
                exp = [w for w, (c, sl) in st.items() if c == "peyyala" and not sl]
                if exp:
                    keep["expansion_wits"] = sorted(exp, key=WITNESSES.index)
            keep.pop("singular", None)
            if len(keep["wits"]) == 1 and n_av >= 3:
                keep["singular"] = True
            continue
        by_text[t] = r
        out.append(r)
    if merged:
        e["readings"] = out
        _recategorize(e)
    return merged


def _recategorize(e):
    cats = [r["category"] for r in e["readings"]
            if not r.get("base") and not r.get("boundary_slip") and not r.get("heading")]
    if not cats and e.get("heading"):
        # a heading entry whose readings are all heading (or slip) readings keeps
        # the category of those readings (never null; 724 entries at the first
        # 2.9.4 run, where the per-reading unit-end rule flags every reading)
        cats = [r["category"] for r in e["readings"] if not r.get("base") and r.get("category")]
    e["categories"] = sorted(set(cats), key=lambda c: _RANK[c])
    e["category"] = _primary(cats)


def _recategorize_after_merge(e):
    """_recategorize after the duplicate-reading merge, except that a heading
    entry whose readings are all heading readings keeps the category it had
    (otherwise it would be left with none; 225 such entries at 2.9.2)."""
    prev = (e.get("category"), e.get("categories"))
    _recategorize(e)
    if e["category"] is None and e.get("heading") and prev[0] is not None:
        e["category"], e["categories"] = prev


def _primary(cats):
    """Entry category: the most significant non-peyyāla category of its readings;
    peyyala only if every differing reading is an abbreviation effect."""
    real = [c for c in cats if c != "peyyala"]
    if real:
        return min(real, key=lambda c: _RANK[c])
    return "peyyala" if cats else None


PEYYALA_WINDOW = 8          # a marker this many base words from the entry
PEYYALA_WIDE_WINDOW = 30    # for written-out or omitted passages of 4+ words


def _base_mark_adjacent(e, marks, base, reach=2):
    """The base has its abbreviation marker within `reach` words of the entry
    (the 'cakkh. …pe… ca' / 'cakkhāyatanañca' case), not merely somewhere in
    the window (sn22.85 Ee 'ham āvuso' / Se 'ahamāvuso' is a word division)."""
    return any(base in ws and m0 - e["pts"][1] <= reach and e["pts"][0] - m1 <= reach
               for m0, m1, ws in marks)


def _marker_positions(app) -> list:
    return sorted(e["pts"][0] for e in app
                  if any(PEYYALA_TOKEN in (r.get("_keys") or ()) for r in e["readings"]))


def _near_marker(e, mk, window) -> bool:
    import bisect
    k = bisect.bisect_left(mk, e["pts"][0] - window)
    return k < len(mk) and mk[k] <= e["pts"][1] + window


def _elided_keys(*texts) -> set:
    """Keys of the words written with an elision apostrophe (idh', tatth')."""
    return {k for t in texts for w in (t or "").split() if re.search(r"[^\W\d_]['’]", w)
            for k in tokenize_witness(w, "pts").keys}


def _evident_truncation(base_keys, rdg_keys, elided=frozenset()) -> bool:
    """A cut that is evidently an abbreviation even without a marker: the
    shorter word ends in a consonant other than ṃ (no Pāli word does: PTS
    'thullaccayāp' for 'thullaccayāpattikkhandhena), or the longer is the
    shorter plus 'nidānaṃ' (the nidāna formula abbreviated to its place name:
    'Sāvatthi' / 'Sāvatthinidānaṃ'). Not a final m or n (the sandhi forms
    idam, yam, pasaṭam before a vowel) and not a word written with an elision
    apostrophe (idh', tatth'; `elided`), which end in a consonant without
    being cut (R3-5)."""
    for x, y in zip(base_keys, rdg_keys):
        if x == y:
            continue
        s_, l_ = (x, y) if len(x) < len(y) else (y, x)
        if not l_.startswith(s_[:3]):
            continue
        if s_ and s_[-1] not in "aāiīuūeoṃmn" and l_.startswith(s_) and s_ not in elided:
            return True
        if l_.endswith("nidānaṃ") and _stem_key(l_[:-len("nidānaṃ")]) == _stem_key(s_):
            return True
    return False


def _truncation_needs_marker(app) -> int:
    """A word cut short counts as an abbreviation (peyyāla, feature
    'truncation') only in the densely abbreviated books (Yamaka, Paṭṭhāna;
    collate_tokens(dense_abbreviation=True)) or with a marker at most
    PEYYALA_WINDOW base words away; elsewhere it is classified as an ordinary
    reading (paññā / paññāpanaṃ is lexical, pātur / pāturahosi word division).
    Returns the number of readings reclassified."""
    mk = _marker_positions(app)
    n = 0
    for e in app:
        if _near_marker(e, mk, PEYYALA_WINDOW):
            continue
        base_r = next(r for r in e["readings"] if r.get("base"))
        changed = False
        for r in e["readings"]:
            if r.get("category") == "peyyala" and "truncation" in (r.get("features") or []) \
                    and r.get("_keys") is not None and not _evident_truncation(
                        base_r["_keys"], r["_keys"], _elided_keys(base_r.get("text"), r.get("text"))):
                cat, feats = classify_reading(base_r["_keys"], r["_keys"], allow_truncation=False)
                if cat:
                    r["category"] = cat
                    if feats and feats != [cat]:
                        r["features"] = feats
                    else:
                        r.pop("features", None)
                    n += len(r["wits"])
                    changed = True
        if changed:
            _recategorize(e)
    return n


PEYYALA_OWN_REACH = 3


def _split_reading(e, r, hit, cat):
    """Replace reading r of entry e by its part for the witnesses in hit,
    recategorized peyyala (features [cat, 'expansion']), and the rest."""
    rest = [w for w in r["wits"] if w not in hit]
    i = e["readings"].index(r)
    new = [dict(r, wits=list(hit), category="peyyala", features=[cat, "expansion"])]
    if rest:
        new.append(dict(r, wits=rest))
    e["readings"][i:i + 1] = new


def _peyyala_contiguous(app, toks, base="pts", reach=PEYYALA_OWN_REACH):
    """Abbreviation seen from each witness's own text (DN 1, MN 119, MN 12,
    SN 44.7): an omission or addition by a witness is peyyāla
      - if that witness has the marker in its own text within `reach` words of
        the reading (it abbreviates right there), or, for an addition, the
        base has its marker within `reach` words, or the addition is a passage
        of 4+ words and another witness has its marker there;
      - or if the entry touches (at most one base word away) an entry in which
        the same witness's reading is already peyyāla (the next words of the
        same written-out or abbreviated stretch).
    Returns the number of readings recategorized."""
    def own_mark(w, e):
        lo, hi = e["pts"] if w == base else e["loc"].get(w, (None, None))
        if lo is None:
            return False
        k = toks[w].keys
        return PEYYALA_TOKEN in k[max(0, lo - reach):min(len(k), hi + reach)]

    def peyyala_wits(e):
        return {w for r in e["readings"] if r.get("category") == "peyyala" for w in r["wits"]}

    n = 0
    for e in app:
        for r in list(e["readings"]):
            cat = r.get("category")
            if cat not in ("omission", "addition") or r.get("heading") or r.get("boundary_slip"):
                continue
            hit = [w for w in r["wits"] if w != base and own_mark(w, e)]
            if cat == "addition" and not hit and any(
                    rr.get("_keys") and all(k == PEYYALA_TOKEN for k in rr["_keys"])
                    for rr in e["readings"] if rr is not r):
                # where the base has nothing, another witness has only its marker:
                # this witness writes out what that one abbreviates (SN 19.17
                # Ce 'So tassa kammassa vipākena …' against M '…pe…')
                hit = [w for w in r["wits"] if w != base]
            if cat == "addition" and not hit:
                # written out where the base abbreviates, or a passage (4+ words)
                # written out where another witness abbreviates; a single added
                # word next to another witness's marker stays an addition
                others = [x for rr in e["readings"] if rr is not r for x in rr["wits"]]
                if own_mark(base, e) or (len(r["_keys"]) >= 4 and any(own_mark(x, e) for x in others)):
                    hit = [w for w in r["wits"] if w != base]
            if hit:
                _split_reading(e, r, hit, cat)
                n += len(hit)
    # a written-out passage split over several addition entries at one base
    # gap (Ce 'So' | 'tassa' | 'kammassa vipākena …'): 4+ added words in all,
    # with a marker within PEYYALA_WIDE_WINDOW base words, are one expansion
    import bisect
    mk = sorted(e["pts"][0] for e in app if any(PEYYALA_TOKEN in r["_keys"] for r in e["readings"]))
    i = 0
    while i < len(app):
        j = i
        while j + 1 < len(app) and app[j + 1]["pts"] == app[i]["pts"] and app[i]["pts"][0] == app[i]["pts"][1]:
            j += 1
        if j > i:
            p = app[i]["pts"][0]
            k = bisect.bisect_left(mk, p - PEYYALA_WIDE_WINDOW)
            if k < len(mk) and mk[k] <= p + PEYYALA_WIDE_WINDOW:
                words = {}
                for e in app[i:j + 1]:
                    for r in e["readings"]:
                        if r.get("category") == "addition":
                            for w in r["wits"]:
                                words[w] = words.get(w, 0) + len(r["_keys"])
                long_w = {w for w, nw in words.items() if nw >= 4 and w != base}
                for e in app[i:j + 1]:
                    for r in list(e["readings"]):
                        if r.get("category") == "addition":
                            hit = [w for w in r["wits"] if w in long_w]
                            if hit:
                                _split_reading(e, r, hit, "addition")
                                n += len(hit)
        i = j + 1
    mk_all = _marker_positions(app)
    changed = True
    while changed:
        changed = False
        for i, e in enumerate(app):
            # no chaining beyond the documented window from an actual marker
            if not _near_marker(e, mk_all, PEYYALA_WIDE_WINDOW):
                continue
            near = [app[j] for j in (i - 1, i + 1) if 0 <= j < len(app)
                    and (app[j]["pts"][0] - e["pts"][1] <= 1 if j > i else e["pts"][0] - app[j]["pts"][1] <= 1)]
            pw = set().union(*[peyyala_wits(x) for x in near]) if near else set()
            if not pw:
                continue
            for r in list(e["readings"]):
                if r.get("category") in ("omission", "addition") and not r.get("heading"):
                    hit = [w for w in r["wits"] if w in pw and w != base]
                    if hit:
                        _split_reading(e, r, hit, r["category"])
                        n += len(hit)
                        changed = True
    for e in app:
        _recategorize(e)
    return n


def _peyyala_runs(app, base="pts"):
    """Abbreviation against written-out text is not an omission or addition.

    The abbreviating witnesses for an entry are those with the abbreviation
    marker in an entry at most PEYYALA_WINDOW base words away. An omission by
    a witness that abbreviates there, and an addition by a witness while some
    other witness abbreviates there, are the two sides of one abbreviation: they are
    recategorized as peyyala (feature 'expansion'). Other readings keep their
    category, so an abbreviation never hides a real difference."""
    # the abbreviating witnesses for an entry are those with the marker in an
    # entry at most PEYYALA_WINDOW base words away from it (not anywhere in a
    # chain of nearby entries: sn22.85, sn48.10, an10.195 had no marker near)
    import bisect
    marks = [(e["pts"][0], e["pts"][1], {w for r in e["readings"] if PEYYALA_TOKEN in r["_keys"]
                                         for w in r["wits"]}) for e in app]
    marks = [m for m in marks if m[2]]
    starts = [m[0] for m in marks]
    longest = max((m[1] - m[0] for m in marks), default=0)
    runs = []
    for e in app:
        lo = bisect.bisect_left(starts, e["pts"][0] - PEYYALA_WIDE_WINDOW - longest)
        ab, wide = set(), set()
        for m0, m1, ws in marks[lo:]:
            if m0 - e["pts"][1] > PEYYALA_WIDE_WINDOW:
                break
            if e["pts"][0] - m1 <= PEYYALA_WIDE_WINDOW:
                wide |= ws
                if m0 - e["pts"][1] <= PEYYALA_WINDOW and e["pts"][0] - m1 <= PEYYALA_WINDOW:
                    ab |= ws
        runs.append(([e], ab, wide))
    for run, abbrev, wide in runs:
        if not wide:
            continue
        for e in run:
            new_readings, changed = [], False
            for r in e["readings"]:
                cat = r.get("category")
                if cat in ("lexical", "morphological") and base in abbrev and _base_mark_adjacent(e, marks, base):
                    # a word written out where the base abbreviates it and keeps only
                    # its ending or beginning (PTS 'cakkh. ca' / 'cakkhāyatanañca')
                    jb = "".join(next(x for x in e["readings"] if x.get("base"))["_keys"])
                    jr = "".join(r["_keys"])
                    hit = list(r["wits"]) if jb and len(jr) - len(jb) >= 4 and (jr.endswith(jb) or jr.startswith(jb)) else []
                elif cat == "omission":
                    nb = len(next(x for x in e["readings"] if x.get("base"))["_keys"])
                    hit = [w for w in r["wits"] if w in (wide if nb >= 4 else abbrev)]
                elif cat == "addition":
                    # written out here while another witness (the base or not)
                    # abbreviates nearby
                    # (a single added word next to another edition's abbreviation
                    # is still an addition; a written-out passage is not). A
                    # written-out passage of 4+ words may lie up to
                    # PEYYALA_WIDE_WINDOW words from the marker it expands.
                    long = len(r["_keys"]) >= 4
                    others = (wide if long else abbrev) - set(r["wits"])
                    hit = list(r["wits"]) if (base in others or (others and long)) else []
                else:
                    hit = []
                rest = [w for w in r["wits"] if w not in hit]
                if hit:
                    changed = True
                    new_readings.append(dict(r, wits=hit, category="peyyala",
                                             features=[cat, "expansion"]))
                if rest:
                    new_readings.append(dict(r, wits=rest) if hit else r)
            if changed:
                e["readings"] = new_readings
                _recategorize(e)


_HEADING_WORD_RE = re.compile(
    # title words only; ordinals (paṭhamaṃ jhānaṃ, dutiyaṃ pi), suttanto, and
    # samattaṃ are ordinary words of running text and are never title evidence
    r"(?:vaggo|vaggā|vaggaṃ|vaggassa|vagge|suttaṃ|suttāni|uddānaṃ|uddānagāthā|"
    r"niṭṭhito|niṭṭhitā|niṭṭhitaṃ|paṇṇāsako|paṇṇāsakaṃ|"
    r"nipāto|saṃyuttaṃ|bhāṇavāro|bhāṇavāraṃ|peyyālo|jātakaṃ|[aā]padānaṃ)$")


def _is_title_reading(keys) -> bool:
    """A title reading: a title word that ends the reading or stands after its
    first word (a title is 'X-suttaṃ', 'X vaggo', 'X niṭṭhitaṃ'; 'Suttaṃ
    geyyaṃ veyyākaraṇaṃ …' begins a list in running text)."""
    keys = list(keys)
    return any(_HEADING_WORD_RE.search(k) for k in (keys if len(keys) == 1 else keys[1:]))


def _markup_heading(e, sc_heading) -> bool:
    """Heading or uddāna by the SuttaCentral HTML markup, projected through the
    alignment: the entry's M span lies wholly in heading/uddāna segments
    (endsutta, endvagga, uddāna verses, h1-h6, header), or M has nothing there
    and the place is an uncollated SC title (gap, including the end of the
    unit) or touches a heading word of M. Entries whose M span is partly heading, or that have no M, fall
    back to the title-word rule (_is_heading)."""
    mask, gaps = sc_heading
    loc = e.get("loc", {}).get("sc")
    if loc is None or not mask:
        return False
    lo, hi = loc
    # the end of the unit: from here on M has only heading words (its colophon,
    # 'Pañcamaṃ') or nothing; the other witnesses' text is judged per reading
    # (_unit_end_heading): Ce's written-out ending is not a title because
    # another witness's title stands at the same place (R3-3)
    at_end = all(mask[lo:])
    if hi > lo:
        return (UNIT_END if at_end else True) if all(mask[lo:hi]) else False
    # M has nothing here: a title position if an uncollated SC title stood
    # here, or the place touches a heading word of M (just before or after it)
    if not (lo in gaps or (lo < len(mask) and mask[lo]) or (0 < lo <= len(mask) and mask[lo - 1])):
        return False
    base_r = next(r for r in e["readings"] if r.get("base"))
    if not base_r.get("_keys"):
        return UNIT_END if at_end else True
    # the base has text here and no witness has anything: the base's own title
    # or uddāna at a title position (AN 3.183-352: Ee prints the nipāta's vagga
    # uddānas after the last sutta, where M has only its colophon)
    if all(not r.get("_keys") for r in e["readings"] if not r.get("base")):
        return True
    # two or more base words that M lacks at a title position: title or uddāna
    # material (Ce may print the same uddāna there); a single short base word
    # (the quotative 'ti' M attaches to the last word) keeps the per-reading rule
    m_empty = any(not r.get("_keys") and "sc" in r["wits"] for r in e["readings"])
    if m_empty and (len(base_r["_keys"]) >= 2 or len("".join(base_r["_keys"])) > 4):
        return UNIT_END if at_end else True
    # the base has text here: only the readings the other witnesses insert at the
    # title position are titles; omissions of the base text keep their category
    flagged = False
    for r in e["readings"]:
        if not r.get("base") and r.get("_keys") and not set(base_r["_keys"]) <= set(r["_keys"]):
            r["heading"] = True
            flagged = True
    if flagged:
        if not [r for r in e["readings"] if not r.get("base") and not r.get("heading")
                and not r.get("boundary_slip")]:
            return True
        _recategorize(e)
    return False


NEXT_TITLE_SIM = 0.8


def _next_title_run(app, n, next_title) -> list:
    """The base prints the next unit's title at the end of this one (SN 22.151
    Ee 'Eso attā' = M's next title 'Soattāsutta'): the entries running to the
    unit's end, at most four base words that M lacks, whose words are similar
    (>= 0.8) to M's next title without its 'sutta' / 'vagga' ending. Returns
    those entries (or [])."""
    t = ortho_key(re.sub(r"(?:suttaṃ|suttanto|sutta|vaggo|vagga)$", "", "".join(next_title)))
    if not t:
        return []
    run, pos, words = [], n, []
    for e in reversed(app):
        if e["pts"][1] != pos:
            break
        base_r = next(r for r in e["readings"] if r.get("base"))
        if not (e.get("heading") or e.get("_unit_end")) and any(
                r.get("_keys") for r in e["readings"] if "sc" in r["wits"] and not r.get("base")):
            break
        words = list(base_r.get("_keys") or ()) + words
        if len(words) > TITLE_MAX_WORDS:
            break
        run.append(e)
        pos = e["pts"][0]
        b = ortho_key("".join(words))
        if b and (b == t or similarity(b, t) >= NEXT_TITLE_SIM):
            return run
    return []


TITLE_MAX_WORDS = 4
UNIT_END = "unit_end"
# colophon ordinals (paṭhamaṃ … dasamaṃ, ekādasamaṃ, vīsatimaṃ; -o forms)
_ORDINAL_RE = re.compile(r"(?:paṭham|dutiy|tatiy|catutth|pañcam|chaṭṭh|sattam|aṭṭham|navam|"
                         r"dasam|rasam|ḷasam|satim|tim)(?:aṃ|o)$")


def _strip_title_ending(s):
    return ortho_key(re.sub(r"(?:suttaṃ|suttanto|sutta|vaggo|vagga)$", "", s))


def _title_like(keys, titles) -> bool:
    """A reading that is itself a title: a title word (_is_title_reading), or
    at most TITLE_MAX_WORDS words that are colophon ordinals or similar
    (>= NEXT_TITLE_SIM, or containing it) to one of `titles` (ortho keys
    without the sutta/vagga ending)."""
    keys = [k for k in keys if k]
    if not keys:
        return False
    if _is_title_reading(keys):
        return True
    if len(keys) > TITLE_MAX_WORDS:
        return False
    if all(_ORDINAL_RE.search(k) for k in keys):
        return True
    j = _strip_title_ending("".join(keys))
    return bool(j) and any(t and (j == t or similarity(j, t) >= NEXT_TITLE_SIM
                                  or (len(t) >= 4 and t in j) or (len(j) >= 2 and j in t))
                           for t in titles)


# paratext at a unit end (round 11): uddāna forms (Tassuddānaṃ, Tatruddānaṃ,
# Uddāne), vagga / peyyāla titles, closing words, the homage and book titles
# (sammāsambuddhassa, -piṭake, -nikāyo), and the BJT editors' note
# vocabulary (suttanāmaṃ, pāṭho, potthake, machasaṃ, likhitaṃ)
_UNIT_END_PARATEXT_RE = re.compile(
    r"(?:udd[āa]n|suttanām|potthak|machasaṃ|likhit|sammāsambuddhassa|piṭak|nikāy|"
    r"(?:vagg|peyyāl)(?:o|ā|aṃ|assa)$|^pāṭho$|samatt(?:o|ā)$|niṭṭhit(?:o|ā|aṃ)$)")
# the next unit's opening abbreviated to its place ('Sāvatthi',
# 'Sāvatthinidānaṃ', 'Rājagahe nidānaṃ')
_NIDANA_RE = re.compile(r"(?:^(?:sāvatth|rājagah|vesāl|kosamb|bārāṇas|kapilavatth|campā)|nidān)")
UNIT_END_SUPPORT = 0.6


def _unit_end_paratext(keys) -> bool:
    """A unit-end reading that is paratext, not text (round 11): it contains an
    uddāna, title, closing, or editorial-note word, or it is only colophon
    ordinals or a lone nidāna place of at most three words."""
    keys = [k for k in keys if k and k != PEYYALA_TOKEN]
    if not keys:
        return True
    if any(_UNIT_END_PARATEXT_RE.search(k) or _HEADING_WORD_RE.search(k) for k in keys):
        return True
    if all(_ORDINAL_RE.search(k) for k in keys):
        return True
    return len(keys) <= 3 and all(_NIDANA_RE.search(k) for k in keys)


def _unit_end_support(keys, wits, unit_keys) -> float:
    """Share of a reading's words (ortho keys, colophon ordinals and 'pe' left
    out) that occur somewhere in the same unit of the base or of a witness
    not in `wits` (`unit_keys`: witness -> set of ortho keys)."""
    ks = [ortho_key(k) for k in keys if k and k != PEYYALA_TOKEN and not _ORDINAL_RE.search(k)]
    if not ks:
        return 0.0
    pool = set().union(*(v for w, v in unit_keys.items() if w not in wits))
    return sum(1 for k in ks if k in pool) / len(ks)


def _unit_end_heading(e, titles, pey_wits=frozenset(), unit_keys=None, wit_words=None) -> bool:
    """Per-reading heading rule after M's last word (R3-3). There the base's
    words and M's are title or uddāna material (the markup rule). If M's
    words in the entry are uddāna verse or other paratext (not title-like),
    the entry stays a heading as a whole: the other witnesses have their
    version of it. Otherwise a witness's written-out abbreviation (a peyyāla
    reading, or any reading of a witness with a peyyāla reading in the
    unit-end entries, `pey_wits`: Ce 'paññāya abhisamayo …', 'karaṇīyaṃ
    sāvakānaṃ …') is not a heading because another witness's title stands at
    the same place: it is counted as peyyāla, but only when it expands text
    (round 11): it is not paratext (_unit_end_paratext) and, given
    `unit_keys`, at least UNIT_END_SUPPORT of its words occur in the same
    unit of the base or of another witness; with `wit_words` (witness -> the
    words of all its candidate readings at the unit end) the share is taken
    over the witness's whole unit-end text, so that one expansion split over
    several entries is counted or hidden as a whole. Every other reading there (a
    title, a colophon ordinal, the next title, a homage formula, the text
    not printed) stays a heading. Returns True when no counted reading is
    left (a heading entry)."""
    base_r = next(r for r in e["readings"] if r.get("base"))
    bk = list(base_r.get("_keys") or ())
    tl = list(titles) + ([_strip_title_ending("".join(bk))] if bk else [])
    m_loc = e.get("loc", {}).get("sc") or (0, 0)
    m_r = next((r for r in e["readings"] if "sc" in r["wits"]), None)
    if m_loc[1] > m_loc[0] and m_r is not None and not m_r.get("base") \
            and not _title_like(m_r.get("_keys") or (), tl):
        return True
    counted = False
    for r in e["readings"]:
        if r.get("base") or r.get("boundary_slip"):
            continue
        keys = list(r.get("_keys") or ())
        expansion = r.get("category") == "peyyala" or set(r["wits"]) <= set(pey_wits)
        if not keys or "sc" in r["wits"] or not expansion or _title_like(keys, tl) \
                or _unit_end_paratext(keys) or (unit_keys is not None and _unit_end_support(
                    [k for w in r["wits"] for k in wit_words.get(w, ())] if wit_words else keys,
                    r["wits"], unit_keys) < UNIT_END_SUPPORT):
            r["heading"] = True
            continue
        r.pop("heading", None)
        if r.get("category") != "peyyala":
            r["category"] = "peyyala"
            r["features"] = list(dict.fromkeys((r.get("features") or []) + ["expansion"]))
        counted = True
    if not counted:
        return True
    _recategorize(e)
    return False


# Editors' notes typed into a witness's text (round 11): BJT/VRI notes on
# readings of other editions ('Ayaṃ pāṭho machasaṃ potthake na dissate',
# 'Uddāne loke ti suttanāmaṃ', '… itipi pāṭho'). The words are never text of
# the Mahāsaṅgīti (M has none of them), and the DPD attests 'pāṭha' (variant
# reading) and 'potthaka' (book) only in bracketed editorial notes; the
# canonical 'potthaka' (bark cloth: potthako, varapotthake) is not matched.
_NOTE_WORD_RE = re.compile(
    r"(?:pāṭho(?:yaṃ)?$|^(?:pāḷi|pāli|syāma|maramma|sīhaḷa|sīhala|sīhaḷakkhara|sīhalamuddita)?"
    r"potthak(?:e|esu)$|suttanām)")
# edition sigla in a note ('machasaṃ' = the Chaṭṭhasaṅgāyana edition, 'sīmu' =
# the Sinhala printed edition): a note only in a short reading, since a long
# Ce passage can carry one inline and its other words are text
_NOTE_SIGLUM_RE = re.compile(r"^(?:machas(?:aṃ|u)|sachasaṃ|s[iī]mu)$")
NOTE_SIGLUM_MAX_WORDS = 6


def _editorial_note(keys) -> bool:
    """A reading that carries an editors' note (_NOTE_WORD_RE; an edition
    siglum in a reading of at most NOTE_SIGLUM_MAX_WORDS words), or an
    'Uddāne' note on a word of the uddāna ('Uddāne āraddhaviriyo'ti padañca')."""
    keys = [k for k in keys if k]
    if any(_NOTE_WORD_RE.search(k) for k in keys):
        return True
    if len(keys) <= NOTE_SIGLUM_MAX_WORDS and any(_NOTE_SIGLUM_RE.search(k) for k in keys):
        return True
    return "uddāne" in keys and any(k in ("padañca", "padaṃ", "padāni") for k in keys)


def _editorial_note_readings(app) -> int:
    """Readings with an editors' note are flagged heading (not counted); an
    entry left with no counted reading becomes a heading entry ('heading_by'
    'editorial_note'). Returns the number of readings flagged."""
    n = 0
    for e in app:
        if e.get("heading"):
            continue
        flagged = False
        for r in e["readings"]:
            if not r.get("base") and not r.get("heading") and _editorial_note(r.get("_keys") or ()):
                r["heading"] = True
                flagged = True
                n += 1
        if not flagged:
            continue
        if not [r for r in e["readings"] if not r.get("base") and not r.get("heading")
                and not r.get("boundary_slip")]:
            e["heading"] = True
            e["heading_by"] = "editorial_note"
        else:
            _recategorize(e)
    return n


def _title_words_apply(e, sc_heading) -> bool:
    """The title-word fallback is used only where the markup cannot decide and
    the place can structurally be a title: never when M has words here in a
    segment the markup marks as body text (DN 1 'paṭhamajjhānaṃ' / 'paṭhamaṃ
    jhānaṃ'), and only for short readings (a title is a few words, not a
    clause)."""
    words = re.findall(r"[^\W\d_]+", e.get("base", ""))
    if words and all(len(w) >= 3 and w.isupper() for w in words):
        return True        # a PTS heading printed in capitals
    if sc_heading is not None:
        mask, _ = sc_heading
        loc = e.get("loc", {}).get("sc")
        if loc is not None and loc[1] > loc[0] and mask and not all(mask[loc[0]:loc[1]]):
            return False
    lens = [len(r.get("_keys") or ()) for r in e["readings"]]
    return max(lens, default=0) <= TITLE_MAX_WORDS


def _is_heading(e) -> bool:
    """Per reading, like abbreviation: a reading containing a title word (…vaggo,
    …suttaṃ, …suttāni, uddānaṃ, niṭṭhito, samatto, …paṇṇāsako, nipāto,
    bhāṇavāro, colophon ordinals such as dasamaṃ) is flagged heading and not
    counted; the other readings keep their category (sn52.5: Ee Sāriputto, Se
    sārīputto is a spelling variant, Ce kaṇṭakīsuttaṃ a title). The entry is a
    heading when its PTS base is a title (printed in capitals, or containing a
    title word) or when every differing reading is a title; then it is left out
    of the category totals. Returns True for a heading entry."""
    base_r = next(r for r in e["readings"] if r.get("base"))
    words = re.findall(r"[^\W\d_]+", e["base"])
    if (words and all(len(w) >= 3 and w.isupper() for w in words)) or _is_title_reading(base_r["_keys"]):
        return True
    flagged = False
    for r in e["readings"]:
        if not r.get("base") and _is_title_reading(r.get("_keys", ())):
            r["heading"] = True
            flagged = True
    if not flagged:
        return False
    rest = [r for r in e["readings"] if not r.get("base") and not r.get("heading")
            and not r.get("boundary_slip")]
    if not rest:
        return True
    _recategorize(e)
    return False


BOUNDARY_WINDOW = 3
LONG_SLIP_MIN = 4
LONG_SLIP_SIM = 0.85


def _okeys(keys):
    return tuple(ortho_key(k) for k in keys)


def _not_a_slip(keys) -> bool:
    """Readings that are never boundary slips (R3-8): a colophon ordinal
    (Navamaṃ, Dasamaṃ, Aṭṭhārasamaṃ; the heading rules judge it) and an
    abbreviated close ('…pe… amatadvāraṃ āhacca tiṭṭhati itipī”ti'; the
    peyyāla rules judge it)."""
    keys = [k for k in keys if k]
    return bool(keys) and (PEYYALA_TOKEN in keys or all(_ORDINAL_RE.search(k) for k in keys))


def _boundary_slips(app, n, base, neighbours, window=BOUNDARY_WINDOW):
    """Unit-boundary slips (the unit boundary drawn a word or two differently).

    For each witness and each edge of the unit, take the entries that run
    contiguously from the edge (starting within `window` base words of it).
    If, after each of them, the base text and the witness text become equal
    once up to three words from the end (start) of the neighbouring unit are
    put in front of (after) either of them (compared after the spelling folds,
    word division ignored), the witness's differing readings in those entries
    are boundary slips: flagged boundary_slip and not counted. Examples: AN
    4.10, PTS and Ce begin "me bhikkhave" (Cattāro ends AN 4.9) where M Be Se
    have "Cattārome bhikkhave"; Se AN 8.1 lacks "evaṃ me", which ends Se's
    AN 7. Entries whose every difference is a slip are removed from the
    apparatus and returned."""
    def concat(keys):
        return ortho_key("".join(keys))

    others = sorted({w for e in app for r in e["readings"] for w in r["wits"] if w != base})
    slipped = {}  # id(entry) -> set of witnesses
    for w in others:
        tail_b, head_b = neighbours.get(base, ((), ()))
        tail_w, head_w = neighbours.get(w, ((), ()))
        for edge in ("start", "end"):
            if edge == "start":
                seq = [e for e in app if e["pts"][0] <= window]
                pos = 0
            else:
                seq = [e for e in reversed(app) if e["pts"][1] >= n - window]
                pos = n
            acc_b, acc_w, run = [], [], []
            for e in seq:
                if edge == "start" and e["pts"][0] != pos:
                    break
                if edge == "end" and e["pts"][1] != pos:
                    break
                pos = e["pts"][1] if edge == "start" else e["pts"][0]
                rb = next(r for r in e["readings"] if r.get("base"))
                rw = next((r for r in e["readings"] if w in r["wits"]), None)
                if rw is None:
                    break
                if edge == "start":
                    acc_b, acc_w = acc_b + list(rb["_keys"]), acc_w + list(rw["_keys"])
                else:
                    acc_b, acc_w = list(rb["_keys"]) + acc_b, list(rw["_keys"]) + acc_w
                run.append(e)
                if not acc_b and not acc_w:
                    continue
                ok = False
                for k in range(0, 4):
                    for j in range(0, 4):
                        if k and j or (k == 0 and j == 0):
                            continue
                        if edge == "start":
                            nb, nw = list(tail_b[len(tail_b) - k:]) if k else [], list(tail_w[len(tail_w) - j:]) if j else []
                            if (k and len(tail_b) < k) or (j and len(tail_w) < j):
                                continue
                            ok = concat(nb + acc_b) == concat(nw + acc_w)
                        else:
                            nb, nw = list(head_b[:k]), list(head_w[:j])
                            if len(nb) < k or len(nw) < j:
                                continue
                            ok = concat(acc_b + nb) == concat(acc_w + nw)
                        if ok:
                            break
                    if ok:
                        break
                if ok:
                    # only the edge-most entry, and omissions/additions further in, are
                    # boundary effects; other differences in the run (spelling, word
                    # division) are real and stay
                    for idx, e2 in enumerate(run):
                        r2 = next(r for r in e2["readings"] if w in r["wits"])
                        if idx == 0 or r2.get("category") in ("omission", "addition"):
                            slipped.setdefault(id(e2), set()).add(w)
    # long boundary differences: a run of base words a witness lacks at the
    # start (end) of the unit that the witness's previous (next) unit has
    # verbatim (AN 10.218: Se's AN 10.217 ends 25 words later), or words a
    # witness adds at the start (end) that the base's previous (next) unit has
    for w in others:
        tail_b, head_b = neighbours.get(base, ((), ()))
        tail_w, head_w = neighbours.get(w, ((), ()))
        for edge in ("start", "end"):
            seq = app if edge == "start" else list(reversed(app))
            pos = 0 if edge == "start" else n
            acc_om, acc_add, run = [], [], []
            for e in seq:
                if (edge == "start" and e["pts"][0] != pos) or (edge == "end" and e["pts"][1] != pos):
                    break
                rw = next((r for r in e["readings"] if w in r["wits"]), None)
                rb = next(r for r in e["readings"] if r.get("base"))
                if rw is None or rw.get("base"):
                    break
                if rw["_keys"] and rb["_keys"]:
                    break
                pos = e["pts"][1] if edge == "start" else e["pts"][0]
                if edge == "start":
                    acc_om += list(rb["_keys"])
                    acc_add += list(rw["_keys"])
                else:
                    acc_om = list(rb["_keys"]) + acc_om
                    acc_add = list(rw["_keys"]) + acc_add
                run.append(e)
            if not run:
                continue
            nb_w = tail_w if edge == "start" else head_w
            nb_b = tail_b if edge == "start" else head_b
            def matches(acc, nb):
                # verbatim inside the neighbour, or (allowing a few spelling and
                # reading differences) at its adjoining end
                if len(acc) < LONG_SLIP_MIN or not nb:
                    return False
                a, t = concat(acc), concat(nb)
                if a in t:
                    return True
                part = t[-len(a):] if edge == "start" else t[:len(a)]
                return len(t) >= len(a) and similarity(a, part) >= LONG_SLIP_SIM
            om_ok = matches(acc_om, nb_w)
            add_ok = matches(acc_add, nb_b)
            if om_ok or add_ok:
                for e2 in run:
                    slipped.setdefault(id(e2), set()).add(w)
    removed = []
    for e in app:
        ws = slipped.get(id(e))
        if not ws:
            continue
        new = []
        for r in e["readings"]:
            if r.get("base"):
                new.append(r)
                continue
            if _not_a_slip(r.get("_keys") or ()):
                new.append(r)
                continue
            keep = [x for x in r["wits"] if x not in ws]
            slip = [x for x in r["wits"] if x in ws]
            if keep:
                new.append(dict(r, wits=keep))
            if slip:
                new.append(dict(r, wits=slip, boundary_slip=True))
        e["readings"] = new
        _recategorize(e)
        if e["category"] is None:
            e["_slip_only"] = True
            removed.append(e)
    return removed


def _entry(u, keys, toks, base, witnesses, dpd, sc_segments, page_prefix):
    g0, g1 = u.base
    base_keys = keys[base]
    groups = {}
    for w in witnesses:
        groups.setdefault(keys[w], []).append(w)
    n_av = len(witnesses)
    readings = []
    cats = []
    for rk, wits in groups.items():
        w0 = wits[0]
        lo, hi = u.spans[w0]
        text = " ".join(toks[w0].surface[lo:hi])
        r = {"text": text, "wits": wits, "_keys": rk}
        if rk == base_keys:
            r["base"] = True
        else:
            cat, feats = classify_reading(base_keys, rk)
            r["category"] = cat
            if feats and feats != [cat]:
                r["features"] = feats
            cats.append(cat)
            if cat == "lexical" and base_keys and rk:
                s = similarity(" ".join(base_keys).replace(" ", ""), "".join(rk))
                r["sim"] = round(s, 3)
                if s < 0.5:
                    r["weak_pairing"] = True
        if len(wits) == 1 and n_av >= 3:
            r["singular"] = True
        if dpd is not None and rk:
            r["dpd"] = [dpd(k) for k in rk]
        readings.append(r)
    readings.sort(key=lambda r: (not r.get("base", False), WITNESSES.index(r["wits"][0])))
    primary = _primary(cats)
    e = {
        "pts": [g0, g1],
        "base": " ".join(toks[base].surface[g0:g1]),
        "category": primary,
        "categories": sorted(set(cats), key=lambda c: _RANK[c]),
        "readings": readings,
        "loc": {w: list(u.spans[w]) for w in witnesses if w != base},
    }
    page = _page_at(toks[base].page_breaks, g0)
    if page is not None:
        e["page"] = f"{page_prefix}{page}"
    if sc_segments is not None and "sc" in u.spans:
        lo, hi = u.spans["sc"]
        j = lo if lo < len(sc_segments) else len(sc_segments) - 1
        if j >= 0:
            e["sc_seg"] = sc_segments[j]
    return e


def _is_pure_omission(e, base):
    """Every reading either equals the base or is empty (and some is empty)."""
    if not e["base"]:
        return None
    om = None
    for r in e["readings"]:
        if r.get("base"):
            continue
        if r["text"] or r.get("boundary_slip"):
            return None
        if r.get("category") == "omission":
            kind = "omission"
        elif r.get("category") == "peyyala" and "expansion" in r.get("features", []):
            kind = "expansion"   # the base writes out what this witness abbreviates
        else:
            return None
        if om is not None:
            return None
        om = (kind, tuple(r["wits"]))
    return om


def _merge_omission_runs(app, base):
    out = []
    for e in app:
        if out:
            p = out[-1]
            op, oe = _is_pure_omission(p, base), _is_pure_omission(e, base)
            if (op is not None and op == oe and p["pts"][1] == e["pts"][0]
                    and bool(p.get("heading")) == bool(e.get("heading"))):
                p["pts"][1] = e["pts"][1]
                p["base"] = p["base"] + " " + e["base"]
                for r_p, r_e in zip(p["readings"], e["readings"]):
                    if r_p.get("base"):
                        r_p["text"] = p["base"]
                        if "dpd" in r_p and "dpd" in r_e:
                            r_p["dpd"] = r_p["dpd"] + r_e["dpd"]
                for w, span in e["loc"].items():
                    if w in p["loc"]:
                        p["loc"][w][1] = span[1]
                continue
        out.append(e)
    return out


BASE_GAP_MIN_WORDS = 500
BASE_GAP_MIN_WITNESSES = 3


def mark_base_gaps(app, base) -> int:
    """Text the base edition does not print (the PTS Paṭṭhāna stops before
    the later divisions, so the other witnesses' text piles up at a few Ee
    points). A base position where the entries of zero base width, each with
    text in at least three non-base witnesses, add up to at least 500 words
    (the longest reading of each) is a gap in the base: those entries get
    base_gap: true. The Ee base and the categories are unchanged. Returns the
    number of entries marked."""
    words = Counter()
    for e in app:
        if e["pts"][0] != e["pts"][1] or e.get("heading"):
            continue
        rs = [r for r in e["readings"] if not r.get("base") and r["text"].strip()]
        if sum(len([w for w in r["wits"] if w != base]) for r in rs) < BASE_GAP_MIN_WITNESSES:
            continue
        words[e["pts"][0]] += max(len(r["text"].split()) for r in rs)
    gaps = {p for p, n in words.items() if n >= BASE_GAP_MIN_WORDS}
    k = 0
    for e in app:
        if e["pts"][0] == e["pts"][1] and e["pts"][0] in gaps and not e.get("heading"):
            e["base_gap"] = True
            k += 1
    return k


def _stats(app, base, witnesses, n_base, n_units, varying):
    others = [w for w in witnesses if w != base]
    by_cat = Counter(e["category"] for e in app if not e.get("heading"))
    by_w = {w: Counter() for w in others}
    sing = {w: Counter() for w in witnesses}
    tok = {w: Counter() for w in others}
    weak = Counter()
    for e in app:
        if e.get("heading"):
            continue
        for r in e["readings"]:
            if r.get("boundary_slip") or r.get("heading"):
                continue
            for w in r["wits"]:
                if w == base:
                    continue
                if r.get("base"):
                    by_w[w]["agrees_with_base"] += 1
                    continue
                cat = witness_category(r, w)
                if cat is None:
                    continue
                by_w[w][cat] += 1
                if r.get("weak_pairing"):
                    weak[w] += 1
                if cat == "omission":
                    tok[w]["omitted_base_tokens"] += e["pts"][1] - e["pts"][0]
                elif cat == "addition":
                    tok[w]["added_tokens"] += len(r["text"].split())
            if r.get("singular"):
                c = "base_reading" if r.get("base") else witness_category(r, r["wits"][0])
                if c:
                    sing[r["wits"][0]][c] += 1
    return {
        "base_tokens": n_base,
        "units": n_units,
        "varying_units": varying,
        "entries": len(app),
        "heading_entries": sum(1 for e in app if e.get("heading")),
        "heading_entries_by": dict(Counter(e["heading_by"] for e in app if e.get("heading"))),
        "heading_readings_flagged": sum(1 for e in app if not e.get("heading")
                                        for r in e["readings"] if r.get("heading")),
        "entries_by_category": {c: by_cat.get(c, 0) for c in CATEGORIES},
        "readings_by_witness": {w: dict(by_w[w]) for w in others},
        "singular_readings": {w: dict(sing[w]) for w in witnesses if sing[w]},
        "tokens_by_witness": {w: dict(tok[w]) for w in others},
        "weak_pairings": dict(weak),
    }
