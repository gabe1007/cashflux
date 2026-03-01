"""
extraction/_internal/text.py
----------------------------
Generic text utilities for PDF extraction.
Reusable across informativos.py and intimacoes.py.

Internal module — not intended for import outside extraction/.
"""

from __future__ import annotations

import re
from pathlib import Path

import fitz


def limpar_texto(raw: str) -> str:
    """Remove PDF navigation artifacts and normalize whitespace."""
    # Remove "Início" navigation links baked into the PDF
    texto = re.sub(r"\nInício", "", raw)
    # Collapse multiple blank lines
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto


def normalizar_campo(valor: str) -> str:
    """Collapse internal whitespace and newlines in a single field value."""
    return " ".join(valor.split())


def extrair_texto_pdf(caminho: Path) -> str:
    """Extract full plain text from a PDF, page by page."""
    doc = fitz.open(str(caminho))
    paginas = [pagina.get_text() for pagina in doc]
    doc.close()
    return "".join(paginas)


def dividir_secoes(texto: str) -> tuple[str, str]:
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
