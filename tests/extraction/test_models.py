"""Tests for extraction/models.py — Pydantic models and domain enums."""

import pytest
from pydantic import ValidationError

from extraction.models import (
    AreaJuridica,
    DecisaoExtraida,
    EmentaSecao,
    Outcome,
    TesesDeJulgamento,
)


# ---------------------------------------------------------------------------
# AreaJuridica enum
# ---------------------------------------------------------------------------


class TestAreaJuridica:
    def test_values(self):
        assert AreaJuridica.CIVIL == "Civil"
        assert AreaJuridica.COMERCIAL == "Comercial"
        assert AreaJuridica.PUBLICO == "Público"
        assert AreaJuridica.CRIMINAL == "Criminal"
        assert AreaJuridica.ORGAO_ESPECIAL == "Órgão Especial"
        assert AreaJuridica.RECURSOS == "Recursos"
        assert AreaJuridica.UNIFORMIZACAO == "Uniformização"
        assert AreaJuridica.PRIMEIRO_GRAU == "1º Grau"
        assert AreaJuridica.DESCONHECIDA == "Desconhecida"

    def test_is_str(self):
        assert isinstance(AreaJuridica.CIVIL, str)
        assert f"Área: {AreaJuridica.CIVIL}" == "Área: Civil"


# ---------------------------------------------------------------------------
# Outcome enum
# ---------------------------------------------------------------------------


class TestOutcome:
    def test_all_values_are_lowercase(self):
        for member in Outcome:
            assert member.value == member.value.lower()

    def test_key_values(self):
        assert Outcome.PROCEDENTE == "procedente"
        assert Outcome.IMPROCEDENTE == "improcedente"
        assert Outcome.PARCIALMENTE_PROCEDENTE == "parcialmente_procedente"
        assert Outcome.PROVIDO == "provido"
        assert Outcome.DESPROVIDO == "desprovido"
        assert Outcome.DESCONHECIDO == "desconhecido"


# ---------------------------------------------------------------------------
# DecisaoExtraida
# ---------------------------------------------------------------------------


def _make_decisao(**overrides) -> DecisaoExtraida:
    """Factory with sensible defaults for all required fields."""
    defaults = dict(
        informativo_numero="160",
        arquivo_origem="informativo-160-test.pdf",
        numero_decisao=1,
        numero_processo="0000001-23.2024.8.24.0000",
        tipo_decisao="Acórdão",
        relator="Des. João Silva",
        orgao_julgador="1a Câmara de Direito Civil",
        origem="Capital",
        classe="Apelação",
        data_julgamento="01/01/2024",
        area_juridica=AreaJuridica.CIVIL,
        ementa="EMENTA DE TESTE.",
        teses_de_julgamento=[],
        outcome=Outcome.PROVIDO,
        texto_raw="1. EMENTA DE TESTE.\nProcesso: ...",
    )
    defaults.update(overrides)
    return DecisaoExtraida(**defaults)


class TestDecisaoExtraida:
    def test_valid_creation(self):
        d = _make_decisao()
        assert d.numero_decisao == 1
        assert d.area_juridica == AreaJuridica.CIVIL

    def test_numero_processo_strips_whitespace(self):
        d = _make_decisao(numero_processo="0000001-23. 2024.\n8.24. 0000")
        assert d.numero_processo == "0000001-23.2024.8.24.0000"

    def test_numero_processo_strips_tabs_and_newlines(self):
        d = _make_decisao(numero_processo="0000001-\t23.2024\n.8.24.0000")
        assert d.numero_processo == "0000001-23.2024.8.24.0000"

    def test_numero_processo_already_clean(self):
        d = _make_decisao(numero_processo="0000001-23.2024.8.24.0000")
        assert d.numero_processo == "0000001-23.2024.8.24.0000"

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            DecisaoExtraida(
                informativo_numero="160",
                arquivo_origem="test.pdf",
                numero_decisao=1,
                # numero_processo missing
                tipo_decisao="Acórdão",
                relator="Des. Teste",
                orgao_julgador="Câmara",
                origem="Capital",
                classe="Apelação",
                data_julgamento="01/01/2024",
                area_juridica=AreaJuridica.CIVIL,
                ementa="TESTE.",
                teses_de_julgamento=[],
                outcome=Outcome.PROVIDO,
                texto_raw="raw",
            )

    def test_optional_fields_default_empty(self):
        d = _make_decisao()
        assert d.dispositivos_relevantes == []
        assert d.jurisprudencia_relevante == []
        assert d.ementa_secoes == []

    def test_teses_de_julgamento_populated(self):
        teses = [
            TesesDeJulgamento(numero=1, texto="Primeira tese."),
            TesesDeJulgamento(numero=2, texto="Segunda tese."),
        ]
        d = _make_decisao(teses_de_julgamento=teses)
        assert len(d.teses_de_julgamento) == 2
        assert d.teses_de_julgamento[0].texto == "Primeira tese."

    def test_ementa_secoes_populated(self):
        secoes = [EmentaSecao(numero="I", titulo="CASO EM EXAME", texto="Texto.")]
        d = _make_decisao(ementa_secoes=secoes)
        assert len(d.ementa_secoes) == 1
        assert d.ementa_secoes[0].titulo == "CASO EM EXAME"

    def test_invalid_area_juridica_raises(self):
        """AreaJuridica is a StrEnum — Pydantic must reject unknown string values."""
        with pytest.raises(ValidationError):
            _make_decisao(area_juridica="Área Inválida")

    def test_invalid_outcome_raises(self):
        """Outcome is a StrEnum — Pydantic must reject unknown string values."""
        with pytest.raises(ValidationError):
            _make_decisao(outcome="ganhou")


# ---------------------------------------------------------------------------
# TesesDeJulgamento
# ---------------------------------------------------------------------------


class TestTesesDeJulgamento:
    def test_normal_creation(self):
        t = TesesDeJulgamento(numero=1, texto="A responsabilidade é objetiva.")
        assert t.numero == 1
        assert t.texto == "A responsabilidade é objetiva."

    def test_numero_zero_is_accepted(self):
        """There is no lower-bound constraint on numero — zero is permitted.
        This documents the permissive contract so a future constraint
        change will be caught explicitly."""
        t = TesesDeJulgamento(numero=0, texto="Tese zero.")
        assert t.numero == 0
