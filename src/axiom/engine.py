"""Canonical Markdown records and the public Phase 1 memory operations."""

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import tempfile
from typing import TYPE_CHECKING
import unicodedata
from uuid import UUID, uuid4, uuid5

from pydantic import TypeAdapter
import yaml

from .chunks import ChunkRanker, Span
from .context import ContextOptions, render_context
from .models import (
    MAX_CONTEXT_BUDGET, Budget, Filters, Lifecycle, Memory, MemoryInput, MemoryType, ReindexReport, ReviewBatch, SessionUpdate, Settings,
    Slug, TRUSTED, Verification, now,
)
from .legacy import Audience, expand_query, legacy_search
from .retrieval import query_index
from .storage import (
    AxiomError, MAX_NOTE_BYTES, MAX_SESSION_BYTES, NAMESPACE, atomic_write, checked_path,
    decode_memory, encode_memory, marker_id, navigation_path, read_limited, service_lock, sync_directory,
    vault_lock,
)

if TYPE_CHECKING:
    from .semantic import SemanticRanker


@dataclass(frozen=True)
class SearchHit:
    memory: Memory
    path: str
    spans: tuple[Span, ...] = ()


@dataclass(frozen=True)
class Record:
    memory: Memory
    path: Path
    raw: str


def _duplicates_key(memory: Memory) -> tuple[str, str, str]:
    def normalized(text: str) -> str:
        return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

    return memory.memory_type, normalized(memory.title), normalized(memory.content)


class MemoryEngine:
    def __init__(self, settings: Settings, *, ranker: "SemanticRanker | None" = None):
        self.settings = settings
        self.ranker = ranker
        self.vault = settings.vault
        self.root = checked_path(self.vault, NAMESPACE)
        self.state = settings.state
        if marker_id(self.vault) != settings.vault_id:
            raise AxiomError("vault does not match the configured ownership marker")
        if self.state.resolve() != self.state:
            raise AxiomError("state must use its resolved path")

    def _folder(self, area: str, project: str) -> Path:
        return checked_path(self.root, area, TypeAdapter(Slug).validate_python(project))

    def _lock(self):
        return vault_lock(self.vault, self.settings.vault_id)

    def _scan(self, project: str) -> tuple[dict[UUID, Record], tuple[str, ...]]:
        records: dict[UUID, Record] = {}
        invalid = []
        duplicates: set[UUID] = set()
        for area in ("Memory", "Handoffs", "Inbox"):
            try:
                directory = self._folder(area, project)
            except AxiomError:
                invalid.append(f"{area}/{project}")
                continue
            if area != "Inbox":
                paths = sorted(directory.glob("*.md"))
            else:
                paths = []
                for batch in sorted(directory.glob("[!.]*")):
                    try:
                        batch_id = UUID(batch.name)
                        safe_batch = checked_path(directory, batch.name)
                        if str(batch_id) != batch.name or not safe_batch.is_dir():
                            raise AxiomError("expected an inbox batch directory")
                    except (OSError, ValueError):
                        invalid.append(batch.relative_to(self.root).as_posix())
                        continue
                    paths.extend(sorted(safe_batch.glob("*.md")))
            for path in paths:
                try:
                    safe = checked_path(directory, *path.relative_to(directory).parts)
                    record_id = UUID(safe.stem)
                    raw = read_limited(safe, MAX_NOTE_BYTES)
                    memory = decode_memory(raw)
                    expected_source = {"Memory": "manual", "Handoffs": "handoff", "Inbox": "session"}
                    if (
                        safe.stem != str(record_id) or memory.id != record_id or memory.project != project
                        or memory.source != expected_source[area]
                        or (area == "Inbox" and str(memory.source_session) != safe.parent.name)
                    ):
                        raise AxiomError("metadata does not match its stored path")
                except (OSError, ValueError, RecursionError, yaml.YAMLError):
                    invalid.append(path.relative_to(self.root).as_posix())
                    continue
                if record_id in duplicates:
                    invalid.append(path.relative_to(self.root).as_posix())
                elif record_id in records:
                    invalid.append(path.relative_to(self.root).as_posix())
                    invalid.append(records.pop(record_id).path.relative_to(self.root).as_posix())
                    duplicates.add(record_id)
                else:
                    records[record_id] = Record(memory, path, raw)
        return records, tuple(sorted(invalid))

    def _effective(self, records: dict[UUID, Record]) -> dict[UUID, Memory]:
        superseded = {
            item.memory.supersedes for item in records.values()
            if item.memory.supersedes in records
            and item.memory.supersession_committed
            and records[item.memory.supersedes].memory.created_at <= item.memory.created_at
        }
        return {
            key: row.memory.model_copy(update={"lifecycle": Lifecycle.SUPERSEDED})
            if key in superseded and row.memory.lifecycle == Lifecycle.ACTIVE else row.memory
            for key, row in records.items()
        }

    def _hit(self, record: Record, memory: Memory, spans: tuple[Span, ...] = ()) -> SearchHit:
        return SearchHit(memory, record.path.relative_to(self.vault).as_posix(), spans)

    def _new(self, project: str, data: MemoryInput, *, agent: str, source: str = "manual",
             source_session: UUID | None = None, record_id: UUID | None = None,
             verification: Verification = Verification.UNVERIFIED,
             lifecycle: Lifecycle = Lifecycle.DRAFT) -> Memory:
        created = now()
        return Memory.model_validate({
            **data.model_dump(), "id": record_id or uuid4(), "project": project,
            "source": source, "source_session": source_session, "originating_agent": agent,
            "created_at": created, "updated_at": created, "verification": verification,
            "lifecycle": lifecycle, "revision": 1,
            "supersession_committed": bool(data.supersedes and lifecycle == Lifecycle.ACTIVE),
        })

    def _validate_change(self, memory: Memory, records: dict[UUID, Record]) -> None:
        effective = self._effective(records)
        if any(related not in records for related in memory.related_memory_ids):
            raise AxiomError("related memory IDs must exist in the same project")
        if memory.supersedes:
            predecessor = effective.get(memory.supersedes)
            current = records.get(memory.id)
            already_committed = current and current.memory.supersession_committed
            if predecessor is None or predecessor.created_at > memory.created_at or (
                not already_committed and predecessor.lifecycle != Lifecycle.ACTIVE
            ):
                raise AxiomError("a successor must reference an active memory in the same project")
        if any(
            row.memory.id != memory.id and _duplicates_key(row.memory) == _duplicates_key(memory)
            for row in records.values()
        ):
            raise AxiomError("duplicate memory in this project")

    def _write_new(self, area: str, memory: Memory) -> Record:
        folder = self._folder(area, memory.project)
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        path = checked_path(folder, f"{memory.id}.md")
        raw = encode_memory(memory)
        atomic_write(path, raw, replace=False)
        return Record(memory, path, raw)

    def create_memory(self, project: str, data: MemoryInput, *, agent: str = "human",
                      verification: Verification = Verification.UNVERIFIED,
                      lifecycle: Lifecycle = Lifecycle.ACTIVE) -> SearchHit:
        if lifecycle not in {Lifecycle.ACTIVE, Lifecycle.DRAFT}:
            raise AxiomError("new memories must start active or draft")
        memory = self._new(project, data, agent=agent, lifecycle=lifecycle, verification=verification)
        with self._lock():
            records, _ = self._scan(project)
            self._validate_change(memory, records)
            return self._hit(self._write_new("Memory", memory), memory)

    def _required(self, records: dict[UUID, Record], record_id: UUID) -> Record:
        if record_id not in records:
            raise AxiomError("memory ID not found in this project")
        return records[record_id]

    def get_memory(self, project: str, record_id: UUID) -> SearchHit:
        with self._lock():
            records, _ = self._scan(project)
            record = self._required(records, record_id)
            return self._hit(record, self._effective(records)[record_id])

    def review_snapshot(self, project: str, record_id: UUID) -> tuple[SearchHit, str]:
        """Return the record and fingerprint from the same canonical scan."""
        with self._lock():
            records, _ = self._scan(project)
            row = self._required(records, record_id)
            return self._hit(row, self._effective(records)[record_id]), sha256(row.raw.encode()).hexdigest()

    def _revise(self, old: Record, **changes) -> SearchHit:
        revised = Memory.model_validate({
            **old.memory.model_dump(), **changes, "revision": old.memory.revision + 1,
            "updated_at": max(now(), old.memory.updated_at, changes.get("reviewed_at", old.memory.updated_at)),
        })
        revisions = checked_path(self._folder("Revisions", revised.project), str(revised.id))
        revisions.mkdir(parents=True, mode=0o700, exist_ok=True)
        archive = checked_path(revisions, f"{old.memory.revision:08d}.md")
        if not archive.exists():
            atomic_write(archive, old.raw, replace=False)
        elif read_limited(archive, MAX_NOTE_BYTES) != old.raw:
            raise AxiomError("revision snapshot conflicts with the current file")
        if read_limited(old.path, MAX_NOTE_BYTES) != old.raw:
            raise AxiomError("memory changed during update, retry after reviewing the current note")
        atomic_write(old.path, encode_memory(revised))
        return self._hit(old, revised)

    def update_memory(self, project: str, record_id: UUID, *, expected_revision: int, **changes) -> SearchHit:
        permitted = {
            "title", "content", "domain", "tags", "source_references", "related_memory_ids",
            "verification", "lifecycle",
        }
        if not changes or changes.keys() - permitted:
            raise AxiomError("pass one or more editable memory fields")
        with self._lock():
            records, _ = self._scan(project)
            old = self._required(records, record_id)
            if old.memory.revision != expected_revision:
                raise AxiomError("revision changed, reload the memory before editing")
            current = self._effective(records)[record_id]
            if old.memory.source != "manual":
                if current.lifecycle == Lifecycle.DRAFT:
                    claim = changes.get("verification")
                    if isinstance(claim, str) and claim in TRUSTED:
                        raise AxiomError("assign confirmed or verified status during review")
                elif changes != {"lifecycle": Lifecycle.ARCHIVED}:
                    raise AxiomError("reviewed agent records can only be archived; submit a new draft for changes")
            candidate_status = changes.get("lifecycle", old.memory.lifecycle)
            changes["supersession_committed"] = (
                old.memory.supersession_committed
                or bool(old.memory.supersedes and candidate_status == Lifecycle.ACTIVE)
            )
            candidate = Memory.model_validate({**old.memory.model_dump(), **changes})
            allowed = {
                Lifecycle.DRAFT: {Lifecycle.DRAFT, Lifecycle.ACTIVE, Lifecycle.ARCHIVED},
                Lifecycle.ACTIVE: {Lifecycle.ACTIVE, Lifecycle.ARCHIVED},
                Lifecycle.ARCHIVED: {Lifecycle.ARCHIVED},
                Lifecycle.SUPERSEDED: {Lifecycle.ACTIVE, Lifecycle.ARCHIVED},
            }
            if candidate.lifecycle not in allowed[current.lifecycle]:
                raise AxiomError("invalid lifecycle transition")
            self._validate_change(candidate, records)
            hit = self._revise(old, **changes)
            if current.lifecycle == Lifecycle.SUPERSEDED and hit.memory.lifecycle == Lifecycle.ACTIVE:
                return SearchHit(hit.memory.model_copy(update={"lifecycle": Lifecycle.SUPERSEDED}),
                                 hit.path)
            return hit

    def history(self, project: str, record_id: UUID) -> list[Memory]:
        with self._lock():
            records, _ = self._scan(project)
            current = self._required(records, record_id).memory
            folder = checked_path(self._folder("Revisions", project), str(record_id))
            snapshots = []
            for path in sorted(folder.glob("*.md")):
                if not path.stem.isascii() or not path.stem.isdecimal():
                    continue
                revision = int(path.stem)
                if revision >= current.revision:
                    continue
                snapshot = decode_memory(read_limited(path, MAX_NOTE_BYTES))
                if (snapshot.id, snapshot.project, snapshot.revision) != (record_id, project, revision):
                    raise AxiomError("revision metadata does not match its stored path")
                snapshots.append(snapshot)
            return snapshots + [current]

    def import_session(self, bundle: SessionUpdate) -> list[SearchHit]:
        payload = bundle.model_dump_json().encode()
        if len(payload) > MAX_SESSION_BYTES:
            raise AxiomError("session update exceeds the size limit")
        digest = sha256(payload).hexdigest()
        with self._lock():
            records, _ = self._scan(bundle.project)
            inbox = self._folder("Inbox", bundle.project)
            destination = checked_path(inbox, str(bundle.session_id))
            ids = [uuid5(bundle.session_id, str(index)) for index in range(len(bundle.items))]
            if destination.exists():
                marker = checked_path(destination, ".digest")
                if read_limited(marker, 128).strip() != digest:
                    raise AxiomError("session ID already exists with different content")
                effective = self._effective(records)
                return [self._hit(self._required(records, item_id), effective[item_id]) for item_id in ids]
            staged_records = []
            for record_id, item in zip(ids, bundle.items, strict=True):
                if record_id in records:
                    raise AxiomError("session memory ID is already in use")
                data = MemoryInput.model_validate(item.model_dump(exclude={"verification"}))
                memory = self._new(bundle.project, data, agent=bundle.originating_agent, source="session",
                                   source_session=bundle.session_id, record_id=record_id,
                                   verification=Verification(item.verification))
                self._validate_change(memory, records)
                row = Record(memory, destination / f"{memory.id}.md", encode_memory(memory))
                staged_records.append(row)
                records[memory.id] = row
            inbox.mkdir(parents=True, mode=0o700, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".session-", dir=inbox) as staging:
                pending = Path(staging) / "pending"
                pending.mkdir(mode=0o700)
                for row in staged_records:
                    atomic_write(pending / row.path.name, row.raw, replace=False)
                atomic_write(pending / ".digest", digest + "\n", replace=False)
                os.rename(pending, destination)
                sync_directory(inbox)
            return [self._hit(row, row.memory) for row in staged_records]

    def create_handoff(self, project: str, data: MemoryInput, *, agent: str) -> SearchHit:
        if data.memory_type != MemoryType.WORKING:
            raise AxiomError("handoffs must use the working memory type")
        memory = self._new(project, data, agent=agent, source="handoff")
        with self._lock():
            records, _ = self._scan(project)
            self._validate_change(memory, records)
            return self._hit(self._write_new("Handoffs", memory), memory)

    def review(self, project: str, record_id: UUID, *, approve: bool, reviewer: str, expected_revision: int,
               verification: Verification | None = None, expected_sha256: str | None = None,
               activation_guard=None) -> SearchHit:
        with self._lock():
            records, _ = self._scan(project)
            old = self._required(records, record_id)
            changes, _ = self._review_plan(old, records, approve=approve, reviewer=reviewer,
                                           expected_revision=expected_revision, verification=verification,
                                           expected_sha256=expected_sha256, activation_guard=activation_guard)
            return self._revise(old, **changes)

    def _review_plan(self, old, records, *, approve, reviewer, expected_revision, verification,
                     expected_sha256, activation_guard=None):
        if old.memory.lifecycle != Lifecycle.DRAFT:
            raise AxiomError("only a draft can be reviewed")
        if old.memory.revision != expected_revision:
            raise AxiomError("revision changed, reload the memory before reviewing")
        if expected_sha256 is not None and sha256(old.raw.encode()).hexdigest() != expected_sha256:
            raise AxiomError("draft digest changed, reload the memory before reviewing")
        if activation_guard is not None and (not approve or not activation_guard(tuple(self._effective(records).values()))):
            raise AxiomError("local activation authorization or project records changed")
        if not approve and verification:
            raise AxiomError("verification applies only when approving a draft")
        reviewed = max(now(), old.memory.updated_at)
        inherited = old.memory.verification
        if old.memory.source != "manual" and inherited in TRUSTED:
            # Drafts edited by earlier versions may carry evidence labels without review.
            inherited = Verification.UNVERIFIED
        changes = {
            "lifecycle": Lifecycle.ACTIVE if approve else Lifecycle.ARCHIVED,
            "verification": (verification or inherited) if approve else Verification.UNVERIFIED,
            "reviewed_by": reviewer,
            "reviewed_at": reviewed,
            "supersession_committed": bool(approve and old.memory.supersedes),
        }
        candidate = Memory.model_validate({**old.memory.model_dump(), **changes, "updated_at": reviewed})
        if approve:
            self._validate_change(candidate, records)
        return changes, candidate

    def review_queue(self, project: str) -> list[tuple[SearchHit, str]]:
        with self._lock():
            records, _ = self._scan(project)
            return [(self._hit(row, row.memory), sha256(row.raw.encode()).hexdigest())
                    for row in sorted(records.values(), key=lambda row: (row.memory.created_at, row.memory.id))
                    if row.memory.lifecycle == Lifecycle.DRAFT]

    def review_batch(self, batch: ReviewBatch, *, reviewer: str) -> list[SearchHit]:
        if batch.vault_id != self.settings.vault_id:
            raise AxiomError("review batch does not match the selected vault")
        with self._lock():
            records, _ = self._scan(batch.project)
            planned = []
            for item in batch.decisions:
                old = self._required(records, item.id)
                changes, candidate = self._review_plan(
                    old, records, approve=item.action == "approve", reviewer=reviewer,
                    expected_revision=item.revision, verification=item.verification, expected_sha256=item.sha256,
                )
                records[item.id] = Record(candidate, old.path, old.raw)
                planned.append((old, changes))
            return [self._revise(old, **changes) for old, changes in planned]

    def list_memories(self, filters: Filters) -> list[SearchHit]:
        return self.search_memory(filters, "")

    def _indexed(
        self, filters: Filters, query: str, *, state: Path, allowed: dict[UUID, str] | None = None,
    ) -> tuple[list[SearchHit], ReindexReport]:
        records, invalid = self._scan(filters.project)
        effective = self._effective(records)
        digest = sha256()
        fingerprints = {}
        for record_id in sorted(records):
            fingerprint = sha256(records[record_id].raw.encode())
            if allowed is not None:
                lifecycle = effective[record_id].lifecycle
                if lifecycle != Lifecycle.ACTIVE or allowed.get(record_id) != fingerprint.hexdigest():
                    del effective[record_id]
                    continue
            digest.update(fingerprint.digest())
            fingerprints[str(record_id)] = fingerprint.hexdigest()
        state.mkdir(parents=True, mode=0o700, exist_ok=True)
        scoped = {str(key): value for key, value in effective.items()}
        if isinstance(self.ranker, ChunkRanker) and query.strip():
            ranked = self.ranker.rank_spans(state, scoped, fingerprints, filters, query, digest.hexdigest())
        else:
            rank = self.ranker.rank if self.ranker is not None else query_index
            ranked = dict.fromkeys(rank(state, scoped, filters, query, digest.hexdigest()), ())
        hits = [self._hit(records[UUID(key)], effective[UUID(key)], spans) for key, spans in ranked.items()]
        return hits, ReindexReport(indexed=len(records), invalid=invalid)

    def search_memory(self, filters: Filters, query: str) -> list[SearchHit]:
        with self._lock():
            hits, _ = self._indexed(filters, query, state=self.state)
            return hits

    def rebuild_index(self, project: str) -> ReindexReport:
        filters = Filters(project=project)
        with self._lock():
            self.state.mkdir(parents=True, mode=0o700, exist_ok=True)
            target = checked_path(self.state, f"{project}.sqlite3")
            with tempfile.TemporaryDirectory(prefix=".index-", dir=self.state) as staging:
                temporary = Path(staging)
                _, report = self._indexed(filters, "", state=temporary)
                os.replace(temporary / target.name, target)
                sync_directory(self.state)
                return report

    def export_memories(self, project: str, *, lifecycle: Lifecycle | None = Lifecycle.ACTIVE) -> list[SearchHit]:
        with self._lock():
            records, _ = self._scan(project)
            effective = self._effective(records)
            return [
                self._hit(records[key], memory) for key, memory in sorted(effective.items())
                if lifecycle is None or memory.lifecycle == lifecycle
            ]

    def build_context(
        self, filters: Filters, query: str, *, budget: int | None = None,
        legacy_manifest: Path | None = None, legacy_audience: Audience = "local",
        glossary: Path | None = None,
        compact: bool = False,
        options: ContextOptions = ContextOptions(),
    ) -> str:
        cap = self.context_cap(filters.project, budget)
        active = Filters.model_validate({**filters.model_dump(), "lifecycle": Lifecycle.ACTIVE})
        if glossary is not None:
            query = expand_query(self.vault, active.project, glossary, query)
        excerpts = () if legacy_manifest is None else tuple(legacy_search(
            self.vault, self.settings.vault_id, active.project, legacy_manifest, query,
            active.limit, audience=legacy_audience,
        ))
        return render_context(active.project, self.search_memory(active, query), cap, legacy=excerpts,
                              compact_query=query if compact else None, query=query, options=options)

    def context_cap(self, project: str, budget: int | None, *, server_limit: int | None = None) -> int:
        limit = min(server_limit or MAX_CONTEXT_BUDGET, self.settings.project_budget_caps.get(project, MAX_CONTEXT_BUDGET))
        default = limit if server_limit is not None else min(limit, self.settings.context_budget)
        cap = TypeAdapter(Budget).validate_python(default if budget is None else budget)
        if cap > limit:
            raise AxiomError("requested budget exceeds the project or agent limit")
        return cap

    def build_disclosed_context(
        self, filters: Filters, query: str, *, budget: int, approved: dict[UUID, str],
        compact: bool = False,
        options: ContextOptions = ContextOptions(),
    ) -> str:
        """Render only exact approved managed revisions, with no writes to the vault."""
        cap = self.context_cap(filters.project, budget)
        active = Filters.model_validate({**filters.model_dump(), "lifecycle": Lifecycle.ACTIVE})
        with service_lock(self.state):
            if marker_id(self.vault) != self.settings.vault_id:
                raise AxiomError("vault does not match the configured ownership marker")
            hits, _ = self._indexed(active, query, state=self.state, allowed=approved)
            if marker_id(self.vault) != self.settings.vault_id:
                raise AxiomError("vault changed during disclosure")
        return render_context(active.project, hits, cap, compact_query=query if compact else None,
                              query=query, options=options)

    def navigation(self) -> dict[str, str | bool | None]:
        target = self.settings.index_note
        return {
            "landing": f"{NAMESPACE}/Start Here.md",
            "index_note": target,
            "index_exists": bool(target and navigation_path(self.vault, target).is_file()),
        }
