"""Run every golden question through the full pipeline (server not required).
Run: python -m scripts.eval [chapter.pdf]"""
from concurrent.futures import ThreadPoolExecutor

from app import images, rag
from scripts.common import GOLDEN, build_index

chunks, vectors = build_index()
items = images.load_images()
image_vectors = images.build_image_index(items)
gate = words = image = 0
with ThreadPoolExecutor(4) as pool:  # results keep the order of GOLDEN
    results = list(pool.map(lambda g: rag.answer(g["q"], chunks, vectors), GOLDEN))

print(f"{'question':58} {'top':5} {'answered':8} {'image':8} img score")
for g, r in zip(GOLDEN, results):
    img = images.pick_image(g["q"], r["answer"], items, image_vectors, r["grounded"])
    img_id = img["id"] if img else None
    best = images.score_images(g["q"], r["answer"], items, image_vectors).max()

    gate_ok = r["grounded"] != g.get("refuse", False)
    words_ok = g.get("refuse") or any(w in r["answer"].lower() for w in g["words"])
    image_ok = img_id == g["image"]
    gate, words, image = gate + gate_ok, words + bool(words_ok), image + image_ok
    failed = [n for n, ok in (("gate", gate_ok), ("words", words_ok), ("image", image_ok)) if not ok]
    print(f"{g['q'][:58]:58} {r['top_score']:.3f} {str(r['grounded']):8} {str(img_id):8} {best:.3f} "
          f"{'CHECK ' + ','.join(failed) if failed else 'OK'}")

n = len(GOLDEN)
print(f"\nanswer gating {gate}/{n}   expected words {words}/{n}   image {image}/{n}")
