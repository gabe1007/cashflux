"""Tests for extraction/_internal/text.py — text cleaning and section splitting."""

from extraction._internal.text import dividir_secoes, limpar_texto, normalizar_campo


# ---------------------------------------------------------------------------
# limpar_texto
# ---------------------------------------------------------------------------


class TestLimparTexto:
    def test_removes_inicio_artifact(self):
        raw = "Some text\nInícioMore text"
        assert limpar_texto(raw) == "Some textMore text"

    def test_removes_multiple_inicio_artifacts(self):
        raw = "A\nInícioB\nInícioC"
        assert limpar_texto(raw) == "ABC"

    def test_collapses_triple_blank_lines(self):
        raw = "A\n\n\n\nB"
        assert limpar_texto(raw) == "A\n\nB"

    def test_collapses_many_blank_lines(self):
        raw = "A\n\n\n\n\n\n\nB"
        assert limpar_texto(raw) == "A\n\nB"

    def test_preserves_double_blank_line(self):
        raw = "A\n\nB"
        assert limpar_texto(raw) == "A\n\nB"

    def test_no_artifacts_passthrough(self):
        raw = "Clean text\nwith normal lines"
        assert limpar_texto(raw) == "Clean text\nwith normal lines"

    def test_combined_artifacts(self):
        raw = "A\nInício\n\n\n\nB\nInícioC"
        result = limpar_texto(raw)
        assert "Início" not in result
        assert "\n\n\n" not in result

    def test_tabs_preserved(self):
        """limpar_texto does NOT strip tabs — that is normalizar_campo's job."""
        raw = "A\tB"
        assert limpar_texto(raw) == "A\tB"

    def test_inicio_without_preceding_newline_is_preserved(self):
        """The regex anchors on \\nInício, so a bare 'Início' at position 0
        (no leading newline) is intentionally left untouched."""
        raw = "InícioSome text"
        assert limpar_texto(raw) == "InícioSome text"


# ---------------------------------------------------------------------------
# normalizar_campo
# ---------------------------------------------------------------------------


class TestNormalizarCampo:
    def test_collapses_spaces(self):
        assert normalizar_campo("a   b   c") == "a b c"

    def test_collapses_newlines(self):
        assert normalizar_campo("a\nb\nc") == "a b c"

    def test_collapses_mixed_whitespace(self):
        assert normalizar_campo("a \t\n  b") == "a b"

    def test_strips_leading_trailing(self):
        assert normalizar_campo("  a  ") == "a"

    def test_empty_string(self):
        assert normalizar_campo("") == ""

    def test_only_whitespace_returns_empty(self):
        assert normalizar_campo("   ") == ""
        assert normalizar_campo("\t\n  \t") == ""


# ---------------------------------------------------------------------------
# dividir_secoes
# ---------------------------------------------------------------------------


class TestDividirSecoes:
    def test_splits_on_section_ii_header(self):
        texto = "I - SUMA\nSummary content\nII - DECISÕES\nDecision content"
        secao_i, secao_ii = dividir_secoes(texto)
        assert "SUMA" in secao_i
        assert "DECISÕES" in secao_ii
        assert "Decision content" in secao_ii

    def test_secao_ii_empty_when_no_header(self):
        texto = "Some random text without section markers"
        secao_i, secao_ii = dividir_secoes(texto)
        assert secao_ii == ""
        assert secao_i == texto

    def test_missing_suma_header(self):
        texto = "Preamble text\nII - DECISÕES\nDecision content"
        secao_i, secao_ii = dividir_secoes(texto)
        assert secao_i == ""
        assert "DECISÕES" in secao_ii

    def test_secao_ii_contains_everything_after_marker(self):
        texto = "I - SUMA\nA\nII - DECISÕES\nB\nC\nD"
        _, secao_ii = dividir_secoes(texto)
        assert "B" in secao_ii
        assert "C" in secao_ii
        assert "D" in secao_ii

    def test_partial_match_ii_decis(self):
        """The code matches 'II - DECIS' (partial), so truncated headers work."""
        texto = "I - SUMA\nX\nII - DECIS\nY"
        _, secao_ii = dividir_secoes(texto)
        assert "Y" in secao_ii
