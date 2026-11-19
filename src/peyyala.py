"""Uniform marking of peyyāla (abbreviated repetition) in every witness.

The editions abbreviate repeated passages differently, and none of them is
expanded here (expansion is an editorial act, and the editions abbreviate
at different places). What differs is only the notation:

  PTS (GRETIL)  ". . . pe . . .", "--pe--", "--la--", "|| la ||", "la-pe",
                and a bare ". . ." for an omitted repetition
  SC, VRI       "…pe…"
  BJT           "-pe-", "- pe -", "pe"
  Thai          ".pe." (ฯเปฯ), "... pe ...", ".la." (ฯลฯ)

mark() rewrites every such notation as the single form " …pe… ", so after
tokenization every abbreviation is the one token PEYYALA_TOKEN ("pe") in
every witness, and "la" or a bare PTS ellipsis no longer differ from "pe"
(the bare ellipsis previously produced no token at all). The collator can
then recognize abbreviation tokens with is_peyyala() and treat them
specially (e.g. never report them as variants, and allow a run of witness
tokens opposite a PTS "pe"). SC's bare "…" is left alone: SC uses it for
elision inside quotations as well.

mark() is applied when witness texts are loaded (src/witness_units.py);
the parsed data files keep each edition's own notation, so character
offsets of notes, page breaks and concordance spans stay valid.
"""
import re

PEYYALA_TOKEN = 'pe'
MARK = ' …pe… '

_LETTER = 'a-zāīūṭḍṇṅñṃṁḷA-ZĀĪŪṬḌṆṄÑṂḶ'
_NOT_LETTER_BEFORE = rf'(?<![{_LETTER}…])'
_NOT_LETTER_AFTER = rf'(?![{_LETTER}…])'

_DOTS = r'(?:\.\s*){3}|…|\.\.\.'

_RULES = {
    'gretil': [
        # ". . . pe . . ." with an optional repetition count ". . . pe (3) . . ."
        re.compile(rf'(?:{_DOTS})\s*(?:pe|la)\s*(?:\(\d+\)\s*)?(?:{_DOTS})', re.I),
        re.compile(r'-{1,2}\s*(?:la-pe|pe-la|pe|la)\s*-{1,2}', re.I),
        re.compile(rf'{_NOT_LETTER_BEFORE}(?:la-pe|pe-la|la|pe){_NOT_LETTER_AFTER}', re.I),
        re.compile(r'\.\s\.\s\.'),            # bare PTS ellipsis
    ],
    'bjt': [
        re.compile(rf'-\s*pe\s*-?{_NOT_LETTER_AFTER}', re.I),
        re.compile(rf'{_NOT_LETTER_BEFORE}pe{_NOT_LETTER_AFTER}', re.I),
    ],
    'thai': [
        re.compile(rf'(?:{_DOTS})\s*(?:pe|la)\s*(?:{_DOTS})', re.I),
        re.compile(r'\.(?:pe|la)\.', re.I),
    ],
    'vri': [
        re.compile(r'…\s*pe\s*…', re.I),
    ],
    'sc': [
        re.compile(r'…\s*pe\s*…', re.I),
    ],
}


def mark(text: str, edition: str) -> str:
    """Rewrite the edition's peyyāla notation as ' …pe… '."""
    if not text:
        return text
    for rx in _RULES.get(edition, ()):
        text = rx.sub(MARK, text)
    # one mark for adjacent marks, single spaces around it
    text = re.sub(r'(?:\s*…pe…\s*)+', MARK, text)
    return text


def count(text: str, edition: str) -> int:
    return mark(text, edition).count('…pe…')


def is_peyyala(token: str) -> bool:
    return token == PEYYALA_TOKEN
