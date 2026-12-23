"""Shared by the evaluation scripts."""
import json
import sys

from app import chunker, config as C, extract, llm

GOLDEN = json.loads((C.BASE_DIR / "tests" / "golden.json").read_text(encoding="utf-8"))
PDF = sys.argv[1] if len(sys.argv) > 1 else str(C.BASE_DIR / "data" / "Sound.pdf")


def build_index(target_words: int = C.CHUNK_WORDS):
    chunks = chunker.chunk_pages(extract.extract_pages(PDF), target_words)
    return chunks, llm.embed_docs([c["text"] for c in chunks])
