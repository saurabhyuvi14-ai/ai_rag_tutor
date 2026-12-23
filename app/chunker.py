"""Sentence-aware chunking with overlap. Keeps page + section metadata for citations."""
import re

from . import config as C

SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")
HEADING = re.compile(r"^\d{1,2}\.\d(?:\.\d)?\s+[A-Z].{2,80}$")
MIN_WORDS = 15  # smaller leftovers carry no complete idea


def _count(buf) -> int:
    return sum(len(s.split()) for s, _ in buf)


def _units(pages, max_words):
    """Yield ("heading", text, page) and ("sentence", text, page) in reading order."""
    for p in pages:
        paragraph = []

        def sentences():
            for s in SENTENCE.split(" ".join(paragraph)):
                words = s.split()
                # very long 'sentences' (bullet lists, formulas) are hard-split by words
                for i in range(0, len(words), max_words):
                    yield "sentence", " ".join(words[i : i + max_words]), p["page"]

        lines = p["text"].split("\n")
        while lines:
            line = lines.pop(0)
            if HEADING.match(line):
                # ALL-CAPS headings wrap onto a second ALL-CAPS line
                while line.isupper() and lines and lines[0].isupper():
                    line += " " + lines.pop(0)
                yield from sentences()
                paragraph = []
                yield "heading", line, p["page"]
            else:
                paragraph.append(line)
        yield from sentences()


def chunk_pages(pages, target_words=C.CHUNK_WORDS, overlap_words=C.OVERLAP_WORDS):
    chunks, section = [], "Introduction"
    buf = []  # list of (sentence, page)
    fresh = False  # does buf hold anything besides overlap from the previous chunk?

    def flush():
        if fresh and _count(buf) >= MIN_WORDS:
            chunks.append({
                "id": f"c{len(chunks):03d}",
                "text": " ".join(s for s, _ in buf),
                "pages": sorted({page for _, page in buf}),
                "section": section,
            })

    for kind, text, page in _units(pages, target_words // 2):
        if kind == "heading":  # never mix two sections in one chunk
            flush()
            buf, fresh, section = [], False, text
            continue
        buf.append((text, page))
        fresh = True
        if _count(buf) >= target_words:
            flush()
            tail = []
            for item in reversed(buf):  # carry the last ~overlap_words forward
                tail.insert(0, item)
                if _count(tail) >= overlap_words:
                    break
            buf, fresh = tail, False
    flush()
    return chunks
