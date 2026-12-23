"""Image metadata, embeddings and selection of at most ONE diagram per answer."""
import json

import numpy as np

from . import config as C, llm

METADATA = C.BASE_DIR / "data" / "images.json"  # ships with the repo, not with DATA_DIR


def load_images() -> list[dict]:
    items = json.loads(METADATA.read_text(encoding="utf-8"))
    for it in items:
        if not (C.STATIC_DIR / "images" / it["filename"]).exists():
            raise FileNotFoundError(f"images.json lists a missing file: {it['filename']}")
        it["url"] = f"/static/images/{it['filename']}"
    return items


def build_image_index(items: list[dict]) -> np.ndarray:
    return llm.embed_docs(
        [f"{i['title']}. {', '.join(i['keywords'])}. {i['description']}" for i in items]
    )


def score_images(query: str, answer: str, items, vectors) -> np.ndarray:
    """0.6 * sim(question) + 0.4 * sim(answer) + 0.03 per keyword found in the text."""
    q, a = llm.embed_queries([query, answer[:500]])
    scores = 0.6 * (vectors @ q) + 0.4 * (vectors @ a)
    text = f"{query} {answer}".lower()
    bonus = [0.03 * sum(k in text for k in it["keywords"]) for it in items]
    return scores + np.array(bonus)


def pick_image(query: str, answer: str, items, vectors, grounded: bool = True):
    """Return the best image, or None. A wrong picture is worse than no picture."""
    if not grounded:
        return None
    scores = score_images(query, answer, items, vectors)
    j = int(np.argmax(scores))
    if scores[j] < C.IMG_MIN_SIM:
        return None
    return {**items[j], "score": round(float(scores[j]), 3)}
