"""extraction — PDF → structured Python objects (no DB, no LLM)."""

from .models import (
    AreaJuridica,
    DecisaoExtraida,
    EmentaSecao,
    Outcome,
    TesesDeJulgamento,
)
from .informativos import extrair, numero_informativo

__all__ = [
    "AreaJuridica",
    "DecisaoExtraida",
    "EmentaSecao",
    "Outcome",
    "TesesDeJulgamento",
    "extrair",
    "numero_informativo",
]
