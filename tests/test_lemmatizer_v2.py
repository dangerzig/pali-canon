"""Tests for lemmatizer v2 (choosing among DPD readings).

Covers:
- Rule 1: DPD form headwords resolve to the lemma they are a form of
  (bhikkhave -> bhikkhu, bhagavato -> bhagavant, arahaṃ -> arahant).
- Rule 2: readings that cannot be free-standing words ("in comps"; letter,
  prefix, root, ...) are demoted for free-standing tokens but not for
  compound/sandhi components.
- Rule 3: EM estimation of lemma priors (anchoring, determinism, order
  independence, tie-breaking by DPD order) and the committed prior table.
- The override list (every entry is a real DPD headword, with a reason).
- lemma_alternatives on tokens and through the Token model.
- Lemmatizer(rules=frozenset()) still reproduces v1.
"""

import json
from types import SimpleNamespace

import pytest

from lemmatize_canon import (
    Lemmatizer, Reading, DPD_DB, PRIORS_FILE, READING_OVERRIDES, V2_RULES,
    PRIOR_MARGIN, estimate_lemma_priors, is_non_free, load_lemma_priors,
    parse_form_target, prior_key, priors_checksum,
)
from pali.models import Segment, Token

requires_dpd = pytest.mark.skipif(not DPD_DB.exists(), reason="DPD database not present")
requires_priors = pytest.mark.skipif(not PRIORS_FILE.exists(), reason="prior table not built")


@pytest.fixture(scope="module")
def v2():
    lem = Lemmatizer()
    yield lem
    lem.close()


@pytest.fixture(scope="module")
def v1():
    lem = Lemmatizer(rules=frozenset())
    yield lem
    lem.close()


# =============================================================================
# Rule 1 parsing (pure)
# =============================================================================

class TestParseFormTarget:
    def test_case_form(self):
        assert parse_form_target("masc, voc pl of bhikkhu", "!bhikkh", "u masc")[0] == "bhikkhu"

    def test_first_of_wins_over_irreg_form_of(self):
        got = parse_form_target("aor 1st sg of anucaṅkami, irreg form of anucaṅkamiṃ",
                                "!anucaṅkam", "i aor issaṃ")
        assert got[0] == "anucaṅkami"

    def test_trailing_comma_stripped(self):
        assert parse_form_target("masc, nom sg of arahant, irreg", "!*", "arahant masc") == ["arahant"]

    def test_negated_form_names_the_a_compound(self):
        got = parse_form_target("prp, masc & nt nom sg of na jānanta", "!ajān", "anta prp")
        assert got[0] == "ajānanta"
        assert "aṭṭhāna" in parse_form_target("nt, abl sg of na ṭhāna", "!aṭṭhān", "a nt")
        assert parse_form_target("opt 1st pl of na assa", "!an", "assa opt")[0] == "anassa"

    def test_in_comps_from(self):
        assert parse_form_target("masc, in comps, mano group, from ayas", "!ay", "as masc")[0] == "ayas"

    def test_pattern_fallback_when_grammar_names_nothing(self):
        assert parse_form_target("card, x pl", "!*", "dvi card") == ["dvi"]
        assert parse_form_target("pr", "!vedh", "ati pr") == ["vedhati"]
        assert parse_form_target("card, instr, from pañca", "!pañc", "a1 card")[-1] == "pañca"

    def test_pattern_is_second_candidate(self):
        # imperatives cite the non-headword 3sg imperative; the stem + pattern
        # spelling (gacchati) is the fallback
        assert parse_form_target("imp 2nd sg of gacchatu", "!gacch", "ati pr") == ["gacchatu", "gacchati"]

    def test_not_a_form(self):
        assert parse_form_target("adj, from taṇhā", "taṇh", "a adj") == ["taṇhā"]
        assert parse_form_target("ind", "-", "") == []


class TestIsNonFree:
    def test_in_comps(self):
        assert is_non_free("adj", "adj, in comps, from paññā")
        assert is_non_free("ind", "ind, in comps, abbrev of iti")

    def test_non_word_pos(self):
        for pos in ("letter", "prefix", "suffix", "root", "cs", "ve"):
            assert is_non_free(pos, "")

    def test_free_words(self):
        assert not is_non_free("fem", "fem, abstr, from pajānāti")
        assert not is_non_free("ind", "ind")
        assert not is_non_free("adj", "adj, comp")


# =============================================================================
# Rule 3 estimation (pure)
# =============================================================================

class TestEstimateLemmaPriors:
    OBS = {
        ("a|x",): 10,               # anchors a
        ("b|x",): 2,                # anchors b
        ("a|x", "b|x"): 6,          # ambiguous between a and b
        ("b|x", "c|x"): 4,          # c never seen alone
    }

    def test_anchored_lemma_wins_ambiguous_mass(self):
        p, _ = estimate_lemma_priors(self.OBS)
        assert p["a|x"] > p["b|x"]
        assert p["b|x"] > p["c|x"]
        assert abs(sum(p.values()) - sum(self.OBS.values())) < 0.01

    def test_deterministic_and_order_independent(self):
        p1, r1 = estimate_lemma_priors(self.OBS)
        shuffled = {tuple(reversed(k)): v for k, v in reversed(list(self.OBS.items()))}
        p2, r2 = estimate_lemma_priors(shuffled)
        assert p1 == p2 and r1 == r2
        assert priors_checksum(p1) == priors_checksum(p2)

    def test_duplicate_sets_merge(self):
        p1, _ = estimate_lemma_priors({("a|x", "b|x"): 4, ("a|x",): 1})
        p2, _ = estimate_lemma_priors({("b|x", "a|x"): 2, ("a|x", "b|x"): 2, ("a|x",): 1})
        assert p1 == p2

    def test_converges(self):
        _, rounds = estimate_lemma_priors(self.OBS)
        assert rounds < 20000

    def test_symmetric_set_stays_tied(self):
        p, _ = estimate_lemma_priors({("a|x", "b|x"): 8})
        assert p["a|x"] == p["b|x"]


def _chooser(priors, rules=V2_RULES):
    return SimpleNamespace(rules=rules, priors=priors)


class TestChooseReading:
    R = [Reading("araha", "adj", None, 0), Reading("arahant", "masc", None, 2),
         Reading("va", "letter", None, 1, demoted=True)]

    def test_prior_key(self):
        assert prior_key("dhamma", "masc") == prior_key("dhamma", "adj") == "dhamma"
        assert prior_key("atthi", "pr") == "atthi|v" != prior_key("atthi", "masc")

    def test_prior_argmax(self):
        best, pool, rule = Lemmatizer._choose_reading(_chooser({"arahant": 50, "araha": 5}), self.R)
        assert best.lemma == "arahant" and rule == "priors"
        assert all(not r.demoted for r in pool)

    def test_margin_keeps_dpd_order_on_near_ties(self):
        near = PRIOR_MARGIN * 5 - 0.1
        best, _, rule = Lemmatizer._choose_reading(_chooser({"arahant": near, "araha": 5}), self.R)
        assert best.lemma == "araha" and rule == "priors_kept"

    def test_citation_weight(self):
        rs = [Reading("sayanta", "prp", None, 0), Reading("sayaṃ", "ind", None, 1, citation=True)]
        # 100 x 3 = 300 >= 2 x 120
        best, _, _ = Lemmatizer._choose_reading(_chooser({"sayanta": 120, "sayaṃ": 100}), rs)
        assert best.lemma == "sayaṃ"

    def test_present_verb_citation_stands(self):
        rs = [Reading("bhavati", "pr", None, 0, citation=True), Reading("bhavant", "masc", None, 2)]
        best, _, rule = Lemmatizer._choose_reading(_chooser({"bhavati|v": 10, "bhavant": 10000}), rs)
        assert best.lemma == "bhavati" and rule == "priors_kept"

    def test_tie_goes_to_dpd_order(self):
        best, _, _ = Lemmatizer._choose_reading(_chooser({"arahant": 5, "araha": 5}), self.R)
        assert best.lemma == "araha"
        best, _, _ = Lemmatizer._choose_reading(_chooser({}), self.R)
        assert best.lemma == "araha"

    def test_unseen_readings_tie_at_zero(self):
        best, _, _ = Lemmatizer._choose_reading(_chooser({"other": 9}), self.R)
        assert best.lemma == "araha"

    def test_same_lemma_two_pos_pool_their_mass(self):
        rs = [Reading("kappa", "adj", None, 0), Reading("kappeti", "pr", None, 1),
              Reading("kappa", "masc", None, 2)]
        best, _, _ = Lemmatizer._choose_reading(_chooser({"kappa": 1000, "kappeti|v": 600}), rs)
        assert (best.lemma, best.pos) == ("kappa", "adj")

    def test_demoted_used_only_when_nothing_else(self):
        only = [Reading("va", "letter", None, 0, demoted=True)]
        best, pool, _ = Lemmatizer._choose_reading(_chooser({}), only)
        assert best.lemma == "va" and pool == only

    def test_demoted_never_beats_free_reading_even_with_mass(self):
        best, _, _ = Lemmatizer._choose_reading(_chooser({"va": 1e6}), self.R)
        assert best.lemma != "va"

    def test_without_priors_rule_uses_dpd_order(self):
        best, _, rule = Lemmatizer._choose_reading(
            _chooser({"arahant": 50}, rules=frozenset({"forms", "free"})), self.R)
        assert best.lemma == "araha" and rule == "dpd_order"


# =============================================================================
# DPD-backed behaviour
# =============================================================================

@requires_dpd
@requires_priors
class TestFormHeadwords:
    def test_bhikkhave(self, v2):
        t = v2.lookup_word("bhikkhave")
        assert (t.lemma, t.pos) == ("bhikkhu", "masc")

    def test_bhagavato(self, v2):
        t = v2.lookup_word("bhagavato")
        assert t.lemma == "bhagavant"

    def test_arahaṃ(self, v2):
        assert v2.lookup_word("arahaṃ").lemma == "arahant"

    def test_negated_form(self, v2):
        hid = v2.conn.execute("select id from dpd_headwords where lemma_1='ajānaṃ'").fetchone()[0]
        assert [r["lemma_1"] for r in v2._resolve_form(hid)] == ["ajānanta"]

    def test_imperative_falls_back_to_present(self, v2):
        hid = v2.conn.execute("select id from dpd_headwords where lemma_1='gaccha 1'").fetchone()[0]
        assert {r["pos"] for r in v2._resolve_form(hid)} == {"pr"}

    def test_v1_unchanged(self, v1):
        assert v1.lookup_word("bhikkhave").lemma == "bhikkhave"
        assert v1.lookup_word("vā").pos == "letter"
        assert v1.lookup_word("ti").lemma == "ti"
        assert v1.lookup_word("bhikkhave").lemma_alternatives is None


@requires_dpd
@requires_priors
class TestFreeStanding:
    def test_paññā_not_in_comps_adj(self, v2):
        assert (v2.lookup_word("paññā").lemma, v2.lookup_word("paññā").pos) == ("paññā", "fem")

    def test_saññā(self, v2):
        assert v2.lookup_word("saññā").lemma == "saññā"

    def test_vā_not_letter(self, v2):
        t = v2.lookup_word("vā")
        assert (t.lemma, t.pos) == ("vā", "ind")

    def test_components_keep_in_comps_readings(self, v2):
        # a comps-only reading is not demoted inside a compound/sandhi split
        readings = v2._readings(v2_ids(v2, "paññā"), free_standing=False)
        assert not any(r.demoted for r in readings)
        assert "pañña|adj" in {r.key for r in readings}
        readings = v2._readings(v2_ids(v2, "paññā"), free_standing=True)
        assert {r.key for r in readings if r.demoted} == {"pañña|adj"}

    def test_citation_preferences(self, v2):
        assert (v2.lookup_word("sayaṃ").lemma, v2.lookup_word("sayaṃ").pos) == ("sayaṃ", "ind")
        assert v2.lookup_word("taṇhā").lemma == "taṇhā"
        assert v2.lookup_word("dhammā").lemma == "dhamma"
        assert v2.lookup_word("dhammā").pos == "masc"
        assert v2.lookup_word("khandhā").lemma == "khandha"      # plural headword
        assert v2.lookup_word("bhavati").lemma == "bhavati"      # pr citation
        assert v2.lookup_word("bhikkhū").lemma == "bhikkhu"      # not aor bhikkhi

    def test_quotative_logic_untouched(self, v2):
        # Bug A / Bug B / -nti behaviour still holds under v2
        assert v2.lookup_word("jānāti").lemma == "jānāti"
        assert v2.lookup_word("santi").sandhi is None
        assert v2.lookup_word("evanti").sandhi == ["evaṃ", "iti"]


def v2_ids(lem, word):
    import json
    row = lem._lookup_dpd(word)
    return json.loads(row["headwords"])


@requires_dpd
class TestOverrides:
    def test_every_override_is_a_dpd_headword_with_reason(self, v2):
        for word, (lemma, pos, reason) in READING_OVERRIDES.items():
            rows = [v2._headword_row(i) for i in v2._headwords_for_lemma(lemma)]
            assert rows, (word, lemma)
            if word == "assaṃ":
                # pos is the form's own: DPD assa 3.1 is "opt of atthi"
                hid = v2.conn.execute("select id from dpd_headwords where lemma_1='assa 3.1'").fetchone()[0]
                assert v2._headword_row(hid)["pos"] == pos
                assert v2._override_reading(word).root == "√as 1"
            else:
                assert any(r["pos"] == pos for r in rows), (word, lemma, pos)
            assert len(reason) > 20

    def test_free_ti_is_iti(self, v2):
        t = v2.lookup_word("ti")
        assert (t.lemma, t.pos) == ("iti", "ind")
        assert v2.decisions["ti"] == "override"

    def test_pe_is_peyyala(self, v2):
        assert v2.lookup_word("pe").lemma == "peyyāla"

    def test_pe_is_flagged_editorial(self, v2):
        t = v2.lookup_word("pe")
        assert t.editorial == "peyyala" and t.to_dict()["editorial"] == "peyyala"
        assert v2.lookup_word("dhammo").editorial is None

    def test_particle_split_ti_is_iti(self, v2):
        from lemmatize_canon import SANDHI_PARTICLES
        assert SANDHI_PARTICLES["ti"]["lemma"] == "iti"
        assert SANDHI_PARTICLES["tī"]["lemma"] == "iti"

    def test_sato_is_sata_with_santa_alternative(self, v2):
        t = v2.lookup_word("sato")
        assert (t.lemma, t.pos) == ("sata", "pp")
        assert "santa" in (t.lemma_alternatives or [])

    def test_chandas_merged_into_chanda(self, v2):
        for w in ("chando", "chandaṃ"):
            assert v2.lookup_word(w).lemma == "chanda"
        ids = v2_ids(v2, "chando")
        assert "chandas" not in {r.lemma for r in v2._readings(ids, True, "chando")}

    def test_ti_override_has_no_spurious_alternatives(self, v2):
        assert v2.lookup_word("ti").lemma_alternatives is None

    def test_sati_family_and_ve(self, v2):
        for w in ("sati", "satiṃ", "satiyā"):
            assert v2.lookup_word(w).lemma == "sati"
        assert v2.lookup_word("ve").lemma == "ve"

    def test_overrides_rule_can_be_switched_off(self):
        with Lemmatizer(rules=frozenset({"forms", "free"})) as lem:
            assert lem.lookup_word("ti").lemma == "ti"


@requires_dpd
@requires_priors
class TestAlternatives:
    def test_ambiguous_token_lists_alternatives(self, v2):
        t = v2.lookup_word("arahaṃ")
        assert t.lemma_alternatives and "araha" in t.lemma_alternatives
        assert "lemma_alternatives" in t.to_dict()

    def test_unambiguous_token_has_none(self, v2):
        t = v2.lookup_word("bhikkhave")
        assert t.lemma_alternatives is None
        assert "lemma_alternatives" not in t.to_dict()


class TestTokenModel:
    def test_roundtrip(self):
        d = {"id": "x:1", "pali": "arahaṃ",
             "tokens": [{"word": "arahaṃ", "lemma": "arahant", "pos": "masc",
                         "lemma_alternatives": ["araha"]}]}
        seg = Segment.from_dict(d)
        assert seg.tokens[0].lemma_alternatives == ["araha"]
        assert seg.tokens[0].to_dict() == d["tokens"][0]

    def test_absent_field(self):
        t = Token(word="ca", lemma="ca", pos="ind")
        assert "lemma_alternatives" not in t.to_dict()


@requires_priors
class TestCommittedPriorTable:
    def test_checksum_verifies(self):
        priors = load_lemma_priors()
        assert priors and priors_checksum(priors)

    def test_bad_checksum_rejected(self, tmp_path):
        import json
        data = json.loads(PRIORS_FILE.read_text(encoding="utf-8"))
        data["priors"][next(iter(data["priors"]))] += 1
        bad = tmp_path / "p.json"
        bad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError):
            load_lemma_priors(bad)

    def test_key_format(self):
        priors = load_lemma_priors()
        assert "arahant" in priors and "atthi|v" in priors

    def test_table_matches_corpus_run_metadata(self):
        import json
        data = json.loads(PRIORS_FILE.read_text(encoding="utf-8"))
        assert data["em_rounds"] < 20000          # converged, not capped
        assert data["corpus_tokens"] > 2_800_000


class TestEditorialExclusion:
    def _data_dir(self, tmp_path):
        import json
        d = tmp_path / "lemmatized" / "dn"
        d.mkdir(parents=True)
        seg = {"id": "dn99:1", "pali": "x",
               "tokens": [{"word": "dhammo", "lemma": "dhamma", "pos": "masc"},
                          {"word": "pe", "lemma": "peyyāla", "pos": "nt", "editorial": "peyyala"}]}
        (d / "dn99.json").write_text(json.dumps({"id": "dn99", "segments": [seg]}), encoding="utf-8")
        return tmp_path

    def test_counts_skip_editorial_by_default(self, tmp_path):
        from pali.vocab import Vocabulary
        v = Vocabulary(self._data_dir(tmp_path))
        stats = v.get_vocabulary(nikaya="dn")
        assert "peyyāla" not in stats.lemma_counts and stats.total_tokens == 1

    def test_counts_can_include_editorial(self, tmp_path):
        from pali.vocab import Vocabulary
        v = Vocabulary(self._data_dir(tmp_path), include_editorial=True)
        stats = v.get_vocabulary(nikaya="dn")
        assert stats.lemma_counts.get("peyyāla") == 1 and stats.total_tokens == 2

    def test_token_model_roundtrip(self):
        d = {"id": "x", "pali": "pe",
             "tokens": [{"word": "pe", "lemma": "peyyāla", "pos": "nt", "editorial": "peyyala"}]}
        assert Segment.from_dict(d).tokens[0].to_dict() == d["tokens"][0]


# =============================================================================
# v2.1 (code review fixes B1-B6)
# =============================================================================

def _comp_lemmas(t):
    return [c.get("lemma") for c in (t.components or [])]


@requires_dpd
@requires_priors
class TestV21Splits:
    def test_whole_word_beats_split(self, v2):
        assert (v2.lookup_word("yassa").lemma, v2.lookup_word("yassa").sandhi) == ("ya", None)
        assert v2.lookup_word("sudaṃ").lemma == "sudaṃ"
        assert v2.lookup_word("asīti").lemma == "asīti"

    def test_dpd_sandhi_headword_ranked_first_keeps_split(self, v2):
        assert v2.lookup_word("kinti").sandhi == ["kiṃ", "iti"]
        assert v2.lookup_word("tissa").sandhi is not None

    def test_keep_split_list(self, v2):
        from lemmatize_canon import KEEP_SPLIT
        assert v2.lookup_word("kodha").sandhi == ["ko", "idha"]
        assert all(len(reason) > 10 for reason in KEEP_SPLIT.values())

    def test_best_split_reconstructs(self, v2):
        assert _comp_lemmas(v2.lookup_word("tveva")) == ["tu", "eva"]
        assert _comp_lemmas(v2.lookup_word("vāpi")) == ["vā", "api"]

    def test_best_split_by_prior(self, v2):
        assert _comp_lemmas(v2.lookup_word("katamañca")) == ["katama", "ca"]

    def test_v2_rules_reproduce_v2_split(self):
        from lemmatize_canon import V2_RULES
        with Lemmatizer(rules=V2_RULES) as lem:
            assert lem.lookup_word("yassa").sandhi == ["yo", "assa"]


@requires_dpd
@requires_priors
class TestV21FunctionWordsAndComponents:
    def test_no_is_particle(self, v2):
        t = v2.lookup_word("no")
        assert (t.lemma, t.pos) == ("no", "ind") and "ahaṃ" in t.lemma_alternatives

    def test_va(self, v2):
        t = v2.lookup_word("va")
        assert t.lemma == "va" and t.lemma_alternatives == ["eva", "iva", "vā"]

    def test_te_unchanged(self, v2):
        t = v2.lookup_word("te")
        assert t.lemma == "ta" and "tvaṃ" in t.lemma_alternatives

    def test_overrides_in_components(self, v2):
        assert _comp_lemmas(v2.lookup_word("satova")) == ["sata", "eva"]
        assert "iti" in _comp_lemmas(v2.lookup_word("subhantveva"))

    def test_component_non_free_demoted(self, v2):
        assert _comp_lemmas(v2.lookup_word("cepi")) == ["ce", "api"]
        assert _comp_lemmas(v2.lookup_word("lokahito"))[-1] == "hita"
        assert _comp_lemmas(v2.lookup_word("yānasukhaṃ"))[0] == "yāna"

    def test_copula(self, v2):
        t = v2.lookup_word("parisuddhasīlomhī")
        assert t.components[-1]["lemma"] == "atthi" and t.components[-1]["pos"] == "pr"

    def test_metrical_cā(self, v2):
        assert (v2.lookup_word("cā").lemma, v2.lookup_word("cā").pos) == ("ca", "ind")

    def test_custom_asa_split(self, v2):
        assert _comp_lemmas(v2.lookup_word("gandhāsā")) == ["gandha", "āsā"]


class TestV21Exports:
    def test_strip_editorial_text(self):
        from pali.vocab import strip_editorial_text
        assert "pe" not in strip_editorial_text("puthusippāyatanāni …pe… diṭṭheva").split()
        assert strip_editorial_text("pemaṃ peyyāla") == "pemaṃ peyyāla"

    def test_raw_export_lemmas_and_editorial(self, tmp_path):
        import csv, json
        d = tmp_path / "lemmatized" / "dn"
        d.mkdir(parents=True)
        seg = {"id": "dn99:1", "pali": "Dhammo …pe… hoti",
               "tokens": [{"word": "dhammo", "lemma": "dhamma"},
                          {"word": "pe", "lemma": "peyyāla", "editorial": "peyyala"},
                          {"word": "hoti", "lemma": "hoti"}]}
        (d / "dn99.json").write_text(json.dumps({"id": "dn99", "segments": [seg]}), encoding="utf-8")
        (d / "_index.json").write_text(json.dumps({"suttas": [{"id": "dn99"}]}), encoding="utf-8")
        from pali.vocab import Vocabulary
        v = Vocabulary(tmp_path)
        assert v._sutta_export_text("dn99", True) == "dhamma hoti"
        assert "pe" not in v._sutta_export_text("dn99", False).split()


# =============================================================================
# v2.2 (residual errors found after an evaluation of v2.1)
# =============================================================================

def _seg_lemmas(lem, text, word):
    seg = lem.lemmatize_segment({"id": "t:1", "pali": text})
    return [(t.get("lemma"), t.get("lemma_alternatives")) for t in seg["tokens"] if t["word"] == word]


@requires_dpd
@requires_priors
class TestV22Context:
    def test_sati_locative_absolute(self, v2):
        assert _seg_lemmas(v2, "imasmiṃ sati idaṃ hoti", "sati")[0][0] == "santa"
        assert _seg_lemmas(v2, "phasse sati vedanā hoti", "sati")[0][0] == "santa"
        assert _seg_lemmas(v2, "jātiyā kho sati jarāmaraṇaṃ hoti", "sati")[0][0] == "santa"

    def test_sati_noun_kept(self, v2):
        assert _seg_lemmas(v2, "katamā tasmiṃ samaye sati hoti", "sati")[0][0] == "sati"
        assert _seg_lemmas(v2, "sati upaṭṭhitā hoti", "sati")[0][0] == "sati"
        # the type-level lemma is unchanged
        assert v2.lookup_word("sati").lemma == "sati"

    def test_te_second_person(self, v2):
        lemma, alts = _seg_lemmas(v2, "namo te purisuttama", "te")[0]
        assert lemma == "tvaṃ" and "ta" in alts
        assert _seg_lemmas(v2, "upamaṃ te karissāmi brāhmaṇa", "te")[0][0] == "tvaṃ"

    def test_te_plural_kept(self, v2):
        assert _seg_lemmas(v2, "ye te ānanda dhammā", "te")[0][0] == "ta"
        assert _seg_lemmas(v2, "te bhikkhū evamāhaṃsu", "te")[0][0] == "ta"
        assert _seg_lemmas(v2, "na te samathamajjhagū", "te")[0][0] == "ta"

    def test_context_rule_switch(self):
        from lemmatize_canon import V21_RULES
        with Lemmatizer(rules=V21_RULES) as lem:
            assert _seg_lemmas(lem, "imasmiṃ sati idaṃ hoti", "sati")[0][0] == "sati"


@requires_dpd
@requires_priors
class TestV22Words:
    def test_assam_is_atthi(self, v2):
        t = v2.lookup_word("assaṃ")
        assert t.lemma == "atthi" and "ima" in t.lemma_alternatives

    def test_split_compares_with_first(self, v2):
        assert v2.lookup_word("saccaṭṭhena").sandhi == ["sacca", "aṭṭhena"]

    def test_negation_reconstructs(self, v2):
        assert v2.lookup_word("anajjavo").sandhi == ["na", "ajjavo"]

    def test_keep_split_entries_documented(self):
        from lemmatize_canon import KEEP_SPLIT
        assert all("DPD" in reason for reason in KEEP_SPLIT.values())


def test_custom_lemma_yaml_has_only_strings():
    """YAML turns bare no/yes/on/off into booleans (nosi once had part False)."""
    from pali import custom_lemmas
    for word, (parts, comps) in custom_lemmas.SANDHI_DECOMPOSITIONS.items():
        assert all(isinstance(p, str) for p in parts), word
        assert all(isinstance(c.get("lemma"), str) for c in comps), word


# =============================================================================
# v2.2 follow-up fixes (found in code review)
# =============================================================================

@requires_dpd
@requires_priors
class TestV22Fixes:
    def test_no_hidden_negation(self, v2):
        assert _comp_lemmas(v2.lookup_word("avijjāhetuko")) == ["avijjā", "hetuka"]
        assert _comp_lemmas(v2.lookup_word("saṅkhārakkhandhapariyāpanno")) == [
            "saṅkhārakkhandha", "pariyāpanna"]
        assert _comp_lemmas(v2.lookup_word("saṅkhārahetukaṃ")) == ["saṅkhāra", "hetuka"]
        assert _comp_lemmas(v2.lookup_word("napariyāpannaṃ")) == ["na", "pariyāpanna"]

    def test_visible_elision_keeps_negation(self, v2):
        assert _comp_lemmas(v2.lookup_word("vipākābyākataṃ")) == ["vipāka", "abyākata"]

    def test_lengthened_before_quotative(self, v2):
        assert _seg_lemmas(v2, "taṃ santamidaṃ atthī ti pajānāti", "atthī")[0][0] == "atthi"

    def test_sati_recall_patterns(self, v2):
        for text in ("rūpe kho bhikkhave sati", "roge hi bho gotama sati",
                     "aññā sati vā upādisese", "pāpuṇāti sati sati āyatane"):
            assert all(l == "santa" for l, _ in _seg_lemmas(v2, text, "sati")), text
        assert _seg_lemmas(v2, "bhante sati upaṭṭhitā", "sati")[0][0] == "sati"

    def test_te_not_blocked_by_other_te(self, v2):
        lemmas = [l for l, _ in _seg_lemmas(
            v2, "idaṃ te khāditabbaṃ idaṃ te na khāditabbaṃ", "te")]
        assert len(set(lemmas)) == 1

    def test_te_first_plural_verb(self, v2):
        assert _seg_lemmas(v2, "te na sakkoma ñāpetuṃ bhante", "te")[0][0] == "ta"

    def test_assam(self, v2):
        assert (v2.lookup_word("assaṃ").lemma, v2.lookup_word("assaṃ").pos) == ("atthi", "opt")
        assert _comp_lemmas(v2.lookup_word("cassaṃ")) == ["ca", "atthi"]
        assert "atthi" not in _comp_lemmas(v2.lookup_word("assampi"))

    def test_vati_verse_initial(self, v2):
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "vāti gandho disā sabbā"})
        assert seg["tokens"][0]["lemma"] == "vāti"
        seg = v2.lemmatize_segment({"id": "t:2", "pali": "sallapeyya vāti"})
        assert seg["tokens"][1]["sandhi"] == ["vā", "iti"]

    def test_multipart_split_needs_lemmas(self, v2):
        t = v2.lookup_word("midhekacce")
        assert all(c.get("lemma") for c in t.components)

    def test_stats_count_context_rules(self):
        with Lemmatizer() as lem:
            lem.lemmatize_segment({"id": "t:1", "pali": "imasmiṃ sati idaṃ hoti"})
            top = dict(lem.get_stats()["top_lemmas"])
            assert top.get("santa") == 1 and "sati" not in top


@requires_dpd
@requires_priors
class TestV23Fixes:
    """v2.3: negations need evidence; quote normalisation uses the context rules."""

    def test_negation_needs_evidence(self, v2):
        # A lexical a-word is not a negation: attā is atta "self", not a + ttā.
        assert not v2._is_negation_of("attā", "ttā")
        assert not v2._is_negation_of("attha", "ttha")
        # DPD marks ahetuka as a negative compound (na > a + ...).
        assert v2._is_negation_of("ahetuko", "hetuko")
        # apariyāpanna: no neg mark, but spelled a + the headword pariyāpanna.
        assert v2._is_negation_of("apariyāpanno", "pariyāpanno")

    def test_lexical_a_word_split_allowed(self, v2):
        t = v2.lookup_word("atthattā")
        assert t.sandhi == ["atthi", "attā"]
        assert _comp_lemmas(t) == ["atthi", "atta"]

    def test_respelled_boundary_still_blocked(self, v2):
        # The abstract suffix: mutta + ttā, not mutto + attā ("freed self").
        assert v2.lookup_word("muttattā").sandhi == ["mutta", "ttā"]

    def test_reanalysis_of_word_before_blocked(self, v2):
        # Without negation evidence, a candidate that also changes the lemma
        # of the word before does not replace DPD's first split.
        assert v2.lookup_word("buddhipaṭilābhattā").sandhi == ["buddhi", "paṭilābha", "ttā"]
        assert v2.lookup_word("vādasatassu").sandhi == ["vāda", "sata", "ssu"]

    def test_r2_1_negation_guards_kept(self, v2):
        assert _comp_lemmas(v2.lookup_word("avijjāhetuko")) == ["avijjā", "hetuka"]
        assert _comp_lemmas(v2.lookup_word("saṅkhārahetukaṃ")) == ["saṅkhāra", "hetuka"]
        assert _comp_lemmas(v2.lookup_word("vipākābyākataṃ")) == ["vipāka", "abyākata"]

    def test_quote_form_gets_context_rules(self, v2):
        # The short form of satī before ti is a locative absolute after a
        # locative, as the plain sati would be.
        long, = _seg_lemmas(v2, "passaddhiyā satī ti", "satī")
        plain, = _seg_lemmas(v2, "passaddhiyā sati", "sati")
        assert long[0] == plain[0] == "santa"

    def test_quote_form_without_context_is_type_level(self, v2):
        # No locative: the short form's own choice (the noun sati).
        (lemma, _), = _seg_lemmas(v2, "ayaṃ vuccati satī ti", "satī")
        (plain, _), = _seg_lemmas(v2, "ayaṃ vuccati sati", "sati")
        assert lemma == plain

    def test_quote_keeps_surface(self, v2):
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "passaddhiyā satī ti"})
        assert [t["word"] for t in seg["tokens"]] == ["passaddhiyā", "satī", "ti"]


# =============================================================================
# v2.4 (fixes from an error analysis)
# =============================================================================

class TestV24Folds:
    """Pure tests of the spelling folds and the variant-pair test."""

    def test_one_fold_apart(self):
        from lemmatize_canon import one_fold_apart
        assert one_fold_apart("thīnamiddha", "thinamiddha")        # length
        assert one_fold_apart("saṃkilesa", "saṅkilesa")            # nasal
        assert one_fold_apart("paṭinissajati", "paṭinissajjati")   # gemination
        assert one_fold_apart("paḷāsa", "palāsa")                  # ḷ/l
        assert one_fold_apart("majjhima", "majhima")               # C + Ch
        assert not one_fold_apart("kāma", "kamma")                 # two kinds
        assert not one_fold_apart("dhamma", "dhamma")

    @staticmethod
    def _h(lemma, pos, meaning, root=None, sign=None):
        return {"lemma": lemma, "pos": pos, "meaning": meaning, "root_key": root, "root_sign": sign}

    def test_variant_pair_accepts(self):
        from lemmatize_canon import variant_pair_reason
        a = self._h("thīnamiddha", "nt", "dullness and drowsiness; sloth and torpor")
        b = self._h("thinamiddha", "nt", "dullness and drowsiness; sloth and torpor; rigidity")
        assert variant_pair_reason(a, b) is None
        # one empty meaning is enough
        assert variant_pair_reason(a, self._h("thinamiddha", "nt", "")) is None

    def test_variant_pair_guards(self):
        from lemmatize_canon import variant_pair_reason as why
        h = self._h
        assert why(h("kāma", "masc", "sense desire"), h("kamma", "nt", "action")) == "pos"
        assert why(h("bhava", "masc", "state of existence; form of becoming", "√bhū", "a"),
                   h("bhāva", "masc", "state; condition; characteristic; nature", "√bhū", "a")) == "meaning"
        assert why(h("agā", "imperf", "went; came (to)"), h("āgā", "imperf", "came (to); arrived")) == "initial"
        assert why(h("kariyamāna", "prp", "being made", "√kar", "iya"),
                   h("kāriyamāna", "prp", "being made to perform", "√kar", "*e iya")) == "root"
        assert why(h("alīna", "pp", "not stuck; not attached"),
                   h("allīna", "pp", "stuck; clung; adhered; attached")) == "negation"
        assert why(h("satadhā", "ind", "in one hundred ways"),
                   h("sattadhā", "ind", "in seven ways")) == "number"
        assert why(h("ghaṭikāra", "masc", "name of a potter"), h("ghaṭīkara", "masc", "potter")) == "name"


@pytest.fixture(scope="module")
def v24():
    from lemmatize_canon import V24_RULES
    lem = Lemmatizer(rules=V24_RULES)
    yield lem
    lem.close()


@requires_dpd
@requires_priors
class TestV24Rules:
    """v2.4 rules (variants, names, agent, verbforms, assu, nana), run with
    the v2.4 rule set."""

    @pytest.fixture
    def v2(self, v24):
        return v24

    def test_variant_groups_table(self):
        from lemmatize_canon import VARIANT_GROUPS_FILE
        data = json.loads(VARIANT_GROUPS_FILE.read_text(encoding="utf-8"))
        assert data["groups_count"] == len(data["groups"]) > 1000
        for g in data["groups"]:
            spellings = [m["lemma"] for m in g["members"]]
            assert len(set(spellings)) == len(spellings) >= 2
            best = max(m["mass"] for m in g["members"])
            assert next(m for m in g["members"] if m["lemma"] == g["canonical"])["mass"] == best

    def test_variants_one_lemma(self, v2):
        assert v2.lookup_word("thīnamiddha").lemma == v2.lookup_word("thinamiddhaṃ").lemma
        assert v2.lookup_word("saṃkilesa").lemma == v2.lookup_word("saṅkilesā").lemma == "saṅkilesa"
        assert v2.lookup_word("paṭinissajati").lemma == "paṭinissajjati"

    def test_variants_not_false_merges(self, v2):
        assert v2.lookup_word("kāmo").lemma == "kāma"
        assert v2.lookup_word("kammaṃ").lemma == "kamma"
        assert v2.lookup_word("bhāvo").lemma != v2.lookup_word("bhavo").lemma

    def test_variants_in_components(self, v2):
        t = v2.lookup_word("thinamiddhanīvaraṇaṃ")
        lemmas = _comp_lemmas(t) if t.sandhi else [t.lemma]
        assert "thīnamiddha" not in lemmas or "thinamiddha" not in lemmas

    def test_variants_switch(self):
        from lemmatize_canon import V23_RULES
        with Lemmatizer(rules=V23_RULES) as lem:
            assert lem.variant_map == {}
            assert lem.lookup_word("saṃkilesa").lemma != "x"

    def test_names_after_title(self, v2):
        assert _seg_lemmas(v2, "āyasmā tisso", "tisso")[0][0] == "tissa"
        assert _seg_lemmas(v2, "āyasmantaṃ channaṃ etadavoca", "channaṃ")[0][0] == "channa"
        assert _seg_lemmas(v2, "tisso bhikkhu", "tisso")[0][0] == "tissa"
        assert _seg_lemmas(v2, "vajirāya bhikkhuniyā", "vajirāya")[0][0] == "vajirā"

    def test_names_guards(self, v2):
        # plural noun after: a numeral; adjectives modify the noun; function words stay
        assert _seg_lemmas(v2, "channaṃ bhikkhūnaṃ", "channaṃ")[0][0] == "cha"
        assert _seg_lemmas(v2, "sīlavā bhikkhu", "sīlavā")[0][0] == "sīlavant"
        assert _seg_lemmas(v2, "kiṃ nāma", "kiṃ")[0][0] == "ka"
        assert _seg_lemmas(v2, "tisso vedanā", "tisso")[0][0] == "ti"
        # a participle before nāma: the Vinaya's definitions
        assert _seg_lemmas(v2, "ukkaṭṭhaṃ nāma nāmaṃ", "ukkaṭṭhaṃ")[0][0] == "ukkaṭṭha"

    def test_agent_before_singular_hoti(self, v2):
        lemma, alts = _seg_lemmas(v2, "vācaṃ bhāsitā hoti", "bhāsitā")[0]
        assert lemma == "bhāsitar" and "bhāsita" in alts
        assert _seg_lemmas(v2, "vaṇaṃ paṭicchādetā hoti", "paṭicchādetā")[0][0] == "paṭicchādetar"
        assert _seg_lemmas(v2, "na ca katthitā siyā bhikkhu", "katthitā")[0][0] == "katthitar"

    def test_agent_not_before_plural(self, v2):
        assert _seg_lemmas(v2, "gopānasiyopi rakkhitā honti", "rakkhitā")[0][0] == "rakkhita"

    def test_ehi_is_imperative(self, v2):
        t = v2.lookup_word("ehi")
        assert (t.lemma, t.pos) == ("eti", "pr") and "ima" in t.lemma_alternatives

    def test_imperative_before_vocative(self, v2):
        assert _seg_lemmas(v2, "āgamehi tvaṃ mahānāma", "āgamehi")[0][0] == "āgameti"
        assert _seg_lemmas(v2, "pasādehi kokālika sāriputtamoggallānesu cittaṃ", "pasādehi")[0][0] == "pasādeti"
        # instrumental plural before a particle or na stays a noun
        assert _seg_lemmas(v2, "kilesehi kho vāhana", "kilesehi")[0][0] == "kilesa"
        assert _seg_lemmas(v2, "tehi kilesehi na limpati", "kilesehi")[0][0] == "kilesa"

    def test_plural_verb_before_iti_in_split(self, v2):
        assert _comp_lemmas(v2.lookup_word("uttarantīti")) == ["uttarati", "iti"]

    def test_assu(self, v2):
        assert _seg_lemmas(v2, "sedo medo assu vasā kheḷo", "assu")[0][0] == "assu"
        (lemma, alts), = _seg_lemmas(v2, "ye assu darathā", "assu")
        assert lemma == "atthi" and "assosi" in alts
        assert _seg_lemmas(v2, "mittāpi dummanā assū ti", "assū")[0][0] == "atthi"
        # the lengthened optative nearby is no clue for "tear"
        assert _seg_lemmas(v2, "amittāpi attamanā assu mittāpi dummanā assū ti", "assu")[0][0] == "atthi"

    def test_nanam_is_nana(self, v2):
        assert v2.lookup_word("nānaṃ").lemma == "nānaṃ"

    def test_double_negation(self, v2):
        t = v2.lookup_word("nanahetu")
        assert t.sandhi == ["na", "na", "hetu"] and _comp_lemmas(t) == ["na", "na", "hetu"]
        assert _comp_lemmas(v2.lookup_word("nanahetuṃ"))[-1] == "hetu"
        # genuine nanu is untouched
        assert v2.lookup_word("nanvāyaṃ").sandhi[0] == "nanu"

    def test_v23_reproduced_without_v24_rules(self):
        from lemmatize_canon import V23_RULES
        # DPD order (no priors): the v2.4 rules alone change these
        with Lemmatizer(rules=V23_RULES, priors={}) as lem:
            assert lem.lookup_word("ehi").lemma == "ima"
            assert lem.lookup_word("nanahetu").sandhi == ["nanu", "ahetu"]
            lem.lemmatize_segment({"id": "t:1", "pali": "ye assu darathā vācaṃ bhāsitā hoti"})
            assert lem.stats["context_assu"] == lem.stats["context_agent"] == 0


# =============================================================================
# v2.5 (fixes from a code review of v2.4)
# =============================================================================

class TestV25Identity:
    """The identity guard of the variant-pair test (pure)."""

    @staticmethod
    def _h(lemma, pos, meaning, construction=""):
        return {"lemma": lemma, "pos": pos, "meaning": meaning, "root_key": None,
                "root_sign": None, "construction": construction}

    def test_different_constituents(self):
        from lemmatize_canon import variant_pair_reason as why
        a = self._h("visabhāgabādha", "masc", "kinds of oppression", "visabhāga + bādha")
        b = self._h("visabhāgābādha", "masc", "kinds of oppression", "visabhāga + ābādha")
        assert why(a, b) is None                       # v2.4 test merged them
        assert why(a, b, identity=True) == "construction"

    def test_generic_gloss_words(self):
        from lemmatize_canon import variant_pair_reason as why
        a = self._h("visabhāgabādha", "masc", "various kinds of oppression")
        b = self._h("visabhāgābādha", "masc", "various kinds of illness")
        assert why(a, b) is None
        assert why(a, b, identity=True) == "generic"

    def test_same_constituents_agree(self):
        from lemmatize_canon import constructions_agree as agree
        assert agree("thīna + middha", "thina + middha")
        assert agree("thīnamiddha + nīvaraṇa", "thina + middha + nīvaraṇa")    # finer split
        assert agree("na > a + manussa + pariggahīta", "amanussa + pariggahita")
        assert agree("catur + dīpa", "catu + dīpa")                            # stem-final r
        assert agree("na > an + agāra + iya", "na > an + agāra + *iya")        # suffix
        assert agree("√kul + a", "√kul + a + ya")                              # derivations ignored
        assert agree("", "visabhāga + bādha")                                  # one missing
        assert not agree("aññatra + yoga", "aññatra + āyoga")

    def test_v25_table(self):
        from lemmatize_canon import VARIANT_GROUPS_V25_FILE
        data = json.loads(VARIANT_GROUPS_V25_FILE.read_text(encoding="utf-8"))
        spellings = {m["lemma"] for g in data["groups"] for m in g["members"]}
        assert "visabhāgabādha" not in spellings
        assert {"thīnamiddha", "thinamiddha"} <= spellings


@requires_dpd
@requires_priors
class TestV25Respell:
    """Variants as a final respelling: choices are made on DPD's spellings."""

    def test_type_level_keeps_dpd_spelling(self, v2):
        # the word cache (and so every choice) sees DPD's own spelling
        assert v2.lookup_word("saṃkileso").lemma == "saṃkilesa"
        assert v2.variant_map == {}

    def test_respelled_in_output(self, v2):
        assert _seg_lemmas(v2, "saṃkileso", "saṃkileso")[0][0] == "saṅkilesa"
        assert _seg_lemmas(v2, "paṭinissajati", "paṭinissajati")[0][0] == "paṭinissajjati"
        a = _seg_lemmas(v2, "thīnamiddhaṃ", "thīnamiddhaṃ")[0][0]
        assert a == _seg_lemmas(v2, "thinamiddhaṃ", "thinamiddhaṃ")[0][0]

    def test_main_homonym_decides(self, v2):
        # jāni 1.1 "loss" is DPD's main homonym; only jāni 2.1 "wife" is in janī's group
        assert ("jāni", "fem") not in v2.respell_map
        assert v2.respell_map[("saṃkilesa", "masc")] == "saṅkilesa"

    def test_respelled_in_components(self, v2):
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "thinamiddhanīvaraṇaṃ"})
        t = seg["tokens"][0]
        lemmas = [c["lemma"] for c in t["components"]] if t.get("sandhi") else [t["lemma"]]
        assert "thinamiddha" not in lemmas or "thīnamiddha" not in lemmas

    def test_no_knock_on_readings(self, v2):
        # unrelated homonyms keep the choice made without variant groups
        assert _seg_lemmas(v2, "mudhā", "mudhā")[0][0] == "mudhā"
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "sahassampi"})
        assert [c["lemma"] for c in seg["tokens"][0]["components"]] == ["sahassa", "api"]
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "vāsaṃ kappesahaṃ"})
        assert [c["lemma"] for c in seg["tokens"][1]["components"]] == ["kappeti", "ahaṃ"]
        assert _seg_lemmas(v2, "ussukkaṃ na karī", "karī")[0][0] != "kārī"

    def test_respell_is_pure(self, v2):
        from lemmatize_canon import V25_RULES
        with Lemmatizer(rules=V25_RULES - {"respell"}, priors=v2.priors) as plain:
            for text in ("saṃkileso ca thīnamiddhaṃ ca", "khuddā vitakkā", "mudhā labhati"):
                a = v2.lemmatize_segment({"id": "t:1", "pali": text})["tokens"]
                b = plain.lemmatize_segment({"id": "t:1", "pali": text})["tokens"]
                for x, y in zip(a, b):
                    assert x.get("pos") == y.get("pos")
                    if x.get("lemma") != y.get("lemma"):
                        assert v2.respell_map[(y["lemma"], y.get("pos"))] == x["lemma"]


@requires_dpd
@requires_priors
class TestV25Rules:
    """Agreement and context checks of v2.5."""

    def test_name_gender_agrees_with_noun(self, v2):
        assert _seg_lemmas(v2, "sudhammā nāma janikā", "sudhammā")[0][0] != "sudhamma"
        assert _seg_lemmas(v2, "sāvatthiyaṃ saddhā nāma upāsikā hoti", "saddhā")[0][0] == "saddhā"
        assert _seg_lemmas(v2, "tena kho pana samayena tisso nāma bhikkhu", "tisso")[0][0] == "tissa"
        assert _seg_lemmas(v2, "vajirāya bhikkhuniyā", "vajirāya")[0][0] == "vajirā"

    def test_name_needs_same_case_as_title(self, v2):
        assert _seg_lemmas(v2, "dhammāya ca pokkharaṇiyā rājā mahāsudassano",
                           "pokkharaṇiyā")[0][0] == "pokkharaṇī"
        assert _seg_lemmas(v2, "āyasmantaṃ channaṃ etadavoca", "channaṃ")[0][0] == "channa"

    def test_definition_is_not_name(self, v2):
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "visāṇaṃ nāma"}, None, None,
                                   "yaṃ kiñci visāṇaṃ")
        assert seg["tokens"][0]["lemma"] == "visāṇa"

    def test_imperative_before_vocative_is_verb(self, v2):
        assert _seg_lemmas(v2, "ciraṃ jīva gahapati", "jīva")[0][0] == "jīvati"

    def test_agent_needs_masculine_person(self, v2):
        assert _seg_lemmas(v2, "bhittipi rakkhitā hoti", "rakkhitā")[0][0] == "rakkhita"
        assert _seg_lemmas(v2, "aññehi manussehi ñātā hoti", "ñātā")[0][0] == "ñāta"
        assert _seg_lemmas(v2, "vācaṃ bhāsitā hoti", "bhāsitā")[0][0] == "bhāsitar"
        assert _seg_lemmas(v2, "rañño nāgo sotā ca hoti", "sotā")[0][0] == "sotar"

    def test_imperative_not_a_noun_plural(self, v2):
        assert _seg_lemmas(v2, "kāmehi bho gotama kāmasukhaṃ", "kāmehi")[0][0] == "kāma"
        assert _seg_lemmas(v2, "āgamehi tvaṃ mahānāma", "āgamehi")[0][0] == "āgameti"
        assert v2.lookup_word("ehi").lemma == "eti"

    def test_assu_across_segments(self, v2):
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "assu"}, None, "medo", "vasā")
        assert seg["tokens"][0]["lemma"] == "assu"
        seg = v2.lemmatize_segment({"id": "t:1", "pali": "assu"}, None, None, None)
        assert seg["tokens"][0]["lemma"] == "atthi"

    def test_assu_heat_and_stain(self, v2):
        assert _seg_lemmas(v2, "ekassa kho mahārāja assu rāgadosamohehi samalaṃ uṇhaṃ",
                           "assu")[0][0] == "assu"
        assert _seg_lemmas(v2, "ye assu darathā", "assu")[0][0] == "atthi"

    def test_v24_reproduced_without_v25_rules(self):
        from lemmatize_canon import V24_RULES
        with Lemmatizer(rules=V24_RULES, priors={}) as lem:
            assert lem.respell_map == {} and lem.variant_map
            assert _seg_lemmas(lem, "bhittipi rakkhitā hoti", "rakkhitā")[0][0] == "rakkhitar"
