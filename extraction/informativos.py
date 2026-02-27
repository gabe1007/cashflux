"""
extraction/informativos.py
--------------------------
Extracts structured decisions from TJSC informativo PDFs.

Entry point:
    extrair_informativos(pdf_path) -> list[DecisaoExtraida]

Each returned DecisaoExtraida represents one decision from Section II (DECISÕES).
Section I (SUMA) is ignored.

No database access. No LLM calls. Pure text extraction + regex.
"""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from pathlib import Path

import fitz  # PyMuPDF
from pydantic import BaseModel, field_validator


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------


class AreaJuridica(StrEnum):
    CIVIL = "Civil"
    COMERCIAL = "Comercial"
    PUBLICO = "Público"
    CRIMINAL = "Criminal"
    ORGAO_ESPECIAL = "Órgão Especial"
    RECURSOS = "Recursos"
    UNIFORMIZACAO = "Uniformização"
    PRIMEIRO_GRAU = "1º Grau"
    DESCONHECIDA = "Desconhecida"


class Outcome(StrEnum):
    PROCEDENTE = "procedente"
    IMPROCEDENTE = "improcedente"
    PARCIALMENTE_PROCEDENTE = "parcialmente_procedente"
    PROVIDO = "provido"
    DESPROVIDO = "desprovido"
    PARCIALMENTE_PROVIDO = "parcialmente_provido"
    INCONSTITUCIONAL = "inconstitucional"
    EXTINTO = "extinto"
    NAO_CONHECIDO = "nao_conhecido"
    INDEFERIDO = "indeferido"
    PREJUDICADO = "prejudicado"
    DECLINADO = "declinado"
    DESCONHECIDO = "desconhecido"


class TesesDeJulgamento(BaseModel):
    numero: int
    texto: str


class EmentaSecao(BaseModel):
    """A numbered sub-section within an ementa (e.g. I. CASO EM EXAME)."""
    numero: str       # Roman numeral: "I", "II", "III", ...
    titulo: str       # Section title: "CASO EM EXAME", "QUESTÃO", ...
    texto: str        # Section body text

class DecisaoExtraida(BaseModel):
    """One decision extracted from a TJSC informativo PDF."""

    # Location
    informativo_numero: str  # "157", "158", ...
    arquivo_origem: str  # filename only

    # Decision identity
    numero_decisao: int
    numero_processo: str  # CNJ format: XXXXXXX-XX.XXXX.X.XX.XXXX
    tipo_decisao: str  # Acórdão | Sentença | Decisão Monocrática | ...

    # Parties / court
    relator: str  # Des./Desa. name or Juiz/Juíza name
    orgao_julgador: str
    origem: str
    classe: str  # Apelação | Agravo de Instrumento | ...

    # Date
    data_julgamento: str  # DD/MM/YYYY — kept as str; parse to date in DB layer

    # Content
    area_juridica: AreaJuridica
    ementa: str  # raw ementa text (may include TESE DE JULGAMENTO inline)
    teses_de_julgamento: list[TesesDeJulgamento]
    dispositivos_relevantes: list[str] = []   # law articles cited
    jurisprudencia_relevante: list[str] = []  # precedents cited
    ementa_secoes: list[EmentaSecao] = []     # structured sub-sections
    outcome: Outcome
    texto_raw: str  # full block text before parsing

    @field_validator("numero_processo")
    @classmethod
    def validar_processo(cls, v: str) -> str:
        # Remove any whitespace/newlines embedded in a line-broken CNJ number
        return re.sub(r"\s+", "", v)


# ---------------------------------------------------------------------------
# Internal constants
# ---------------------------------------------------------------------------

# Section header patterns → AreaJuridica mapping (order matters: most specific first)
_AREA_MAP: list[tuple[re.Pattern[str], AreaJuridica]] = [
    (re.compile(r"Órgão Especial", re.I), AreaJuridica.ORGAO_ESPECIAL),
    (re.compile(r"Direito\s+P[úu]blico", re.I), AreaJuridica.PUBLICO),
    (re.compile(r"Direito\s+Comercial", re.I), AreaJuridica.COMERCIAL),
    (re.compile(r"Direito\s+Civil", re.I), AreaJuridica.CIVIL),
    (re.compile(r"Crimin", re.I), AreaJuridica.CRIMINAL),  # matches "Criminal" and "Criminais"
    (re.compile(r"Turma[s]?\s+de\s+Recurso|Turmas?\s+Recursal", re.I), AreaJuridica.RECURSOS),
    (re.compile(r"Uniformiza", re.I), AreaJuridica.UNIFORMIZACAO),
    (re.compile(r"(?:Senten[çc]as?|Decis[õo]es?)\s+.*?(?:1[oº]|Primeiro)\s+Grau", re.I), AreaJuridica.PRIMEIRO_GRAU),
    (re.compile(r"Vice.Presid[eê]ncia", re.I), AreaJuridica.RECURSOS),
]

# Lines that are pure section headers (appear between decisions)
_SECTION_HEADER_RE = re.compile(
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

# CNJ case number inside "Processo: XXXXXXX-XX.XXXX.X.XX.XXXX (tipo)".
# Allow optional whitespace (including newlines) between segments — the PDF
# renderer sometimes breaks the number mid-field.
_PROCESSO_RE = re.compile(
    r"Processo:\s*"
    r"(\d{7}-\s*\d{2}\s*\.\s*\d{4}\s*\.\s*\d\s*\.\s*\d{2}\s*\.\s*\d{4})"  # grupo 1
    r"\s*\(([^)\n]+)\)",  # grupo 2: tipo (Acórdão, Sentença, ...)
)

# All known metadata field labels (handles newlines within multi-word labels)
_META_LABEL_RE = re.compile(
    r"(?:Processo|Relator[a]?|Juiz[a]?|Origem"
    r"|Órgão\s+Julgador|Data\s+de\s+Julgamento|Classe):",
    re.IGNORECASE,
)

# Date inside Data de Julgamento value
_DATA_RE = re.compile(r"\d{2}/\d{2}/\d{4}")

# Classe: is used as a block-end marker in _dividir_decisoes.
# The value may be on the same line ("Classe: Apelação.") or the next line
# ("Classe:\nApelação.") — so we allow an optional newline before the value.
_CLASSE_RE = re.compile(r"Classe:[ \t]*\n?.+", re.MULTILINE)

# Tese de Julgamento — two formats:
# 1. Mixed-case standalone (after ementa body, before metadata)
_TESE_LOWER_RE = re.compile(
    r"Tese[s]? de [Jj]ulgamento:?\s*(.+?)(?=(?:Dispositivos|Jurisprud[eê]ncia|Processo:|\Z))",
    re.DOTALL | re.IGNORECASE,
)
# 2. UPPERCASE inline in ementa body
_TESE_UPPER_RE = re.compile(
    r"TESE[S]?\s+DE\s+JULGAMENTO:?\s*(.+?)(?=(?:DISPOSITIVOS|JURISPRUD[EÊ]NCIA|Processo:|\Z))",
    re.DOTALL,
)

# Individual numbered tese items: "1. text." or "1. text" up to next "2. " etc.
_TESE_ITEM_RE = re.compile(r"(\d+)\.\s+(.+?)(?=\s*\d+\.\s|\Z)", re.DOTALL)

# Outcome keywords (checked in order of specificity — most specific first)
_OUTCOME_PATTERNS: list[tuple[re.Pattern[str], Outcome]] = [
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
_DISPOSITIVOS_RE = re.compile(
    r"Dispositivos?\s+relevantes?\s+citad[oa]s?:?\s*(.+?)"
    r"(?=Jurisprud[eê]ncia|Processo:|\Z)",
    re.DOTALL | re.IGNORECASE,
)

# Jurisprudência relevante citada — same two format variants.
# Terminates at Processo: or end of block.
_JURISPRUDENCIA_RE = re.compile(
    r"Jurisprud[eê]ncia\s+relevante\s+citada:?\s*(.+?)"
    r"(?=Processo:|\Z)",
    re.DOTALL | re.IGNORECASE,
)

# Ementa sub-sections: roman numeral sections like "I. CASO EM EXAME. 1. ..."
# or "I. CASO EM EXAMEAutora ajuizou..." (title flows into narrative).
# In normalized ementas the title is ALL CAPS; body begins at the first
# lowercase letter, digit, or period+space after the title.
# Captures: (roman_numeral, TITLE, body_text)
_EMENTA_SECAO_RE = re.compile(
    r"(I{1,3}|IV|VI{0,3}|V)\.\s+"
    r"([A-ZÀ-Ú][A-ZÀ-Ú ]+)"          # title: CASO EM EXAME (greedy — all caps words)
    r"\.?\s*"                          # optional period + optional whitespace
    r"(.+?)"                           # body: any text
    r"(?=\s+(?:I{1,3}|IV|VI{0,3}|V)\.\s+[A-ZÀ-Ú]{2}|\Z)",
    re.DOTALL,
)


# ---------------------------------------------------------------------------
# Text cleaning
# ---------------------------------------------------------------------------


def _limpar_texto(raw: str) -> str:
    """Remove PDF navigation artifacts and normalize whitespace."""
    # Remove "Início" navigation links baked into the PDF
    texto = re.sub(r"\nInício", "", raw)
    # Collapse multiple blank lines
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto


def _normalizar_campo(valor: str) -> str:
    """Collapse internal whitespace and newlines in a single field value."""
    return " ".join(valor.split())


# ---------------------------------------------------------------------------
# Section splitting
# ---------------------------------------------------------------------------


def _extrair_texto_pdf(caminho: Path) -> str:
    """Extract full plain text from a PDF, page by page."""
    doc = fitz.open(str(caminho))
    paginas = [pagina.get_text() for pagina in doc]
    doc.close()
    return "".join(paginas)


def _dividir_secoes(texto: str) -> tuple[str, str]:
    """
    Split informativo text into (secao_i, secao_ii).
    Returns empty string for secao_i if not found.
    """
    idx_ii = texto.find("II - DECISÕES")
    if idx_ii == -1:
        # Fallback: try without accent
        idx_ii = texto.find("II - DECIS")
    if idx_ii == -1:
        return texto, ""

    idx_i = texto.find("I - SUMA")
    secao_i = texto[idx_i:idx_ii] if idx_i != -1 else ""
    secao_ii = texto[idx_ii:]
    return secao_i, secao_ii


# ---------------------------------------------------------------------------
# Area classification
# ---------------------------------------------------------------------------


def _classificar_area(header: str) -> AreaJuridica:
    for pattern, area in _AREA_MAP:
        if pattern.search(header):
            return area
    return AreaJuridica.DESCONHECIDA


def _construir_mapa_areas(secao_ii: str) -> list[tuple[int, AreaJuridica]]:
    """
    Return a list of (position, area) for every section header in secao_ii.
    Used to assign area to each decision based on which header precedes it.
    """
    mapa: list[tuple[int, AreaJuridica]] = []
    for m in _SECTION_HEADER_RE.finditer(secao_ii):
        area = _classificar_area(m.group())
        mapa.append((m.start(), area))
    return mapa


def _area_para_posicao(pos: int, mapa: list[tuple[int, AreaJuridica]]) -> AreaJuridica:
    """Find the most recent area header before pos."""
    area = AreaJuridica.DESCONHECIDA
    for header_pos, header_area in mapa:
        if header_pos < pos:
            area = header_area
        else:
            break
    return area


# ---------------------------------------------------------------------------
# Decision block parsing
# ---------------------------------------------------------------------------


def _extrair_teses(bloco: str) -> list[TesesDeJulgamento]:
    """Extract numbered Tese de Julgamento items from a decision block."""
    teses_texto: str | None = None

    # Try mixed-case standalone section first (more structured)
    m = _TESE_LOWER_RE.search(bloco)
    if m:
        teses_texto = m.group(1)
    else:
        # Try UPPERCASE inline in ementa
        m = _TESE_UPPER_RE.search(bloco)
        if m:
            teses_texto = m.group(1)

    if not teses_texto:
        return []

    teses: list[TesesDeJulgamento] = []
    for item_m in _TESE_ITEM_RE.finditer(teses_texto):
        numero = int(item_m.group(1))
        texto = _normalizar_campo(item_m.group(2))
        teses.append(TesesDeJulgamento(numero=numero, texto=texto))

    return teses


def _extrair_dispositivos(bloco: str) -> list[str]:
    """Extract law articles from 'Dispositivos relevantes citados:' section."""
    m = _DISPOSITIVOS_RE.search(bloco)
    if not m:
        return []
    raw = m.group(1)
    # Split on semicolons, normalize each item
    items = [_normalizar_campo(item).strip(". ") for item in raw.split(";")]
    return [item for item in items if item]


def _extrair_jurisprudencia(bloco: str) -> list[str]:
    """Extract precedent citations from 'Jurisprudência relevante citada:' section."""
    m = _JURISPRUDENCIA_RE.search(bloco)
    if not m:
        return []
    raw = m.group(1)
    # Split on semicolons, normalize each item
    items = [_normalizar_campo(item).strip(". ") for item in raw.split(";")]
    return [item for item in items if item]


def _extrair_ementa_secoes(ementa: str) -> list[EmentaSecao]:
    """Extract roman-numeral sub-sections from ementa text (I. CASO EM EXAME, etc.)."""
    secoes: list[EmentaSecao] = []
    for m in _EMENTA_SECAO_RE.finditer(ementa):
        numero = m.group(1)
        titulo = _normalizar_campo(m.group(2))
        texto = _normalizar_campo(m.group(3))
        # Filter false positives: real section titles are multi-word (e.g.
        # "CASO EM EXAME", "QUESTÃO EM DISCUSSÃO") — skip single-word matches
        # like "ART" from legal article references (e.g. "I. ART. 80")
        if len(titulo.split()) < 2:
            continue
        secoes.append(EmentaSecao(numero=numero, titulo=titulo, texto=texto))
    return secoes


def _inferir_outcome(ementa: str) -> Outcome:
    """Infer decision outcome from ementa text."""
    for pattern, outcome in _OUTCOME_PATTERNS:
        if pattern.search(ementa):
            return outcome
    return Outcome.DESCONHECIDO


def _extrair_ementa(bloco: str, num_decisao: int) -> str:
    """
    Extract the ementa body from a decision block.
    Covers both 'N. EMENTA: [text]' and 'N. [narrative text]' formats.
    """
    # Remove the decision number prefix
    sem_num = re.sub(rf"^{num_decisao}\.\s*", "", bloco.strip())

    # Strip the leading "EMENTA: " keyword if present
    sem_num = re.sub(r"^EMENTA:\s*", "", sem_num, flags=re.IGNORECASE)

    # Ementa ends where the metadata block begins (Processo:)
    idx_processo = sem_num.find("Processo:")
    if idx_processo != -1:
        ementa = sem_num[:idx_processo]
    else:
        ementa = sem_num

    return _normalizar_campo(ementa)


def _parsear_metadata(bloco: str) -> dict[str, str]:
    """
    Parse the metadata fields (Processo, Relator, Origem, etc.)
    from a decision block.

    Uses a label-split strategy: find all field label positions, then extract
    the value as the text between consecutive labels. This handles field labels
    that wrap across lines (e.g. "Data de\\nJulgamento:", "Órgão\\nJulgador:").

    Returns a dict with keys: numero_processo, tipo_decisao, relator,
    origem, orgao_julgador, data_julgamento, classe.
    """
    meta: dict[str, str] = {
        "numero_processo": "",
        "tipo_decisao": "",
        "relator": "",
        "origem": "",
        "orgao_julgador": "",
        "data_julgamento": "",
        "classe": "",
    }

    idx = bloco.find("Processo:")
    if idx == -1:
        return meta
    metadata_str = bloco[idx:]

    # Extract Processo + tipo separately (they have a structured sub-format)
    pm = _PROCESSO_RE.search(metadata_str)
    if pm:
        meta["numero_processo"] = pm.group(1)
        meta["tipo_decisao"] = _normalizar_campo(pm.group(2))

    # Split remaining metadata on any known field label to get (label → value) pairs
    label_matches = list(_META_LABEL_RE.finditer(metadata_str))
    for i, lm in enumerate(label_matches):
        raw_label = re.sub(r"\s+", " ", lm.group()).rstrip(":").lower()
        value_start = lm.end()
        value_end = label_matches[i + 1].start() if i + 1 < len(label_matches) else len(metadata_str)
        value = _normalizar_campo(metadata_str[value_start:value_end]).strip(". ")

        if "processo" in raw_label:
            pass  # already parsed above
        elif "relator" in raw_label or "juiz" in raw_label:
            meta["relator"] = value
        elif "origem" in raw_label:
            meta["origem"] = value
        elif "órgão" in raw_label or "orgao" in raw_label:
            meta["orgao_julgador"] = value
        elif "data" in raw_label:
            dm = _DATA_RE.search(value)
            if dm:
                meta["data_julgamento"] = dm.group()
        elif "classe" in raw_label:
            meta["classe"] = value.rstrip(".")

    return meta


def _parsear_decisao(
    bloco: str,
    area: AreaJuridica,
    informativo_numero: str,
    arquivo_origem: str,
) -> DecisaoExtraida | None:
    """
    Parse one raw decision block into a DecisaoExtraida.
    Returns None if the block is not a valid decision (missing Processo:).
    """
    if "Processo:" not in bloco:
        return None

    # Extract decision number from the start of the block
    num_m = re.match(r"^(\d+)\.", bloco.strip())
    if not num_m:
        return None
    numero_decisao = int(num_m.group(1))

    ementa = _extrair_ementa(bloco, numero_decisao)
    teses = _extrair_teses(bloco)
    dispositivos = _extrair_dispositivos(bloco)
    jurisprudencia = _extrair_jurisprudencia(bloco)
    ementa_secoes = _extrair_ementa_secoes(ementa)
    outcome = _inferir_outcome(bloco)
    meta = _parsear_metadata(bloco)

    if not meta["numero_processo"]:
        return None

    return DecisaoExtraida(
        informativo_numero=informativo_numero,
        arquivo_origem=arquivo_origem,
        numero_decisao=numero_decisao,
        numero_processo=meta["numero_processo"],
        tipo_decisao=meta["tipo_decisao"],
        relator=meta["relator"],
        orgao_julgador=meta["orgao_julgador"],
        origem=meta["origem"],
        classe=meta["classe"],
        data_julgamento=meta["data_julgamento"],
        area_juridica=area,
        ementa=ementa,
        teses_de_julgamento=teses,
        dispositivos_relevantes=dispositivos,
        jurisprudencia_relevante=jurisprudencia,
        ementa_secoes=ementa_secoes,
        outcome=outcome,
        texto_raw=bloco,
    )


# ---------------------------------------------------------------------------
# Section II splitting into individual decision blocks
# ---------------------------------------------------------------------------


def _dividir_decisoes(
    secao_ii: str,
    mapa_areas: list[tuple[int, AreaJuridica]],
) -> list[tuple[str, AreaJuridica]]:
    """
    Split Section II into (bloco_texto, area) pairs, one per decision.

    Strategy: anchor on Processo: CNJ pattern (present in every decision).
    For each Processo:, find its Classe: ending (block_end) and its decision
    start by scanning FORWARD from the previous Classe: boundary — this avoids
    confusing internal paragraph numbers (1. 2. 3. ...) with decision numbers.
    """
    resultado: list[tuple[str, AreaJuridica]] = []

    # Find all Processo: anchors
    processo_matches = list(_PROCESSO_RE.finditer(secao_ii))
    if not processo_matches:
        return resultado

    # Build list of (block_start, block_end, area) for each decision
    blocos_posicoes: list[tuple[int, int, AreaJuridica]] = []

    # Track the end of the previous decision's Classe: field
    prev_classe_end: int = 0

    for pm in processo_matches:
        # Find Classe: after this Processo: → marks block_end
        after_processo = secao_ii[pm.start():]
        classe_m = _CLASSE_RE.search(after_processo)
        if not classe_m:
            continue
        block_end = pm.start() + classe_m.end()

        # Decision starts at the FIRST "^\d+." in the region between
        # the previous decision's end and this Processo:.
        # This correctly skips section headers (no leading digits) and avoids
        # internal paragraph numbers by scanning forward, not backward.
        search_region = secao_ii[prev_classe_end : pm.start()]
        first_num_m = re.search(r"(?m)^\d+\.", search_region)
        if not first_num_m:
            prev_classe_end = block_end
            continue
        block_start = prev_classe_end + first_num_m.start()

        area = _area_para_posicao(block_start, mapa_areas)
        blocos_posicoes.append((block_start, block_end, area))

        prev_classe_end = block_end

    # Extract and deduplicate blocks
    seen_nums: set[int] = set()
    for block_start, block_end, area in blocos_posicoes:
        bloco = secao_ii[block_start:block_end].strip()
        num_m = re.match(r"^(\d+)\.", bloco)
        if not num_m:
            continue
        num = int(num_m.group(1))
        if num in seen_nums:
            continue
        seen_nums.add(num)
        resultado.append((bloco, area))

    return resultado


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def _numero_informativo(caminho: Path) -> str:
    """Extract informativo edition number from filename, e.g. '157'."""
    m = re.search(r"informativo-(\d+)-", caminho.name)
    return m.group(1) if m else "000"


def extrair_informativos(pdf_path: Path) -> list[DecisaoExtraida]:
    """
    Extract all decisions from a single TJSC informativo PDF.

    Args:
        pdf_path: Path to the informativo PDF file.

    Returns:
        List of DecisaoExtraida, one per decision in Section II.
        Empty list if the PDF has no parseable Section II.
    """
    informativo_numero = _numero_informativo(pdf_path)
    arquivo_origem = pdf_path.name

    texto_raw = _extrair_texto_pdf(pdf_path)
    texto_limpo = _limpar_texto(texto_raw)

    _, secao_ii = _dividir_secoes(texto_limpo)
    if not secao_ii:
        return []

    mapa_areas = _construir_mapa_areas(secao_ii)
    blocos = _dividir_decisoes(secao_ii, mapa_areas)

    decisoes: list[DecisaoExtraida] = []
    for bloco, area in blocos:
        decisao = _parsear_decisao(bloco, area, informativo_numero, arquivo_origem)
        if decisao:
            decisoes.append(decisao)

    return sorted(decisoes, key=lambda d: d.numero_decisao)


# ---------------------------------------------------------------------------
# Manual inspection entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        pdf_path = Path(sys.argv[1])
    else:
        pdfs = sorted(Path("data/informativos").glob("informativo-157*.pdf"))
        if not pdfs:
            pdfs = sorted(Path("data/informativos").glob("*.pdf"))
        pdf_path = pdfs[0]

    print(f"Extracting: {pdf_path.name}\n")
    decisoes = extrair_informativos(pdf_path)
    print(f"Total decisions: {len(decisoes)}\n")
    print("=" * 72)

    for d in decisoes:
        print(f"\n[{d.numero_decisao}] {d.classe}")
        print(f"  Área:     {d.area_juridica}")
        print(f"  Outcome:  {d.outcome}")
        print(f"  Processo: {d.numero_processo} ({d.tipo_decisao})")
        print(f"  Relator:  {d.relator}")
        print(f"  Órgão:    {d.orgao_julgador}")
        print(f"  Origem:   {d.origem}")
        print(f"  Data:     {d.data_julgamento}")
        print(f"  Ementa:   {d.ementa[:120]}{'...' if len(d.ementa) > 120 else ''}")
        if d.teses_de_julgamento:
            print(f"  Teses ({len(d.teses_de_julgamento)}):")
            for t in d.teses_de_julgamento:
                print(f"    {t.numero}. {t.texto[:100]}{'...' if len(t.texto) > 100 else ''}")
        if d.dispositivos_relevantes:
            print(f"  Dispositivos ({len(d.dispositivos_relevantes)}):")
            for item in d.dispositivos_relevantes:
                print(f"    - {item[:100]}{'...' if len(item) > 100 else ''}")
        if d.jurisprudencia_relevante:
            print(f"  Jurisprudência ({len(d.jurisprudencia_relevante)}):")
            for item in d.jurisprudencia_relevante:
                print(f"    - {item[:100]}{'...' if len(item) > 100 else ''}")
        if d.ementa_secoes:
            print(f"  Seções da ementa ({len(d.ementa_secoes)}):")
            for s in d.ementa_secoes:
                print(f"    {s.numero}. {s.titulo}: {s.texto[:80]}{'...' if len(s.texto) > 80 else ''}")
        print("-" * 72)
