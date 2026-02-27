"""extraction — PDF → structured Python objects (no DB, no LLM)."""

from extraction.informativos import DecisaoExtraida, TesesDeJulgamento, extrair_informativos

__all__ = ["DecisaoExtraida", "TesesDeJulgamento", "extrair_informativos"]
