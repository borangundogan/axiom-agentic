"""Low-cost, opt-in evidence checks over already authorized candidates."""

from dataclasses import dataclass
import re
import unicodedata

from .retrieval import query_terms


STOP_WORDS = frozenset("""
a an and are as at be by can could did do does for from give how i in is it its me of on or please
report should tell than that the their this to use was were what when where which who why will with would
also any both find list using evidence code current
das der die ein eine für ist mit und von was welche welcher wie zu
como con cuál de del el en es la los para por qué se un una y
bir bu için ile hangi mi nasıl ve veya
""".split())


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold()))


def anchors(query: str) -> set[str]:
    return {term.casefold() for term in query_terms(query)} - STOP_WORDS


@dataclass(frozen=True)
class RelevanceSignals:
    similarity: float
    margin: float
    lexical: float


def measure_relevance(terms: set[str], candidate_texts: list[str], scores: dict[str, float],
                      candidate_ids: list[str]) -> RelevanceSignals:
    ordered = sorted(scores.values(), reverse=True)
    best_candidate = max((scores.get(key, -1.0) for key in candidate_ids), default=-1.0)
    margin = ordered[0] - ordered[1] if len(ordered) >= 2 else 0.0
    overlap = max((len(terms & words(text)) for text in candidate_texts), default=0)
    return RelevanceSignals(best_candidate, margin, overlap / len(terms) if terms else 0.0)


@dataclass(frozen=True)
class AnswerabilityGate:
    strong: float = 0.85
    weak: float = 0.82
    margin: float = 0.025
    lexical: float = 0.5

    def accepts(self, signals: RelevanceSignals) -> bool:
        return signals.similarity >= self.strong or (
            signals.similarity >= self.weak
            and (signals.margin >= self.margin or signals.lexical >= self.lexical)
        )
