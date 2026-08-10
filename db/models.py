"""
db/models.py
------------
SQLAlchemy ORM models for Phase 1: editions, documents, chunks.

Phase 3 will add: judges, arguments, argument_outcomes.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from config import settings


class Base(DeclarativeBase):
    pass


class Edition(Base):
    """
    One row per informativo PDF (e.g. informativo 158).
    """
    __tablename__ = "editions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    numero:          Mapped[str] = mapped_column(String, unique=True, nullable=False)
    arquivo_origem:  Mapped[str] = mapped_column(String, nullable=False)
    total_decisoes:  Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )

    documents: Mapped[list[Document]] = relationship(
        back_populates="edition", cascade="all, delete-orphan"
    )


class Document(Base):
    """
    One row per decision extracted from a TJSC informativo PDF.
    """
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_relator", "relator"),
        Index("ix_documents_orgao_julgador", "orgao_julgador"),
        Index("ix_documents_area_juridica", "area_juridica"),
        Index("ix_documents_outcome", "outcome"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    edition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("editions.id"), nullable=False
    )

    # Case metadata
    numero_decisao:   Mapped[int]  = mapped_column(Integer, nullable=False)
    numero_processo:  Mapped[str]  = mapped_column(String, nullable=False)
    tipo_decisao:     Mapped[str]  = mapped_column(String, nullable=False)
    relator:          Mapped[str]  = mapped_column(String, nullable=False)
    orgao_julgador:   Mapped[str]  = mapped_column(String, nullable=False)
    origem:           Mapped[str]  = mapped_column(String, nullable=False)
    classe:           Mapped[str]  = mapped_column(String, nullable=False)
    data_julgamento:  Mapped[date | None] = mapped_column(Date, nullable=True)

    # Classification
    area_juridica: Mapped[str] = mapped_column(String, nullable=False)
    outcome:       Mapped[str] = mapped_column(String, nullable=False)

    # Content
    ementa:        Mapped[str] = mapped_column(Text, nullable=False)
    texto_raw:     Mapped[str] = mapped_column(Text, nullable=False)

    # Structured enrichments (variable-length, stored as JSON)
    teses_de_julgamento:      Mapped[list | None] = mapped_column(JSONB, default=list)
    dispositivos_relevantes:  Mapped[list | None] = mapped_column(JSONB, default=list)
    jurisprudencia_relevante: Mapped[list | None] = mapped_column(JSONB, default=list)
    ementa_secoes:            Mapped[list | None] = mapped_column(JSONB, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )

    # Relationships
    edition:    Mapped[Edition] = relationship(back_populates="documents")
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class Chunk(Base):
    """
    Text chunk with pgvector embedding and tsvector for hybrid search.
    """
    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False
    )

    content:           Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index:       Mapped[int] = mapped_column(Integer, nullable=False)
    section_type:      Mapped[str] = mapped_column(String, nullable=False)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, default=dict)
    embedding = mapped_column(Vector(settings.embedding_dimensions))
    search_vector = mapped_column(TSVECTOR, nullable=True)

    # Relationships
    document: Mapped[Document] = relationship(back_populates="chunks")
