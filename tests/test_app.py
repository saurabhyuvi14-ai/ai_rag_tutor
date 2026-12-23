"""Offline tests: FAKE_MODELS replaces Ollama. Run: pytest"""
import os
import tempfile

os.environ["FAKE_MODELS"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp()  # never touch real topics
os.environ["MIN_SIM"] = "0.2"  # the fake embedder scores lower than the real one

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import chunker, config as C, extract, images, llm, rag, store
from app.main import app

client = TestClient(app)
PDF = C.BASE_DIR / "data" / "Sound.pdf"


def post_pdf(data, name="a.pdf"):
    return client.post("/upload", files={"file": (name, data, "application/pdf")})


def ask(topic, question):
    return client.post("/chat", json={"topicId": topic, "question": question})


@pytest.fixture(scope="module")
def topic():
    r = post_pdf(PDF.read_bytes())
    assert r.status_code == 200
    return r.json()["topicId"]


# --- extraction and chunking ---
def test_extraction_is_clean():
    pages = extract.extract_pages(str(PDF))
    text = "\n".join(p["text"] for p in pages)
    assert "Reprint" not in text
    assert len({p["text"] for p in pages}) == len(pages) == 13  # duplicate page 11 dropped


def test_chunks_are_bounded_and_tagged():
    chunks = chunker.chunk_pages(extract.extract_pages(str(PDF)))
    assert 40 <= len(chunks) <= 60
    assert all(15 <= len(c["text"].split()) <= 210 and c["pages"] for c in chunks)
    assert "11.3.1 ECHO" in {c["section"] for c in chunks}


def test_chunks_overlap_and_keep_pages():
    pages = [{"page": n, "text": " ".join(f"Word{n}x{i} is here now." for i in range(20))} for n in (1, 2)]
    chunks = chunker.chunk_pages(pages, target_words=40, overlap_words=8)
    last = chunks[0]["text"].split(". ")[-1]
    assert last in chunks[1]["text"]
    assert any(c["pages"] == [1, 2] for c in chunks)


# --- upload errors ---
def test_upload_errors(monkeypatch):
    assert post_pdf(b"hello", "a.txt").status_code == 400
    assert post_pdf(b"hello").json()["detail"] == "File is not a real PDF"
    assert post_pdf(b"%PDF-garbage").status_code == 422
    blank = pymupdf.open()
    blank.new_page()
    r = post_pdf(blank.tobytes())
    assert r.status_code == 422 and "scanned" in r.json()["detail"]
    monkeypatch.setattr(C, "MAX_PDF_MB", 0)
    assert post_pdf(PDF.read_bytes()).status_code == 413


def test_remove_topic_deletes_its_data():
    topic_id = post_pdf(PDF.read_bytes()).json()["topicId"]
    assert client.delete(f"/topics/{topic_id}").status_code == 204
    assert not store.topic_dir(topic_id).exists()
    assert ask(topic_id, "What is sound?").status_code == 404
    assert client.delete(f"/topics/{topic_id}").status_code == 404


def test_same_pdf_twice_gets_new_topic(topic):
    assert post_pdf(PDF.read_bytes()).json()["topicId"] != topic


# --- chat ---
def test_chat_answers_with_sources_and_survives_restart(topic):
    store._cache.clear()  # same as restarting the server
    r = ask(topic, "How is sound produced by a vibrating object?").json()
    assert r["answer"] and 1 <= len(r["sources"]) <= C.TOP_K


@pytest.mark.parametrize("question", ["", "     ", "x" * 5000])
def test_bad_questions(topic, question):
    assert ask(topic, question).status_code == 422


def test_bad_topics():
    assert ask("doesnotexist", "What is sound?").status_code == 404
    assert ask("../../etc", "What is sound?").status_code == 400
    assert client.get("/images/doesnotexist").status_code == 404


def test_low_score_never_calls_llm(topic, monkeypatch):
    monkeypatch.setattr(C, "MIN_SIM", 1.1)
    monkeypatch.setattr(llm, "chat", lambda *a: pytest.fail("LLM was called"))
    r = ask(topic, "Who won the cricket world cup?").json()
    assert r["answer"] == rag.REFUSAL and r["image"] is None and r["sources"] == []


def test_llm_refusal_has_no_image(topic, monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *a: rag.REFUSAL)
    monkeypatch.setattr(C, "IMG_MIN_SIM", -1)
    assert ask(topic, "How is sound produced by a bell?").json()["image"] is None


def test_non_english_question(topic):
    assert "English" in ask(topic, "ध्वनि क्या है?").json()["answer"]


def test_ollama_down_returns_503(topic, monkeypatch):
    monkeypatch.setattr(C, "FAKE_MODELS", False)
    monkeypatch.setattr(C, "OLLAMA_URL", "http://127.0.0.1:1")
    r = ask(topic, "What is sound?")
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


# --- images ---
def test_images_endpoint(topic):
    items = client.get(f"/images/{topic}").json()
    assert len(items) == 6
    assert all(client.get(i["url"]).status_code == 200 for i in items)


def test_image_threshold():
    items = images.load_images()
    vectors = images.build_image_index(items)
    best = images.pick_image("vocal cords human voice larynx speak", "vocal cords voice", items, vectors)
    assert best is None or best["id"] == "img_003"
    assert images.pick_image("zebra", "zebra", items, vectors) is None
