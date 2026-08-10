"""
ingestion/pipeline.py
---------------------
Orchestrates the full ingestion pipeline:
  PDF → extract → chunk → embed → store in PostgreSQL.

Usage:
    uv run python -m ingestion.pipeline              # ingest all new PDFs
    uv run python -m ingestion.pipeline --pdf FILE    # ingest specific PDF
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import date, datetime
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select

from config import settings
from db.connection import get_session
from db.models import Chunk, Document, Edition
from extraction import extrair, numero_informativo
from extraction.models import DecisaoExtraida
from .chunk import ChunkResult, chunk_decisao
from .embed import embed_texts

logger = logging.getLogger(__name__)


def _parse_date(date_str: str) -> date | None:
    """
    Parse DD/MM/YYYY string to a date object. Returns None if empty.
    """
    if not date_str or not date_str.strip():
        return None
    return datetime.strptime(date_str.strip(), "%d/%m/%Y").date()


def _decisao_to_document(decisao: DecisaoExtraida, edition_id: UUID) -> Document:
    """
    Map a DecisaoExtraida to a SQLAlchemy Document row.
    """
    return Document(
        edition_id               = edition_id,
        numero_decisao           = decisao.numero_decisao,
        numero_processo          = decisao.numero_processo,
        tipo_decisao             = decisao.tipo_decisao,
        relator                  = decisao.relator,
        orgao_julgador           = decisao.orgao_julgador,
        origem                   = decisao.origem,
        classe                   = decisao.classe,
        data_julgamento          = _parse_date(decisao.data_julgamento),
        area_juridica            = decisao.area_juridica.value,
        outcome                  = decisao.outcome.value,
        ementa                   = decisao.ementa,
        texto_raw                = decisao.texto_raw,
        teses_de_julgamento      = [t.model_dump() for t in decisao.teses_de_julgamento],
        dispositivos_relevantes  = decisao.dispositivos_relevantes,
        jurisprudencia_relevante = decisao.jurisprudencia_relevante,
        ementa_secoes            = [s.model_dump() for s in decisao.ementa_secoes],
    )


def _chunk_to_row(chunk: ChunkResult, document_id: UUID, embedding: list[float]) -> Chunk:
    """
    Map a ChunkResult + embedding to a SQLAlchemy Chunk row.
    """
    return Chunk(
        document_id   = document_id,
        content       = chunk.content,
        chunk_index   = chunk.chunk_index,
        section_type  = chunk.section_type,
        metadata_     = chunk.metadata,
        embedding     = embedding,
        search_vector = func.to_tsvector("portuguese", chunk.content),
    )


async def ingest_pdf(pdf_path: Path) -> int:
    """
    Ingest a single informativo PDF into the database.

    Returns the number of documents ingested, or 0 if already ingested.
    """
    numero = numero_informativo(pdf_path)

    async with get_session() as session:
        async with session.begin():
            # Check idempotency (inside transaction to prevent race conditions)
            existing = await session.execute(
                select(Edition).where(Edition.numero == numero)
            )
            if existing.scalar_one_or_none():
                logger.info("Skipping %s (already ingested)", pdf_path.name)
                return 0

            # Extract decisions
            logger.info("Extracting %s ...", pdf_path.name)
            decisoes = extrair(pdf_path)
            if not decisoes:
                logger.warning("No decisions found in %s", pdf_path.name)
                return 0

            # Chunk all decisions
            all_chunks: list[tuple[int, ChunkResult]] = []  # (decisao_index, chunk)
            for i, decisao in enumerate(decisoes):
                for chunk in chunk_decisao(decisao):
                    all_chunks.append((i, chunk))

            # Embed all chunks in one batch
            logger.info("Embedding %d chunks from %s ...", len(all_chunks), pdf_path.name)
            texts = [c.content for _, c in all_chunks]
            embeddings = await embed_texts(texts)

            # Store in DB
            edition = Edition(
                numero         = numero,
                arquivo_origem = pdf_path.name,
                total_decisoes = len(decisoes),
            )
            session.add(edition)
            await session.flush()  # get edition.id

            doc_map: dict[int, Document] = {}
            for i, decisao in enumerate(decisoes):
                doc = _decisao_to_document(decisao, edition.id)
                session.add(doc)
                doc_map[i] = doc

            await session.flush()  # get document ids

            for (decisao_idx, chunk), embedding in zip(all_chunks, embeddings):
                doc = doc_map[decisao_idx]
                row = _chunk_to_row(chunk, doc.id, embedding)
                session.add(row)

    logger.info(
        "Ingested %s: %d decisions, %d chunks",
        pdf_path.name, len(decisoes), len(all_chunks),
    )
    return len(decisoes)


async def run(pdf_path: Path | None = None) -> None:
    """
    Run the ingestion pipeline.

    Args:
        pdf_path: If given, ingest only this PDF. Otherwise, ingest all PDFs
                  in data/informativos/.
    """
    if pdf_path:
        pdfs = [pdf_path]
    else:
        pdfs = sorted(settings.data_dir.glob("informativo-*.pdf"))

    if not pdfs:
        logger.warning("No PDFs found in %s", settings.data_dir)
        return

    total_docs = 0
    for pdf in pdfs:
        try:
            count = await ingest_pdf(pdf)
            total_docs += count
        except Exception:
            logger.exception("Failed to ingest %s", pdf.name)

    logger.info("Pipeline complete: %d new documents ingested from %d PDFs", total_docs, len(pdfs))


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description = "Ingest TJSC informativo PDFs")
    parser.add_argument("--pdf", type = Path, help = "Ingest a specific PDF file")
    args = parser.parse_args()

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            TimedRotatingFileHandler(
                log_dir / "ingestion.log",
                when="midnight",
                backupCount=30,
            ),
        ],
    )

    asyncio.run(run(args.pdf))


if __name__ == "__main__":
    main()
