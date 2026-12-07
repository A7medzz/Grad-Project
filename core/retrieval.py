"""Bilingual retrieval: BM25 (SQLite FTS5) + multilingual dense vectors, fused with RRF.

Dense model: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 (already cached
locally, 384-d). It maps Arabic and English into one space, which is what makes AR→EN and
EN→AR search work. BGE-M3 remains the planned upgrade (DEC-06); swap via PLATFORM_EMBEDDER."""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .nlp import tokenize
from .store import ROOT

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

MODEL_NAME = os.environ.get("PLATFORM_EMBEDDER", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
VEC_DIR = Path(os.environ.get("PLATFORM_VECTORS", ROOT / "data" / "db" / "vectors"))
RRF_K = 60

_model = None
_model_lock = threading.Lock()


def encoder():
    global _model
    with _model_lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer
            device = os.environ.get("PLATFORM_DEVICE", "cpu")  # "cuda" if a CUDA build of torch is installed
            try:  # use the local copy without contacting the Hub
                _model = SentenceTransformer(MODEL_NAME, device=device, local_files_only=True)
            except Exception:  # first run on a new machine: download once (~470 MB), cached afterwards
                _model = SentenceTransformer(MODEL_NAME, device=device)
            _model.max_seq_length = 128
        return _model


def embed(texts: list[str], batch_size: int = 64, show_progress: bool = False) -> np.ndarray:
    v = encoder().encode(texts, batch_size=batch_size, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=show_progress)
    return v.astype(np.float16)


@dataclass
class DenseIndex:
    """Normalised vectors + row ids for one table ('passages' or 'fact_checks')."""
    kind: str
    rids: np.ndarray
    vecs: np.ndarray  # float32 [n, d] in memory (float16 on disk; NumPy float16 matmul is ~25x slower)

    @classmethod
    def load(cls, conn, kind: str) -> "DenseIndex":
        path = VEC_DIR / f"{kind}.npz"
        if path.exists():
            z = np.load(path)
            rids, vecs = z["rids"].astype(np.int64), z["vecs"].astype(np.float32)
        else:
            rids, vecs = np.zeros(0, np.int64), np.zeros((0, 384), np.float32)
        extra = conn.execute("SELECT rid, vec FROM extra_vectors WHERE kind = ? ORDER BY rid", (kind,)).fetchall()
        if extra:
            rids = np.concatenate([rids, np.array([r["rid"] for r in extra], np.int64)])
            vecs = np.vstack([vecs, np.stack([np.frombuffer(r["vec"], np.float16) for r in extra]).astype(np.float32)])
        return cls(kind, rids, vecs)

    def add(self, conn, rids: list[int], vecs: np.ndarray) -> None:
        conn.executemany("INSERT OR REPLACE INTO extra_vectors(kind, rid, vec) VALUES (?, ?, ?)",
                         [(self.kind, int(r), v.astype(np.float16).tobytes()) for r, v in zip(rids, vecs)])
        self.rids = np.concatenate([self.rids, np.array(rids, np.int64)])
        self.vecs = np.vstack([self.vecs, vecs.astype(np.float32)])

    def remove(self, rids: set[int]) -> None:
        keep = ~np.isin(self.rids, list(rids))
        self.rids, self.vecs = self.rids[keep], self.vecs[keep]

    def search(self, qvec: np.ndarray, k: int, allowed: np.ndarray | None = None) -> list[tuple[int, float]]:
        if len(self.rids) == 0:
            return []
        scores = self.vecs @ qvec.astype(np.float32)
        if allowed is not None:
            scores = np.where(allowed, scores, -2.0)
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [(int(self.rids[i]), float(scores[i])) for i in top if scores[i] > -2.0]


# Function words that match most passages: they add cost to BM25 without changing the ranking.
STOPWORDS = {
    "في", "من", "علي", "الي", "عن", "ان", "او", "ما", "لا", "هذا", "هذه", "ذلك", "التي", "الذي", "مع", "كان", "قد", "هو", "هي", "ثم",
    "the", "a", "an", "of", "to", "in", "on", "and", "or", "is", "are", "was", "were", "for", "with", "by", "at", "from", "that", "this", "it", "as", "be",
}


def fts_query(text: str, max_terms: int = 32) -> str | None:
    """OR-query of quoted, normalised tokens (quotes neutralise FTS5 syntax in user input)."""
    tokens = tokenize(text)
    content = [t for t in tokens if t not in STOPWORDS]
    seen, terms = set(), []
    for t in content or tokens:  # a query made only of stopwords still searches
        if t not in seen and len(t) > 1:
            seen.add(t)
            terms.append('"' + t.replace('"', '') + '"')
        if len(terms) >= max_terms:
            break
    return " OR ".join(terms) if terms else None


def rrf(*ranked_lists: list[int], k: int = RRF_K) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for lst in ranked_lists:
        for rank, rid in enumerate(lst):
            scores[rid] = scores.get(rid, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: -x[1])
