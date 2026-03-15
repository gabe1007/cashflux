"""Tests for ingestion/chunk.py — chunking logic (no DB, no API calls)."""

import pytest

from extraction.models import (
    AreaJuridica,
    DecisaoExtraida,
    EmentaSecao,
    Outcome,
    TesesDeJulgamento,
)
from ingestion.chunk import ChunkResult, _build_metadata, _split_text, chunk_decisao


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_decisao(**overrides) -> DecisaoExtraida:
    """Build a minimal DecisaoExtraida with sensible defaults."""
    defaults = dict(
        numero_decisao           = 1,
        ementa                   = "EMENTA CURTA DE TESTE.",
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
        texto_raw                = "1. EMENTA CURTA DE TESTE. Processo: ...",
        informativo_numero       = "158",
        arquivo_origem           = "informativo-158-test.pdf",
    )
    defaults.update(overrides)
    return DecisaoExtraida(**defaults)


# ---------------------------------------------------------------------------
# _split_text
# ---------------------------------------------------------------------------


class TestSplitText:
    def test_empty_string(self):
        assert _split_text("", 100, 20) == []

    def test_whitespace_only(self):
        assert _split_text("   ", 100, 20) == []

    def test_short_text_returns_single_chunk(self):
        result = _split_text("Hello world.", 100, 20)
        assert result == ["Hello world."]

    def test_text_exactly_at_limit(self):
        text = "A" * 100
        result = _split_text(text, 100, 20)
        assert result == [text]

    def test_splits_at_sentence_boundary(self):
        text = "First sentence. Second sentence. Third sentence."
        result = _split_text(text, 30, 5)
        assert len(result) >= 2
        # First chunk should end at a sentence boundary
        assert result[0].endswith(".")

    def test_splits_at_max_size_when_no_boundary(self):
        text = "A" * 200  # no sentence boundaries
        result = _split_text(text, 100, 20)
        assert len(result) >= 2
        assert all(len(c) <= 100 for c in result)

    def test_overlap_creates_repeated_content(self):
        # Build text with clear sentence boundaries
        sentences = [f"Sentence {i} here." for i in range(20)]
        text = " ".join(sentences)
        result = _split_text(text, 80, 30)
        if len(result) >= 2:
            # The end of chunk[0] should overlap with start of chunk[1]
            tail = result[0][-30:]
            assert tail in result[1] or result[1].startswith(tail.strip())

    def test_always_makes_progress(self):
        """Ensure _split_text never gets stuck in an infinite loop."""
        text = "A" * 500
        result = _split_text(text, 100, 50)
        assert len(result) >= 2
        # Verify all text is covered
        combined = "".join(result)
        assert len(combined) >= len(text)

    def test_preserves_all_content(self):
        text = "First sentence. Second sentence. Third sentence."
        result = _split_text(text, 25, 5)
        # Every word from the original text should appear in at least one chunk
        for word in text.split():
            assert any(word in chunk for chunk in result)


# ---------------------------------------------------------------------------
# _build_metadata
# ---------------------------------------------------------------------------


class TestBuildMetadata:
    def test_includes_all_fields(self):
        decisao = _make_decisao()
        meta = _build_metadata(decisao)

        assert meta["relator"] == "Des. Teste"
        assert meta["orgao_julgador"] == "Primeira Câmara de Direito Civil"
        assert meta["area_juridica"] == "Civil"
        assert meta["outcome"] == "provido"
        assert meta["classe"] == "Apelação Cível"
        assert meta["numero_processo"] == "5000000-00.2024.8.24.0000"
        assert meta["informativo_numero"] == "158"

    def test_enum_values_are_strings(self):
        decisao = _make_decisao(
            area_juridica=AreaJuridica.CRIMINAL,
            outcome=Outcome.DESPROVIDO,
        )
        meta = _build_metadata(decisao)

        assert meta["area_juridica"] == "Criminal"
        assert meta["outcome"] == "desprovido"
        assert isinstance(meta["area_juridica"], str)


# ---------------------------------------------------------------------------
# chunk_decisao
# ---------------------------------------------------------------------------


class TestChunkDecisao:
    def test_short_ementa_produces_single_ementa_chunk(self):
        decisao = _make_decisao(ementa="EMENTA CURTA.")
        chunks = chunk_decisao(decisao)

        ementa_chunks = [c for c in chunks if c.section_type == "ementa"]
        assert len(ementa_chunks) == 1
        assert ementa_chunks[0].content == "EMENTA CURTA."
        assert ementa_chunks[0].chunk_index == 0

    def test_all_chunks_are_chunk_result(self):
        decisao = _make_decisao()
        chunks = chunk_decisao(decisao)
        assert all(isinstance(c, ChunkResult) for c in chunks)

    def test_chunk_indices_are_sequential(self):
        decisao = _make_decisao(
            teses_de_julgamento=[
                TesesDeJulgamento(numero=1, texto="Tese um."),
                TesesDeJulgamento(numero=2, texto="Tese dois."),
            ],
            dispositivos_relevantes=["Art. 14 CDC"],
        )
        chunks = chunk_decisao(decisao)
        indices = [c.chunk_index for c in chunks]
        assert indices == list(range(len(chunks)))

    def test_ementa_secoes_creates_per_section_chunks(self):
        decisao = _make_decisao(
            ementa_secoes=[
                EmentaSecao(numero="I", titulo="CASO EM EXAME", texto="Texto do caso."),
                EmentaSecao(numero="II", titulo="QUESTÃO", texto="Texto da questão."),
            ],
        )
        chunks = chunk_decisao(decisao)
        ementa_chunks = [c for c in chunks if c.section_type == "ementa"]

        assert len(ementa_chunks) == 2
        assert "I. CASO EM EXAME" in ementa_chunks[0].content
        assert "II. QUESTÃO" in ementa_chunks[1].content

    def test_teses_create_tese_chunks(self):
        decisao = _make_decisao(
            teses_de_julgamento=[
                TesesDeJulgamento(numero=1, texto="Primeira tese."),
                TesesDeJulgamento(numero=2, texto="Segunda tese."),
            ],
        )
        chunks = chunk_decisao(decisao)
        tese_chunks = [c for c in chunks if c.section_type == "tese"]

        assert len(tese_chunks) >= 1
        combined = " ".join(c.content for c in tese_chunks)
        assert "1. Primeira tese." in combined
        assert "2. Segunda tese." in combined

    def test_referencias_create_referencia_chunks(self):
        decisao = _make_decisao(
            dispositivos_relevantes=["Art. 14 CDC", "Art. 927 CC"],
            jurisprudencia_relevante=["STJ REsp 123456"],
        )
        chunks = chunk_decisao(decisao)
        ref_chunks = [c for c in chunks if c.section_type == "referencia"]

        assert len(ref_chunks) >= 1
        combined = " ".join(c.content for c in ref_chunks)
        assert "Art. 14 CDC" in combined
        assert "STJ REsp 123456" in combined

    def test_no_teses_no_refs_only_ementa(self):
        decisao = _make_decisao(
            teses_de_julgamento=[],
            dispositivos_relevantes=[],
            jurisprudencia_relevante=[],
        )
        chunks = chunk_decisao(decisao)

        assert all(c.section_type == "ementa" for c in chunks)

    def test_metadata_attached_to_all_chunks(self):
        decisao = _make_decisao()
        chunks = chunk_decisao(decisao)

        for chunk in chunks:
            assert chunk.metadata["relator"] == "Des. Teste"
            assert chunk.metadata["area_juridica"] == "Civil"

    def test_long_ementa_gets_split(self):
        # Create an ementa longer than chunk_size (5000)
        long_ementa = ". ".join(["Sentença longa número " + str(i) for i in range(300)])
        decisao = _make_decisao(ementa=long_ementa)
        chunks = chunk_decisao(decisao)
        ementa_chunks = [c for c in chunks if c.section_type == "ementa"]

        assert len(ementa_chunks) >= 2

    def test_empty_ementa_secoes_falls_back_to_raw_ementa(self):
        decisao = _make_decisao(
            ementa="EMENTA PRINCIPAL DO CASO.",
            ementa_secoes=[],
        )
        chunks = chunk_decisao(decisao)
        ementa_chunks = [c for c in chunks if c.section_type == "ementa"]

        assert len(ementa_chunks) == 1
        assert ementa_chunks[0].content == "EMENTA PRINCIPAL DO CASO."
