"""
Tests for extraction/_internal/areas.py — area classification and position mapping.
"""

import pytest

from extraction.models import AreaJuridica
from extraction._internal.areas import (
    area_para_posicao,
    classificar_area,
    construir_mapa_areas,
)


# ---------------------------------------------------------------------------
# classificar_area
# ---------------------------------------------------------------------------


class TestClassificarArea:
    @pytest.mark.parametrize(
        "header, expected",
        [
            ("Órgão Especial", AreaJuridica.ORGAO_ESPECIAL),
            ("Câmaras de Direito Público", AreaJuridica.PUBLICO),
            ("Primeiro Grupo de Câmaras de Direito Público", AreaJuridica.PUBLICO),
            ("Câmaras de Direito Comercial", AreaJuridica.COMERCIAL),
            ("Câmaras de Direito Civil", AreaJuridica.CIVIL),
            ("Segundo Grupo de Câmaras de Direito Civil", AreaJuridica.CIVIL),
            ("Câmaras Criminais", AreaJuridica.CRIMINAL),
            ("Primeiro Grupo de Direito Criminal", AreaJuridica.CRIMINAL),
            ("Turmas de Recursos", AreaJuridica.RECURSOS),
            ("Turma de Recursos", AreaJuridica.RECURSOS),
            ("Turma Recursal", AreaJuridica.RECURSOS),
            ("Turma de Uniformização", AreaJuridica.UNIFORMIZACAO),
            ("Sentenças / Decisões de 1º Grau", AreaJuridica.PRIMEIRO_GRAU),
            ("Sentenças de 1º Grau", AreaJuridica.PRIMEIRO_GRAU),
            ("Decisões Monocráticas das Vice-Presidências", AreaJuridica.RECURSOS),
        ],
    )
    def test_known_headers(self, header, expected):
        assert classificar_area(header) == expected

    def test_unknown_header_returns_desconhecida(self):
        assert classificar_area("Something Unexpected") == AreaJuridica.DESCONHECIDA

    def test_case_insensitive(self):
        assert classificar_area("câmaras de direito civil") == AreaJuridica.CIVIL
        assert classificar_area("ÓRGÃO ESPECIAL") == AreaJuridica.ORGAO_ESPECIAL

    def test_header_with_surrounding_whitespace(self):
        """classificar_area uses regex search, not fullmatch,
        so extra surrounding whitespace still matches."""
        assert classificar_area("  Câmaras de Direito Civil  ") == AreaJuridica.CIVIL
        assert classificar_area("  Câmaras Criminais  ") == AreaJuridica.CRIMINAL


# ---------------------------------------------------------------------------
# construir_mapa_areas
# ---------------------------------------------------------------------------


class TestConstruirMapaAreas:
    def test_finds_headers_with_positions(self):
        secao_ii = (
            "II - DECISÕES\n"
            "Câmaras de Direito Civil\n"
            "1. EMENTA: ...\n"
            "Câmaras de Direito Público\n"
            "2. EMENTA: ...\n"
        )
        mapa = construir_mapa_areas(secao_ii)
        assert len(mapa) == 2
        assert mapa[0][1] == AreaJuridica.CIVIL
        assert mapa[1][1] == AreaJuridica.PUBLICO
        assert mapa[0][0] < mapa[1][0]

    def test_empty_when_no_headers(self):
        assert construir_mapa_areas("Just some text") == []

    def test_positions_are_strictly_sorted(self):
        """area_para_posicao assumes the map is ordered ascending by position.
        This test guards that construir_mapa_areas always produces that ordering."""
        secao_ii = (
            "Câmaras de Direito Civil\n"
            "1. EMENTA: ...\n"
            "Câmaras de Direito Comercial\n"
            "2. EMENTA: ...\n"
            "Câmaras de Direito Público\n"
            "3. EMENTA: ...\n"
        )
        mapa = construir_mapa_areas(secao_ii)
        assert len(mapa) == 3
        positions = [pos for pos, _ in mapa]
        assert positions == sorted(positions)


# ---------------------------------------------------------------------------
# area_para_posicao
# ---------------------------------------------------------------------------


class TestAreaParaPosicao:
    def test_returns_area_of_preceding_header(self):
        mapa = [(10, AreaJuridica.CIVIL), (100, AreaJuridica.PUBLICO)]
        assert area_para_posicao(50, mapa) == AreaJuridica.CIVIL
        assert area_para_posicao(150, mapa) == AreaJuridica.PUBLICO

    def test_returns_desconhecida_before_first_header(self):
        mapa = [(100, AreaJuridica.CIVIL)]
        assert area_para_posicao(5, mapa) == AreaJuridica.DESCONHECIDA

    def test_empty_mapa_returns_desconhecida(self):
        assert area_para_posicao(50, []) == AreaJuridica.DESCONHECIDA

    def test_exact_position_of_header(self):
        """Position exactly at header should not match (header_pos < pos)."""
        mapa = [(50, AreaJuridica.CIVIL)]
        assert area_para_posicao(50, mapa) == AreaJuridica.DESCONHECIDA

    def test_multiple_areas_in_sequence(self):
        mapa = [
            (0, AreaJuridica.CIVIL),
            (100, AreaJuridica.COMERCIAL),
            (200, AreaJuridica.PUBLICO),
            (300, AreaJuridica.CRIMINAL),
        ]
        assert area_para_posicao(50, mapa) == AreaJuridica.CIVIL
        assert area_para_posicao(150, mapa) == AreaJuridica.COMERCIAL
        assert area_para_posicao(250, mapa) == AreaJuridica.PUBLICO
        assert area_para_posicao(350, mapa) == AreaJuridica.CRIMINAL
