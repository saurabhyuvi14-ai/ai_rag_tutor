"""Thin wrappers over Ollama. FAKE_MODELS=1 gives a deterministic offline stand-in for tests."""
import hashlib
import re

import httpx
import numpy as np

from . import config as C

BATCH = 16  # texts per embedding request


class ModelError(RuntimeError):
    """Ollama is down, timed out, or the model is not pulled."""


def _post(path: str, body: dict, timeout: int) -> dict:
    try:
        r = httpx.post(f"{C.OLLAMA_URL}{path}", json=body, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        raise ModelError(f"Ollama request failed: {e}") from e


def _fake_embed(text: str, dim: int = 256) -> np.ndarray:
    v = np.zeros(dim, dtype="float32")
    for w in re.findall(r"[a-z]{3,}", text.lower()):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
    return v


def embed(texts: list[str]) -> np.ndarray:
    """Return an L2-normalised (n, d) matrix. Normalised => dot product == cosine."""
    if C.FAKE_MODELS:
        m = np.stack([_fake_embed(t) for t in texts])
    else:
        rows = []
        for i in range(0, len(texts), BATCH):
            body = {"model": C.EMBED_MODEL, "input": texts[i : i + BATCH]}
            rows += _post("/api/embed", body, timeout=120)["embeddings"]
        m = np.array(rows, dtype="float32")
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return m / norms


# nomic-embed-text is trained with these task prefixes; use them consistently.
def embed_docs(texts: list[str]) -> np.ndarray:
    return embed(["search_document: " + t for t in texts])


def embed_queries(texts: list[str]) -> np.ndarray:
    return embed(["search_query: " + t for t in texts])


def chat(system: str, user: str) -> str:
    if C.FAKE_MODELS:
        return "[fake-llm] " + user[-200:]
    body = {
        "model": C.CHAT_MODEL,
        "stream": False,
        "options": {"temperature": 0.2, "seed": 42, "num_ctx": 4096},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    return _post("/api/chat", body, timeout=180)["message"]["content"].strip()
