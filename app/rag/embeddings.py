"""Pluggable embedding providers: local ONNX MiniLM, optional BGE-M3/E5, optional OpenRouter, and deterministic hash fallback."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)
DEFAULT_ONNX_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "rag" / "onnx"


class EmbeddingProvider(ABC):
    name: str
    version: str
    dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def metadata(self) -> dict[str, Any]:
        return {
            "embedding_model": self.name,
            "embedding_version": self.version,
            "embedding_dim": self.dim,
        }


class MultilingualHashEmbeddingProvider(EmbeddingProvider):
    """Fast, zero-download deterministic char+word n-gram signed hash embeddings (EN/HI/Hinglish safe)."""

    def __init__(self, dim: int = 384) -> None:
        self.name = "multilingual-char-word-hash-v1"
        self.version = "1.0"
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        clean = re.sub(r"\s+", " ", (text or "").lower()).strip()
        if not clean:
            return vec.tolist()
        # Word tokens (higher weight) + char 3-5 grams (morphology & Devanagari robustness)
        words = re.findall(r"[\w\u0900-\u097f]{2,}", clean)
        features: list[tuple[str, float]] = [(f"w:{w}", 2.0) for w in words]
        for w in words:
            padded = f"<{w}>"
            for n in (3, 4):
                for i in range(max(0, len(padded) - n + 1)):
                    features.append((f"c:{padded[i:i+n]}", 0.7))
        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            h = int.from_bytes(digest[:4], "little")
            idx = h % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec.tolist()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


class OnnxMiniLMProvider(EmbeddingProvider):
    """Offline ONNX Runtime provider reusing Aarogyam's bundled data/rag/onnx/model.onnx (384-dim)."""

    def __init__(self, model_dir: Path = DEFAULT_ONNX_DIR, max_length: int = 256) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model_path = model_dir / "model.onnx"
        tok_path = model_dir / "tokenizer.json"
        if not (model_path.is_file() and tok_path.is_file()):
            raise FileNotFoundError(f"ONNX model or tokenizer missing in {model_dir}")

        self.name = "all-MiniLM-L6-v2-onnx"
        self.version = "1.0"
        self.dim = 384
        self.max_length = max_length
        raw_tok = Tokenizer.from_file(str(tok_path))
        if hasattr(raw_tok, "enable_truncation"):
            raw_tok.enable_truncation(max_length=max_length)
            raw_tok.enable_padding(length=None)
            self.tokenizer = raw_tok
            self._manual_pad = False
        else:
            # tokenizers >= 1.0 API uses CompiledTokenizer
            self.tokenizer = raw_tok.compile()
            self._manual_pad = True
        self.session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_names = {i.name for i in self.session.get_inputs()}

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        encs = self.tokenizer.encode_batch([t or " " for t in texts])
        if self._manual_pad:
            seqs = [list(e.ids)[: self.max_length] for e in encs]
            masks = [list(e.attention_mask)[: self.max_length] for e in encs]
            max_len = max(len(s) for s in seqs)
            input_ids = np.array([s + [0] * (max_len - len(s)) for s in seqs], dtype=np.int64)
            attention_mask = np.array([m + [0] * (max_len - len(m)) for m in masks], dtype=np.int64)
        else:
            input_ids = np.array([e.ids for e in encs], dtype=np.int64)
            attention_mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feeds: dict[str, np.ndarray] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in self.input_names:
            feeds["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)
        outputs = self.session.run(None, feeds)[0]  # (batch, seq, dim)
        mask = np.expand_dims(attention_mask, -1).astype(np.float32)
        pooled = (outputs * mask).sum(axis=1) / np.clip(mask.sum(axis=1), a_min=1e-9, a_max=None)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        norms = np.clip(norms, a_min=1e-9, a_max=None)
        normalized = pooled / norms
        return normalized.astype(np.float32).tolist()


class SentenceTransformerProvider(EmbeddingProvider):
    """Optional provider for BAAI/bge-m3 or intfloat/multilingual-e5-base when sentence-transformers is installed."""

    def __init__(self, model_name: str = "intfloat/multilingual-e5-base") -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]

        self.name = model_name
        self.version = "st"
        self.model = SentenceTransformer(model_name)
        self.dim = int(self.model.get_sentence_embedding_dimension())

    def embed(self, texts: list[str]) -> list[list[float]]:
        arr = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return arr.tolist()


def create_embedding_provider(preferred: str | None = None) -> EmbeddingProvider:
    """Select the best available embedding provider cleanly without crashing offline."""
    choice = (preferred or os.getenv("EMBEDDING_PROVIDER") or "auto").strip().lower()

    if choice in ("onnx", "onnx_minilm", "auto"):
        try:
            prov = OnnxMiniLMProvider()
            logger.info("Using local ONNX embedding provider: %s (%d-dim)", prov.name, prov.dim)
            return prov
        except Exception as exc:
            if choice in ("onnx", "onnx_minilm"):
                logger.warning("ONNX embedding provider unavailable (%s), falling back to hash.", exc)

    if choice in ("bge-m3", "multilingual-e5", "sentence_transformers"):
        model_name = {
            "bge-m3": "BAAI/bge-m3",
            "multilingual-e5": "intfloat/multilingual-e5-base",
        }.get(choice, os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base"))
        try:
            return SentenceTransformerProvider(model_name=model_name)
        except Exception as exc:
            logger.warning("sentence_transformers unavailable (%s), falling back.", exc)

    return MultilingualHashEmbeddingProvider(dim=384)


def cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0
