"""Incremental, revision-bound chunk vectors over an authorized managed snapshot."""

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import os
import re
import sqlite3
from typing import NamedTuple
import unicodedata

from .retrieval import literal_match, query_terms
from .semantic import E5_TOKENS, SemanticRanker, reciprocal_rank_fusion
from .storage import checked_path


HEADING = re.compile(r"^[ ]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
CHUNK_VERSION = "markdown-v1"


class Span(NamedTuple):
    start: int
    end: int
    digest: str


@dataclass(frozen=True)
class Chunk:
    parent: str
    start: int
    end: int
    heading: str
    prefix: str


def paragraphs(body):
    """Yield canonical character offsets and an ATX heading breadcrumb."""
    headings = {}
    offset = 0
    start = end = None
    fence = None
    for line in body.splitlines(keepends=True):
        opening = FENCE.match(line.rstrip("\r\n"))
        match = HEADING.match(line.rstrip("\r\n")) if fence is None else None
        if match or (not line.strip() and fence is None):
            if start is not None:
                yield start, end, " / ".join(headings.values())
                start = end = None
            if match:
                level = len(match[1])
                headings = {n: title for n, title in headings.items() if n < level}
                headings[level] = match[2]
        else:
            if start is None:
                start = offset
            end = offset + len(line.rstrip("\r\n"))
        if opening and fence is None:
            fence = opening[1]
        elif opening and opening[1].startswith(fence or "") and not opening[2].strip():
            fence = None
        offset += len(line)
    if start is not None:
        yield start, end, " / ".join(headings.values())


def chunk_record(parent, memory, tokenizer, contextual):
    body = memory.content
    for start, end, heading in paragraphs(body):
        prefix = (" · ".join(filter(None, (memory.title[:100], heading[-100:]))) + "\n") if contextual else ""
        if prefix:
            prefix_offsets = tokenizer.encode(prefix, add_special_tokens=False).offsets
            if len(prefix_offsets) > 56:
                prefix = prefix[:prefix_offsets[55][1]].rstrip() + "\n"
        encoded = tokenizer.encode(body[start:end], add_special_tokens=False)
        offsets = encoded.offsets
        room = min(192, max(32, E5_TOKENS - len(tokenizer.encode("passage: " + prefix).ids) - 8))
        if len(offsets) <= room:
            yield Chunk(parent, start, end, heading, prefix)
            continue
        step = room - 20
        for i in range(0, len(offsets), step):
            tail = min(i + room, len(offsets))
            left = start if i == 0 else start + offsets[i][0]
            right = end if tail == len(offsets) else start + offsets[tail - 1][1]
            if left < right:
                yield Chunk(parent, left, right, heading, prefix)
            if tail == len(offsets):
                break


class ChunkRanker(SemanticRanker):
    def __init__(self, mode, encoder, similarity, *, pool=40):
        super().__init__("dense", encoder, similarity)
        self.chunk_mode = mode
        self.pool = pool
        self.tokenizer = encoder.offset_tokenizer()

    def _index(self, state, project, records, fingerprints):
        path = checked_path(state, f"{project}.{self.chunk_mode}.chunks.sqlite3")
        for suffix in ("-journal", "-shm", "-wal"):
            checked_path(state, path.name + suffix)
        if not path.exists():
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        version = f"{CHUNK_VERSION}:{self.encoder.fingerprint}"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, digest TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS chunks (
                parent TEXT NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
                start INTEGER NOT NULL, end INTEGER NOT NULL, prefix TEXT NOT NULL, vector BLOB NOT NULL,
                PRIMARY KEY(parent, start, end))""")
            old = dict(db.execute("SELECT id, digest FROM notes"))
            current = {key: sha256(f"{version}:{fingerprints[key]}".encode()).hexdigest() for key in records}
            db.executemany("DELETE FROM notes WHERE id=?", [(key,) for key, value in old.items()
                                                            if current.get(key) != value])
            changed = [key for key, value in current.items() if old.get(key) != value]
            for key in changed:
                db.execute("INSERT INTO notes VALUES (?, ?)", (key, current[key]))
                chunks = list(chunk_record(key, records[key], self.tokenizer, self.chunk_mode != "plain-chunk"))
                for start in range(0, len(chunks), 16):
                    batch = chunks[start:start + 16]
                    texts = [row.prefix + records[key].content[row.start:row.end] for row in batch]
                    vectors = self.encoder.encode(texts, prefix="passage")
                    db.executemany("INSERT INTO chunks VALUES (?, ?, ?, ?, ?)", [
                        (key, row.start, row.end, row.prefix, vector.tobytes())
                        for row, vector in zip(batch, vectors, strict=True)
                    ])
            return db.execute("SELECT parent,start,end,prefix,vector FROM chunks ORDER BY parent,start,end").fetchall()

    def rank_spans(self, state, records, fingerprints, filters, query, digest):
        rows = self._index(state, filters.project, records, fingerprints)
        rows = [row for row in rows if (
            (filters.lifecycle is None or records[row[0]].lifecycle == filters.lifecycle)
            and (filters.domain is None or records[row[0]].domain == filters.domain)
            and (filters.memory_type is None or records[row[0]].memory_type == filters.memory_type)
        )]
        if not query_terms(query):
            return {}
        deep = max(filters.limit, self.pool)
        if not rows:
            if self.chunk_mode != "chunk-hybrid":
                return {}
            return {key: (Span(0, len(records[key].content), fingerprints[key]),)
                    for key in super().rank(state, records, filters, query, digest)}
        np = self.encoder.np
        q = self.encoder.encode([query], prefix="query")[0]
        scores = np.stack([np.frombuffer(row[4], dtype="<f4") for row in rows]) @ q
        by_score = sorted(range(len(rows)), key=lambda i: (-scores[i], i))
        dense = [i for i in by_score if scores[i] >= self.similarity]
        if self.chunk_mode != "chunk-hybrid":
            return _parent_spans(rows, (_shortlist(dense, rows, deep),), fingerprints, filters.limit)
        lexical = _lexical(rows, records, query)
        deep_filters = filters.model_copy(update={"limit": deep})
        documents = super().rank(state, records, deep_filters, query, digest)
        ranked = _parent_spans(rows, (_shortlist(dense, rows, deep), _shortlist(lexical, rows, deep)),
                               fingerprints, filters.limit, documents=documents)
        for i in by_score:
            key, start, end, _, _ = rows[i]
            if key in ranked and not ranked[key]:
                ranked[key] = (Span(start, end, fingerprints[key]),)
        return ranked


def _lexical(rows, records, query):
    # Keep lexical derivatives in memory so revocations cannot leave FTS segments on disk.
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE chunk_terms USING fts5(prefix, body, tokenize='unicode61')")
        db.executemany("INSERT INTO chunk_terms(rowid,prefix,body) VALUES (?, ?, ?)", [
            (i + 1, unicodedata.normalize("NFC", prefix), unicodedata.normalize("NFC", records[key].content[start:end]))
            for i, (key, start, end, prefix, _) in enumerate(rows)
        ])
        return [i - 1 for i, in db.execute(
            "SELECT rowid FROM chunk_terms WHERE chunk_terms MATCH ? ORDER BY bm25(chunk_terms, 0.6, 1.0), rowid",
            (literal_match(query),),
        )]


def _shortlist(indices, rows, depth):
    seen = {}
    selected = []
    for i in indices:
        key = rows[i][0]
        if seen.get(key, 0) >= 3:
            continue
        seen[key] = seen.get(key, 0) + 1
        selected.append(i)
        if len(selected) == depth:
            break
    return selected


def _parent_spans(rows, routes, fingerprints, limit, *, documents=()):
    # Each parent earns at most one vote per route. Distinct excerpts can still accompany it.
    parents = [[rows[i][0] for i in route] for route in routes]
    order = reciprocal_rank_fusion(*parents, list(documents))[:limit]
    candidates = {key: [] for key in order}
    for i in reciprocal_rank_fusion(*routes):
        key, start, end, _, _ = rows[i]
        spans = candidates.get(key)
        if spans is None or len(spans) == 3:
            continue
        if all(max(0, min(end, span.end) - max(start, span.start)) * 2 < min(end-start, span.end-span.start)
               for span in spans):
            spans.append(Span(start, end, fingerprints[key]))
    return {key: tuple(spans) for key, spans in candidates.items()}
