"""Tests for extraction/informativos.py — InformativosExtractor orchestrator."""

from pathlib import Path

import fitz
import pytest

from extraction.informativos import InformativosExtractor
from extraction.models import AreaJuridica, Outcome

DATA_DIR = Path(__file__).parent.parent.parent / "data" / "informativos"


# ---------------------------------------------------------------------------
# _numero_informativo
# ---------------------------------------------------------------------------


class TestNumeroInformativo:
    def setup_method(self):
        self.extractor = InformativosExtractor()

    def test_extracts_number_from_filename(self):
        path = Path("informativo-160-abc123.pdf")
        assert self.extractor._numero_informativo(path) == "160"

    def test_three_digit_number(self):
        path = Path("informativo-157-xyz.pdf")
        assert self.extractor._numero_informativo(path) == "157"

    def test_no_match_returns_000(self):
        path = Path("random-file.pdf")
        assert self.extractor._numero_informativo(path) == "000"

    def test_multi_digit_number(self):
        path = Path("informativo-9-short.pdf")
        assert self.extractor._numero_informativo(path) == "9"

    def test_four_digit_number(self):
        """Future-proof: edition numbers may eventually exceed three digits."""
        path = Path("informativo-1000-future.pdf")
        assert self.extractor._numero_informativo(path) == "1000"


# ---------------------------------------------------------------------------
# Integration test — requires real PDF files in data/informativos/
# ---------------------------------------------------------------------------


@pytest.mark.integration
class TestExtrairIntegration:
    """Run against a real TJSC informativo PDF.

    Skip with: pytest -m "not integration"
    """

    @pytest.fixture
    def pdf_path(self):
        pdfs = sorted(DATA_DIR.glob("informativo-*.pdf"))
        if not pdfs:
            pytest.skip("No PDF files in data/informativos/")
        return pdfs[0]

    def test_extracts_decisions_from_real_pdf(self, pdf_path):
        extractor = InformativosExtractor()
        decisoes = extractor.extrair(pdf_path)

        assert len(decisoes) > 0, "Should extract at least one decision"

        for d in decisoes:
            assert d.numero_decisao > 0
            assert d.numero_processo  # non-empty
            assert d.relator
            assert d.ementa
            assert isinstance(d.area_juridica, AreaJuridica)
            assert isinstance(d.outcome, Outcome)
            assert d.informativo_numero != "000"
            assert d.arquivo_origem == pdf_path.name

    def test_decisions_sorted_by_number(self, pdf_path):
        extractor = InformativosExtractor()
        decisoes = extractor.extrair(pdf_path)
        numeros = [d.numero_decisao for d in decisoes]
        assert numeros == sorted(numeros)

    def test_no_duplicate_decision_numbers(self, pdf_path):
        extractor = InformativosExtractor()
        decisoes = extractor.extrair(pdf_path)
        numeros = [d.numero_decisao for d in decisoes]
        assert len(numeros) == len(set(numeros))


# ---------------------------------------------------------------------------
# Edge-case unit tests — no real PDFs required
# ---------------------------------------------------------------------------


class TestExtrairEdgeCases:
    def test_extrair_on_nonexistent_file_raises(self):
        """PyMuPDF propagates the OS error when the file does not exist.
        This documents that InformativosExtractor does NOT swallow the error."""
        extractor = InformativosExtractor()
        with pytest.raises((FileNotFoundError, Exception)):
            extractor.extrair(Path("/nonexistent/path/informativo-000-x.pdf"))

    def test_extrair_on_non_pdf_raises(self, tmp_path):
        """Passing a plain text file (not a PDF) to extrair() should raise
        a fitz error (or a generic Exception), not silently return [].
        This documents the failure contract so callers know to guard against it."""
        fake_pdf = tmp_path / "informativo-000-fake.pdf"
        fake_pdf.write_text("this is not a pdf", encoding="utf-8")
        extractor = InformativosExtractor()
        with pytest.raises((fitz.FileDataError, fitz.EmptyFileError, Exception)):
            extractor.extrair(fake_pdf)

    def test_extrair_returns_empty_when_no_secao_ii(self):
        from unittest.mock import patch
        
        with patch("extraction.informativos.extrair_texto_pdf") as mock_extrair:
            # Provide text that does not contain 'II - DECISÕES'
            mock_extrair.return_value = "I - SUMA\nAlgum sumário aqui. Fim."
            extractor = InformativosExtractor()
            result = extractor.extrair(Path("informativo-160-dummy.pdf"))
            assert result == []
