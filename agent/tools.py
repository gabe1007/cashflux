"""
agent/tools.py
--------------
LangChain tools exposed to the LangGraph agent.
"""

from __future__ import annotations

from langchain_core.tools import tool

from retrieval.search import hybrid_search, keyword_search, search_chunks


def _format_results(results) -> str:
    """
    Format search results into readable text for the lawyer.
    """
    if not results:
        return "Nenhum resultado encontrado."

    blocks = []
    for i, r in enumerate(results, 1):
        data = r.data_julgamento.isoformat() if r.data_julgamento else "s/d"
        header = (
            f"[{i}] score={r.similarity:.3f} | {r.section_type} | "
            f"{r.classe} | {r.area_juridica} | {r.outcome}\n"
            f"    Processo: {r.numero_processo} | Relator: {r.relator} | "
            f"Órgão: {r.orgao_julgador} | Julgamento: {data}"
        )
        blocks.append(f"{header}\n{r.content}")
    return "\n\n---\n\n".join(blocks)


_SEARCH_FNS = {
    "hybrid":  hybrid_search,
    "vector":  search_chunks,
    "keyword": keyword_search,
}


@tool
async def buscar_jurisprudencia(
    query: str,
    k: int                      = 8,
    search_mode: str           = "hybrid",
    relator: str | None        = None,
    orgao_julgador: str | None = None,
    area_juridica: str | None  = None,
    outcome: str | None        = None,
) -> str:
    """
    Semantic search over TJSC jurisprudence via vector similarity.

    Use this tool whenever the lawyer needs decisions, ementas, theses, or
    precedents from TJSC on a topic. The `query` should be a natural-language
    description of what is being searched (e.g. "responsabilidade civil do
    Estado por omissão em segurança pública").

    Args:
        query: Natural-language description of what to search for.
        k: Maximum number of chunks to return (default 8).
        search_mode: Search strategy — "hybrid" (default, best overall),
            "vector" (pure semantic), or "keyword" (pure full-text).
            Use "keyword" when the query has exact legal terms, article
            numbers, or case numbers. Use "vector" for broad conceptual
            queries. Use "hybrid" when unsure.
        relator: Optional filter by judge name (partial match).
        orgao_julgador: Optional filter by chamber/court (partial match).
        area_juridica: Optional filter by legal area (e.g. "Direito Civil",
            "Direito Público", "Direito Criminal").
        outcome: Optional filter by outcome (e.g. "provido", "improvido").

    Returns:
        Formatted relevant chunks with metadata and similarity scores.
    """
    search_fn = _SEARCH_FNS.get(search_mode, hybrid_search)
    results = await search_fn(
        query,
        k              = k,
        relator        = relator,
        orgao_julgador = orgao_julgador,
        area_juridica  = area_juridica,
        outcome        = outcome,
    )
    return _format_results(results)


TOOLS = [buscar_jurisprudencia]
