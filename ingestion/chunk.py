"""
ingestion/chunk.py
------------------
Splits a DecisaoExtraida into semantic text chunks respecting
legal document structure.

Each chunk is a (text, metadata) tuple ready for embedding and DB storage.
"""

from __future__ import annotations

from dataclasses import dataclass

from config import settings
from extraction.models import DecisaoExtraida


@dataclass
class ChunkResult:
    """
    A text chunk with its metadata, ready for embedding.
    """

    content: str
    chunk_index: int
    section_type: str  # "ementa" | "tese" | "referencia"
    metadata: dict


def chunk_decisao(decisao: DecisaoExtraida) -> list[ChunkResult]:
    """
    Split a single decision into semantic chunks.

    Strategy:
    - If the decision has ementa_secoes (structured sections), each section
      becomes its own chunk. Sections exceeding chunk_size are split further.
    - Otherwise, the raw ementa is split at sentence boundaries.
    - Teses de julgamento (if present) become a separate chunk.
    - Dispositivos + jurisprudência (if present) become a separate chunk.

    Returns:
        List of ChunkResult, ordered by chunk_index.
    """
    meta = _build_metadata(decisao)
    chunks: list[ChunkResult] = []
    idx = 0

    # --- Ementa chunks ---
    if decisao.ementa_secoes:
        for secao in decisao.ementa_secoes:
            header = f"{secao.numero}. {secao.titulo}"
            text = f"{header}\n{secao.texto}"
            for part in _split_text(text, settings.chunk_size, settings.chunk_overlap):
                chunks.append(ChunkResult(
                    content=part,
                    chunk_index=idx,
                    section_type="ementa",
                    metadata=meta,
                ))
                idx += 1
    else:
        for part in _split_text(decisao.ementa, settings.chunk_size, settings.chunk_overlap):
            chunks.append(ChunkResult(
                content=part,
                chunk_index=idx,
                section_type="ementa",
                metadata=meta,
            ))
            idx += 1

    # --- Teses chunk ---
    if decisao.teses_de_julgamento:
        teses_text = "\n".join(
            f"{t.numero}. {t.texto}" for t in decisao.teses_de_julgamento
        )
        for part in _split_text(teses_text, settings.chunk_size, settings.chunk_overlap):
            chunks.append(ChunkResult(
                content=part,
                chunk_index=idx,
                section_type="tese",
                metadata=meta,
            ))
            idx += 1

    # --- Referências chunk (dispositivos + jurisprudência) ---
    ref_parts: list[str] = []
    if decisao.dispositivos_relevantes:
        ref_parts.append(
            "Dispositivos relevantes citados: "
            + "; ".join(decisao.dispositivos_relevantes)
        )
    if decisao.jurisprudencia_relevante:
        ref_parts.append(
            "Jurisprudência relevante citada: "
            + "; ".join(decisao.jurisprudencia_relevante)
        )
    if ref_parts:
        ref_text = "\n".join(ref_parts)
        for part in _split_text(ref_text, settings.chunk_size, settings.chunk_overlap):
            chunks.append(ChunkResult(
                content=part,
                chunk_index=idx,
                section_type="referencia",
                metadata=meta,
            ))
            idx += 1

    return chunks


def _build_metadata(d: DecisaoExtraida) -> dict:
    """Build denormalized metadata dict for filtering during retrieval."""
    return {
        "relator": d.relator,
        "orgao_julgador": d.orgao_julgador,
        "area_juridica": d.area_juridica.value,
        "outcome": d.outcome.value,
        "classe": d.classe,
        "numero_processo": d.numero_processo,
        "informativo_numero": d.informativo_numero,
    }


def _split_text(text: str, max_size: int, overlap: int) -> list[str]:
    """
    Split text into chunks respecting sentence boundaries.

    If text fits within max_size, returns it as-is.
    Otherwise, splits at sentence endings ('. ') with overlap.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_size:
        return [text]

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = start + max_size

        if end >= len(text):
            chunks.append(text[start:].strip())
            break

        # Find last sentence boundary before end
        split_at = text.rfind(". ", start, end)
        if split_at == -1 or split_at <= start:
            # No sentence boundary found; split at max_size
            split_at = end
        else:
            split_at += 1  # include the period

        chunks.append(text[start:split_at].strip())
        start = max(split_at - overlap, split_at)
        # Ensure we always advance
        if start <= chunks[-1] and split_at < len(text):
            start = split_at

    return [c for c in chunks if c]
