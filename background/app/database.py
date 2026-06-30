from __future__ import annotations

import re

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


DATABASE_URL = settings.database_url

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


if DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_runtime_schema() -> None:
    """Small MVP-safe schema patcher for columns added before Alembic exists."""
    if engine.dialect.name != "postgresql":
        return None
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                ALTER TABLE document_chunks
                ADD COLUMN IF NOT EXISTS token_count INTEGER DEFAULT 0,
                ADD COLUMN IF NOT EXISTS metadata_json TEXT DEFAULT '{}',
                ADD COLUMN IF NOT EXISTS embedding TEXT DEFAULT '',
                ADD COLUMN IF NOT EXISTS embedding_model VARCHAR(80) DEFAULT ''
                """
            )
        )
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            current_vector_type = connection.scalar(
                text(
                    """
                    SELECT format_type(attribute.atttypid, attribute.atttypmod)
                    FROM pg_attribute attribute
                    JOIN pg_class class ON class.oid = attribute.attrelid
                    JOIN pg_namespace namespace ON namespace.oid = class.relnamespace
                    WHERE class.relname = 'document_chunks'
                      AND namespace.nspname = current_schema()
                      AND attribute.attname = 'embedding_vector'
                      AND NOT attribute.attisdropped
                    LIMIT 1
                    """
                )
            )
            expected_vector_type = f"vector({settings.embedding_dimension})"
            if current_vector_type is None:
                connection.execute(
                    text(
                        f"""
                        ALTER TABLE document_chunks
                        ADD COLUMN embedding_vector vector({settings.embedding_dimension})
                        """
                    )
                )
            elif _vector_dimension(current_vector_type) != settings.embedding_dimension:
                # embedding_vector is a derived cache/index column. JSON embeddings
                # remain stored and can be rewritten after the embedding model changes.
                connection.execute(text("ALTER TABLE document_chunks DROP COLUMN embedding_vector"))
                connection.execute(
                    text(
                        f"""
                        ALTER TABLE document_chunks
                        ADD COLUMN embedding_vector vector({settings.embedding_dimension})
                        """
                    )
                )
    except Exception:
        # pgvector is optional in MVP: JSON embeddings still keep RAG functional.
        return None
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_vector_hnsw
                    ON document_chunks
                    USING hnsw (embedding_vector vector_cosine_ops)
                    """
                )
            )
    except Exception:
        try:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_vector_ivfflat
                        ON document_chunks
                        USING ivfflat (embedding_vector vector_cosine_ops)
                        WITH (lists = 100)
                        """
                    )
                )
        except Exception:
            pass
    return None


def _vector_dimension(vector_type: str | None) -> int | None:
    if not vector_type:
        return None
    match = re.search(r"vector\((\d+)\)", vector_type)
    return int(match.group(1)) if match else None
