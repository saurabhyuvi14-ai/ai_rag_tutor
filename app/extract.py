"""PDF -> clean text per page (2-column layout, overprinted bold text, headers/footers)."""
import re

import pymupdf

NOISE = re.compile(r"^(Reprint \d{4}-\d{2}|SCIENCE|SOUND|OUND|uestions?|Q|\d{1,3})$", re.I)


def _clean_lines(text: str) -> str:
    """Drop headers/footers and collapse bold lines that the PDF prints several times."""
    out = []
    for line in (" ".join(raw.split()) for raw in text.splitlines()):
        if not line or NOISE.match(line) or (out and line == out[-1]):
            continue
        out.append(line)
    return "\n".join(out)


def extract_pages(pdf_path: str) -> list[dict]:
    """Return [{"page": int, "text": str}]. Raises ValueError for unreadable/scanned PDFs."""
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as e:
        raise ValueError("Not a readable PDF") from e

    pages, seen = [], set()
    with doc:
        if doc.needs_pass:
            raise ValueError("PDF is password protected")
        for number, page in enumerate(doc, start=1):
            mid = page.rect.width / 2
            blocks = [b for b in page.get_text("blocks") if b[6] == 0]  # 0 = text block
            # reading order: whole left column top->bottom, then the right column
            blocks.sort(key=lambda b: (b[0] >= mid - 20, round(b[1]), b[0]))
            text = _clean_lines("\n".join(b[4] for b in blocks))
            if text and text not in seen:  # Sound.pdf page 11 is an exact copy of page 10
                seen.add(text)
                pages.append({"page": number, "text": text})

    if sum(len(p["text"]) for p in pages) < 200:
        raise ValueError("No extractable text (scanned PDF?). OCR is not supported.")
    return pages
