"""Per-topic persistence: data/<topicId>/{chunks.json, vectors.npy}"""
import json
import shutil
from pathlib import Path

import numpy as np

from . import config as C

_cache = {}


def topic_dir(topic_id: str) -> Path:
    if not (topic_id.isascii() and topic_id.isalnum()):  # blocks ../../etc
        raise ValueError("bad topicId")
    return C.DATA_DIR / topic_id


def save(topic_id: str, chunks: list[dict], vectors: np.ndarray) -> None:
    d = topic_dir(topic_id)
    d.mkdir(parents=True, exist_ok=True)
    np.save(d / "vectors.npy", vectors)
    (d / "chunks.json").write_text(json.dumps(chunks), encoding="utf-8")


def load(topic_id: str):
    """Return (chunks, vectors), or None if the topic does not exist."""
    if topic_id not in _cache:
        d = topic_dir(topic_id)
        if not (d / "chunks.json").exists():
            return None
        chunks = json.loads((d / "chunks.json").read_text(encoding="utf-8"))
        _cache[topic_id] = (chunks, np.load(d / "vectors.npy"))
    return _cache[topic_id]


def delete(topic_id: str) -> None:
    shutil.rmtree(topic_dir(topic_id))
    _cache.pop(topic_id, None)
