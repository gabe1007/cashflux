"""
extraction/_internal/patterns.py
--------------------------------
Compiled regex patterns and mapping constants used by informativos.py.
Internal module — not intended for import outside extraction/.
"""

from __future__ import annotations

import re

from ..models import AreaJuridica, Outcome


# --- Area / Section classification ---

# Section header patterns → AreaJuridica mapping (order matters: most specific first)
AREA_MAP: list[tuple[re.Pattern[str], AreaJuridica]] = [
    (re.compile(r"Órgão Especial", re.I), AreaJuridica.ORGAO_ESPECIAL),
    (re.compile(r"Direito\s+P[úu]blico", re.I), AreaJuridica.PUBLICO),
    (re.compile(r"Direito\s+Comercial", re.I), AreaJuridica.COMERCIAL),
    (re.compile(r"Direito\s+Civil", re.I), AreaJuridica.CIVIL),
    (re.compile(r"Crimin", re.I), AreaJuridica.CRIMINAL),
    (re.compile(r"Turma[s]?\s+de\s+Recurso|Turmas?\s+Recursal", re.I), AreaJuridica.RECURSOS),
    (re.compile(r"Uniformiza", re.I), AreaJuridica.UNIFORMIZACAO),
    (re.compile(r"(?:Senten[çc]as?|Decis[õo]es?)\s+.*?(?:1[oº]|Primeiro)\s+Grau", re.I), AreaJuridica.PRIMEIRO_GRAU),
    (re.compile(r"Vice.Presid[eê]ncia", re.I), AreaJuridica.RECURSOS),
]

# Lines that are pure section headers (appear between decisions)
SECTION_HEADER_RE = re.compile(
    r"^(?:"
    r"Órgão Especial"
    r"|(?:Primeiro |Segundo |Terceiro )?Grupo de Câmaras de Direito (?:Civil|Comercial|Público)"
    r"|Câmaras de Direito (?:Civil|Comercial|Público)"
    r"|Câmaras Criminais"
    r"|Turmas? de Recursos?"
    r"|Turma de Uniformização"
    r"|Sentenças(?: / Decisões)?(?: de)? 1[oº] Grau"
    r"|Decisões Monocráticas das Vice-Presidências"
    r"|Primeiro Grupo de Direito Criminal"
    r"|Segundo Grupo de Direito Criminal"
    r")$",
    re.MULTILINE,
)


# --- Case metadata ---

# CNJ case number inside "Processo: XXXXXXX-XX.XXXX.X.XX.XXXX (tipo)".
# Allow optional whitespace (including newlines) between segments — the PDF
# renderer sometimes breaks the number mid-field.
PROCESSO_RE = re.compile(
    r"Processo:\s*"
    r"(\d{7}-\s*\d{2}\s*\.\s*\d{4}\s*\.\s*\d\s*\.\s*\d{2}\s*\.\s*\d{4})"  # grupo 1
    r"\s*\(([^)\n]+)\)",  # grupo 2: tipo (Acórdão, Sentença, ...)
)

# All known metadata field labels (handles newlines within multi-word labels)
META_LABEL_RE = re.compile(
    r"(?:Processo|Relator[a]?(?:\s+p/\s+o\s+acórdão)?|Juiz[a]?|Origem"
    r"|Órgão\s+Julgador|Data\s+de\s+Julgamento|Classe):",
    re.IGNORECASE,
)

# Date inside Data de Julgamento value
DATA_RE = re.compile(r"\d{2}/\d{2}/\d{4}")

# Classe: is used as a block-end marker in _dividir_decisoes.
# The value may be on the same line ("Classe: Apelação.") or the next line
# ("Classe:\nApelação.") — so we allow an optional newline before the value.
CLASSE_RE = re.compile(r"Classe:[ \t]*\n?.+", re.MULTILINE)


# --- Ementa enrichment ---

# Tese de Julgamento — two formats:
# 1. Mixed-case standalone (after ementa body, before metadata)
TESE_LOWER_RE = re.compile(
    r"Tese[s]? de [Jj]ulgamento:?\s*(.+?)(?=(?:Dispositivos|Jurisprud[eê]ncia|Processo:|\Z))",
    re.DOTALL | re.IGNORECASE,
)
# 2. UPPERCASE inline in ementa body
TESE_UPPER_RE = re.compile(
    r"TESE[S]?\s+DE\s+JULGAMENTO:?\s*(.+?)(?=(?:DISPOSITIVOS|JURISPRUD[EÊ]NCIA|Processo:|\Z))",
    re.DOTALL,
)

# Individual numbered tese items: "1. text." or "1. text" up to next "2. " etc.
TESE_ITEM_RE = re.compile(r"(\d+)\.\s+(.+?)(?=\s*\d+\.\s|\Z)", re.DOTALL)

# Outcome keywords (checked in order of specificity — most specific first)
OUTCOME_PATTERNS: list[tuple[re.Pattern[str], Outcome]] = [
    (re.compile(r"\bPARCIALMENTE\s+PROCEDENTE", re.I), Outcome.PARCIALMENTE_PROCEDENTE),
    (re.compile(r"\bPARCIALMENTE\s+PROVID", re.I), Outcome.PARCIALMENTE_PROVIDO),
    (re.compile(r"\bIMPROCEDEN", re.I), Outcome.IMPROCEDENTE),
    (re.compile(r"\bPROCEDEN", re.I), Outcome.PROCEDENTE),
    (re.compile(r"\bDESPROVID", re.I), Outcome.DESPROVIDO),
    (re.compile(r"\bPROVID", re.I), Outcome.PROVIDO),
    (re.compile(r"\bINCONSTITUCIONAL", re.I), Outcome.INCONSTITUCIONAL),
    (re.compile(r"\bEXTINT[OA]", re.I), Outcome.EXTINTO),
    (re.compile(r"\bN[ÃA]O\s+CONHECID", re.I), Outcome.NAO_CONHECIDO),
    (re.compile(r"\bINDEFERID", re.I), Outcome.INDEFERIDO),
    (re.compile(r"\bPREJUDICAD", re.I), Outcome.PREJUDICADO),
    (re.compile(r"\bDECLIN", re.I), Outcome.DECLINADO),
]

# Dispositivos relevantes citados — two format variants:
# 1. ALL CAPS inline: "DISPOSITIVOS RELEVANTES CITADOS: CPC, ART. 966, V; ..."
# 2. Mixed-case standalone: "Dispositivos\nrelevantes citados: CPC, arts. 561, ..."
# Terminates at Jurisprudência, Processo:, or end of block.
DISPOSITIVOS_RE = re.compile(
    r"Dispositivos?\s+relevantes?\s+citad[oa]s?:?\s*(.+?)"
    r"(?=Jurisprud[eê]ncia|Processo:|\Z)",
    re.DOTALL | re.IGNORECASE,
)

# Jurisprudência relevante citada — same two format variants.
# Terminates at Processo: or end of block.
JURISPRUDENCIA_RE = re.compile(
    r"Jurisprud[eê]ncia\s+relevante\s+citada:?\s*(.+?)"
    r"(?=Processo:|\Z)",
    re.DOTALL | re.IGNORECASE,
)

# --- Citation splitting (jurisprudência / dispositivos) ---

# Court/case/law prefixes that indicate the START of a new citation
CITATION_START_RE = re.compile(
    r"^(?:STJ|STF|TJSC|TJSP|TJPR|TJRS|TJRJ|TJMG|TJGO|TRF\d?|TST|TSE"
    r"|Súmula|SÚMULA|S[úu]mulas"
    r"|Tema\s+\d"
    r"|Apela[çc][ãa]o|Agravo|REsp|AREsp|AgInt|AgRg|EDcl|RHC|HC|RE\b|AI\b"
    r"|Conflito|A[çc][ãa]o\s+Rescis[óo]ria"
    r"|CC\b|CDC\b|CPC\b|CP\b|CPP\b|CTN\b|CLT\b|ECA\b|CF\b|CRFB\b|LRP\b"
    r"|Lei\b|Decreto\b|C[óo]digo\b|Constitui[çc][ãa]o\b|Portaria\b"
    r"|\d+\.)",
    re.IGNORECASE,
)

# Bare court name with no case details — should be merged with the next segment
BARE_COURT_RE = re.compile(
    r"^(?:STJ|STF|TJSC|TJSP|TJPR|TJRS|TJRJ|TJMG|TJGO|TRF\d?|TST|TSE)$",
    re.IGNORECASE,
)


# Ementa sub-sections: roman numeral sections like "I. CASO EM EXAME. 1. ..."
# or "I. CASO EM EXAMEAutora ajuizou..." (title flows into narrative).
# In normalized ementas the title is ALL CAPS; body begins at the first
# lowercase letter, digit, or period+space after the title.
# Captures: (roman_numeral, TITLE, body_text)
EMENTA_SECAO_RE = re.compile(
    r"(I{1,3}|IV|VI{0,3}|V)\.\s+"
    r"([A-ZÀ-Ú][A-ZÀ-Ú ]+)"
    r"\.?\s*"
    r"(.+?)"
    r"(?=\s+(?:I{1,3}|IV|VI{0,3}|V)\.\s+[A-ZÀ-Ú]{2}|\Z)",
    re.DOTALL,
)
