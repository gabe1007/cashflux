"""
retrieval/search.py
-------------------
Hybrid search over ingested TJSC chunks: pgvector semantic search,
PostgreSQL full-text keyword search, and RRF fusion of both.

- `search_chunks` — pure vector (cosine distance)
- `keyword_search` — pure full-text (tsvector + ts_rank)
- `hybrid_search` — runs both in parallel, merges via Reciprocal Rank Fusion
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select

from db.connection import get_session
from db.models import Chunk, Document
from ingestion.embed import get_embeddings_model


@dataclass
class SearchResult:
    chunk_id: str
    document_id: str
    content: str
    section_type: str
    similarity: float
    numero_processo: str
    relator: str
    orgao_julgador: str
    area_juridica: str
    outcome: str
    classe: str
    data_julgamento: date | None


async def search_chunks(
    query: str,
    *,
    k: int                     = 8,
    relator: str | None        = None,
    orgao_julgador: str | None = None,
    area_juridica: str | None  = None,
    outcome: str | None        = None,
) -> list[SearchResult]:
    """
    Semantic search over chunk embeddings with optional metadata filters.

    Uses pgvector cosine distance ('<=>'). Similarity is reported as
    '1 - distance' so higher is better.
    """
    embedder = get_embeddings_model()
    query_vec = await embedder.aembed_query(query)

    distance = Chunk.embedding.cosine_distance(query_vec).label("distance")

    stmt = (
        select(Chunk, Document, distance)
        .join(Document, Chunk.document_id == Document.id)
    )

    if relator:
        stmt = stmt.where(Document.relator.ilike(f"%{relator}%"))
    if orgao_julgador:
        stmt = stmt.where(Document.orgao_julgador.ilike(f"%{orgao_julgador}%"))
    if area_juridica:
        stmt = stmt.where(Document.area_juridica == area_juridica)
    if outcome:
        stmt = stmt.where(Document.outcome == outcome)

    stmt = stmt.order_by(distance).limit(k)

    async with get_session() as session:
        rows = (await session.execute(stmt)).all()

    return [
        SearchResult(
            chunk_id          = str(chunk.id),
            document_id       = str(doc.id),
            content           = chunk.content,
            section_type      = chunk.section_type,
            similarity        = 1.0 - float(dist),
            numero_processo   = doc.numero_processo,
            relator           = doc.relator,
            orgao_julgador    = doc.orgao_julgador,
            area_juridica     = doc.area_juridica,
            outcome           = doc.outcome,
            classe            = doc.classe,
            data_julgamento   = doc.data_julgamento,
        )
        for chunk, doc, dist in rows
    ]


def _apply_filters(stmt, *, relator, orgao_julgador, area_juridica, outcome):
    """
    Apply optional metadata filters to a statement that already joins Document.
    """
    if relator:
        stmt = stmt.where(Document.relator.ilike(f"%{relator}%"))
    if orgao_julgador:
        stmt = stmt.where(Document.orgao_julgador.ilike(f"%{orgao_julgador}%"))
    if area_juridica:
        stmt = stmt.where(Document.area_juridica == area_juridica)
    if outcome:
        stmt = stmt.where(Document.outcome == outcome)
    return stmt


def _row_to_result(chunk: Chunk, doc: Document, score: float) -> SearchResult:
    """Map a DB row pair + score to a SearchResult."""
    return SearchResult(
        chunk_id        = str(chunk.id),
        document_id     = str(doc.id),
        content         = chunk.content,
        section_type    = chunk.section_type,
        similarity      = score,
        numero_processo = doc.numero_processo,
        relator         = doc.relator,
        orgao_julgador  = doc.orgao_julgador,
        area_juridica   = doc.area_juridica,
        outcome         = doc.outcome,
        classe          = doc.classe,
        data_julgamento = doc.data_julgamento,
    )


async def keyword_search(
    query: str,
    *,
    k: int                     = 8,
    relator: str | None        = None,
    orgao_julgador: str | None = None,
    area_juridica: str | None  = None,
    outcome: str | None        = None,
) -> list[SearchResult]:
    """
    Full-text search using PostgreSQL tsvector with Portuguese dictionary.

    Converts the query via 'plainto_tsquery('portuguese', ...)`` and ranks
    results with 'ts_rank'.  Higher similarity = better match.
    """
    tsquery = func.plainto_tsquery("portuguese", query)
    rank    = func.ts_rank(Chunk.search_vector, tsquery).label("rank")

    stmt = (
        select(Chunk, Document, rank)
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.search_vector.op("@@")(tsquery))
    )
    stmt = _apply_filters(
        stmt, relator = relator, orgao_julgador = orgao_julgador,
        area_juridica = area_juridica, outcome = outcome,
    )
    stmt = stmt.order_by(rank.desc()).limit(k)

    async with get_session() as session:
        rows = (await session.execute(stmt)).all()

    return [_row_to_result(chunk, doc, float(rank_)) for chunk, doc, rank_ in rows]


def _rrf_merge(
    vector_results: list[SearchResult],
    keyword_results: list[SearchResult],
    k: int,
    rrf_k: int = 60,
) -> list[SearchResult]:
    """
    Reciprocal Rank Fusion of two ranked lists.

    RRF score for each result: 'sum(1 / (rrf_k + rank))' across the lists
    it appears in.  'rrf_k' (default 60) is the standard smoothing constant.
    """
    scores: dict[str, float] = {}
    result_map: dict[str, SearchResult] = {}

    for rank, r in enumerate(vector_results, 1):
        scores[r.chunk_id]     = scores.get(r.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        result_map[r.chunk_id] = r

    for rank, r in enumerate(keyword_results, 1):
        scores[r.chunk_id] = scores.get(r.chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        if r.chunk_id not in result_map:
            result_map[r.chunk_id] = r

    ranked_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:k]

    return [
        SearchResult(
            chunk_id        = result_map[cid].chunk_id,
            document_id     = result_map[cid].document_id,
            content         = result_map[cid].content,
            section_type    = result_map[cid].section_type,
            similarity      = scores[cid],
            numero_processo = result_map[cid].numero_processo,
            relator         = result_map[cid].relator,
            orgao_julgador  = result_map[cid].orgao_julgador,
            area_juridica   = result_map[cid].area_juridica,
            outcome         = result_map[cid].outcome,
            classe          = result_map[cid].classe,
            data_julgamento = result_map[cid].data_julgamento,
        )
        for cid in ranked_ids
    ]


async def hybrid_search(
    query: str,
    *,
    k: int                     = 8,
    vector_k: int              = 20,
    keyword_k: int             = 20,
    rrf_k: int                 = 60,
    relator: str | None        = None,
    orgao_julgador: str | None = None,
    area_juridica: str | None  = None,
    outcome: str | None        = None,
) -> list[SearchResult]:
    """
    Hybrid search: vector + keyword with RRF fusion.

    Fetches 'vector_k' results from cosine search and 'keyword_k' from
    full-text search, then merges via Reciprocal Rank Fusion returning
    the top 'k' results.
    """
    import asyncio

    filter_kwargs = dict(
        relator=relator, orgao_julgador=orgao_julgador,
        area_juridica=area_juridica, outcome=outcome,
    )

    vector_task = search_chunks(query, k=vector_k, **filter_kwargs)
    keyword_task = keyword_search(query, k=keyword_k, **filter_kwargs)

    vector_results, keyword_results = await asyncio.gather(vector_task, keyword_task)

    return _rrf_merge(vector_results, keyword_results, k=k, rrf_k=rrf_k)
