"""Verify explicit, scoped assertions found in exact source excerpts."""

from datetime import date
import re
import unicodedata

from pydantic import Field

from .models import Model, Title


ASSERTION = re.compile(
    r"^[ \t]*(?P<key>[^\[\]\n=]+?)\s+\[(?P<scope>[^\]\n]+)\][ \t]*=[ \t]*(?P<value>[^\n]+?)[ \t]*\.?[ \t]*$",
    re.M,
)
VALIDITY = re.compile(r"^(?P<value>.+?)\s+@\s+(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$")


class EvidenceClause(Model):
    key: Title
    scope: Title
    as_of: date | None = None
    value: Title | None = None


class EvidenceRequest(Model):
    clauses: tuple[EvidenceClause, ...] = Field(min_length=1, max_length=12)


def _literal(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def verify_evidence(clauses, excerpts):
    """Return support states for explicit assertions. Missing or ambiguous prose stays insufficient."""
    facts = []
    for excerpt in excerpts:
        for match in ASSERTION.finditer(excerpt):
            key, scope, value = match["key"], match["scope"], match["value"]
            start = end = None
            validity = VALIDITY.match(value)
            if validity:
                try:
                    value, start, end = validity[1], date.fromisoformat(validity[2]), date.fromisoformat(validity[3])
                except ValueError:
                    continue
                if end < start:
                    continue
            elif " @ " in value:
                continue
            facts.append((_literal(key), _literal(scope), _literal(value), start, end))
    states = []
    for clause in clauses:
        values = {value for key, scope, value, start, end in facts
                  if (key, scope) == (_literal(clause.key), _literal(clause.scope))
                  and (start is None if clause.as_of is None else start is not None and start <= clause.as_of <= end)}
        if not values:
            states.append("insufficient")
        elif len(values) > 1 or (clause.value is not None and _literal(clause.value) not in values):
            states.append("conflicting")
        else:
            states.append("supported")
    if "conflicting" in states:
        overall = "conflicting"
    elif all(state == "supported" for state in states):
        overall = "supported"
    elif "supported" in states:
        overall = "partially supported"
    else:
        overall = "insufficient"
    return overall, tuple(states)
