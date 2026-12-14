"""Tests for pali.export — LaTeX generation."""

import pytest
from pathlib import Path
from conftest import requires_data, slow

from pali.export import escape_latex, is_verse, format_verse, Exporter


# =========================================================================
# escape_latex()
# =========================================================================

class TestEscapeLatex:
    def test_ampersand(self):
        assert escape_latex("a & b") == r"a \& b"

    def test_percent(self):
        assert escape_latex("100%") == r"100\%"

    def test_dollar(self):
        assert escape_latex("$x$") == r"\$x\$"

    def test_hash(self):
        assert escape_latex("#1") == r"\#1"

    def test_underscore(self):
        assert escape_latex("a_b") == r"a\_b"

    def test_braces(self):
        assert escape_latex("{x}") == r"\{x\}"

    def test_empty(self):
        assert escape_latex("") == ""

    def test_pali_unchanged(self):
        text = "Evaṃ me sutaṃ"
        assert escape_latex(text) == text

    def test_backslash(self):
        assert escape_latex("a\\b") == r"a\textbackslash{}b"

    def test_backslash_with_braces(self):
        """Regression: backslash + braces must not double-escape."""
        assert escape_latex("\\{x}") == r"\textbackslash{}\{x\}"


# =========================================================================
# is_verse()
# =========================================================================

class TestIsVerse:
    def test_verse_text(self):
        # High comma/semicolon density suggests verse
        text = "Manopubbaṅgamā dhammā, manoseṭṭhā manomayā; manasā ce paduṭṭhena"
        assert is_verse(text) is True

    def test_prose_text(self):
        text = "Evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati"
        assert is_verse(text) is False

    def test_empty(self):
        assert is_verse("") is False

    def test_none(self):
        assert is_verse(None) is False


# =========================================================================
# format_verse()
# =========================================================================

class TestFormatVerse:
    def test_semicolon_to_line_break(self):
        result = format_verse("line one; line two")
        assert "\\\\\n" in result

    def test_comma_indentation(self):
        result = format_verse("half one, half two")
        assert "\\vin" in result


# =========================================================================
# Exporter.to_latex()
# =========================================================================

@requires_data
class TestExporterToLatex:
    @pytest.fixture
    def exporter(self, data_dir):
        return Exporter(data_dir)

    def test_single_sutta(self, exporter):
        latex = exporter.to_latex("dn1")
        assert "\\begin{document}" in latex
        assert "\\end{document}" in latex
        assert "Brahmajālasutta" in latex

    def test_multiple_suttas(self, exporter):
        latex = exporter.to_latex(["dn1", "dn2"])
        assert "\\tableofcontents" in latex

    def test_custom_title(self, exporter):
        latex = exporter.to_latex("dn1", title="Custom Title")
        assert "Custom Title" in latex

    def test_nonexistent_sutta(self, exporter):
        with pytest.raises(FileNotFoundError):
            exporter.to_latex("dn999")

    def test_not_a_collation_unit(self, exporter):
        # an1.1 is collated inside the unit an1.1-10
        with pytest.raises(FileNotFoundError, match="an1.1-10"):
            exporter.to_latex("an1.1")

    def test_apparatus_and_page_refs(self, exporter):
        latex = exporter.to_latex("dn1", include_variants=True, include_refs=True)
        assert latex.count("\\edtext{") > 1000
        assert "\\ledsidenote{D~\\textsc{i}~1}" in latex
        assert "Ee" in latex and "Se" in latex

    def test_options_off(self, exporter):
        body = lambda t: t.split("\\begin{document}", 1)[1]  # preamble defines \\variant via \\edtext
        no_var = body(exporter.to_latex("dn1", include_variants=False, include_refs=True))
        assert "\\edtext{" not in no_var and "\\ledsidenote{" in no_var
        no_ref = body(exporter.to_latex("dn1", include_variants=True, include_refs=False))
        assert "\\edtext{" in no_ref and "\\ledsidenote{" not in no_ref

    def test_grouped_units(self, exporter):
        # suttas stored inside a samyutta/nipata file, and a KN book
        for sid in ("sn1.1", "an4.1", "dhp"):
            assert "\\edtext{" in exporter.to_latex(sid)


    @pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "data" / "bilara-data" / "html").is_dir(),
                        reason="needs SuttaCentral's HTML markup (scripts/fetch_sources.py sc)")
    def test_layout_follows_sc_markup(self, exporter):
        body = exporter.to_latex("dn1").split("\\begin{document}", 1)[1]
        # collated section headings are headings, with no notes on them
        assert "\\subsection*{2. Sīla}" in body
        assert "\\edtext{Sīla}" not in body
        # prose with many commas is not broken at each comma (the old verse guess)
        assert "\\vin" not in body
        # an SC paragraph of several segments is one numbered paragraph
        assert "karaṇīyaṃ.\nMamaṃ vā, bhikkhave, pare vaṇṇaṃ" in body
        # verse lines end with a line break
        verse = exporter.to_latex("sn1.1").split("\\begin{document}", 1)[1]
        assert " \\\\\n" in verse

    def test_segment_range(self, exporter):
        full = exporter.to_latex("dn1", with_categories=True)
        part = exporter.to_latex("dn1", with_categories=True,
                                 segments=("dn1:1.6.3", "dn1:1.6.4"))
        body = part.split("\\begin{document}", 1)[1]
        assert "\\begin{titlepage}" not in body
        assert body.count("\\edtext{") == 8
        # the passage's notes are those of the full text
        for note in ("\\edtext{uppilāvitā}{\\Afootnote{ubbillāvitā Ee [lex.]; ubbilāvino Ce [lex.]; ubbilāvitattā Se [lex.]}}",
                     "\\edtext{tumhehi}{\\Afootnote{tumhe Ee [morph.]}}"):
            assert note in body and note in full
        assert "\\ledsidenote{D~\\textsc{i}~3}" in body
        # categories are relative to the printed M text, not to Ee: Ce/Se
        # ubbil- against M uppil- differs in voicing, which is lexical
        assert "ubbilāvitattaṃ Ce Se [lex.]" in body
        assert "Brahmajālasutta dn1:1.6.3--1.6.4" in body

    def test_notes_sit_on_their_reading(self, exporter):
        # inline HTML in the SC text (<b>...</b>) is removed before tokenizing,
        # so no note lands on a tag letter
        body = exporter.to_latex("mnd").split("\\begin{document}", 1)[1]
        assert "\\edtext{b}" not in body and "\\edtext{/b}" not in body

    def test_every_note_starts_on_its_m_reading(self, data_dir):
        # notes are placed from the collator's own token stream: the anchored
        # words are the start of the entry's M reading, and an addition follows
        # the M word before the gap (DN 7 joins words across segments)
        import typeset_critical as tc
        from collation_core import tokenize_witness
        from pali.apparatus import load_critical
        keys = lambda t: tuple(tokenize_witness(t or "", "sc").keys)
        for coll, sid in (("dn", "dn1"), ("dn", "dn7"), ("dn", "dn27")):
            segs = tc.resolve_unit(coll, sid, data_dir)["segments"]
            placed, dropped, reason = tc._placements(segs, load_critical(data_dir, coll, sid),
                                                     tc._collator_order(coll, sid, data_dir),
                                                     tc._heading_index(data_dir))
            assert reason is None
            text = {s["id"]: keys(tc._strip_tags(s.get("pali", "") or "")) for s in segs}
            for seg_id, lst in placed.items():
                for a, b, e, mode in lst:
                    if mode == "post":
                        continue
                    m = keys(next(r for r in e["readings"] if "sc" in r["wits"])["text"])
                    got = text[seg_id][a:b]
                    # the anchored words are the reading's opening words, or,
                    # after a heading it begins on, its first words of text
                    assert any(m[i:i + len(got)] == got for i in range(len(m))), (sid, seg_id, m)
            assert dropped <= 5

    def test_yamaka_volumes_get_the_combined_apparatus(self, exporter):
        body = exporter.to_latex("yamaka2").split("\\begin{document}", 1)[1]
        assert body.count("\\edtext{") > 1000

    def test_segment_range_empty_endpoints(self, exporter):
        # sn35.24:1.5 has no text: the passage ends there, not at the end of the sutta
        body = exporter.to_latex("sn35.24", segments=("sn35.24:1.4", "sn35.24:1.5")).split("\\begin{document}", 1)[1]
        assert body.count("\\pstart") >= 1
        full = exporter.to_latex("sn35.24").split("\\begin{document}", 1)[1]
        assert len(body) < len(full) / 2

    def test_segment_range_heading_only(self, exporter):
        with pytest.raises(ValueError, match="no text"):
            exporter.to_latex("dn1", segments=("dn1:1.7.0.1", "dn1:1.7.0.1"))

    @pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "data" / "bilara-data" / "html").is_dir(),
                        reason="needs SuttaCentral's HTML markup (scripts/fetch_sources.py sc)")
    def test_grouped_markup_files(self, exporter):
        # dhp1-20_html.json holds the templates of dhp1: its stanza keeps its lines
        body = exporter.to_latex("dhp", segments=("dhp1:1", "dhp1:4")).split("\\begin{document}", 1)[1]
        assert body.count(" \\\\\n") >= 3

    def test_segment_range_errors(self, exporter):
        with pytest.raises(ValueError):
            exporter.to_latex("dn1", segments=("dn1:1.6.4", "dn1:1.6.3"))
        with pytest.raises(ValueError):
            exporter.to_latex("dn1", segments=("dn1:1.6.3", "dn1:999.1"))
        with pytest.raises(ValueError):
            exporter.to_latex(["dn1", "dn2"], segments=("dn1:1.6.3", "dn1:1.6.4"))
        with pytest.raises(ValueError):
            exporter.to_latex("dn1", segments=())

# =========================================================================
# Exporter.export_latex()
# =========================================================================

@requires_data
class TestExporterExportLatex:
    @pytest.fixture
    def exporter(self, data_dir):
        return Exporter(data_dir)

    def test_creates_file(self, exporter, tmp_path):
        output = tmp_path / "dn1.tex"
        exporter.export_latex("dn1", str(output))
        assert output.exists()

    def test_file_content(self, exporter, tmp_path):
        output = tmp_path / "dn1.tex"
        exporter.export_latex("dn1", str(output))
        content = output.read_text(encoding="utf-8")
        assert "\\begin{document}" in content
        assert "Brahmajālasutta" in content

    def test_custom_title(self, exporter, tmp_path):
        output = tmp_path / "custom.tex"
        exporter.export_latex("dn1", str(output), title="Test Title")
        content = output.read_text(encoding="utf-8")
        assert "Test Title" in content

    def test_multiple_suttas(self, exporter, tmp_path):
        output = tmp_path / "multi.tex"
        exporter.export_latex(["dn1", "dn2"], str(output))
        content = output.read_text(encoding="utf-8")
        assert "\\tableofcontents" in content


# =========================================================================
# Exporter.export_pdf()
# =========================================================================

@slow
@requires_data
class TestExporterExportPdf:
    @pytest.fixture
    def exporter(self, data_dir):
        return Exporter(data_dir)

    def test_returns_bool(self, exporter, tmp_path):
        output = tmp_path / "test.pdf"
        result = exporter.export_pdf("dn1", str(output))
        assert isinstance(result, bool)

    def test_keep_tex(self, exporter, tmp_path):
        output = tmp_path / "test.pdf"
        exporter.export_pdf("dn1", str(output), keep_tex=True)
        tex_path = tmp_path / "test.tex"
        # .tex file should exist regardless of whether PDF compiled
        assert tex_path.exists()

    def test_tex_preserved_on_failure(self, exporter, tmp_path):
        """When PDF compilation fails, .tex should still be preserved if keep_tex=True."""
        output = tmp_path / "test_fail.pdf"
        # Even if xelatex isn't installed, the .tex file should survive
        result = exporter.export_pdf("dn1", str(output), keep_tex=True)
        tex_path = tmp_path / "test_fail.tex"
        assert tex_path.exists()

    def test_nonexistent_sutta_pdf(self, exporter, tmp_path):
        """export_pdf with nonexistent sutta should still return bool."""
        output = tmp_path / "no_sutta.pdf"
        result = exporter.export_pdf("dn999", str(output))
        assert isinstance(result, bool)
