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
from pathlib import Path

import fitz

from .models import (
    AreaJuridica,
    DecisaoExtraida,
    EmentaSecao,
    Outcome,
    TesesDeJulgamento,
)
from ._patterns import (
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
    for pattern, area in AREA_MAP:
        if pattern.search(header):
            return area
    return AreaJuridica.DESCONHECIDA


def _construir_mapa_areas(secao_ii: str) -> list[tuple[int, AreaJuridica]]:
    """
    Return a list of (position, area) for every section header in secao_ii.
    Used to assign area to each decision based on which header precedes it.
    """
    mapa: list[tuple[int, AreaJuridica]] = []
    for m in SECTION_HEADER_RE.finditer(secao_ii):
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
    m = TESE_LOWER_RE.search(bloco)
    if m:
        teses_texto = m.group(1)
    else:
        # Try UPPERCASE inline in ementa
        m = TESE_UPPER_RE.search(bloco)
        if m:
            teses_texto = m.group(1)

    if not teses_texto:
        return []

    teses: list[TesesDeJulgamento] = []
    for item_m in TESE_ITEM_RE.finditer(teses_texto):
        numero = int(item_m.group(1))
        texto = _normalizar_campo(item_m.group(2))
        teses.append(TesesDeJulgamento(numero=numero, texto=texto))

    return teses


def _extrair_dispositivos(bloco: str) -> list[str]:
    """Extract law articles from 'Dispositivos relevantes citados:' section."""
    m = DISPOSITIVOS_RE.search(bloco)
    if not m:
        return []
    raw = m.group(1)
    # Split on semicolons, normalize each item
    items = [_normalizar_campo(item).strip(". ") for item in raw.split(";")]
    return [item for item in items if item]


def _extrair_jurisprudencia(bloco: str) -> list[str]:
    """Extract precedent citations from 'Jurisprudência relevante citada:' section."""
    m = JURISPRUDENCIA_RE.search(bloco)
    if not m:
        return []
    raw = m.group(1)
    # Split on semicolons, normalize each item
    items = [_normalizar_campo(item).strip(". ") for item in raw.split(";")]
    return [item for item in items if item]


def _extrair_ementa_secoes(ementa: str) -> list[EmentaSecao]:
    """Extract roman-numeral sub-sections from ementa text (I. CASO EM EXAME, etc.)."""
    secoes: list[EmentaSecao] = []
    for m in EMENTA_SECAO_RE.finditer(ementa):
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
    for pattern, outcome in OUTCOME_PATTERNS:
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
    pm = PROCESSO_RE.search(metadata_str)
    if pm:
        meta["numero_processo"] = pm.group(1)
        meta["tipo_decisao"] = _normalizar_campo(pm.group(2))

    # Split remaining metadata on any known field label to get (label → value) pairs
    label_matches = list(META_LABEL_RE.finditer(metadata_str))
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
            dm = DATA_RE.search(value)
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
    processo_matches = list(PROCESSO_RE.finditer(secao_ii))
    if not processo_matches:
        return resultado

    # Build list of (block_start, block_end, area) for each decision
    blocos_posicoes: list[tuple[int, int, AreaJuridica]] = []

    # Track the end of the previous decision's Classe: field
    prev_classe_end: int = 0

    for pm in processo_matches:
        # Find Classe: after this Processo: → marks block_end
        after_processo = secao_ii[pm.start():]
        classe_m = CLASSE_RE.search(after_processo)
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
