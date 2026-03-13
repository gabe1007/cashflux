"""
extraction/informativos.py
--------------------------
Extracts structured decisions from TJSC informativo PDFs.

Usage:
    extractor = InformativosExtractor()
    decisoes = extractor.extrair(pdf_path)  # -> list[DecisaoExtraida]

Each returned DecisaoExtraida represents one decision from Section II (DECISÕES).
Section I (SUMA) is ignored.

No database access. No LLM calls. Pure text extraction + regex.
"""

from __future__ import annotations

import re
from pathlib import Path

from .models import DecisaoExtraida
from ._internal import (
    construir_mapa_areas,
    dividir_decisoes,
    dividir_secoes,
    extrair_texto_pdf,
    limpar_texto,
    parsear_decisao,
)


class InformativosExtractor:
    """
    Extracts structured decisions from TJSC informativo PDFs.

    Stateless and reusable — instantiate once and call extrair() per PDF.
    Orchestrates _internal helpers for text extraction, section splitting,
    area classification, and decision block parsing.
    """

    def extrair(self, pdf_path: Path) -> list[DecisaoExtraida]:
        """
        Extract all decisions from a single TJSC informativo PDF.

        Args:
            pdf_path: Path to the informativo PDF file.

        Returns:
            List of DecisaoExtraida, one per decision in Section II,
            sorted by decision number. Empty list if no parseable Section II.
        """
        informativo_numero = self._numero_informativo(pdf_path)
        arquivo_origem = pdf_path.name

        texto_raw = extrair_texto_pdf(pdf_path)
        texto_limpo = limpar_texto(texto_raw)

        _, secao_ii = dividir_secoes(texto_limpo)
        if not secao_ii:
            return []

        mapa_areas = construir_mapa_areas(secao_ii)
        blocos = dividir_decisoes(secao_ii, mapa_areas)

        decisoes: list[DecisaoExtraida] = []
        for bloco, area in blocos:
            decisao = parsear_decisao(bloco, area, informativo_numero, arquivo_origem)
            if decisao:
                decisoes.append(decisao)

        return sorted(decisoes, key=lambda d: d.numero_decisao)

    def _numero_informativo(self, caminho: Path) -> str:
        """Extract informativo edition number from filename, e.g. '157'."""
        m = re.search(r"informativo-(\d+)-", caminho.name)
        return m.group(1) if m else "000"


# ---------------------------------------------------------------------------
# Manual inspection entry point
# ---------------------------------------------------------------------------


"""if __name__ == "__main__":
    import sys

    DATA_DIR = Path(__file__).parent.parent / "data" / "informativos"

    if len(sys.argv) > 1:
        pdf_path = Path(sys.argv[1])
    else:
        pdfs = sorted(DATA_DIR.glob("informativo-160*.pdf"))
        pdf_path = pdfs[0]

    extractor = InformativosExtractor()

    print(f"Extracting: {pdf_path.name}\n")
    decisoes = extractor.extrair(pdf_path)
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
"""