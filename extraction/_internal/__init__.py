"""extraction._internal — private implementation modules."""

from .patterns import (
    AREA_MAP,
    CLASSE_RE,
    DATA_RE,
    DISPOSITIVOS_RE,
    EMENTA_SECAO_RE,
    JURISPRUDENCIA_RE,
    META_LABEL_RE,
    OUTCOME_PATTERNS,
    PROCESSO_RE,
    SECTION_HEADER_RE,
    TESE_ITEM_RE,
    TESE_LOWER_RE,
    TESE_UPPER_RE,
)
from .text import (
    dividir_secoes,
    extrair_texto_pdf,
    limpar_texto,
    normalizar_campo,
)
