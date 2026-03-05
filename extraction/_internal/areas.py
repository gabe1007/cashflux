"""
extraction/_internal/areas.py
------------------------------
Area classification utilities for TJSC informativo parsing.

Maps section headers found in Section II to AreaJuridica enum values,
and resolves the legal area for each decision based on its position
relative to the nearest preceding section header.

Internal module — not intended for import outside extraction/.
"""

from __future__ import annotations

from ..models import AreaJuridica
from .patterns import AREA_MAP, SECTION_HEADER_RE


def classificar_area(header: str) -> AreaJuridica:
    """
    Return the AreaJuridica that matches a section header string.
    """
    for pattern, area in AREA_MAP:
        if pattern.search(header):
            return area
    return AreaJuridica.DESCONHECIDA


def construir_mapa_areas(secao_ii: str) -> list[tuple[int, AreaJuridica]]:
    """
    Return a list of (position, area) for every section header in secao_ii.

    Used to assign a legal area to each decision based on which header
    precedes it in the document.
    """
    mapa: list[tuple[int, AreaJuridica]] = []
    for m in SECTION_HEADER_RE.finditer(secao_ii):
        area = classificar_area(m.group())
        mapa.append((m.start(), area))
    return mapa


def area_para_posicao(pos: int, mapa: list[tuple[int, AreaJuridica]]) -> AreaJuridica:
    """
    Return the most recent AreaJuridica whose header appears before pos.
    """
    area = AreaJuridica.DESCONHECIDA
    for header_pos, header_area in mapa:
        if header_pos < pos:
            area = header_area
        else:
            break
    return area
