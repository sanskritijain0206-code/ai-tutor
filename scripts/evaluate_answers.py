"""Measure complete answers. Uses the chat model, so it takes a minute or two.

Run from the project folder:
python -m scripts.evaluate_answers Sound.pdf                      (the 22 test questions)
python -m scripts.evaluate_answers Sound.pdf tests/unseen.json    (questions not used for tuning)
"""

import json
import sys

from app import extract, images, rag
from app.chunker import chunk_pages

questions_file = sys.argv[2] if len(sys.argv) > 2 else "tests/golden.json"
with open(questions_file, encoding="utf-8") as file:
    golden = json.load(file)
chunks = chunk_pages(extract.extract_pages(sys.argv[1]))
vectors = rag.embed_chunks(chunks)
pictures = images.load()
picture_vectors = images.embed(pictures)

answers_right = images_right = flagged = 0
for item in golden:
    result = rag.answer(item["q"], chunks, vectors)
    picture, top = None, 0
    if result["grounded"]:
        picture = images.pick(pictures, picture_vectors, *result["vectors"])
        question, answer = result["vectors"]
        top = (0.6 * (picture_vectors @ question) + 0.4 * (picture_vectors @ answer)).max()
    shown = picture["id"] if picture else None

    if item.get("refuse"):
        answer_ok = not result["grounded"]
    else:
        text = result["answer"].lower().replace(",", "")
        answer_ok = result["grounded"] and all(w in text for w in item["words"])
    image_ok = shown == item.get("image")
    answers_right += answer_ok
    images_right += image_ok

    marks = f"answer {'ok   ' if answer_ok else 'WRONG'} image {'ok   ' if image_ok else 'WRONG'}"
    print(f"{marks} search {result['score']:.2f} image {top:.2f} {shown}  {item['q']}")
    print(f"      {' '.join(result['answer'].split())}")
    for sentence in result["sentences"]:
        if not sentence["supported"]:
            flagged += 1
            print(f"      FLAGGED: {sentence['text']}")

print(f"\nAnswers {answers_right}/{len(golden)}, images {images_right}/{len(golden)}")
print(f"Flagged sentences: {flagged}")
