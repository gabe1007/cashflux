"""Tests for extraction/_internal/decisions.py — decision block parsing."""

import pytest

from extraction.models import AreaJuridica, Outcome
from extraction._internal.decisions import (
    _extrair_dispositivos,
    _extrair_ementa,
    _extrair_ementa_secoes,
    _extrair_jurisprudencia,
    _extrair_teses,
    _inferir_outcome,
    _parsear_metadata,
    dividir_decisoes,
    parsear_decisao,
)


# ---------------------------------------------------------------------------
# Fixtures — realistic text blocks
# ---------------------------------------------------------------------------

BLOCO_COMPLETO = """\
7. EMENTA: APELAÇÃO. DIREITO CIVIL. RESPONSABILIDADE CIVIL. \
DANOS MORAIS. RECURSO DESPROVIDO.
Tese de Julgamento: 1. A responsabilidade do fornecedor é objetiva. \
2. O dano moral é presumido in re ipsa.
Dispositivos relevantes citados: CDC, art. 14; CC, art. 927, parágrafo único.
Jurisprudência relevante citada: STJ, REsp 1.234.567/SC; TJSC, Ap. 0001234-56.2023.8.24.0001.
Processo: 0012345-67.2024.8.24.0023 (Acórdão)
Relator: Des. Maria Souza
Origem: Florianópolis
Órgão Julgador: 2a Câmara de Direito Civil
Data de Julgamento: 15/03/2024
Classe: Apelação"""

BLOCO_SEM_TESES = """\
3. EMENTA: AGRAVO DE INSTRUMENTO. TUTELA DE URGÊNCIA. INDEFERIDA. RECURSO PROVIDO.
Processo: 0099999-11.2023.8.24.0001 (Acórdão)
Relator: Des. João Teste
Origem: Capital
Órgão Julgador: 1a Câmara de Direito Público
Data de Julgamento: 20/05/2024
Classe: Agravo de Instrumento"""

BLOCO_TESE_UPPERCASE = """\
5. EMENTA: AÇÃO CIVIL PÚBLICA. IMPROBIDADE ADMINISTRATIVA. TESE DE JULGAMENTO: \
1. A prova do dano é dispensável. 2. O ônus da prova é do réu.
Processo: 0055555-22.2024.8.24.0023 (Acórdão)
Relator: Des. Carlos Inline
Origem: Joinville
Órgão Julgador: 3a Câmara de Direito Público
Data de Julgamento: 10/06/2024
Classe: Apelação"""

BLOCO_SEM_PROCESSO = """\
12. EMENTA: TEXTO SEM CAMPO PROCESSO.
Relator: Des. Sem Processo
Origem: Capital
Classe: Apelação"""

BLOCO_SENTENCA = """\
9. EMENTA: AÇÃO DE COBRANÇA. PROCEDENTE.
Processo: 0099001-11.2024.8.24.0001 (Sentença)
Relator: Juiz Teste Sentença
Origem: Blumenau
Órgão Julgador: 1ª Vara Cível
Data de Julgamento: 10/10/2024
Classe: Ação de Cobrança"""

BLOCO_DECISAO_MONOCRATICA = """\
10. EMENTA: AGRAVO REGIMENTAL. RECURSO NÃO CONHECIDO.
Processo: 0099002-22.2024.8.24.0002 (Decisão Monocrática)
Relator: Des. Mono Crático
Origem: Joinville
Órgão Julgador: Vice-Presidência
Data de Julgamento: 11/10/2024
Classe: Agravo Regimental"""

BLOCO_TESE_UNICA = """\
20. EMENTA: APELAÇÃO. RESPONSABILIDADE CIVIL. RECURSO DESPROVIDO.
Tese de Julgamento: 1. O nexo de causalidade é requisito indispensável.
Processo: 0020020-20.2024.8.24.0020 (Acórdão)
Relator: Des. João Único
Origem: Florianópolis
Órgão Julgador: 3a Câmara de Direito Civil
Data de Julgamento: 05/05/2024
Classe: Apelação"""

BLOCO_EMENTA_SECOES = """\
1. EMENTA: I. CASO EM EXAME. Autor ajuizou ação indenizatória. \
II. QUESTÃO EM DISCUSSÃO. Saber se houve dano moral. \
III. SOLUÇÃO ADOTADA. O recurso foi provido.
Processo: 0011111-22.2024.8.24.0000 (Acórdão)
Relator: Des. Teste Seções
Origem: Capital
Órgão Julgador: 1a Câmara de Direito Civil
Data de Julgamento: 01/07/2024
Classe: Apelação"""


# ---------------------------------------------------------------------------
# _extrair_ementa
# ---------------------------------------------------------------------------


class TestExtrairEmenta:
    def test_with_ementa_prefix(self):
        ementa = _extrair_ementa(BLOCO_COMPLETO, 7)
        assert ementa.startswith("APELAÇÃO")
        assert "Processo:" not in ementa

    def test_without_ementa_prefix(self):
        bloco = "3. AGRAVO. RECURSO PROVIDO.\nProcesso: 000-00.0000.0.00.0000 (X)"
        ementa = _extrair_ementa(bloco, 3)
        assert ementa.startswith("AGRAVO")
        assert "Processo:" not in ementa

    def test_normalizes_whitespace(self):
        bloco = "1. EMENTA:   MULTI\n  LINE  TEXT.\nProcesso: 000-00.0000.0.00.0000 (X)"
        ementa = _extrair_ementa(bloco, 1)
        assert "  " not in ementa
        assert "\n" not in ementa


# ---------------------------------------------------------------------------
# _extrair_teses
# ---------------------------------------------------------------------------


class TestExtrairTeses:
    def test_mixed_case_format(self):
        teses = _extrair_teses(BLOCO_COMPLETO)
        assert len(teses) == 2
        assert teses[0].numero == 1
        assert "responsabilidade" in teses[0].texto.lower()
        assert teses[1].numero == 2
        assert "dano moral" in teses[1].texto.lower()

    def test_uppercase_inline_format(self):
        teses = _extrair_teses(BLOCO_TESE_UPPERCASE)
        assert len(teses) >= 1
        assert teses[0].numero == 1

    def test_uppercase_inline_with_spaces(self):
        # TESE_UPPER_RE allows \s+ space matching. If TESE_LOWER_RE fails due to exact space " de ",
        # the upper RE should catch it.
        bloco = "5. EMENTA: TESE  DE  JULGAMENTO: 1. Uppercase with extra spaces."
        teses = _extrair_teses(bloco)
        assert len(teses) == 1
        assert teses[0].numero == 1

    def test_no_teses_returns_empty(self):
        assert _extrair_teses(BLOCO_SEM_TESES) == []

    def test_no_teses_in_random_text(self):
        assert _extrair_teses("Just some random text") == []

    def test_single_tese(self):
        """A block with exactly one numbered tese should return a list of length 1."""
        teses = _extrair_teses(BLOCO_TESE_UNICA)
        assert len(teses) == 1
        assert teses[0].numero == 1
        assert "nexo de causalidade" in teses[0].texto.lower()


# ---------------------------------------------------------------------------
# _extrair_dispositivos
# ---------------------------------------------------------------------------


class TestExtrairDispositivos:
    def test_parses_semicolon_separated(self):
        dispositivos = _extrair_dispositivos(BLOCO_COMPLETO)
        assert len(dispositivos) == 2
        assert any("CDC" in d for d in dispositivos)
        assert any("CC" in d for d in dispositivos)

    def test_no_section_returns_empty(self):
        assert _extrair_dispositivos(BLOCO_SEM_TESES) == []


# ---------------------------------------------------------------------------
# _extrair_jurisprudencia
# ---------------------------------------------------------------------------


class TestExtrairJurisprudencia:
    def test_parses_semicolon_separated(self):
        juris = _extrair_jurisprudencia(BLOCO_COMPLETO)
        assert len(juris) == 2
        assert any("STJ" in j for j in juris)
        assert any("TJSC" in j for j in juris)

    def test_no_section_returns_empty(self):
        assert _extrair_jurisprudencia(BLOCO_SEM_TESES) == []

    def test_smart_split_keeps_internal_semicolons(self):
        """When ';' separates fields within a citation (court; case; relator),
        they should stay as one citation, not be split into fragments."""
        bloco = (
            "1. EMENTA: TESTE.\n"
            "Jurisprudência relevante citada: TJSP; "
            "Apelação Cível 1002663-66.2020.8.26.0045; "
            "Relator (a): Neto Barbosa; "
            "Órgão Julgador: 29ª Câmara.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Relator: Des. Teste\nOrigem: Capital\n"
            "Órgão Julgador: 1a Câmara\n"
            "Data de Julgamento: 01/01/2024\nClasse: Apelação"
        )
        juris = _extrair_jurisprudencia(bloco)
        assert len(juris) == 1
        assert "TJSP" in juris[0]
        assert "Apelação Cível" in juris[0]


# ---------------------------------------------------------------------------
# _extrair_ementa_secoes
# ---------------------------------------------------------------------------


class TestExtrairEmentaSecoes:
    def test_extracts_roman_numeral_sections(self):
        ementa = _extrair_ementa(BLOCO_EMENTA_SECOES, 1)
        secoes = _extrair_ementa_secoes(ementa)
        assert len(secoes) >= 2
        titulos = [s.titulo for s in secoes]
        assert "CASO EM EXAME" in titulos

    def test_skips_single_word_titles(self):
        """Single-word titles like 'I. ART.' should be skipped."""
        ementa = "I. ART. 80 do CPC. II. CASO EM EXAME. Texto aqui."
        secoes = _extrair_ementa_secoes(ementa)
        for s in secoes:
            assert len(s.titulo.split()) >= 2

    def test_no_sections_returns_empty(self):
        assert _extrair_ementa_secoes("Simple ementa without sections") == []


# ---------------------------------------------------------------------------
# _inferir_outcome
# ---------------------------------------------------------------------------


class TestInferirOutcome:
    @pytest.mark.parametrize(
        "text, expected",
        [
            ("RECURSO DESPROVIDO", Outcome.DESPROVIDO),
            ("RECURSO PROVIDO", Outcome.PROVIDO),
            ("PARCIALMENTE PROCEDENTE", Outcome.PARCIALMENTE_PROCEDENTE),
            ("PARCIALMENTE PROVIDO", Outcome.PARCIALMENTE_PROVIDO),
            ("JULGADO IMPROCEDENTE", Outcome.IMPROCEDENTE),
            ("AÇÃO PROCEDENTE", Outcome.PROCEDENTE),
            ("DECLARADA INCONSTITUCIONAL", Outcome.INCONSTITUCIONAL),
            ("PROCESSO EXTINTO", Outcome.EXTINTO),
            ("RECURSO NÃO CONHECIDO", Outcome.NAO_CONHECIDO),
            ("PEDIDO INDEFERIDO", Outcome.INDEFERIDO),
            ("RECURSO PREJUDICADO", Outcome.PREJUDICADO),
            ("COMPETÊNCIA DECLINADA", Outcome.DECLINADO),
        ],
    )
    def test_each_outcome_pattern(self, text, expected):
        assert _inferir_outcome(text) == expected

    def test_no_match_returns_desconhecido(self):
        assert _inferir_outcome("Texto sem desfecho") == Outcome.DESCONHECIDO

    def test_parcialmente_procedente_before_procedente(self):
        """PARCIALMENTE PROCEDENTE must match before PROCEDENTE."""
        result = _inferir_outcome("FOI PARCIALMENTE PROCEDENTE A AÇÃO")
        assert result == Outcome.PARCIALMENTE_PROCEDENTE

    def test_case_insensitive(self):
        assert _inferir_outcome("recurso desprovido") == Outcome.DESPROVIDO

    def test_provido_does_not_match_desprovido(self):
        """DESPROVIDO contains 'PROVIDO' as a substring.
        The DESPROVIDO pattern must fire before PROVIDO — this test guards
        against any future regex reordering that would break this."""
        result = _inferir_outcome("RECURSO DESPROVIDO")
        assert result == Outcome.DESPROVIDO
        assert result != Outcome.PROVIDO


# ---------------------------------------------------------------------------
# _parsear_metadata
# ---------------------------------------------------------------------------


class TestParsearMetadata:
    def test_full_metadata(self):
        meta = _parsear_metadata(BLOCO_COMPLETO)
        assert meta["numero_processo"] == "0012345-67.2024.8.24.0023"
        assert meta["tipo_decisao"] == "Acórdão"
        assert meta["relator"] == "Des. Maria Souza"
        assert meta["origem"] == "Florianópolis"
        assert meta["orgao_julgador"] == "2a Câmara de Direito Civil"
        assert meta["data_julgamento"] == "15/03/2024"
        assert meta["classe"] == "Apelação"

    def test_missing_processo_returns_empty(self):
        meta = _parsear_metadata("No processo field here")
        assert meta["numero_processo"] == ""
        assert meta["relator"] == ""

    def test_line_wrapped_labels(self):
        """Labels like 'Data de\\nJulgamento:' should still be matched."""
        bloco = (
            "Processo: 0000001-23.2024.8.24.0000 (Acórdão)\n"
            "Relator: Des. Teste\n"
            "Origem: Capital\n"
            "Órgão\nJulgador: 1a Câmara\n"
            "Data de\nJulgamento: 01/01/2024\n"
            "Classe: Apelação"
        )
        meta = _parsear_metadata(bloco)
        assert meta["data_julgamento"] == "01/01/2024"

    def test_classe_on_next_line(self):
        bloco = (
            "Processo: 0000001-23.2024.8.24.0000 (Acórdão)\n"
            "Relator: Des. Teste\n"
            "Origem: Capital\n"
            "Órgão Julgador: 1a Câmara\n"
            "Data de Julgamento: 01/01/2024\n"
            "Classe:\nApelação."
        )
        meta = _parsear_metadata(bloco)
        assert meta["classe"] == "Apelação"

    def test_relator_p_o_acordao(self):
        """Some PDFs use 'Relator p/ o acórdão:' instead of 'Relator:'."""
        bloco = (
            "Processo: 0000001-23.2024.8.24.0000 (Acórdão)\n"
            "Relator p/ o acórdão: Des. João Henrique Blasi\n"
            "Origem: Chapecó\n"
            "Órgão Julgador: Grupo de Câmaras de Direito Público\n"
            "Data de Julgamento: 26/11/2025\n"
            "Classe: Ação Rescisória"
        )
        meta = _parsear_metadata(bloco)
        assert meta["relator"] == "Des. João Henrique Blasi"


# ---------------------------------------------------------------------------
# parsear_decisao (integration of all helpers)
# ---------------------------------------------------------------------------


class TestParsearDecisao:
    def test_valid_block_returns_decisao(self):
        d = parsear_decisao(BLOCO_COMPLETO, AreaJuridica.CIVIL, "160", "test.pdf")
        assert d is not None
        assert d.numero_decisao == 7
        assert d.area_juridica == AreaJuridica.CIVIL
        assert d.informativo_numero == "160"
        assert d.arquivo_origem == "test.pdf"
        assert d.outcome == Outcome.DESPROVIDO
        assert len(d.teses_de_julgamento) == 2
        assert len(d.dispositivos_relevantes) == 2
        assert len(d.jurisprudencia_relevante) == 2

    def test_missing_processo_returns_none(self):
        result = parsear_decisao(BLOCO_SEM_PROCESSO, AreaJuridica.CIVIL, "160", "t.pdf")
        assert result is None

    def test_no_number_prefix_returns_none(self):
        bloco = "No number prefix here.\nProcesso: 000-00.0000.0.00.0000 (X)"
        result = parsear_decisao(bloco, AreaJuridica.CIVIL, "160", "t.pdf")
        assert result is None

    def test_processo_without_valid_number(self):
        # Has "Processo:" but no actual CNJ number
        bloco = "1. EMENTA: TESTE.\nProcesso: N/A\nRelator: Des. Teste"
        result = parsear_decisao(bloco, AreaJuridica.CIVIL, "160", "t.pdf")
        assert result is None

    def test_block_without_teses(self):
        d = parsear_decisao(BLOCO_SEM_TESES, AreaJuridica.PUBLICO, "160", "t.pdf")
        assert d is not None
        assert d.teses_de_julgamento == []
        assert d.area_juridica == AreaJuridica.PUBLICO

    def test_area_desconhecida_propagates(self):
        """AreaJuridica.DESCONHECIDA is a valid value — parsear_decisao should
        return a DecisaoExtraida with that area rather than raising or returning None."""
        d = parsear_decisao(BLOCO_COMPLETO, AreaJuridica.DESCONHECIDA, "160", "t.pdf")
        assert d is not None
        assert d.area_juridica == AreaJuridica.DESCONHECIDA

    def test_tipo_decisao_sentenca(self):
        d = parsear_decisao(BLOCO_SENTENCA, AreaJuridica.PRIMEIRO_GRAU, "160", "t.pdf")
        assert d is not None
        assert d.tipo_decisao == "Sentença"

    def test_tipo_decisao_decisao_monocratica(self):
        d = parsear_decisao(BLOCO_DECISAO_MONOCRATICA, AreaJuridica.RECURSOS, "160", "t.pdf")
        assert d is not None
        assert d.tipo_decisao == "Decisão Monocrática"


# ---------------------------------------------------------------------------
# dividir_decisoes
# ---------------------------------------------------------------------------


class TestDividirDecisoes:
    def test_splits_multiple_decisions(self):
        secao_ii = (
            "Câmaras de Direito Civil\n"
            "1. EMENTA: PRIMEIRA DECISÃO. RECURSO PROVIDO.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Relator: Des. A\nOrigem: Capital\n"
            "Órgão Julgador: 1a Câmara\n"
            "Data de Julgamento: 01/01/2024\n"
            "Classe: Apelação\n"
            "2. EMENTA: SEGUNDA DECISÃO. RECURSO DESPROVIDO.\n"
            "Processo: 0000002-22.2024.8.24.0002 (Acórdão)\n"
            "Relator: Des. B\nOrigem: Joinville\n"
            "Órgão Julgador: 2a Câmara\n"
            "Data de Julgamento: 02/02/2024\n"
            "Classe: Agravo de Instrumento\n"
        )
        mapa = [(0, AreaJuridica.CIVIL)]
        blocos = dividir_decisoes(secao_ii, mapa)
        assert len(blocos) == 2
        assert "PRIMEIRA" in blocos[0][0]
        assert "SEGUNDA" in blocos[1][0]
        assert blocos[0][1] == AreaJuridica.CIVIL
        assert blocos[1][1] == AreaJuridica.CIVIL

    def test_skips_duplicate_numbers(self):
        """If same decision number appears twice, only the first is kept."""
        secao_ii = (
            "1. EMENTA: PRIMEIRA.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Relator: Des. A\nOrigem: Capital\n"
            "Órgão Julgador: 1a Câmara\n"
            "Data de Julgamento: 01/01/2024\n"
            "Classe: Apelação\n"
            "1. EMENTA: DUPLICADA.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Relator: Des. A\nOrigem: Capital\n"
            "Órgão Julgador: 1a Câmara\n"
            "Data de Julgamento: 01/01/2024\n"
            "Classe: Apelação\n"
        )
        mapa = [(0, AreaJuridica.CIVIL)]
        blocos = dividir_decisoes(secao_ii, mapa)
        assert len(blocos) == 1

    def test_assigns_correct_areas(self):
        secao_ii = (
            "Câmaras de Direito Civil\n"
            "1. EMENTA: CIVIL.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Relator: Des. A\nOrigem: Capital\n"
            "Órgão Julgador: 1a Câmara\n"
            "Data de Julgamento: 01/01/2024\n"
            "Classe: Apelação\n"
            "Câmaras de Direito Público\n"
            "2. EMENTA: PÚBLICO.\n"
            "Processo: 0000002-22.2024.8.24.0002 (Acórdão)\n"
            "Relator: Des. B\nOrigem: Joinville\n"
            "Órgão Julgador: 1a Câmara Público\n"
            "Data de Julgamento: 02/02/2024\n"
            "Classe: Apelação\n"
        )
        from extraction._internal.areas import construir_mapa_areas

        mapa = construir_mapa_areas(secao_ii)
        blocos = dividir_decisoes(secao_ii, mapa)
        assert len(blocos) == 2
        assert blocos[0][1] == AreaJuridica.CIVIL
        assert blocos[1][1] == AreaJuridica.PUBLICO

    def test_empty_input(self):
        assert dividir_decisoes("", []) == []

    def test_processo_without_classe(self):
        secao_ii = (
            "1. EMENTA: TESTE.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Relator: Des. A\n"
        )
        blocos = dividir_decisoes(secao_ii, [])
        assert len(blocos) == 0

    def test_processo_without_preceding_number(self):
        secao_ii = (
            "Just a narrative text.\n"
            "Processo: 0000001-11.2024.8.24.0001 (Acórdão)\n"
            "Classe: Apelação\n"
        )
        blocos = dividir_decisoes(secao_ii, [])
        assert len(blocos) == 0
