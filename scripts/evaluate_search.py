"""Measure the search on the 22 test questions. Quick: it does not use the chat model.

Run from the project folder: python -m scripts.evaluate_search Sound.pdf

found@4  how often a chunk with the right passage is in the 4 results
MRR      1 if the right passage is always first, 0.5 if it is always second, and so on
"""

import json
import sys

from app import extract, llm, rag, search
from app.chunker import chunk_pages

with open("tests/golden.json", encoding="utf-8") as file:
    golden = json.load(file)
inside = [g for g in golden if not g.get("refuse")]
outside = [g for g in golden if g.get("refuse")]
pages = extract.extract_pages(sys.argv[1])


def question_vectors(items):
    return llm.embed([f"search_query: {g['q']}" for g in items])


def right_rank(item, vector, chunks, vectors, mode):
    """Place of the first result that has the right passage, or None."""
    best, _ = search.find(item["q"], vector, chunks, vectors, mode)
    for rank, index in enumerate(best, start=1):
        if item["find"] in chunks[index]["text"]:
            return rank
    return None


asked = question_vectors(inside)
print(f"{'words':>5} {'chunks':>6}  {'search':8} {'found@4':>8} {'MRR':>5}  missed")
for size in (80, 140, 250):
    chunks = chunk_pages(pages, target=size)
    vectors = rag.embed_chunks(chunks)
    lost = [g["find"] for g in inside if not any(g["find"] in c["text"] for c in chunks)]
    assert not lost, f"Test passages that are not in any chunk: {lost}"
    for mode in ("meaning", "hybrid"):
        ranks = [right_rank(g, v, chunks, vectors, mode) for g, v in zip(inside, asked)]
        found = sum(r is not None for r in ranks)
        mrr = sum(1 / r for r in ranks if r) / len(ranks)
        missed = [g["q"] for g, r in zip(inside, ranks) if r is None]
        print(f"{size:5} {len(chunks):6}  {mode:8} {found:5}/{len(ranks)} {mrr:5.2f}  {missed}")

print("\nBest meaning score per question (normal chunk size). Used to choose MIN_SIM.")
vectors = rag.embed_chunks(chunk_pages(pages))
for name, items in (("in the chapter", inside), ("not in the chapter", outside)):
    scores = (question_vectors(items) @ vectors.T).max(axis=1)
    print(f"  {name}: lowest {scores.min():.2f}, highest {scores.max():.2f}")
    for item, score in sorted(zip(items, scores), key=lambda pair: pair[1]):
        print(f"    {score:.2f}  {item['q']}")
