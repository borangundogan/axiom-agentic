"""Select exact source spans, using small local semantic batches when enabled."""

from collections.abc import Callable
from dataclasses import dataclass
import re

from .relevance import anchors, words

SpanScorer = Callable[[str, list[str]], list[float]]
BOUNDARY = re.compile(r"\n[ \t]*\n+|(?<=[.!?。！？])\s+(?=[^\s])")
TOPIC_BREAK = re.compile(r"\band\b|\bversus\b|\bund\b|\by\b|\bve\b|;", re.I)


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    terms: frozenset[str]
    score: float


@dataclass
class PassagePlan:
    sources: list[tuple[str, str]]
    candidates: list[list[Passage]]
    topics: list[set[str]]

    def select(self, assemble, fits, *, adaptive: bool = False) -> str:
        chosen: list[list[Passage]] = [[] for _ in self.sources]
        seen_text: set[str] = set()
        covered: set[str] = set()
        best = max((part.score for parts in self.candidates for part in parts), default=0.0)
        multi_topic = len(self.topics) > 1

        def commit(source, part):
            body = self.sources[source][1]
            text = body[part.start:part.end]
            if text in seen_text or any(s.start <= part.start and part.end <= s.end for s in chosen[source]):
                return False
            chosen[source].append(part)
            if not fits(assemble(self.sources, chosen)):
                chosen[source].pop()
                return False
            covered.update(part.terms)
            seen_text.add(text)
            return True

        for source, parts in enumerate(self.candidates):
            ordered = sorted(parts, key=lambda part: (
                -sum(bool((topic - covered) & part.terms) for topic in self.topics),
                -part.score, part.start,
            ))
            for part in ordered:
                # With adaptive allocation, a lower-scoring source earns space by contributing new terms.
                if adaptive and seen_text and part.score < best - 0.045 and not (part.terms - covered):
                    continue
                if commit(source, part):
                    break

        remaining = sorted(((source, part) for source, parts in enumerate(self.candidates) for part in parts),
                           key=lambda pair: (-pair[1].score, pair[0], pair[1].start))
        for source, part in remaining:
            if adaptive and not (part.terms - covered):
                if not multi_topic or part.score < best - 0.025 or chosen[source]:
                    continue
            commit(source, part)
        return assemble(self.sources, chosen)


def _sentence_offsets(body: str) -> list[tuple[int, int]]:
    boundaries = [(0, 0), *(match.span() for match in BOUNDARY.finditer(body)), (len(body), len(body))]
    return [(left[1], right[0]) for left, right in zip(boundaries, boundaries[1:]) if left[1] < right[0]]


def prepare_passages(sources: list[tuple[str, str]], query: str, mode: str, score: SpanScorer) -> PassagePlan:
    terms = anchors(query)
    queries = [group for part in TOPIC_BREAK.split(query) if (group := anchors(part))]
    topics = queries or [terms]
    passages = []
    for _, body in sources:
        spans = _sentence_offsets(body)
        tokens = [words(body[start:end]) & terms for start, end in spans]
        # Favor literal anchors but sample the beginning, middle and end for translated and paraphrased queries.
        eligible = sorted(range(len(spans)), key=lambda idx: (-len(tokens[idx]), idx))[:5]
        eligible.extend((0, len(spans) // 2, len(spans) - 1) if spans else ())
        selected = {}
        for idx in dict.fromkeys(eligible):
            first = max(0, idx - 1) if mode == "passage" else idx
            last = min(len(spans) - 1, idx + 1) if mode == "passage" else idx
            start, end = spans[first][0], spans[last][1]
            selected[start, end] = frozenset(term for group in tokens[first:last + 1] for term in group)
        passages.append([(start, end, overlap, body[start:end]) for (start, end), overlap in selected.items()])
    texts = [text for group in passages for _, _, _, text in group]
    similarity = iter(score(query, texts) if texts else ())
    # A small lexical contribution helps keep exact names and numbers visible when cosine scores cluster.
    candidates = [[Passage(start, end, overlap, next(similarity) + 0.05 * len(overlap) / max(1, len(terms)))
                   for start, end, overlap, _ in group] for group in passages]
    return PassagePlan(sources, candidates, topics)
