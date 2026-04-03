"""
scripts/setup_chainlit_db.py
-----------------------------
Creates the tables required by Chainlit's PostgreSQL data layer in Supabase.

Run once before starting the app for the first time, or after wiping the DB.

Usage:
    uv run python scripts/setup_chainlit_db.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import asyncpg
from config import settings

# Chainlit expects plain postgresql:// (not postgresql+asyncpg://)
DB_URL = settings.cashflux_database_url.replace("postgresql+asyncpg://", "postgresql://")

SQL = """
CREATE TABLE IF NOT EXISTS "User" (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    identifier  TEXT NOT NULL UNIQUE,
    metadata    JSONB NOT NULL DEFAULT '{}',
    "createdAt" TIMESTAMPTZ DEFAULT NOW(),
    "updatedAt" TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "Thread" (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "createdAt"      TIMESTAMPTZ DEFAULT NOW(),
    "updatedAt"      TIMESTAMPTZ DEFAULT NOW(),
    "deletedAt"      TIMESTAMPTZ,
    name             TEXT,
    "userId"         UUID REFERENCES "User"(id) ON DELETE SET NULL,
    "userIdentifier" TEXT,
    tags             TEXT[],
    metadata         JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS "Step" (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "threadId"  UUID NOT NULL REFERENCES "Thread"(id) ON DELETE CASCADE,
    "parentId"  UUID,
    input       TEXT,
    output      TEXT,
    name        TEXT,
    type        TEXT,
    metadata    JSONB NOT NULL DEFAULT '{}',
    "showInput" TEXT,
    "isError"   BOOLEAN DEFAULT FALSE,
    "startTime" TIMESTAMPTZ,
    "endTime"   TIMESTAMPTZ,
    "createdAt" TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "Element" (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "threadId"    UUID REFERENCES "Thread"(id) ON DELETE CASCADE,
    "stepId"      UUID REFERENCES "Step"(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    mime          TEXT,
    url           TEXT,
    "objectKey"   TEXT,
    "chainlitKey" TEXT,
    display       TEXT,
    size          TEXT,
    language      TEXT,
    page          INT,
    metadata      JSONB NOT NULL DEFAULT '{}',
    props         JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS "Feedback" (
    id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    "stepId" UUID REFERENCES "Step"(id) ON DELETE CASCADE,
    name     TEXT,
    value    NUMERIC NOT NULL,
    comment  TEXT
);
"""


async def main() -> None:
    print(f"Connecting to database...")
    conn = await asyncpg.connect(DB_URL)
    try:
        await conn.execute(SQL)
        print("Chainlit tables created (or already exist):")
        print('  "User", "Thread", "Step", "Element", "Feedback"')
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
