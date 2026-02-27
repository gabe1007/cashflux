"""
extraction/models.py
--------------------
Domain types for TJSC legal document extraction.

These models define the structured output of the extraction layer and serve as
the shared vocabulary used across the project:
  - extraction (produces DecisaoExtraida)
  - db (maps to SQLAlchemy/pgvector tables)
  - ingestion (pipeline type hints)
  - agent (RAG query results)
"""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, field_validator


# Domain enums and value objects
class AreaJuridica(StrEnum):
    CIVIL          = "Civil"
    COMERCIAL      = "Comercial"
    PUBLICO        = "Público"
    CRIMINAL       = "Criminal"
    ORGAO_ESPECIAL = "Órgão Especial"
    RECURSOS       = "Recursos"
    UNIFORMIZACAO  = "Uniformização"
    PRIMEIRO_GRAU  = "1º Grau"
    DESCONHECIDA   = "Desconhecida"


class Outcome(StrEnum):
    PROCEDENTE              = "procedente"
    IMPROCEDENTE            = "improcedente"
    PARCIALMENTE_PROCEDENTE = "parcialmente_procedente"
    PROVIDO                 = "provido"
    DESPROVIDO              = "desprovido"
    PARCIALMENTE_PROVIDO    = "parcialmente_provido"
    INCONSTITUCIONAL        = "inconstitucional"
    EXTINTO                 = "extinto"
    NAO_CONHECIDO           = "nao_conhecido"
    INDEFERIDO              = "indeferido"
    PREJUDICADO             = "prejudicado"
    DECLINADO               = "declinado"
    DESCONHECIDO            = "desconhecido"


# Pydantic models
class TesesDeJulgamento(BaseModel):
    numero: int
    texto: str


class EmentaSecao(BaseModel):
    """
    A numbered sub-section within an ementa (e.g. I. CASO EM EXAME).

    Attributes:
        numero: Roman numeral identifier ("I", "II", "III", ...).
        titulo: Section title in caps ("CASO EM EXAME", "QUESTÃO EM DISCUSSÃO", ...).
        texto: Section body text.
    """
    numero: str
    titulo: str
    texto: str


class DecisaoExtraida(BaseModel):
    """
    One decision extracted from a TJSC informativo PDF.

    Attributes:
        informativo_numero: Edition number ("157", "158", ...).
        arquivo_origem: Source PDF filename.
        numero_decisao: Sequential decision number within the informativo.
        numero_processo: CNJ case number (XXXXXXX-XX.XXXX.X.XX.XXXX).
        tipo_decisao: Decision type (Acórdão | Sentença | Decisão Monocrática | ...).
        relator: Reporting judge (Des./Desa. or Juiz/Juíza name).
        orgao_julgador: Adjudicating chamber.
        origem: Comarca of origin.
        classe: Case class (Apelação | Agravo de Instrumento | ...).
        data_julgamento: Judgment date as DD/MM/YYYY string; parse to date in the DB layer.
        area_juridica: Legal area classification.
        ementa: Raw ementa text (may include TESE DE JULGAMENTO inline).
        teses_de_julgamento: Numbered legal theses extracted from the decision.
        dispositivos_relevantes: Law articles cited.
        jurisprudencia_relevante: Precedents cited.
        ementa_secoes: Structured roman-numeral sub-sections of the ementa.
        outcome: Inferred decision outcome.
        texto_raw: Full raw block text before parsing.
    """

    informativo_numero: str
    arquivo_origem: str

    numero_decisao: int
    numero_processo: str
    tipo_decisao: str

    relator: str
    orgao_julgador: str
    origem: str
    classe: str

    data_julgamento: str

    area_juridica: AreaJuridica
    ementa: str
    teses_de_julgamento: list[TesesDeJulgamento]
    dispositivos_relevantes: list[str] = []
    jurisprudencia_relevante: list[str] = []
    ementa_secoes: list[EmentaSecao] = []
    outcome: Outcome
    texto_raw: str

    @field_validator("numero_processo")
    @classmethod
    def validar_processo(cls, v: str) -> str:
        # Remove any whitespace/newlines embedded in a line-broken CNJ number
        return re.sub(r"\s+", "", v)
