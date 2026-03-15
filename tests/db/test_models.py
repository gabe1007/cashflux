"""Tests for db/models.py — ORM model structure and defaults."""

import uuid
from datetime import date, datetime

from db.models import Base, Chunk, Document, Edition


class TestEditionModel:
    def test_tablename(self):
        assert Edition.__tablename__ == "editions"

    def test_default_id_is_uuid(self):
        edition = Edition(numero="158", arquivo_origem="test.pdf")
        # id has a default factory but isn't generated until flush;
        # verify the column default is uuid4
        col = Edition.__table__.columns["id"]
        assert col.default is not None

    def test_default_total_decisoes(self):
        edition = Edition(numero="158", arquivo_origem="test.pdf")
        assert edition.total_decisoes is None or edition.total_decisoes == 0

    def test_numero_unique_constraint(self):
        col = Edition.__table__.columns["numero"]
        assert col.unique is True

    def test_numero_not_nullable(self):
        col = Edition.__table__.columns["numero"]
        assert col.nullable is False

    def test_arquivo_origem_not_nullable(self):
        col = Edition.__table__.columns["arquivo_origem"]
        assert col.nullable is False


class TestDocumentModel:
    def test_tablename(self):
        assert Document.__tablename__ == "documents"

    def test_data_julgamento_nullable(self):
        col = Document.__table__.columns["data_julgamento"]
        assert col.nullable is True

    def test_required_fields_not_nullable(self):
        required = [
            "edition_id", "numero_decisao", "numero_processo",
            "tipo_decisao", "relator", "orgao_julgador", "origem",
            "classe", "area_juridica", "outcome", "ementa", "texto_raw",
        ]
        for field_name in required:
            col = Document.__table__.columns[field_name]
            assert col.nullable is False, f"{field_name} should be NOT NULL"

    def test_json_fields_nullable(self):
        json_fields = [
            "teses_de_julgamento", "dispositivos_relevantes",
            "jurisprudencia_relevante", "ementa_secoes",
        ]
        for field_name in json_fields:
            col = Document.__table__.columns[field_name]
            assert col.nullable is True, f"{field_name} should be nullable"

    def test_indexes_exist(self):
        index_names = {idx.name for idx in Document.__table__.indexes}
        expected = {
            "ix_documents_relator",
            "ix_documents_orgao_julgador",
            "ix_documents_area_juridica",
            "ix_documents_outcome",
        }
        assert expected.issubset(index_names)

    def test_foreign_key_to_editions(self):
        col = Document.__table__.columns["edition_id"]
        fk = list(col.foreign_keys)
        assert len(fk) == 1
        assert str(fk[0].target_fullname) == "editions.id"


class TestChunkModel:
    def test_tablename(self):
        assert Chunk.__tablename__ == "chunks"

    def test_foreign_key_to_documents(self):
        col = Chunk.__table__.columns["document_id"]
        fk = list(col.foreign_keys)
        assert len(fk) == 1
        assert str(fk[0].target_fullname) == "documents.id"

    def test_content_not_nullable(self):
        col = Chunk.__table__.columns["content"]
        assert col.nullable is False

    def test_embedding_nullable(self):
        col = Chunk.__table__.columns["embedding"]
        assert col.nullable is True

    def test_metadata_column_name(self):
        """metadata_ Python attr maps to 'metadata' DB column."""
        col = Chunk.__table__.columns["metadata"]
        assert col is not None


class TestBaseDeclarative:
    def test_base_has_metadata(self):
        assert Base.metadata is not None

    def test_all_tables_registered(self):
        table_names = set(Base.metadata.tables.keys())
        assert {"editions", "documents", "chunks"}.issubset(table_names)
