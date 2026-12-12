"""Validation for Markdown records, configuration, and portable session updates."""

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160,
                                         pattern=r"^[^\x00-\x1f\x7f]+$")]
Agent = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80,
                                         pattern=r"^[^\x00-\x1f\x7f]+$")]


def clean_body(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not value or any(ord(char) < 32 and char not in "\t\n" for char in value):
        raise ValueError("content must contain text and no binary control characters")
    return value


def validate_note_path(value: str) -> str:
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or path.as_posix() != value
        or path.suffix.casefold() != ".md"
        or any(part.startswith(".") for part in path.parts)
        or any(char in value for char in "\\:#[]|^%\x00\r\n")
    ):
        raise ValueError("expected a safe vault-relative Markdown path")
    return value


Content = Annotated[str, StringConstraints(max_length=100_000), AfterValidator(clean_body)]
NotePath = Annotated[str, StringConstraints(max_length=400), AfterValidator(validate_note_path)]
Limit = Annotated[int, Field(ge=1, le=200)]
MAX_CONTEXT_BUDGET = 20_000
Budget = Annotated[int, Field(ge=128, le=MAX_CONTEXT_BUDGET)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MemoryType(StrEnum):
    SEMANTIC = "semantic"
    EPISODIC = "episodic"
    PROCEDURAL = "procedural"
    WORKING = "working"
    DECISION = "decision"


class Lifecycle(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"


class Verification(StrEnum):
    VERIFIED = "verified"
    CONFIRMED = "confirmed"
    HYPOTHESIS = "hypothesis"
    SUGGESTION = "suggestion"
    UNVERIFIED = "unverified"


TRUSTED = {Verification.VERIFIED, Verification.CONFIRMED}


class SourceReference(Model):
    kind: Literal["note", "url"]
    target: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    fragment: Title | None = None

    @model_validator(mode="after")
    def safe_reference(self) -> "SourceReference":
        if self.kind == "note":
            TypeAdapter(NotePath).validate_python(self.target)
        else:
            url = TypeAdapter(HttpUrl).validate_python(self.target)
            if url.username or url.password or any(char.isspace() for char in self.target):
                raise ValueError("source URL must be a plain HTTP(S) URL without credentials")
        return self


class MemoryInput(Model):
    title: Title
    content: Content
    memory_type: MemoryType
    domain: Slug
    tags: tuple[Slug, ...] = Field(default=(), max_length=24)
    source_references: tuple[SourceReference, ...] = Field(default=(), max_length=12)
    related_memory_ids: tuple[UUID, ...] = Field(default=(), max_length=24)
    supersedes: UUID | None = None

    @model_validator(mode="after")
    def unique_lists(self) -> "MemoryInput":
        if len(set(self.tags)) != len(self.tags) or len(set(self.related_memory_ids)) != len(
            self.related_memory_ids
        ):
            raise ValueError("tags and related memory IDs must be unique")
        return self


class Memory(MemoryInput):
    schema_version: Literal[1] = 1
    id: UUID
    project: Slug
    source: Literal["manual", "session", "handoff"]
    source_session: UUID | None = None
    originating_agent: Agent
    created_at: AwareDatetime
    updated_at: AwareDatetime
    verification: Verification
    lifecycle: Lifecycle
    revision: int = Field(ge=1)
    reviewed_at: AwareDatetime | None = None
    reviewed_by: Agent | None = None
    supersession_committed: bool = False

    @model_validator(mode="after")
    def consistent_metadata(self) -> "Memory":
        if self.updated_at < self.created_at:
            raise ValueError("update time precedes creation time")
        if (self.source == "session") != (self.source_session is not None):
            raise ValueError("session source and session ID must appear together")
        if (self.reviewed_at is None) != (self.reviewed_by is None):
            raise ValueError("review time and reviewer must appear together")
        if self.reviewed_at and not self.created_at <= self.reviewed_at <= self.updated_at:
            raise ValueError("review time must be between creation and update")
        if self.source != "manual" and self.lifecycle != Lifecycle.DRAFT and not self.reviewed_by:
            raise ValueError("agent records must be reviewed before leaving draft")
        if self.id == self.supersedes or self.id in self.related_memory_ids:
            raise ValueError("a memory cannot link to itself")
        if self.supersedes and self.lifecycle == Lifecycle.ACTIVE and not self.supersession_committed:
            raise ValueError("an active successor must commit its supersession")
        if self.supersession_committed and (
            self.supersedes is None or self.lifecycle == Lifecycle.DRAFT or self.verification not in TRUSTED
        ):
            raise ValueError("activating a successor requires confirmed or verified evidence")
        return self


class SessionItem(MemoryInput):
    verification: Literal["unverified", "hypothesis", "suggestion"] = "unverified"


class SessionUpdate(Model):
    schema_version: Literal[1]
    session_id: UUID
    project: Slug
    originating_agent: Agent
    items: tuple[SessionItem, ...] = Field(min_length=1, max_length=30)


class ReviewChoice(Model):
    id: UUID
    revision: int = Field(ge=1)
    sha256: Digest
    action: Literal["approve", "reject"]
    verification: Verification | None = None


class ReviewBatch(Model):
    vault_id: UUID
    project: Slug
    decisions: tuple[ReviewChoice, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_decisions(self):
        if len({item.id for item in self.decisions}) != len(self.decisions):
            raise ValueError("a batch may decide each draft only once")
        return self


class Settings(Model):
    schema_version: Literal[1] = 1
    vault: Path
    state: Path
    vault_id: UUID
    index_note: NotePath | None = None
    default_project: Slug | None = None
    retrieval_limit: Limit = 8
    context_budget: Budget = 1800
    project_budget_caps: dict[Slug, Budget] = Field(default_factory=dict)

    @model_validator(mode="after")
    def separate_storage(self) -> "Settings":
        if not self.vault.is_absolute() or not self.state.is_absolute():
            raise ValueError("vault and state paths must be absolute")
        if self.state.is_relative_to(self.vault) or self.vault.is_relative_to(self.state):
            raise ValueError("vault and derived state must be in separate directory trees")
        return self


class Filters(Model):
    project: Slug
    domain: Slug | None = None
    memory_type: MemoryType | None = None
    lifecycle: Lifecycle | None = Lifecycle.ACTIVE
    limit: Limit = 8


class ReindexReport(Model):
    indexed: int
    invalid: tuple[str, ...]


class ExportRecord(Model):
    path: NotePath
    memory: Memory


class MemoryExport(Model):
    schema_version: Literal[1] = 1
    project: Slug
    records: tuple[ExportRecord, ...]

    @model_validator(mode="after")
    def scoped_records(self) -> "MemoryExport":
        ids = set()
        for record in self.records:
            if record.memory.project != self.project or record.memory.id in ids:
                raise ValueError("export records must belong to this project and have unique IDs")
            ids.add(record.memory.id)
        return self


def now() -> datetime:
    return datetime.now(UTC)
