"""Opt-in local sentence embeddings and atomic, versioned product indexes."""
import logging
import os
import tempfile
import threading
from pathlib import Path

from .schema import digest

logger = logging.getLogger(__name__)


class DenseIndex:
    def __init__(self, model_path: Path, cache_path: Path, family: str, revision: str, backend: str = "numpy"):
        if family not in {"e5", "bge", "minilm"} or backend not in {"numpy", "faiss"}:
            raise ValueError("Unsupported embedding family or vector backend")
        if not model_path.is_dir() or not (model_path / "model.safetensors").is_file():
            raise ValueError("A trusted local model directory with safetensors is required")
        self.path = model_path
        self.cache_path = cache_path
        self.family = family
        self.revision = revision
        self.backend = backend
        self.model = None
        self.lock = threading.Lock()

    @classmethod
    def from_environment(cls):
        path = os.getenv("REVIEW_EMBEDDING_PATH")
        if not path:
            return None
        revision = os.getenv("REVIEW_EMBEDDING_REVISION")
        if not revision:
            raise ValueError("Set REVIEW_EMBEDDING_REVISION for persistent embedding indexes")
        return cls(Path(path), Path(os.getenv("REVIEW_VECTOR_DIR", "data/embeddings")),
                   os.getenv("REVIEW_EMBEDDING_FAMILY", "e5"), revision,
                   os.getenv("REVIEW_VECTOR_BACKEND", "numpy"))

    @property
    def label(self) -> str:
        return f"BM25 + {self.family}:{self.revision} ({self.backend}) + RRF with diversity"

    def _encode(self, texts, query=False):
        if self.model is None:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(str(self.path), local_files_only=True, trust_remote_code=False,
                                             model_kwargs={"use_safetensors": True}, device="cpu")
        if self.family == "e5":
            prefix = "query: " if query else "passage: "
            texts = [prefix + text for text in texts]
        return self.model.encode(texts, convert_to_numpy=True, normalize_embeddings=True,
                                 batch_size=32, show_progress_bar=False)

    def search(self, key: str, reviews: list[dict], query: str, limit: int) -> list[tuple[int, float]]:
        import numpy as np
        if not reviews:
            return []
        fingerprints = [(row["review_id"], row["text"]) for row in reviews]
        version = digest("vector-v1", str(self.path), self.family, self.revision, fingerprints)
        cache_file = self.cache_path / (digest(key, str(self.path), self.family, self.revision) + ".npz")
        with self.lock:
            vectors = None
            try:
                with np.load(cache_file, allow_pickle=False) as payload:
                    if str(payload["version"]) == version:
                        stored = payload["vectors"]
                        if stored.ndim == 2 and stored.shape[0] == len(reviews) and stored.dtype == np.float32:
                            vectors = stored
            except (OSError, ValueError, KeyError):
                pass
            if vectors is None:
                vectors = self._encode([row["text"] for row in reviews])
                self.cache_path.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=self.cache_path, delete=False) as temporary:
                    try:
                        np.savez(temporary, version=version, vectors=vectors)
                    except Exception:
                        temporary.close()
                        Path(temporary.name).unlink(missing_ok=True)
                        raise
                try:
                    os.replace(temporary.name, cache_file)
                finally:
                    Path(temporary.name).unlink(missing_ok=True)
            vector = self._encode([query], query=True)
        if self.backend == "faiss":
            import faiss
            index = faiss.IndexFlatIP(vectors.shape[1])
            index.add(vectors)
            scores, identifiers = index.search(vector, min(limit, len(reviews)))
            return [(int(i), float(score)) for i, score in zip(identifiers[0], scores[0])]
        scores = vectors @ vector[0]
        best = np.argsort(-scores, kind="stable")[:limit]
        return [(int(i), float(scores[i])) for i in best]
