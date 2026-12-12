"""Synthetic-only semantic nominations validated against operator-selected turns."""

from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid5

from pydantic import AwareDatetime, Field, model_validator

from .memory_events import Event, SemanticSource, SemanticSpan, Verdict
from .models import Digest, Model, Slug
from .storage import AxiomError


MAX_SOURCE_BYTES = 6_144
CATEGORIES = {"decision": "decision", "approved_decision": "decision", "refusal": "decision", "revocation": "decision",
              "preference": "personal", "suggestion": "handoff", "completed_work": "procedure", "claimed_work": "procedure",
              "verified_work": "procedure", "finding": "finding", "reference": "reference", "handoff": "handoff"}
USER_AUTHORITY = {"decision", "approved_decision", "preference", "refusal", "revocation", "example_authorization"}
WORK_REPORTS = {"completed_work", "claimed_work", "verified_work", "finding"}


class Message(Model):
    id: Slug
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=6_144)
    source_at: AwareDatetime | None = None


class WorkProof(Model):
    """Independent, operator-pinned synthetic observation for the final report."""

    id: Slug
    text: str = Field(min_length=1, max_length=2_000)
    sha256: Digest
    source_at: AwareDatetime | None = None
    assistant_id: Slug

    @model_validator(mode="after")
    def matches_digest(self):
        if sha256(self.text.encode()).hexdigest() != self.sha256:
            raise ValueError("work proof digest mismatch")
        return self


class SourceWindow(Model):
    project: Slug
    id: UUID
    scope: Literal["synthetic"]
    messages: tuple[Message, ...] = Field(min_length=2, max_length=4)
    work_proof: WorkProof | None = None

    @model_validator(mode="after")
    def bounded_turn(self):
        inputs = [msg.text for msg in self.messages]
        if self.work_proof:
            if self.work_proof.assistant_id != self.messages[-1].id or self.work_proof.id in {msg.id for msg in self.messages}:
                raise ValueError("work proof must bind to the final assistant message with a distinct ID")
            inputs.append(self.work_proof.text)
        if sum(len(text.encode()) for text in inputs) > MAX_SOURCE_BYTES:
            raise ValueError("source byte budget exceeded")
        if len({msg.id for msg in self.messages}) != len(self.messages):
            raise ValueError("duplicate message ID")
        if tuple(msg.role for msg in self.messages[-2:]) != ("user", "assistant"):
            raise ValueError("require a final user-assistant pair")
        if any(a.role == b.role for a, b in zip(self.messages, self.messages[1:])):
            raise ValueError("require ordered, alternating roles")
        if any(any(ord(char) < 32 and char not in "\n\t" for char in text) for text in inputs):
            raise ValueError("unsafe control character in source")
        return self


class Quote(Model):
    message_id: Slug
    quote: str = Field(min_length=1, max_length=2_000)


class Nomination(Model):
    verdict: Verdict
    evidence: tuple[Quote, ...] = Field(min_length=1, max_length=4)


class Ballot(Model):
    candidates: tuple[Nomination, ...] = Field(max_length=3)


def ground(window: SourceWindow, nomination: Nomination, arm: Literal["local", "hybrid", "host"],
           *, enforce_role: bool = True) -> SemanticSource:
    """Resolve literal quotes and structural authority. Meaning still needs review."""
    by_id = {message.id: (message.role, message.text, message.source_at) for message in window.messages}
    proof = window.work_proof
    if proof:
        by_id[proof.id] = ("artifact", proof.text, proof.source_at)
    resolved = []
    for ref in nomination.evidence:
        role, text, source_at = by_id.get(ref.message_id, (None, "", None))
        start = text.find(ref.quote) if ref.quote.strip() else -1
        if start < 0 or text.find(ref.quote, start + 1) >= 0:
            raise AxiomError("evidence quote is absent or ambiguous in its source message")
        resolved.append(SemanticSpan(message_id=ref.message_id, role=role, quote=ref.quote, start=start,
                                     end=start + len(ref.quote), message_sha256=sha256(text.encode()).hexdigest(),
                                     source_at=source_at))
    spans = tuple(sorted(set(resolved), key=lambda span: (tuple(by_id).index(span.message_id), span.start, span.end)))
    ids = {span.message_id for span in spans}
    needed = window.messages[-2].id if nomination.verdict in USER_AUTHORITY else (
        window.messages[-1].id if nomination.verdict in WORK_REPORTS else None)
    if enforce_role and needed and needed not in ids:
        raise AxiomError("candidate lacks evidence from the required role and turn")
    if nomination.verdict == "verified_work" and (proof is None or proof.id not in ids):
        raise AxiomError("verified work requires an exact owner-pinned independent artifact")
    canonical_window = window.model_dump_json(exclude={"work_proof"} if proof is None else None)
    return SemanticSource(project=window.project, window_id=window.id,
                          window_sha256=sha256(canonical_window.encode()).hexdigest(),
                          arm=arm, verdict=nomination.verdict, evidence=spans)


def stage(manager, route: str, window: SourceWindow, ballot: Ballot, arm: Literal["local", "hybrid", "host"]):
    """Validate the operator grant before routing synthetic proposals to existing draft review."""
    profile = manager._policy().routes.get(route)
    if (profile is None or profile.project != window.project or not profile.enabled
            or profile.scope != "synthetic" or "semantic-experiment" not in profile.origins):
        raise AxiomError("semantic experiment is outside the operator's synthetic scope")
    grounded = [ground(window, candidate, arm) for candidate in ballot.candidates]
    receipts = []
    for source in grounded:
        if source.verdict in {"hypothetical", "example_authorization"}:
            continue
        category = CATEGORIES[source.verdict]
        body = "\n\n".join(f"{span.role}\n{span.quote}" for span in source.evidence)
        fingerprint = sha256(source.model_dump_json().encode()).hexdigest()
        heading = " ".join(source.evidence[0].quote.split())
        event = Event(id=uuid5(window.id, fingerprint), route=route, scope="synthetic", origin="semantic-experiment",
                      locator=f"semantic:{window.id}:{fingerprint}", title=f"{category.capitalize()}: {heading}"[:160],
                      content=body, semantic=source)
        manager.enqueue(event)
        receipts.extend(manager.process(event_id=event.id))
    return receipts
