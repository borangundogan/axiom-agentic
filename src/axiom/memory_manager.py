"""Event-driven local worker. Its journal has no hosted disclosure capability."""

from hashlib import sha256
from pathlib import Path
import os
from uuid import UUID, uuid5

from pydantic import AwareDatetime, TypeAdapter

from .engine import MemoryEngine
from .memory_events import Decision, Event, MAX_EVENT_BYTES, MEMORY_TYPES, Policy, QueuedEvent, Tombstone, classify
from .models import MemoryInput, MemoryType, Model, SessionItem, SessionUpdate, Slug, now
from .storage import AxiomError, atomic_write, checked_path, read_limited, service_lock, sync_directory


WORKER = "axiom-policy"
MAX_JOURNAL_BYTES = 100_000
INTAKE = TypeAdapter(QueuedEvent | Tombstone)


class Plan(Model):
    decision: Decision
    bundle: SessionUpdate | None = None


class Receipt(Model):
    event_id: UUID
    project: Slug
    finished_at: AwareDatetime
    decision: Decision
    record_id: UUID | None = None
    revision: int | None = None


class MemoryManager:
    def __init__(self, engine: MemoryEngine, policy_path: Path, *, score_duplicates=None):
        self.engine = engine
        self.state = checked_path(engine.state, "memory-manager")
        self.policy_path = policy_path
        self.scorer = score_duplicates

    def _policy(self):
        stat = self.policy_path.stat(follow_symlinks=False)
        if stat.st_uid != os.getuid() or stat.st_mode & 0o022:
            raise AxiomError("event policy must be writable only by its owner")
        policy = Policy.model_validate_json(read_limited(self.policy_path, MAX_JOURNAL_BYTES))
        if policy.vault_id != self.engine.settings.vault_id:
            raise AxiomError("event policy does not match the selected vault")
        return policy

    def _path(self, area, event_id):
        return checked_path(self.state, area, f"{event_id}.json")

    def _get(self, area, event_id, schema):
        path = self._path(area, event_id)
        if not path.exists():
            return None
        raw = read_limited(path, MAX_JOURNAL_BYTES)
        value = INTAKE.validate_json(raw) if schema is QueuedEvent else schema.model_validate_json(raw)
        if isinstance(value, QueuedEvent) and (value.event.id != event_id
                or sha256(value.event.fingerprint_bytes()).hexdigest() != value.digest):
            raise AxiomError("event ID or intake digest changed")
        if isinstance(value, Tombstone):
            receipt = self._get("receipts", event_id, Receipt)
            if (value.event_id != event_id or receipt is None or receipt.event_id != event_id
                    or receipt.project != value.project or receipt.decision.action != "ignore" or receipt.record_id):
                raise AxiomError("compacted event has no matching ignore receipt")
        return value

    def _put(self, area, event_id, value):
        path = self._path(area, event_id)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        atomic_write(path, value.model_dump_json(indent=2) + "\n", replace=False)

    def _paused(self):
        return checked_path(self.state, "PAUSED").exists()

    def set_paused(self, paused):
        with service_lock(self.state):
            marker = checked_path(self.state, "PAUSED")
            if paused:
                atomic_write(marker, "Local intake and processing paused.\n")
            else:
                self._policy()
                marker.unlink(missing_ok=True)
                sync_directory(self.state)

    def _pending(self):
        events = checked_path(self.state, "events")
        return sorted(
            (path for path in events.glob("*.json")
             if not checked_path(self.state, "receipts", path.name).exists()),
            key=lambda path: (path.stat(follow_symlinks=False).st_mtime_ns, path.name),
        )

    def enqueue(self, event: Event) -> QueuedEvent | Tombstone:
        payload = event.fingerprint_bytes()
        if len(payload) > MAX_EVENT_BYTES:
            raise AxiomError("event exceeds the intake byte limit")
        digest = sha256(payload).hexdigest()
        with service_lock(self.state):
            old = self._get("events", event.id, QueuedEvent)
            if old:
                if old.digest != digest:
                    raise AxiomError("event ID was already used with different content")
                return old
            policy = self._policy()
            profile = policy.permits(event)
            if self._paused() or profile is None:
                raise AxiomError("intake is paused or the event route, source, or scope is disabled")
            if len(self._pending()) >= policy.max_pending:
                raise AxiomError("the local queue is at capacity")
            queued = QueuedEvent(event=event, received_at=now(), project=profile.project, digest=digest)
            self._put("events", event.id, queued)
            return queued

    def inspect(self, event_id):
        with service_lock(self.state):
            queued = self._get("events", event_id, QueuedEvent)
            if queued is None:
                raise AxiomError("event not found in the selected queue")
            return {"intake": queued, "plan": self._get("plans", event_id, Plan),
                    "receipt": self._get("receipts", event_id, Receipt)}

    def status(self):
        with service_lock(self.state):
            self._policy()
            return {"paused": self._paused(), "pending": [path.stem for path in self._pending()],
                    "receipts": sorted(path.stem for path in checked_path(self.state, "receipts").glob("*.json"))}

    def process(self, *, limit=20, event_id=None):
        with service_lock(self.state):
            self._policy()
            if self._paused():
                return []
            pending = [event_id] if event_id else [UUID(path.stem) for path in self._pending()[:limit]]
            return [self._process_one(key) for key in pending]

    def _classify(self, queued, profile):
        records = [hit.memory for hit in self.engine.export_memories(queued.project, lifecycle=None)
                   if hit.memory.source_session != queued.event.id]
        source_times = {}
        for parent in records:
            if parent.source_session and parent.source_session not in source_times:
                event = self._get("events", parent.source_session, QueuedEvent)
                if isinstance(event, QueuedEvent) and event.project == queued.project:
                    source_times[parent.source_session] = event.event.source_at
        decision = classify(queued.event, profile, records, source_times, now(), self.scorer)
        if decision.action == "local-save" and profile.semantic_duplicates and self.scorer is None:
            decision = decision.model_copy(update={"action": "review", "reason": "semantic-check-unavailable"})
        return decision, records

    @staticmethod
    def _plan(queued, profile, decision):
        event = queued.event
        if decision.action == "ignore":
            return Plan(decision=decision)
        item = SessionItem(title=event.title, content=event.content,
                           memory_type=MEMORY_TYPES.get(decision.category, MemoryType.WORKING),
                           domain=profile.domain, source_references=(event.reference,) if event.reference else (),
                           related_memory_ids=decision.related, supersedes=decision.supersedes)
        return Plan(decision=decision, bundle=SessionUpdate(
            schema_version=1, session_id=event.id, project=queued.project,
            originating_agent=event.origin, items=(item,),
        ))

    def _process_one(self, event_id):
        old = self._get("receipts", event_id, Receipt)
        if old is not None:
            return old
        queued = self._get("events", event_id, QueuedEvent)
        if not isinstance(queued, QueuedEvent):
            raise AxiomError("event not found in the selected queue")
        plan = self._get("plans", event_id, Plan)
        profile = self._policy().permits(queued.event)
        hit = None
        if plan and plan.bundle:
            bundle = plan.bundle
            if (bundle.project != queued.project or bundle.session_id != event_id
                    or len(bundle.items) != 1 or bundle.originating_agent != queued.event.origin
                    or bundle.items[0].title != queued.event.title or bundle.items[0].content != queued.event.content):
                raise AxiomError("event plan does not match the authorized intake")
            # Resume the canonical write if it completed before the receipt was committed.
            if checked_path(self.engine.root, "Inbox", queued.project, str(event_id)).is_dir():
                hit = self.engine.get_memory(queued.project, uuid5(event_id, "0"))
        if hit and hit.memory.reviewed_by == WORKER:
            decision = plan.decision
        elif profile is None or profile.project != queued.project:
            decision = Decision(action="review", category=plan.decision.category if plan else "unknown",
                                important=True, reason="policy-revoked")
        else:
            if plan is None:
                decision, records = self._classify(queued, profile)
                plan = self._plan(queued, profile, decision)
                self._put("plans", event_id, plan)
            else:
                records = None
                decision = plan.decision
            if plan.bundle is not None:
                try:
                    hit, = self.engine.import_session(plan.bundle)
                except AxiomError:
                    # The canonical project may have changed since this proposal was planned.
                    decision = decision.model_copy(update={"action": "review", "reason": "canonical-change"})
                if hit and plan.decision.action == "local-save":
                    if records is None:
                        refreshed, records = self._classify(queued, profile)
                        if refreshed.action != "local-save" or refreshed.category != decision.category:
                            decision = refreshed.model_copy(update={"action": "review"})
                    if decision.action == "local-save":
                        hit, decision = self._activate(queued, profile, hit, records, decision)
        receipt = Receipt(event_id=event_id, project=queued.project, finished_at=now(), decision=decision,
                          record_id=hit.memory.id if hit else None, revision=hit.memory.revision if hit else None)
        self._put("receipts", event_id, receipt)
        return receipt

    def _activate(self, queued, profile, hit, records, decision):
        def guarded(active):
            latest = self._policy().permits(queued.event)
            same_snapshot = {row.id: row for row in active if row.source_session != queued.event.id} == {
                row.id: row for row in records
            }
            used = sum(row.reviewed_by == WORKER and row.reviewed_at is not None
                       and row.reviewed_at.date() == now().date() for row in active)
            return latest == profile and same_snapshot and used < profile.daily_auto_limit and not self._paused()

        try:
            snapshot, digest = self.engine.review_snapshot(queued.project, hit.memory.id)
            plan = self._get("plans", queued.event.id, Plan)
            expected = plan.bundle.items[0].model_dump(exclude={"verification"})
            if (snapshot.memory.revision != 1 or snapshot.memory.source_session != queued.event.id
                    or snapshot.memory.model_dump(include=set(MemoryInput.model_fields)) != expected):
                raise AxiomError("event draft changed")
            hit = self.engine.review(queued.project, hit.memory.id, approve=True, reviewer=WORKER,
                                     expected_revision=1, expected_sha256=digest, activation_guard=guarded)
        except AxiomError:
            decision = decision.model_copy(update={"action": "review", "reason": "activation-guard"})
        return hit, decision
