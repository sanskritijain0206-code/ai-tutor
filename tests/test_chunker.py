from app.chunker import chunk_pages


def make_page(number, lines):
    boxes = [{"text": t, "bbox": [0, i, 100, i + 1]} for i, t in enumerate(lines)]
    return {"page": number, "lines": boxes}


def test_sentences_are_never_cut_and_overlap():
    lines = [f"Sentence number {n} has just seven words." for n in "abcdefghijklmnop"]
    chunks = chunk_pages([make_page(1, lines)], target=40, overlap=7)
    assert len(chunks) > 1
    assert all(c["text"].endswith(".") for c in chunks)
    for before, after in zip(chunks, chunks[1:]):
        assert before["sentences"][-1] == after["sentences"][0]


def test_headings_become_the_section():
    page = make_page(1, ["11.2.1 SOUND WAVES ARE", "LONG", "Waves move through the air."])
    chunk = chunk_pages([page])[0]
    assert chunk["section"] == "11.2.1 Sound waves are long"
    assert chunk["text"] == "Waves move through the air."


def test_sentence_across_pages_keeps_both_places():
    pages = [make_page(1, ["The sound wave travels"]), make_page(2, ["through the medium."])]
    chunk = chunk_pages(pages)[0]
    assert chunk["pages"] == [1, 2]
    assert [p["page"] for p in chunk["sentences"][0]["places"]] == [1, 2]


def test_book_questions_and_exercises_are_left_out():
    page = make_page(1, ["Sound needs a medium.", "1. What is sound?", "Exercises", "Do this."])
    assert [c["text"] for c in chunk_pages([page])] == ["Sound needs a medium."]
