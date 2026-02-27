"""extraction — PDF → structured Python objects (no DB, no LLM)."""

from .models import (
    AreaJuridica,
    DecisaoExtraida,
    EmentaSecao,
    Outcome,
    TesesDeJulgamento,
)
from .informativos import extrair_informativos

__all__ = [
    "AreaJuridica",
    "DecisaoExtraida",
    "EmentaSecao",
    "Outcome",
    "TesesDeJulgamento",
    "extrair_informativos",
]
