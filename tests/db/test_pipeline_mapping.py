"""Tests for ingestion/pipeline.py — mapping functions (no DB required)."""

import uuid
from datetime import date

import pytest

from db.models import Chunk, Document
from extraction.models import (
    AreaJuridica,
    DecisaoExtraida,
    EmentaSecao,
    Outcome,
    TesesDeJulgamento,
)
from ingestion.pipeline import _chunk_to_row, _decisao_to_document, _parse_date
from ingestion.chunk import ChunkResult


# ---------------------------------------------------------------------------
# _parse_date
# ---------------------------------------------------------------------------


class TestParseDate:
    def test_valid_date(self):
        assert _parse_date("25/12/2024") == date(2024, 12, 25)

    def test_valid_date_with_whitespace(self):
        assert _parse_date("  01/01/2025  ") == date(2025, 1, 1)

    def test_empty_string_returns_none(self):
        assert _parse_date("") is None

    def test_whitespace_only_returns_none(self):
        assert _parse_date("   ") is None

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError):
            _parse_date("2024-12-25")

    def test_partial_date_raises(self):
        with pytest.raises(ValueError):
            _parse_date("25/12")


# ---------------------------------------------------------------------------
# _decisao_to_document
# ---------------------------------------------------------------------------


def _make_decisao(**overrides) -> DecisaoExtraida:
    """Build a minimal DecisaoExtraida with sensible defaults."""
    defaults = dict(
        numero_decisao           = 1,
        ementa                   = "EMENTA DE TESTE.",
        relator                  = "Des. Teste",
        orgao_julgador           = "Primeira Câmara de Direito Civil",
        origem                   = "Capital",
        numero_processo          = "5000000-00.2024.8.24.0000",
        data_julgamento          = "10/05/2024",
        classe                   = "Apelação Cível",
        area_juridica            = AreaJuridica.CIVIL,
        outcome                  = Outcome.PROVIDO,
        teses_de_julgamento      = [],
        dispositivos_relevantes  = [],
        jurisprudencia_relevante = [],
        ementa_secoes            = [],
        tipo_decisao             = "Acórdão",
        texto_raw                = "1. EMENTA DE TESTE. Processo: ...",
        informativo_numero       = "158",
        arquivo_origem           = "informativo-158-test.pdf",
    )
    defaults.update(overrides)
    return DecisaoExtraida(**defaults)


class TestDecisaoToDocument:
    def test_maps_basic_fields(self):
        edition_id = uuid.uuid4()
        decisao = _make_decisao()
        doc = _decisao_to_document(decisao, edition_id)

        assert isinstance(doc, Document)
        assert doc.edition_id == edition_id
        assert doc.numero_decisao == 1
        assert doc.numero_processo == "5000000-00.2024.8.24.0000"
        assert doc.relator == "Des. Teste"
        assert doc.orgao_julgador == "Primeira Câmara de Direito Civil"
        assert doc.origem == "Capital"
        assert doc.classe == "Apelação Cível"
        assert doc.tipo_decisao == "Acórdão"

    def test_parses_date_correctly(self):
        edition_id = uuid.uuid4()
        decisao = _make_decisao(data_julgamento="25/12/2024")
        doc = _decisao_to_document(decisao, edition_id)

        assert doc.data_julgamento == date(2024, 12, 25)

    def test_empty_date_becomes_none(self):
        edition_id = uuid.uuid4()
        decisao = _make_decisao(data_julgamento="")
        doc = _decisao_to_document(decisao, edition_id)

        assert doc.data_julgamento is None

    def test_maps_enum_values_as_strings(self):
        edition_id = uuid.uuid4()
        decisao = _make_decisao(
            area_juridica=AreaJuridica.CRIMINAL,
            outcome=Outcome.DESPROVIDO,
        )
        doc = _decisao_to_document(decisao, edition_id)

        assert doc.area_juridica == "Criminal"
        assert doc.outcome == "desprovido"

    def test_serializes_teses(self):
        edition_id = uuid.uuid4()
        tese = TesesDeJulgamento(numero=1, texto="Tese de teste")
        decisao = _make_decisao(teses_de_julgamento=[tese])
        doc = _decisao_to_document(decisao, edition_id)

        assert len(doc.teses_de_julgamento) == 1
        assert doc.teses_de_julgamento[0]["numero"] == 1
        assert doc.teses_de_julgamento[0]["texto"] == "Tese de teste"

    def test_serializes_ementa_secoes(self):
        edition_id = uuid.uuid4()
        secao = EmentaSecao(numero="I", titulo="CASO EM EXAME", texto="Texto da seção")
        decisao = _make_decisao(ementa_secoes=[secao])
        doc = _decisao_to_document(decisao, edition_id)

        assert len(doc.ementa_secoes) == 1
        assert doc.ementa_secoes[0]["titulo"] == "CASO EM EXAME"

    def test_maps_content_fields(self):
        edition_id = uuid.uuid4()
        decisao = _make_decisao(
            ementa="EMENTA COMPLETA",
            texto_raw="RAW TEXT",
        )
        doc = _decisao_to_document(decisao, edition_id)

        assert doc.ementa == "EMENTA COMPLETA"
        assert doc.texto_raw == "RAW TEXT"


# ---------------------------------------------------------------------------
# _chunk_to_row
# ---------------------------------------------------------------------------


class TestChunkToRow:
    def test_maps_chunk_fields(self):
        doc_id = uuid.uuid4()
        chunk = ChunkResult(
            content="Some legal text",
            chunk_index=0,
            section_type="ementa",
            metadata={"relator": "Des. Teste"},
        )
        embedding = [0.1] * 10

        row = _chunk_to_row(chunk, doc_id, embedding)

        assert isinstance(row, Chunk)
        assert row.document_id == doc_id
        assert row.content == "Some legal text"
        assert row.chunk_index == 0
        assert row.section_type == "ementa"
        assert row.metadata_ == {"relator": "Des. Teste"}
        assert row.embedding == embedding

    def test_preserves_embedding_dimensions(self):
        doc_id = uuid.uuid4()
        chunk = ChunkResult(
            content="text",
            chunk_index=0,
            section_type="tese",
            metadata={},
        )
        embedding = [0.0] * 1536

        row = _chunk_to_row(chunk, doc_id, embedding)
        assert len(row.embedding) == 1536
