"""Choose MIN_SIM and chunk size with data. Run: python -m scripts.calibrate [chapter.pdf]"""
from app import rag
from scripts.common import GOLDEN, build_index

print(f"{'words':>5} {'chunks':>6} {'page hit@1':>10} {'hit@4':>6} {'lowest in':>9} {'highest out':>11} {'midpoint':>8}")
for size in (80, 140, 250):
    chunks, vectors = build_index(size)
    inside, outside, hit1, hit4 = [], [], 0, 0
    for g in GOLDEN:
        hits = rag.retrieve(g["q"], vectors)
        (outside if g.get("refuse") else inside).append((hits[0][1], g["q"]))
        if not g.get("refuse"):
            ok = [bool(set(chunks[i]["pages"]) & set(g["pages"])) for i, _ in hits]
            hit1 += ok[0]
            hit4 += any(ok)
    low, high = min(inside), max(outside)
    n = len(inside)
    print(f"{size:5} {len(chunks):6} {hit1:7}/{n} {hit4:3}/{n} {low[0]:9.3f} {high[0]:11.3f} {(low[0] + high[0]) / 2:8.3f}")
    print(f"      lowest in: {low[1]!r} | highest out: {high[1]!r}")
