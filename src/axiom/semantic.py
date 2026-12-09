"""Optional offline E5 ranking over a preauthorized snapshot of managed memory."""

from collections import defaultdict
from contextlib import closing
from hashlib import file_digest, sha256
import os
from pathlib import Path
import sqlite3
from typing import TypeVar

from .models import Filters, Memory, TRUSTED
from .relevance import AnswerabilityGate, RelevanceSignals, anchors, measure_relevance
from .retrieval import query_index, query_terms
from .storage import AxiomError, checked_path

CHUNK_MODES = ("plain-chunk", "contextual-chunk", "chunk-hybrid")
MODES = ("bm25", "dense", "hybrid", *CHUNK_MODES)
E5_TOKENS = 256
RRF_K = 60
DEFAULT_SIMILARITY = 0.78


def add_retrieval_options(parser) -> None:
    parser.add_argument("--retrieval-mode", choices=MODES, default="bm25")
    parser.add_argument("--embedding-model", type=Path, help="directory containing local E5 ONNX assets")
    parser.add_argument("--min-similarity", type=float, default=DEFAULT_SIMILARITY,
                        help="minimum cosine similarity for dense candidates")
    parser.add_argument("--answerability-gate", action="store_true",
                        help="abstain when dense or hybrid candidates have weak evidence")
    parser.add_argument("--candidate-pool", type=int, default=40, help="candidate depth for chunk retrieval (1–200)")


class E5Encoder:
    def __init__(self, directory: Path):
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as err:
            raise AxiomError("install AXIOM with the semantic extra for local E5 retrieval") from err
        model = directory / "model.onnx"
        tokenizer = directory / "tokenizer.json"
        fingerprint = sha256(f"e5-mean-v1:{E5_TOKENS}".encode())
        try:
            for path in (model, tokenizer):
                with path.open("rb") as asset:
                    fingerprint.update(file_digest(asset, "sha256").digest())
        except OSError as err:
            raise AxiomError("could not read local model.onnx and tokenizer.json") from err
        ort.disable_telemetry_events()
        self.fingerprint = fingerprint.hexdigest()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        try:
            self.session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
            self.tokenizer = Tokenizer.from_file(str(tokenizer))
            self.tokenizer.enable_truncation(max_length=E5_TOKENS)
            self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        except Exception as err:
            raise AxiomError("the local ONNX model and tokenizer could not be loaded") from err
        self.np = np
        self.inputs = {item.name for item in self.session.get_inputs()}

    def offset_tokenizer(self):
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_str(self.tokenizer.to_str())
        tokenizer.no_truncation()
        tokenizer.no_padding()
        return tokenizer

    def encode(self, texts: list[str], *, prefix: str):
        np = self.np
        encoded = self.tokenizer.encode_batch([f"{prefix}: {text}" for text in texts])
        mask = np.array([item.attention_mask for item in encoded], dtype=np.int64)
        feeds = {"input_ids": np.array([item.ids for item in encoded], dtype=np.int64), "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            feeds["token_type_ids"] = np.zeros_like(mask)
        try:
            hidden = self.session.run(["last_hidden_state"], feeds)[0].astype(np.float32)
        except Exception as err:
            raise AxiomError("the local E5 embedding call failed") from err
        pooled = (hidden * mask[:, :, None]).sum(axis=1, dtype=np.float32) / mask.sum(axis=1, keepdims=True)
        normalized = (pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)).astype("<f4")
        if not np.isfinite(normalized).all():
            raise AxiomError("the local model returned non-finite embeddings")
        return normalized

    def score_passages(self, query: str, passages: list[str]) -> list[float]:
        q = self.encode([query], prefix="query")[0]
        scores = []
        for start in range(0, len(passages), 16):
            vectors = self.encode(passages[start:start + 16], prefix="passage")
            scores.extend(float(value) for value in vectors @ q)
        return scores


RankKey = TypeVar("RankKey", str, int)


def reciprocal_rank_fusion(*rankings: list[RankKey]) -> list[RankKey]:
    scores: dict[RankKey, float] = defaultdict(float)
    for ranking in rankings:
        for rank, record in enumerate(dict.fromkeys(ranking), 1):
            scores[record] += 1 / (RRF_K + rank)
    return sorted(scores, key=lambda record: (-scores[record], record))


class SemanticRanker:
    def __init__(self, mode: str, encoder: E5Encoder, similarity: float = DEFAULT_SIMILARITY, *,
                 gate: AnswerabilityGate | None = None):
        if mode not in {"dense", "hybrid"} or not -1 <= similarity <= 1:
            raise AxiomError("invalid semantic retrieval mode or cosine threshold")
        self.mode = mode
        self.encoder = encoder
        self.similarity = similarity
        self.gate = gate

    def _vectors(self, state: Path, project: str, records: dict[str, Memory], digest: str):
        path = checked_path(state, f"{project}.dense.sqlite3")
        for suffix in ("-journal", "-shm", "-wal"):
            checked_path(state, path.name + suffix)
        if not path.exists():
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        keys = sorted(records)
        snapshot = sha256((digest + self.encoder.fingerprint + ":".join(keys)).encode()).hexdigest()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA secure_delete = ON")
            db.execute("CREATE TABLE IF NOT EXISTS snapshot (digest TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, value BLOB NOT NULL)")
            if db.execute("SELECT digest FROM snapshot").fetchone() != (snapshot,):
                db.execute("DELETE FROM vectors")
                for start in range(0, len(keys), 16):
                    batch = keys[start:start + 16]
                    vectors = self.encoder.encode([f"{records[k].title}\n{records[k].content}" for k in batch],
                                                  prefix="passage")
                    db.executemany("INSERT INTO vectors VALUES (?, ?)",
                                   [(key, vector.tobytes()) for key, vector in zip(batch, vectors, strict=True)])
                db.execute("DELETE FROM snapshot")
                db.execute("INSERT INTO snapshot VALUES (?)", (snapshot,))
            return {key: blob for key, blob in db.execute("SELECT id, value FROM vectors") if key in records}

    def rank(self, state: Path, records: dict[str, Memory], filters: Filters, query: str, digest: str) -> list[str]:
        ranked, signals = self.rank_with_signals(state, records, filters, query, digest, measure=self.gate is not None)
        return [] if self.gate is not None and signals is not None and not self.gate.accepts(signals) else ranked

    def rank_with_signals(
        self, state: Path, records: dict[str, Memory], filters: Filters, query: str, digest: str, *, measure: bool = True,
    ) -> tuple[list[str], RelevanceSignals | None]:
        if not query.strip():
            return query_index(state, records, filters, query, digest), None
        terms = query_terms(query)
        eligible = {key: row for key, row in records.items() if (
            (filters.lifecycle is None or row.lifecycle == filters.lifecycle)
            and (filters.domain is None or row.domain == filters.domain)
            and (filters.memory_type is None or row.memory_type == filters.memory_type)
        )}
        # Refresh the snapshot even when the last eligible record was revoked.
        vectors = self._vectors(state, filters.project, eligible, digest)
        if not terms or not eligible:
            return [], None
        np = self.encoder.np
        q = self.encoder.encode([query], prefix="query")[0]
        cosine = {key: float(np.dot(q, np.frombuffer(blob, dtype="<f4"))) for key, blob in vectors.items()}

        def trust(key):
            row = eligible[key]
            return (0 if row.lifecycle == "active" else 1 if row.lifecycle == "draft" else 2,
                    row.verification not in TRUSTED)

        dense = sorted((key for key, score in cosine.items() if score >= self.similarity),
                       key=lambda key: (*trust(key), -cosine[key], key))[:filters.limit]
        ranked = dense
        if self.mode == "hybrid":
            lexical = query_index(state, records, filters, query, digest)
            ranked = sorted(reciprocal_rank_fusion(lexical, dense), key=trust)[:filters.limit]
        signals = None if not measure else measure_relevance(
            anchors(query), [f"{records[key].title}\n{records[key].content[:4000]}" for key in ranked], cosine, ranked,
        )
        return ranked, signals


def configured_ranker(mode: str, directory: Path | None, similarity: float, *,
                      answerability: bool = False, pool: int = 40) -> SemanticRanker | None:
    if mode == "bm25":
        if answerability:
            raise AxiomError("the answerability gate requires dense or hybrid retrieval")
        return None
    if directory is None:
        raise AxiomError("select a local model directory with --embedding-model")
    if mode in CHUNK_MODES:
        from .chunks import ChunkRanker

        if answerability or not 1 <= pool <= 200:
            raise AxiomError("chunk retrieval requires a pool of 1–200 and no similarity gate")
        return ChunkRanker(mode, E5Encoder(directory.expanduser()), similarity, pool=pool)
    return SemanticRanker(mode, E5Encoder(directory.expanduser()), similarity,
                          gate=AnswerabilityGate() if answerability else None)
