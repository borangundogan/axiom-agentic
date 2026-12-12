"""Bounded extraction from a Codex Stop payload. Selected passages remain unverified."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from uuid import NAMESPACE_URL, UUID, uuid5

from .memory_events import Category, Event, SENSITIVE, StopSource


MAX_FINAL_BYTES = 24_000
MAX_PASSAGE_LENGTH = 2_000
MAX_SELECTIONS = 4
LEAD = re.compile(r"^(?:#{1,6}\s+|[-*]\s+|\d+\.\s+|\*\*)+")
SUPPRESS_SECTION = re.compile(r"^(?:examples?|hypotheticals?|proposals?|suggestions?|plans?|possible approaches)\s*[:.]?$", re.I)
ABORTED = re.compile(r"\b(?:interrupted|cancelled|canceled|aborted)\b", re.I)
ILLUSTRATIVE = re.compile(
    r"\b(?:hypothetical|illustrative|for example|in this example|sample output|pretend|imagine|assuming)\b", re.I)
UNSETTLED = re.compile(
    r"\b(?:still (?:running|pending|open|waiting)|(?:not|never) (?:run|executed|approved|implemented|verified|merged|chosen|decided)|"
    r"(?:has|have|did) not|(?:hasn|haven|didn)['’]t|unverified|awaiting (?:approval|confirmation)|pending approval|"
    r"will be (?:verified|confirmed|implemented|merged)|if (?:approved|we proceed)|unconfirmed|not yet)\b", re.I)
PROPOSED = re.compile(r"^(?:proposal|proposed|plan|recommend(?:ation)?|suggest(?:ion)?|I (?:would|will|can|recommend)|we (?:could|should))\b", re.I)
DECISION = re.compile(r"^(?:decision\s*:|(?:we|the (?:owner|team)) (?:agreed|decided|chose|approved|selected)\b)", re.I)
ACTION = re.compile(r"^(?:(?:I|we)\s+)?(?:implemented|completed|fixed|added|updated|merged|published|shipped|removed|migrated)\b", re.I)
STATE_CHANGE = re.compile(r"\b(?:now (?:uses?|keeps?|records?|rejects?|preserves?|requires?)|(?:was|were) (?:merged|published|deployed|fixed))\b", re.I)
EVIDENCE = re.compile(r"\b(?:\d+ (?:tests? )?pass(?:ed|ing)|(?:test|check|suite)s? (?:passed|confirmed)|commit [0-9a-f]{7,40}|"
                      r"(?:measured|observed) \d+|tests?/[\w./-]+|exit(?:ed with code| code) 0)\b", re.I)
FINDING = re.compile(r"^(?:verified(?: finding)?\b|(?:we|I) (?:verified|measured|observed|confirmed)\b|the (?:test|check|suite|benchmark)\b)", re.I)
HANDOFF = re.compile(r"^(?:handoff\s*:|next (?:step|action)\s*:|resume (?:by|from)\b)", re.I)
REFERENCE = re.compile(r"^(?:reference\s*:|(?:the )?(?:source of truth|runbook|design record|architecture guide)\b)", re.I)
REFERENCE_ANCHOR = re.compile(r"(?:[\w./-]+\.(?:md|py|json|yaml|toml)\b|https?://\S+|\b[A-Z]+-\d+\b)")


@dataclass(frozen=True)
class Passage:
    category: Category
    start: int
    end: int
    text: str


def _blocks(message):
    start = None
    fenced = None
    position = 0
    suppressed = False
    for line in message.splitlines(keepends=True):
        text = line.strip()
        fence = re.match(r"^(`{3,}|~{3,})", text)
        heading = re.match(r"^#{1,6}\s+(.+)", text)
        section_tag = SUPPRESS_SECTION.fullmatch(text.rstrip(":"))
        boundary = not text or fence or fenced or heading or section_tag or text.startswith(">")
        if boundary and start is not None:
            end = start + len(message[start:position].rstrip())
            yield start, end, message[start:end]
            start = None
        if fence:
            marker = fence[1]
            if fenced is None:
                fenced = marker
            elif marker.startswith(fenced) and text == marker:
                fenced = None
        elif not fenced:
            if heading or section_tag:
                name = heading[1] if heading else text
                suppressed = bool(SUPPRESS_SECTION.fullmatch(name.strip().rstrip(":")))
            elif not boundary and not suppressed and start is None:
                start = position + len(line) - len(line.lstrip())
        position += len(line)
    if start is not None:
        end = start + len(message[start:].rstrip())
        yield start, end, message[start:end]


def _category(text: str) -> Category | None:
    first = LEAD.sub("", text).replace("**", "")
    if ILLUSTRATIVE.search(first) or PROPOSED.match(first):
        return None
    if HANDOFF.match(first) and len(first.split()) >= 5:
        return "handoff"
    if UNSETTLED.search(first):
        return None
    if DECISION.match(first):
        return "decision"
    if REFERENCE.match(first) and REFERENCE_ANCHOR.search(first):
        return "reference"
    if EVIDENCE.search(first):
        if ACTION.match(first) or STATE_CHANGE.search(first):
            return "procedure"
        if FINDING.match(first) or re.match(r"^tests?\s*:", first, re.I):
            return "finding"
    return None


def extract(message: str) -> tuple[Passage, ...]:
    """Select whole prose blocks and keep their original code-point offsets."""
    if len(message.encode()) > MAX_FINAL_BYTES or "\r" in message or ABORTED.search(message):
        return ()
    result = []
    for start, end, body in _blocks(message):
        if len(body) > MAX_PASSAGE_LENGTH or SENSITIVE.search(body):
            continue
        category = _category(body)
        if category:
            result.append(Passage(category, start, end, body))
        if len(result) == MAX_SELECTIONS:
            break
    return tuple(result)


def stop_events(envelope, cwd, route, scope, vault_id):
    if (not isinstance(envelope, dict) or envelope.get("hook_event_name") != "Stop"
            or envelope.get("stop_hook_active") is not False):
        return ()
    workspace = cwd.resolve()
    if not isinstance(envelope.get("cwd"), str) or workspace != Path(envelope["cwd"]).resolve():
        return ()
    message = envelope.get("last_assistant_message")
    if not isinstance(message, str):
        return ()
    passages = extract(message)
    if not passages:
        return ()
    session, turn = UUID(envelope["session_id"]), UUID(envelope["turn_id"])
    fingerprint = sha256(message.encode()).hexdigest()
    events = []
    for passage in passages:
        locator = f"codex:{session}/{turn}#{passage.start}-{passage.end}"
        title = " ".join(LEAD.sub("", passage.text).replace("**", "").split())
        prefix = passage.category + ": "
        if title.lower().startswith(prefix):
            title = title[len(prefix):]
        label, separator, _ = title.partition(" — ")
        if separator and 0 < len(label) <= 72:
            title = label
        events.append(Event(id=uuid5(NAMESPACE_URL, f"{vault_id}:{route}:stop:{session}:{turn}:{passage.start}"),
                            route=route, origin="codex-stop", scope=scope, locator=locator,
                            title=(prefix + title)[:160], content=passage.text,
                            stop=StopSource(workspace=workspace, session_id=session, turn_id=turn,
                                            start=passage.start, end=passage.end, message_sha256=fingerprint)))
    return tuple(events)
