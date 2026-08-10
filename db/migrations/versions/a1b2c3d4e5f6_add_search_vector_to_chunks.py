"""add search_vector tsvector column to chunks

Revision ID: a1b2c3d4e5f6
Revises: 6bb67d499ffa
Create Date: 2026-04-12
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = "a1b2c3d4e5f6"
down_revision = "6bb67d499ffa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add nullable tsvector column
    op.add_column("chunks", sa.Column("search_vector", TSVECTOR, nullable=True))

    # 2. Backfill existing rows using Portuguese dictionary
    op.execute(
        "UPDATE chunks SET search_vector = to_tsvector('portuguese', content)"
    )

    # 3. Create GIN index for fast full-text search
    op.create_index(
        "ix_chunks_search_vector",
        "chunks",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_search_vector", table_name="chunks")
    op.drop_column("chunks", "search_vector")
