"""Regression tests for the move to DPD v0.4 (October 2026 release).

Covers:
- DPD's spelling-mistake table is followed to the corrected form.
- Lookup rows with no analysis (bare roots, variant readings, misspellings)
  do not count as valid words for compound splitting.
- Roots carry a single √ (DPD root keys already include it).
- v0.4 re-ranked deconstructions (visesīti) and added rare verbs that make
  common quotatives homographs (dukkhati -> dukkhanti); neither may override
  the quotative reading.
- The DPD release is recorded in the run statistics.
"""

import pytest

from lemmatize_canon import Lemmatizer, DPD_DB

requires_dpd = pytest.mark.skipif(not DPD_DB.exists(), reason="DPD database not present")
pytestmark = [requires_dpd, pytest.mark.corpus]


@pytest.fixture
def lemmatizer():
    lem = Lemmatizer()
    yield lem
    lem.close()


def test_spelling_correction_single_word(lemmatizer):
    t = lemmatizer.lookup_word("abhinivejjetvā")
    assert t.lemma == "abhinivajjetvā"


def test_spelling_correction_multi_word_becomes_split(lemmatizer):
    t = lemmatizer.lookup_word("sūdāni")
    assert t.sandhi == ["sūdā", "hi"]


def test_stub_row_is_not_a_valid_word(lemmatizer):
    # patikuṭ has a lookup row (roots only) but no headword or deconstruction
    assert not lemmatizer._is_valid_word("patikuṭ")
    assert lemmatizer.lookup_word("patikuṭentā").sandhi != ["patikuṭ", "entā"]


def test_root_has_single_sign(lemmatizer):
    t = lemmatizer.lookup_word("abhinivejjetvā")
    assert t.root == "√vajj"


def test_reranked_quotative_preferred(lemmatizer):
    assert lemmatizer.lookup_word("visesīti").sandhi == ["visesi", "iti"]


def test_rare_verb_homograph_keeps_quotative(lemmatizer):
    # v0.4 added dukkhati (3pl dukkhanti); the canon's dukkhanti is dukkhaṃ + iti
    assert lemmatizer.lookup_word("dukkhanti").sandhi == ["dukkhaṃ", "iti"]


@pytest.mark.parametrize("word,lemma", [
    ("santi", "atthi"), ("bhavissanti", "bhavati"), ("abhinandunti", "abhinandi"),
])
def test_primary_verb_nti_still_verb(lemmatizer, word, lemma):
    assert lemmatizer.lookup_word(word).lemma == lemma


@pytest.mark.parametrize("word,parts", [
    ("vāti", ["vā", "iti"]), ("nāssa", ["na", "assa"]), ("ceva", ["ca", "eva"]),
])
def test_common_sandhi_unchanged(lemmatizer, word, parts):
    assert lemmatizer.lookup_word(word).sandhi == parts


def test_dpd_version_recorded(lemmatizer):
    assert lemmatizer.dpd_version and lemmatizer.dpd_version.startswith("v")
    assert lemmatizer.get_stats()["dpd_version"] == lemmatizer.dpd_version
