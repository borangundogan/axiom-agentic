"""Local owner view of pending drafts and their journal evidence."""

from .memory_events import QueuedEvent, topic
from .storage import AxiomError


def _journal(manager, memory):
    if memory.source_session is None:
        return None
    try:
        source = manager.inspect(memory.source_session)
    except AxiomError:
        # A manual import can have a session ID with no event journal.
        if manager._path("events", memory.source_session).exists():
            raise
        return None
    return source if source["intake"].project == memory.project else None


def pending(manager, project):
    groups = {}
    for hit, digest in manager.engine.review_queue(project):
        memory = hit.memory
        source = _journal(manager, memory)
        event = source["intake"].event if source and isinstance(source["intake"], QueuedEvent) else None
        decision = source["receipt"].decision if source and source["receipt"] else None
        if memory.supersedes or memory.related_memory_ids:
            target = str(memory.supersedes or min(memory.related_memory_ids))
            key = f"related:{target}"
        elif event and event.stop:
            key = f"turn:{event.stop.session_id}/{event.stop.turn_id}"
        elif event and event.semantic:
            key = f"window:{event.semantic.window_id}"
        else:
            key = f"topic:{topic(memory.title)}"
        groups.setdefault(key, []).append({"id": str(memory.id), "title": memory.title, "revision": memory.revision,
                                           "sha256": digest, "reason": decision.reason if decision else None})
    return {"vault_id": str(manager.engine.settings.vault_id), "project": project, "groups": groups}


def show(manager, project, record_id):
    engine = manager.engine
    hit, digest = engine.review_snapshot(project, record_id)
    memory = hit.memory
    journal = _journal(manager, memory)
    source = journal["intake"] if journal else None
    related = set(memory.related_memory_ids)
    if memory.supersedes:
        related.add(memory.supersedes)
    decision = journal["receipt"].decision if journal and journal["receipt"] else None
    return {"draft": memory, "path": hit.path, "sha256": digest, "intake": source, "triage": decision,
            "matches_intake": memory.content == source.event.content if isinstance(source, QueuedEvent) else None,
            "history": engine.history(project, record_id),
            "related": [engine.get_memory(project, key).memory for key in sorted(related)]}
