"""Rebuildable per-project FTS5 with deterministic ordering."""

from contextlib import closing
import os
from pathlib import Path
import re
import sqlite3
import unicodedata

from .models import Filters, Lifecycle, Memory
from .storage import AxiomError, checked_path

INDEX_VERSION = 2
MAX_QUERY_TERMS = 32


def query_terms(query: str) -> list[str]:
    if len(query) > 4000:
        raise AxiomError("search query exceeds 4,000 characters")
    tokens = re.findall(r"[^\W_]+", unicodedata.normalize("NFC", query))
    return list(dict.fromkeys(tokens))[:MAX_QUERY_TERMS]


def literal_match(query: str) -> str:
    return " OR ".join(f'"{term}"' for term in query_terms(query))


def connect(state: Path, project: str) -> sqlite3.Connection:
    path = checked_path(state, f"{project}.sqlite3")
    for suffix in ("-journal", "-shm", "-wal"):
        checked_path(state, path.name + suffix)
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    connection = sqlite3.connect(path)
    try:
        if connection.execute("PRAGMA user_version").fetchone()[0] != INDEX_VERSION:
            with connection:
                connection.execute("BEGIN")
                connection.execute("DROP TABLE IF EXISTS memory")
                connection.execute("DROP TABLE IF EXISTS snapshot")
                connection.execute("""
                    CREATE VIRTUAL TABLE memory USING fts5(
                        title, body, tags, id UNINDEXED, domain UNINDEXED, kind UNINDEXED,
                        lifecycle UNINDEXED, quality UNINDEXED, updated UNINDEXED,
                        tokenize = 'unicode61 remove_diacritics 2'
                    )
                """)
                connection.execute("CREATE TABLE snapshot (digest TEXT NOT NULL)")
                connection.execute(f"PRAGMA user_version = {INDEX_VERSION}")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def query_index(state: Path, records: dict[str, Memory], filters: Filters, query: str,
                digest: str) -> list[str]:
    with closing(connect(state, filters.project)) as connection, connection:
        snapshot = connection.execute("SELECT digest FROM snapshot").fetchone()
        if snapshot != (digest,):
            connection.execute("DELETE FROM memory")
            connection.executemany("INSERT INTO memory VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                (
                    unicodedata.normalize("NFC", record.title),
                    unicodedata.normalize("NFC", record.content), " ".join(record.tags), record_id,
                    record.domain, record.memory_type.value, record.lifecycle.value,
                    record.verification.value, record.updated_at.timestamp(),
                )
                for record_id, record in records.items()
            ))
            connection.execute("DELETE FROM snapshot")
            connection.execute("INSERT INTO snapshot VALUES (?)", (digest,))
        conditions = []
        values: list[str | int] = []
        match = literal_match(query)
        if query.strip():
            if not match:
                return []
            conditions.append("memory MATCH ?")
            values.append(match)
        for column, value in (
            ("domain", filters.domain), ("kind", filters.memory_type),
            ("lifecycle", filters.lifecycle),
        ):
            if value is not None:
                conditions.append(f"{column} = ?")
                values.append(value)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        relevance = "bm25(memory, 5.0, 1.0, 2.0)," if query.strip() else ""
        sql = f"""
            SELECT id FROM memory {where}
            ORDER BY
                CASE lifecycle WHEN 'active' THEN 0 WHEN 'draft' THEN 1 ELSE 2 END,
                CASE WHEN quality IN ('verified', 'confirmed') THEN 0 ELSE 1 END,
                {relevance} CAST(updated AS REAL) DESC, id
            LIMIT ?
        """
        return [row[0] for row in connection.execute(sql, [*values, filters.limit])]
