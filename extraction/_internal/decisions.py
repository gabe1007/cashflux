"""
extraction/_internal/decisions.py
----------------------------------
Decision block parsing for TJSC informativo PDFs.

Handles two responsibilities:
1. Splitting Section II text into individual decision blocks (dividir_decisoes).
2. Parsing each block into a structured DecisaoExtraida (parsear_decisao).

Internal module — not intended for import outside extraction/.
"""

from __future__ import annotations

import re

from ..models import AreaJuridica, DecisaoExtraida, EmentaSecao, Outcome, TesesDeJulgamento
from .areas import area_para_posicao
from .patterns import (
    BARE_COURT_RE,
    CITATION_START_RE,
    CLASSE_RE,
    DATA_RE,
    DISPOSITIVOS_RE,
    EMENTA_SECAO_RE,
    JURISPRUDENCIA_RE,
    META_LABEL_RE,
    OUTCOME_PATTERNS,
    PROCESSO_RE,
    TESE_ITEM_RE,
    TESE_LOWER_RE,
    TESE_UPPER_RE,
)
from .text import normalizar_campo


def _extrair_teses(bloco: str) -> list[TesesDeJulgamento]:
    """
    Extract numbered Tese de Julgamento items from a decision block.

    Tries the mixed-case standalone format first ("Tese de Julgamento: 1. ..."),
    then falls back to the UPPERCASE inline format ("TESE DE JULGAMENTO: 1. ...").
    Returns an empty list if neither format is present.
    """
    teses_texto: str | None = None

    m = TESE_LOWER_RE.search(bloco)
    if m:
        teses_texto = m.group(1)
    else:
        m = TESE_UPPER_RE.search(bloco)
        if m:
            teses_texto = m.group(1)

    if not teses_texto:
        return []

    teses: list[TesesDeJulgamento] = []
    for item_m in TESE_ITEM_RE.finditer(teses_texto):
        numero = int(item_m.group(1))
        texto  = normalizar_campo(item_m.group(2))
        teses.append(TesesDeJulgamento(numero=numero, texto=texto))

    return teses


def _smart_split_citations(raw: str) -> list[str]:
    """
    Split on ';' only when the next segment starts a new citation.

    Some clerks use ';' between fields within a single citation (e.g. court;
    case number; relator; chamber; date). Naive split(";") creates fragments.
    This function only splits when the next segment begins with a known court
    or case-type prefix, and merges bare court names with the following segment.
    """
    parts = raw.split(";")
    citations: list[str] = []
    current = ""

    for part in parts:
        cleaned = normalizar_campo(part).strip(". ")
        if not cleaned:
            continue

        if CITATION_START_RE.match(cleaned) and current:
            citations.append(current.strip(". "))
            current = cleaned
        elif current:
            current += "; " + cleaned
        else:
            current = cleaned

    if current:
        citations.append(current.strip(". "))

    # Merge bare court names (e.g. "TJSP") with the next citation
    merged: list[str] = []
    for c in citations:
        if merged and BARE_COURT_RE.match(merged[-1]):
            merged[-1] = merged[-1] + "; " + c
        else:
            merged.append(c)

    return [c for c in merged if c]


def _extrair_dispositivos(bloco: str) -> list[str]:
    """
    Extract law articles from 'Dispositivos relevantes citados:' section.
    """
    m = DISPOSITIVOS_RE.search(bloco)
    if not m:
        return []
    return _smart_split_citations(m.group(1))


def _extrair_jurisprudencia(bloco: str) -> list[str]:
    """
    Extract precedent citations from 'Jurisprudência relevante citada:' section.
    """
    m = JURISPRUDENCIA_RE.search(bloco)
    if not m:
        return []
    return _smart_split_citations(m.group(1))


def _extrair_ementa_secoes(ementa: str) -> list[EmentaSecao]:
    """
    Extract roman-numeral sub-sections from ementa text.

    Matches patterns like "I. CASO EM EXAME. ...", "II. QUESTÃO EM DISCUSSÃO. ...".
    Single-word titles (e.g. "I. ART. 80") are skipped as false positives —
    real section titles are always multi-word.
    """
    secoes: list[EmentaSecao] = []
    for m in EMENTA_SECAO_RE.finditer(ementa):
        numero = m.group(1)
        titulo = normalizar_campo(m.group(2))
        texto  = normalizar_campo(m.group(3))
        if len(titulo.split()) < 2:
            continue
        secoes.append(EmentaSecao(numero=numero, titulo=titulo, texto=texto))
    return secoes


def _inferir_outcome(ementa: str) -> Outcome:
    """
    Infer decision outcome from ementa text.
    """
    for pattern, outcome in OUTCOME_PATTERNS:
        if pattern.search(ementa):
            return outcome
    return Outcome.DESCONHECIDO


def _extrair_ementa(bloco: str, num_decisao: int) -> str:
    """
    Extract the ementa body from a decision block.
    Covers both 'N. EMENTA: [text]' and 'N. [narrative text]' formats.
    """
    sem_num      = re.sub(rf"^{num_decisao}\.\s*", "", bloco.strip())
    sem_num      = re.sub(r"^EMENTA:\s*", "", sem_num, flags=re.IGNORECASE)
    idx_processo = sem_num.find("Processo:")
    ementa       = sem_num[:idx_processo] if idx_processo != -1 else sem_num
    return normalizar_campo(ementa)


def _parsear_metadata(bloco: str) -> dict[str, str]:
    """
    Parse the metadata fields (Processo, Relator, Origem, etc.) from a decision block.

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

    pm = PROCESSO_RE.search(metadata_str)
    if pm:
        meta["numero_processo"] = pm.group(1)
        meta["tipo_decisao"]    = normalizar_campo(pm.group(2))

    label_matches = list(META_LABEL_RE.finditer(metadata_str))
    for i, lm in enumerate(label_matches):
        raw_label   = re.sub(r"\s+", " ", lm.group()).rstrip(":").lower()
        value_start = lm.end()
        value_end   = label_matches[i + 1].start() if i + 1 < len(label_matches) else len(metadata_str)
        value       = normalizar_campo(metadata_str[value_start:value_end]).strip(". ")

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


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parsear_decisao(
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

    num_m = re.match(r"^(\d+)\.", bloco.strip())
    if not num_m:
        return None
    numero_decisao = int(num_m.group(1))

    ementa         = _extrair_ementa(bloco, numero_decisao)
    teses          = _extrair_teses(bloco)
    dispositivos   = _extrair_dispositivos(bloco)
    jurisprudencia = _extrair_jurisprudencia(bloco)
    ementa_secoes  = _extrair_ementa_secoes(ementa)
    outcome        = _inferir_outcome(bloco)
    meta           = _parsear_metadata(bloco)

    if not meta["numero_processo"]:
        return None

    return DecisaoExtraida(
        informativo_numero       = informativo_numero,
        arquivo_origem           = arquivo_origem,
        numero_decisao           = numero_decisao,
        numero_processo          = meta["numero_processo"],
        tipo_decisao             = meta["tipo_decisao"],
        relator                  = meta["relator"],
        orgao_julgador           = meta["orgao_julgador"],
        origem                   = meta["origem"],
        classe                   = meta["classe"],
        data_julgamento          = meta["data_julgamento"],
        area_juridica            = area,
        ementa                   = ementa,
        teses_de_julgamento      = teses,
        dispositivos_relevantes  = dispositivos,
        jurisprudencia_relevante = jurisprudencia,
        ementa_secoes            = ementa_secoes,
        outcome                  = outcome,
        texto_raw                = bloco,
    )


def dividir_decisoes(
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
    resultado:       list[tuple[str, AreaJuridica]] = []
    seen_nums:       set[int]                       = set()
    prev_classe_end: int                            = 0

    for pm in PROCESSO_RE.finditer(secao_ii):
        classe_m = CLASSE_RE.search(secao_ii, pm.start())
        if not classe_m:
            continue
        block_end = classe_m.end()

        # Decision starts at the FIRST "^\d+." in the region between
        # the previous decision's end and this Processo:.
        search_region = secao_ii[prev_classe_end : pm.start()]
        first_num_m   = re.search(r"(?m)^\d+\.", search_region)
        if not first_num_m:
            prev_classe_end = block_end
            continue
        block_start = prev_classe_end + first_num_m.start()

        bloco = secao_ii[block_start:block_end].strip()
        num_m = re.match(r"^(\d+)\.", bloco)
        if not num_m:
            prev_classe_end = block_end
            continue
        num = int(num_m.group(1))
        if num not in seen_nums:
            seen_nums.add(num)
            area = area_para_posicao(block_start, mapa_areas)
            resultado.append((bloco, area))

        prev_classe_end = block_end

    return resultado

