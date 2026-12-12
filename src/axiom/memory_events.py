"""Validated intake records, policy and deterministic triage."""

from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re
import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from .models import Content, Digest, Lifecycle, MemoryType, Model, Slug, SourceReference, Title


Origin = Literal["codex-prompt", "codex-stop", "owner-selection", "local-application", "semantic-experiment"]
Verdict = Literal["decision", "approved_decision", "preference", "suggestion", "refusal", "revocation", "example_authorization",
                  "completed_work", "claimed_work", "verified_work", "finding", "reference", "handoff", "hypothetical"]
Scope = Literal["synthetic", "real"]
Category = Literal["decision", "finding", "procedure", "reference", "handoff", "personal", "unknown", "irrelevant"]
Action = Literal["local-save", "review", "ignore"]
MAX_EVENT_BYTES = 48_000
MEMORY_TYPES = {
    "decision": MemoryType.DECISION,
    "finding": MemoryType.SEMANTIC,
    "procedure": MemoryType.PROCEDURAL,
    "reference": MemoryType.SEMANTIC,
    "handoff": MemoryType.WORKING,
    "personal": MemoryType.EPISODIC,
}
LOW_RISK = {"procedure", "reference"}
CATEGORY = re.compile(r"^(decision|finding|procedure|reference|handoff|personal):\s+", re.I)
ROUTINE = re.compile(r"^(?:ok(?:ay)?|thanks|thank you|done|got it|understood|sounds good)[.!\s]*$", re.I)
SENSITIVE = re.compile(
    r"password|api[ _-]?key|secret|credential|private key|confidential|medical|diagnos|passport|"
    r"salary|personal address|customer data|private[- ]note|sk-[a-zA-Z0-9_-]{12,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    re.I,
)
CONSTRAINT = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*(?:%|percent|seconds?|minutes?|hours?|days?))?|\b(?:never|not|only|except|unless|production|staging)\b", re.I)


class StopSource(Model):
    workspace: Path
    session_id: UUID
    turn_id: UUID
    start: int = Field(ge=0, le=24_000)
    end: int = Field(ge=1, le=24_000)
    message_sha256: Digest


class SemanticSpan(Model):
    message_id: Slug
    role: Literal["user", "assistant", "artifact"]
    quote: str = Field(min_length=1, max_length=2_000)
    start: int = Field(ge=0, le=6_144)
    end: int = Field(ge=1, le=6_144)
    message_sha256: Digest
    source_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def exact_length(self):
        if self.end - self.start != len(self.quote):
            raise ValueError("evidence range does not match quote length")
        return self


class SemanticSource(Model):
    project: Slug
    window_id: UUID
    window_sha256: Digest
    arm: Literal["local", "hybrid", "host"]
    verdict: Verdict
    evidence: tuple[SemanticSpan, ...] = Field(min_length=1, max_length=4)


class Event(Model):
    schema_version: Literal[1] = 1
    id: UUID
    route: Slug
    origin: Origin
    scope: Scope
    locator: Title
    source_at: AwareDatetime | None = None
    reference: SourceReference | None = None
    title: Title
    content: Annotated[Content, Field(max_length=8_000)]
    stop: StopSource | None = None
    semantic: SemanticSource | None = None

    @model_validator(mode="after")
    def stop_provenance(self):
        if (self.origin == "codex-stop") != (self.stop is not None):
            raise ValueError("Stop capture requires source provenance")
        if self.stop and (not self.stop.workspace.is_absolute() or self.stop.end - self.stop.start != len(self.content)):
            raise ValueError("invalid Stop source offsets or workspace")
        if (self.origin == "semantic-experiment") != (self.semantic is not None):
            raise ValueError("semantic intake requires bounded evidence")
        if self.semantic and (self.scope != "synthetic" or self.semantic.verdict in {"hypothetical", "example_authorization"}):
            raise ValueError("semantic experiments require synthetic durable evidence")
        return self

    def fingerprint_bytes(self) -> bytes:
        # Previously queued events did not serialize a Stop field.
        return self.model_dump_json(exclude={name for name in ("stop", "semantic") if getattr(self, name) is None}).encode()


class Profile(Model):
    project: Slug
    domain: Slug
    enabled: bool = False
    scope: Scope = "synthetic"
    origins: tuple[Origin, ...] = ("owner-selection",)
    automatic: tuple[Category, ...] = ()
    automatic_topics: tuple[Title, ...] = ()
    daily_auto_limit: int = Field(default=5, ge=0, le=100)
    stale_after_days: int = Field(default=90, ge=1, le=3650)
    semantic_duplicates: bool = False
    stop_workspace: Path | None = None
    ignored_retention_days: int | None = Field(default=None, ge=1, le=3650)

    @model_validator(mode="after")
    def safe_categories(self):
        if not set(self.automatic) <= LOW_RISK:
            raise ValueError("automatic categories are limited to procedure and reference")
        if self.scope == "real" and self.automatic and not self.automatic_topics:
            raise ValueError("real automatic categories require explicit approved topics")
        if "codex-stop" in self.origins and (self.stop_workspace is None or not self.stop_workspace.is_absolute()):
            raise ValueError("Stop intake requires an explicitly pinned project workspace")
        return self


class Policy(Model):
    schema_version: Literal[1] = 1
    vault_id: UUID
    real_data_enabled: bool = False
    max_pending: int = Field(default=100, ge=1, le=2000)
    routes: dict[Slug, Profile] = Field(min_length=1, max_length=32)

    def permits(self, event: Event) -> Profile | None:
        profile = self.routes.get(event.route)
        if (profile and profile.enabled and profile.scope == event.scope and event.origin in profile.origins
                and (event.stop is None or event.stop.workspace == profile.stop_workspace)
                and (event.semantic is None or event.semantic.project == profile.project)
                and (event.scope == "synthetic" or self.real_data_enabled)):
            return profile
        return None


class QueuedEvent(Model):
    event: Event
    received_at: AwareDatetime
    project: Slug
    digest: Digest


class Tombstone(Model):
    schema_version: Literal[1] = 1
    disposition: Literal["ignore"] = "ignore"
    event_id: UUID
    project: Slug
    digest: Digest
    compacted_at: AwareDatetime


class Decision(Model):
    action: Action
    category: Category
    important: bool
    reason: Slug
    related: tuple[UUID, ...] = ()
    supersedes: UUID | None = None
    model_calls: int = 0
    model_tokens: int = 0


def canonical(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def body_digest(text: str) -> str:
    return sha256(canonical(text).encode()).hexdigest()


def topic(title: str) -> str:
    return canonical(CATEGORY.sub("", title))


def _terms(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", canonical(text)))


def classify(event, profile, records, source_times, current: datetime, score_duplicates=None):
    match = CATEGORY.match(event.title)
    category = match[1].lower() if match else "unknown"
    if ROUTINE.fullmatch(event.content.strip()) and not SENSITIVE.search(event.title):
        return Decision(action="ignore", category="irrelevant", important=False, reason="routine")
    if SENSITIVE.search(event.title + "\n" + event.content) or category == "personal":
        return Decision(action="review", category=category, important=True, reason="sensitive")
    payload = body_digest(event.content)
    duplicate = next((row for row in records if body_digest(row.content) == payload), None)
    if duplicate is not None:
        return Decision(action="ignore", category=category, important=False, reason="exact-duplicate", related=(duplicate.id,))
    active = [row for row in records if row.lifecycle == Lifecycle.ACTIVE]
    same = sorted((row for row in active if topic(row.title) == topic(event.title)), key=lambda row: row.id)
    if same:
        prior_times = [source_times.get(row.source_session) for row in same]
        if event.source_at is not None and any(stamp and stamp > event.source_at for stamp in prior_times):
            return Decision(action="review", category=category, important=True, reason="out-of-order",
                            related=tuple(row.id for row in same[:8]))
        prior = same[0]
        newer = len(same) == 1 and event.source_at and prior_times[0] and event.source_at > prior_times[0]
        constraints = set(CONSTRAINT.findall(canonical(event.content)))
        conflict = len(same) > 1 or constraints != set(CONSTRAINT.findall(canonical(prior.content)))
        return Decision(action="review", category=category, important=True,
                        reason="conflict" if conflict else "consolidation",
                        related=tuple(row.id for row in same[:8]), supersedes=prior.id if newer else None)
    if event.source_at is not None and (current - event.source_at).total_seconds() > profile.stale_after_days * 86400:
        return Decision(action="review", category=category, important=True, reason="outdated")
    if event.source_at is not None and (event.source_at - current).total_seconds() > 300:
        return Decision(action="review", category=category, important=True, reason="future-source-time")
    terms = _terms(event.title + " " + event.content)
    nearby = []
    lexical_candidates = (row for row in records if row.lifecycle == Lifecycle.ACTIVE
                          or (event.origin in {"codex-stop", "semantic-experiment"} and row.lifecycle == Lifecycle.DRAFT))
    for row in lexical_candidates:
        anchors = _terms(row.title) & _terms(event.title) - {"procedure", "reference", "decision", "finding"}
        if not anchors:
            continue
        other = _terms(row.title + " " + row.content)
        overlap = len(terms & other) / max(1, len(terms | other))
        if overlap >= .72:
            return Decision(action="review", category=category, important=True, reason="near-duplicate", related=(row.id,))
        nearby.append((overlap, row))
    calls = tokens = 0
    if score_duplicates and profile.semantic_duplicates and nearby:
        shortlisted = [row for _, row in sorted(nearby, key=lambda pair: (-pair[0], pair[1].id))[:8]]
        scores, calls, tokens = score_duplicates(event, shortlisted)
        best, candidate = max(zip(scores, shortlisted, strict=True), key=lambda pair: pair[0])
        if best >= .90:
            return Decision(action="review", category=category, important=True, reason="semantic-overlap",
                            related=(candidate.id,), model_calls=calls, model_tokens=tokens)
    automatic = (event.origin not in {"codex-stop", "semantic-experiment"} and category in profile.automatic and bool(profile.daily_auto_limit)
                 and (not profile.automatic_topics or topic(event.title) in {topic(value) for value in profile.automatic_topics}))
    return Decision(action="local-save" if automatic else "review", category=category, important=category != "unknown",
                    reason="low-risk-policy" if automatic else "uncertain" if category == "unknown" else "confirmation",
                    model_calls=calls, model_tokens=tokens)
