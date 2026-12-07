"""Ephemeral retrieval from explicitly approved, read-only Obsidian sources."""

from contextlib import closing, ExitStack
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
from typing import Annotated, Literal
import unicodedata
from uuid import UUID

from pydantic import Field, StringConstraints

from .models import Model, NotePath, Slug, Title
from .retrieval import MAX_QUERY_TERMS, literal_match, query_terms
from .storage import AxiomError, NAMESPACE, read_limited

MAX_LEGACY_BYTES = 131_072
MANIFEST_LIMIT = 48_000
PASSAGE_CHARS = 860
Audience = Literal["local", "hosted"]


class Approval(Model):
    path: NotePath
    sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    heading: Title | None = None
    allow_hosted: bool = False


class Allowlist(Model):
    schema_version: Literal[1]
    vault_id: UUID
    project: Slug
    notes: tuple[Approval, ...] = Field(min_length=1, max_length=16)


class GlossaryEntry(Model):
    phrase: Title
    alternatives: tuple[Title, ...] = Field(min_length=1, max_length=4)


class Glossary(Model):
    schema_version: Literal[1]
    project: Slug
    entries: tuple[GlossaryEntry, ...] = Field(min_length=1, max_length=32)


@dataclass(frozen=True)
class LegacyExcerpt:
    path: str
    heading: str | None
    first_line: int
    last_line: int
    sha256: str
    content: str


def _local_json(vault: Path, file: Path) -> str:
    file = file.expanduser()
    if file.resolve().is_relative_to(vault):
        raise AxiomError("use a local approval or glossary file outside the vault")
    return read_limited(file, MANIFEST_LIMIT)


def expand_query(vault: Path, project: str, file: Path, query: str) -> str:
    glossary = Glossary.model_validate_json(_local_json(vault, file))
    if glossary.project != project:
        raise AxiomError("glossary is for a different project")
    tokens = " " + " ".join(query_terms(query)).casefold() + " "
    extras = []
    for entry in glossary.entries:
        selector = " " + " ".join(query_terms(entry.phrase)).casefold() + " "
        if selector.strip() and selector in tokens:
            extras.extend(entry.alternatives)
    if not extras:
        return query
    alternatives = [term for item in extras for term in query_terms(item)]
    kept = dict.fromkeys([*query_terms(query), *alternatives])
    expanded = " ".join(list(kept)[:MAX_QUERY_TERMS])
    return expanded if len(expanded) <= 4000 else query


def _read_note(root_fd: int, approval: Approval) -> str:
    parts = PurePosixPath(approval.path).parts
    if parts[0].casefold() == NAMESPACE.casefold():
        raise AxiomError("legacy approvals must point outside the managed namespace")
    nofollow = os.O_RDONLY | os.O_NOFOLLOW
    try:
        with ExitStack() as stack:
            directory = root_fd
            for part in parts[:-1]:
                directory = os.open(part, nofollow | os.O_DIRECTORY, dir_fd=directory)
                stack.callback(os.close, directory)
            fd = os.open(parts[-1], nofollow | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise AxiomError("approved legacy source must be a regular file")
                if info.st_size > MAX_LEGACY_BYTES:
                    raise AxiomError("approved legacy source exceeds the size limit")
                data = stream.read(MAX_LEGACY_BYTES + 1)
    except OSError as err:
        raise AxiomError("approved legacy source could not be opened safely") from err
    if len(data) > MAX_LEGACY_BYTES:
        raise AxiomError("approved legacy source exceeds the size limit")
    if sha256(data).hexdigest() != approval.sha256:
        raise AxiomError("approved legacy source changed; review it and update its approved digest")
    body = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if any(ord(char) < 32 and char not in "\t\n" for char in body):
        raise AxiomError("approved legacy source contains binary control characters")
    return body


def _headings(lines: list[str], start: int) -> Iterator[tuple[int, int, str]]:
    fence: str | None = None
    for index in range(start, len(lines)):
        line = lines[index]
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            sign, tail = marker.groups()
            if fence is None:
                fence = sign
            elif sign[0] == fence[0] and len(sign) >= len(fence) and not tail.strip():
                fence = None
            continue
        if fence is None and (match := re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*$", line)):
            yield index, len(match[1]), re.sub(r"[ \t]+#+$", "", match[2]).strip()


def _passages(body: str, approval: Approval) -> Iterator[LegacyExcerpt]:
    lines = body.split("\n")
    start = 0
    if lines[0].rstrip("\r") == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r") in {"---", "..."}), None)
        if end is None:
            raise AxiomError("approved legacy source contains unterminated frontmatter")
        start = end + 1

    headings = list(_headings(lines, start))
    if approval.heading is not None:
        matches = [i for i, heading in enumerate(headings) if heading[2] == approval.heading]
        if len(matches) != 1:
            raise AxiomError("approved heading is missing or ambiguous")
        selected = matches[0]
        first, level, title = headings[selected]
        last = next((i for i, depth, _ in headings[selected + 1:] if depth <= level), len(lines))
        ranges = [(first + 1, last, title)]
    else:
        ranges = [(start, headings[0][0] if headings else len(lines), None)]
        ranges.extend((i + 1, headings[pos + 1][0] if pos + 1 < len(headings) else len(lines), title)
                      for pos, (i, _, title) in enumerate(headings))

    for first, last, title in ranges:
        pieces: list[str] = []
        first_line = first
        size = 0
        for line_num in range(first, last):
            line = lines[line_num].rstrip("\r")
            # Long single lines retain line provenance when split.
            for offset in range(0, max(1, len(line)), PASSAGE_CHARS):
                part = line[offset:offset + PASSAGE_CHARS]
                if pieces and size + len(part) + 1 > PASSAGE_CHARS:
                    if text := "\n".join(pieces).strip():
                        yield LegacyExcerpt(approval.path, title, first_line + 1,
                                            previous_line + 1, approval.sha256, text)
                    pieces = []
                    size = 0
                if not pieces:
                    first_line = line_num
                pieces.append(part)
                size += len(part) + 1
                previous_line = line_num
        if pieces and (text := "\n".join(pieces).strip()):
            yield LegacyExcerpt(approval.path, title, first_line + 1, previous_line + 1,
                                approval.sha256, text)


def legacy_search(vault: Path, vault_id: UUID, project: str, manifest: Path, query: str,
                  limit: int, *, audience: Audience = "local") -> list[LegacyExcerpt]:
    allowlist = Allowlist.model_validate_json(_local_json(vault, manifest))
    if (allowlist.vault_id, allowlist.project) != (vault_id, project):
        raise AxiomError("legacy allowlist is for a different vault or project")
    if audience not in {"local", "hosted"}:
        raise AxiomError("invalid legacy audience")
    keys = [(row.path.casefold(), row.heading) for row in allowlist.notes]
    if len(keys) != len(set(keys)):
        raise AxiomError("duplicate legacy approvals")
    match = literal_match(query)
    if not match:
        return []
    with ExitStack() as stack:
        root = os.open(vault, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, root)
        passages = [
            excerpt
            for approval in allowlist.notes
            if audience == "local" or approval.allow_hosted
            for excerpt in _passages(_read_note(root, approval), approval)
        ]

    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("""
            CREATE VIRTUAL TABLE excerpts USING fts5(
                heading, body, tokenize = 'unicode61 remove_diacritics 2'
            )
        """)
        connection.executemany("INSERT INTO excerpts(rowid, heading, body) VALUES (?, ?, ?)", (
            (i, unicodedata.normalize("NFC", row.heading or ""),
             unicodedata.normalize("NFC", row.content))
            for i, row in enumerate(passages, 1)
        ))
        ranked = connection.execute(
            "SELECT rowid FROM excerpts WHERE excerpts MATCH ? ORDER BY bm25(excerpts, 3.0, 1.0), rowid",
            (match,),
        )
        results = []
        seen = set()
        for (rowid,) in ranked:
            excerpt = passages[rowid - 1]
            if excerpt.path in seen:
                continue
            seen.add(excerpt.path)
            results.append(excerpt)
            if len(results) >= limit:
                break
        return results
