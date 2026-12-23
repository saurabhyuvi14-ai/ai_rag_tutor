"""FastAPI front desk: validate input, call the pipeline, return JSON or a clear error."""
import os
import tempfile
import uuid
from functools import lru_cache
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from . import chunker, config as C, extract, images, llm, rag, store

app = FastAPI(title="AI Tutor")
app.mount("/static", StaticFiles(directory=C.STATIC_DIR), name="static")
IMAGES = images.load_images()
ENGLISH_ONLY = "Please ask in English - this tutor only supports English for now."


@lru_cache(maxsize=1)  # lazy, so the server starts even when Ollama is down
def image_vectors():
    return images.build_image_index(IMAGES)


@app.exception_handler(llm.ModelError)
def model_unavailable(request, exc):
    return JSONResponse(
        {"detail": "The AI model is not available. Start Ollama (ollama serve) and try again."},
        status_code=503,
    )


def load_topic(topic_id: str):
    try:
        topic = store.load(topic_id)
    except ValueError:
        raise HTTPException(400, "Invalid topicId")
    if topic is None:
        raise HTTPException(404, "Unknown topicId - upload a PDF first")
    return topic


def is_english(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return not letters or sum(c.isascii() for c in letters) >= len(letters) / 2


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(C.STATIC_DIR / "index.html")


@app.post("/upload")
def upload(file: UploadFile = File(...)):
    limit = C.MAX_PDF_MB * 1024 * 1024
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Only .pdf files are accepted")
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"PDF is larger than {C.MAX_PDF_MB} MB")
    if not data.startswith(b"%PDF"):  # magic bytes: the extension alone proves nothing
        raise HTTPException(400, "File is not a real PDF")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(data)
    try:
        pages = extract.extract_pages(tmp.name)
    except ValueError as e:
        raise HTTPException(422, str(e))
    finally:
        os.unlink(tmp.name)

    chunks = chunker.chunk_pages(pages)
    if not chunks:
        raise HTTPException(422, "No usable text found")
    vectors = llm.embed_docs([c["text"] for c in chunks])
    topic_id = uuid.uuid4().hex[:12]  # new id per upload, so topics never mix
    store.save(topic_id, chunks, vectors)
    return {"topicId": topic_id, "pages": len(pages), "chunks": len(chunks)}


@app.delete("/topics/{topic_id}", status_code=204)
def remove_topic(topic_id: str):
    load_topic(topic_id)  # 400 / 404 for bad ids
    store.delete(topic_id)


class ChatIn(BaseModel):
    topicId: str
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


@app.post("/chat")
def chat(body: ChatIn):
    chunks, vectors = load_topic(body.topicId)
    if not is_english(body.question):
        return {"answer": ENGLISH_ONLY, "image": None, "sources": [], "debug": {}}
    res = rag.answer(body.question, chunks, vectors)
    image = None
    if res["grounded"]:
        image = images.pick_image(body.question, res["answer"], IMAGES, image_vectors())
    return {
        "answer": res["answer"],
        "image": image,
        "sources": res["sources"],
        "debug": {"top_score": round(res["top_score"], 3)},
    }


@app.get("/images/{topic_id}")
def list_images(topic_id: str):
    load_topic(topic_id)  # 400 / 404 for bad ids
    return IMAGES
