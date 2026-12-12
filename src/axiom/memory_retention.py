"""Owner-run inventory and atomic compaction of unreferenced ignored intake."""

from datetime import timedelta
from uuid import UUID

from pydantic import Field

from .memory_events import QueuedEvent, Tombstone
from .memory_manager import Plan, Receipt
from .models import Digest, Model, Slug, now
from .storage import AxiomError, atomic_write, checked_path, service_lock


class RetentionItem(Model):
    event_id: UUID
    digest: Digest


class RetentionInventory(Model):
    vault_id: UUID
    project: Slug
    eligible: tuple[RetentionItem, ...] = Field(max_length=1000)


def _eligible(manager, queued, event_id, project, policy, referenced, current):
    if not isinstance(queued, QueuedEvent) or queued.project != project or event_id in referenced:
        return False
    profile = policy.routes.get(queued.event.route)
    if (not profile or profile.project != project or profile.scope != queued.event.scope
            or profile.ignored_retention_days is None):
        return False
    receipt = manager._get("receipts", event_id, Receipt)
    plan = manager._get("plans", event_id, Plan)
    return bool(receipt and receipt.event_id == event_id and receipt.project == project
                and receipt.record_id is None and receipt.revision is None
                and receipt.decision.action == "ignore" and plan and plan.bundle is None and plan.decision == receipt.decision
                and receipt.finished_at <= current - timedelta(days=profile.ignored_retention_days))


def retain(manager, project, inventory=None):
    """Use a dry-run inventory by default. Apply only explicitly listed event/digest pairs."""
    vault_id = manager.engine.settings.vault_id
    if inventory and (inventory.vault_id != vault_id or inventory.project != project
                      or len({item.event_id for item in inventory.eligible}) != len(inventory.eligible)):
        raise AxiomError("retention inventory does not match the selected vault and project or repeats an event")
    with service_lock(manager.state), manager.engine._lock():
        policy = manager._policy()
        records, invalid = manager.engine._scan(project)
        if invalid:
            raise AxiomError("retention requires a valid canonical project scan")
        referenced = {row.memory.source_session for row in records.values()}
        current = now()
        candidates = []
        targets = inventory.eligible if inventory else None
        events = checked_path(manager.state, "events")
        keys = [item.event_id for item in targets] if targets is not None else sorted(
            UUID(path.stem) for path in events.glob("*.json"))
        for index, key in enumerate(keys):
            queued = manager._get("events", key, QueuedEvent)
            if targets is not None:
                if queued is None or queued.project != project or queued.digest != targets[index].digest:
                    raise AxiomError("retention inventory no longer matches an event")
                if isinstance(queued, Tombstone):
                    continue
            if _eligible(manager, queued, key, project, policy, referenced, current):
                candidates.append(RetentionItem(event_id=key, digest=queued.digest))
                if targets is None and len(candidates) == 1000:
                    break
            elif targets is not None:
                raise AxiomError("retention candidate has changed eligibility")
        if targets is None:
            return RetentionInventory(vault_id=vault_id, project=project, eligible=tuple(candidates))
        for item in candidates:
            # Replacing the envelope in place keeps replay protection across either crash outcome.
            tombstone = Tombstone(event_id=item.event_id, project=project, digest=item.digest, compacted_at=current)
            atomic_write(manager._path("events", item.event_id), tombstone.model_dump_json(indent=2) + "\n")
        return {"compacted": [str(item.event_id) for item in candidates], "already_compacted": len(targets) - len(candidates)}
