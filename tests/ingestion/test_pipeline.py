"""Tests for ingestion/pipeline.py — orchestration logic (mocked DB + API)."""

import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from extraction.models import (
    AreaJuridica,
    DecisaoExtraida,
    Outcome,
    TesesDeJulgamento,
)
from ingestion.pipeline import ingest_pdf, run


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_decisao(**overrides) -> DecisaoExtraida:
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


def _mock_session():
    """Create a mock async session with begin() context manager."""
    session = AsyncMock()

    # scalar_one_or_none returns None → edition not yet ingested
    mock_result       = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute   = AsyncMock(return_value=mock_result)
    session.add       = MagicMock()
    session.flush     = AsyncMock()

    # Make session.begin() work as async context manager
    begin_ctx         = AsyncMock()
    begin_ctx.__aenter__  = AsyncMock(return_value=None)
    begin_ctx.__aexit__   = AsyncMock(return_value=None)
    session.begin     = MagicMock(return_value=begin_ctx)

    # Make get_session() work as async context manager
    session_ctx       = AsyncMock()
    session_ctx.__aenter__  = AsyncMock(return_value=session)
    session_ctx.__aexit__   = AsyncMock(return_value=None)

    return session, session_ctx


# ---------------------------------------------------------------------------
# ingest_pdf
# ---------------------------------------------------------------------------


class TestIngestPdf:
    @pytest.mark.asyncio
    async def test_skips_already_ingested_pdf(self):
        """Idempotency: if edition exists in DB, return 0 and don't extract."""
        session, session_ctx = _mock_session()
        # Simulate edition already exists
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = MagicMock()  # not None
        session.execute = AsyncMock(return_value=mock_result)

        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        with (
            patch("ingestion.pipeline.get_session", return_value=session_ctx),
            patch("ingestion.pipeline.numero_informativo", return_value="158"),
            patch("ingestion.pipeline.extrair") as mock_extrair,
        ):
            result = await ingest_pdf(pdf_path)

        assert result == 0
        mock_extrair.assert_not_called()

    @pytest.mark.asyncio
    async def test_returns_zero_when_no_decisions_extracted(self):
        """If extraction returns empty list, return 0."""
        session, session_ctx = _mock_session()
        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        with (
            patch("ingestion.pipeline.get_session", return_value=session_ctx),
            patch("ingestion.pipeline.numero_informativo", return_value="158"),
            patch("ingestion.pipeline.extrair", return_value=[]),
            patch("ingestion.pipeline.embed_texts") as mock_embed,
        ):
            result = await ingest_pdf(pdf_path)

        assert result == 0
        mock_embed.assert_not_called()

    @pytest.mark.asyncio
    async def test_ingests_decisions_and_returns_count(self):
        """Full flow: extract 2 decisions → chunk → embed → store → return 2."""
        session, session_ctx = _mock_session()
        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        decisoes = [
            _make_decisao(numero_decisao=1, ementa="EMENTA UM."),
            _make_decisao(numero_decisao=2, ementa="EMENTA DOIS."),
        ]

        # Each decision produces 1 chunk (short ementa) → 2 chunks total
        fake_embeddings = [[0.1] * 10, [0.2] * 10]

        with (
            patch("ingestion.pipeline.get_session", return_value=session_ctx),
            patch("ingestion.pipeline.numero_informativo", return_value="158"),
            patch("ingestion.pipeline.extrair", return_value=decisoes),
            patch("ingestion.pipeline.embed_texts", new_callable=AsyncMock, return_value=fake_embeddings),
        ):
            result = await ingest_pdf(pdf_path)

        assert result == 2

    @pytest.mark.asyncio
    async def test_embeds_all_chunks_in_single_batch(self):
        """All chunks from all decisions should be embedded in one API call."""
        session, session_ctx = _mock_session()
        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        decisoes = [
            _make_decisao(
                numero_decisao = 1,
                ementa         = "EMENTA UM.",
                teses_de_julgamento = [
                    TesesDeJulgamento(numero=1, texto="Tese um."),
                ],
            ),
        ]

        # 1 ementa chunk + 1 tese chunk = 2 chunks
        fake_embeddings = [[0.1] * 10, [0.2] * 10]

        with (
            patch("ingestion.pipeline.get_session", return_value=session_ctx),
            patch("ingestion.pipeline.numero_informativo", return_value="158"),
            patch("ingestion.pipeline.extrair", return_value=decisoes),
            patch("ingestion.pipeline.embed_texts", new_callable=AsyncMock, return_value=fake_embeddings) as mock_embed,
        ):
            await ingest_pdf(pdf_path)

        # embed_texts called exactly once with all chunk texts
        mock_embed.assert_called_once()
        texts_arg = mock_embed.call_args[0][0]
        assert len(texts_arg) == 2

    @pytest.mark.asyncio
    async def test_creates_edition_with_correct_metadata(self):
        """Verify Edition object has correct numero and total_decisoes."""
        session, session_ctx = _mock_session()
        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        decisoes = [_make_decisao(numero_decisao=1)]
        fake_embeddings = [[0.1] * 10]

        added_objects = []
        session.add = MagicMock(side_effect=lambda obj: added_objects.append(obj))

        with (
            patch("ingestion.pipeline.get_session", return_value=session_ctx),
            patch("ingestion.pipeline.numero_informativo", return_value="158"),
            patch("ingestion.pipeline.extrair", return_value=decisoes),
            patch("ingestion.pipeline.embed_texts", new_callable=AsyncMock, return_value=fake_embeddings),
        ):
            await ingest_pdf(pdf_path)

        # First added object should be the Edition
        editions = [o for o in added_objects if hasattr(o, 'numero')]
        assert len(editions) == 1
        assert editions[0].numero == "158"
        assert editions[0].total_decisoes == 1

    @pytest.mark.asyncio
    async def test_chunk_to_document_mapping_is_correct(self):
        """Each chunk must map to its parent document, not to another decision's doc."""
        session, session_ctx = _mock_session()
        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        decisoes = [
            _make_decisao(numero_decisao=1, ementa="EMENTA UM."),
            _make_decisao(numero_decisao=2, ementa="EMENTA DOIS."),
        ]

        fake_embeddings = [[0.1] * 10, [0.2] * 10]

        added_objects = []
        session.add = MagicMock(side_effect=lambda obj: added_objects.append(obj))

        with (
            patch("ingestion.pipeline.get_session", return_value=session_ctx),
            patch("ingestion.pipeline.numero_informativo", return_value="158"),
            patch("ingestion.pipeline.extrair", return_value=decisoes),
            patch("ingestion.pipeline.embed_texts", new_callable=AsyncMock, return_value=fake_embeddings),
        ):
            await ingest_pdf(pdf_path)

        from db.models import Chunk as ChunkModel, Document as DocModel

        docs   = [o for o in added_objects if isinstance(o, DocModel)]
        chunks = [o for o in added_objects if isinstance(o, ChunkModel)]

        # 2 decisions → 2 documents
        assert len(docs) == 2
        # 2 short ementas → 2 chunks
        assert len(chunks) == 2

        # Each chunk's document_id must match one of the documents
        doc_ids = {d.id for d in docs if d.id is not None}
        for chunk in chunks:
            if chunk.document_id is not None:
                assert chunk.document_id in doc_ids


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


class TestRun:
    @pytest.mark.asyncio
    async def test_single_pdf_mode(self):
        """When pdf_path is given, only that PDF is ingested."""
        pdf_path = Path("data/informativos/informativo-158-test.pdf")

        with patch("ingestion.pipeline.ingest_pdf", new_callable=AsyncMock, return_value=5) as mock_ingest:
            await run(pdf_path)

        mock_ingest.assert_called_once_with(pdf_path)

    @pytest.mark.asyncio
    async def test_glob_mode_finds_pdfs(self, tmp_path):
        """When no pdf_path, it globs data_dir for informativo PDFs."""
        # Create fake PDFs
        (tmp_path / "informativo-158.pdf").touch()
        (tmp_path / "informativo-159.pdf").touch()
        (tmp_path / "other-file.txt").touch()  # should be ignored

        with (
            patch("ingestion.pipeline.settings") as mock_settings,
            patch("ingestion.pipeline.ingest_pdf", new_callable=AsyncMock, return_value=10) as mock_ingest,
        ):
            mock_settings.data_dir = tmp_path
            await run(None)

        # Should have called ingest_pdf for 2 PDFs only
        assert mock_ingest.call_count == 2

    @pytest.mark.asyncio
    async def test_one_failure_does_not_stop_others(self, tmp_path):
        """If one PDF fails, the rest should still be ingested."""
        (tmp_path / "informativo-158.pdf").touch()
        (tmp_path / "informativo-159.pdf").touch()

        call_count = 0

        async def fake_ingest(pdf):
            nonlocal call_count
            call_count += 1
            if "158" in pdf.name:
                raise RuntimeError("Extraction failed")
            return 5

        with (
            patch("ingestion.pipeline.settings") as mock_settings,
            patch("ingestion.pipeline.ingest_pdf", side_effect=fake_ingest),
        ):
            mock_settings.data_dir = tmp_path
            await run(None)

        # Both PDFs should have been attempted
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_no_pdfs_found_returns_early(self, tmp_path):
        """When data_dir is empty, run should return without calling ingest."""
        with (
            patch("ingestion.pipeline.settings") as mock_settings,
            patch("ingestion.pipeline.ingest_pdf", new_callable=AsyncMock) as mock_ingest,
        ):
            mock_settings.data_dir = tmp_path
            await run(None)

        mock_ingest.assert_not_called()
