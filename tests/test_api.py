"""The must-pass rows of the handout's edge-case checklist."""

import pymupdf
import pytest

from app import config, llm, rag, store

PARTS = [
    "11.1 Production of Sound",
    "Sound is produced by vibrating objects such as a bell.",
    "The human voice is produced by vibrations in the vocal cords.",
    "A stretched rubber band vibrates when it is plucked and makes sound.",
    "11.2 Echo",
    "An echo is heard when sound reflects from a distant wall or cliff.",
    "The reflected sound must reach the ear after one tenth of a second.",
    "Large halls use soft materials to reduce repeated reflections of sound.",
]


@pytest.fixture
def pdf():
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(PARTS):
        page.insert_text((50, 80 + i * 20), line, fontsize=10)
    return doc.tobytes()


def upload(client, data, name="chapter.pdf"):
    return client.post("/upload", files={"file": (name, data, "application/pdf")})


@pytest.fixture
def topic(client, pdf):
    return upload(client, pdf).json()["topicId"]


def ask(client, topic, question):
    return client.post("/chat", json={"topicId": topic, "question": question})


def test_answer_has_proof_and_one_image(client, topic):
    body = ask(client, topic, "How is sound produced by a school bell?").json()
    assert body["grounded"] and body["image"]["id"] == "img_001"
    proof = [s for s in body["sources"][0]["sentences"] if s["proof"]]
    assert proof and proof[0]["places"][0]["page"] == 1


def test_question_outside_chapter_never_reaches_the_model(client, topic, monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *a: pytest.fail("the model was asked"))
    body = ask(client, topic, "Who won the cricket championship yesterday?").json()
    assert body["answer"] == rag.REFUSAL
    assert body["image"] is None and body["sources"] == []


@pytest.mark.parametrize(
    "reply",
    ["I couldn’t find that in this chapter.", "The speed is not given in the provided context."],
)
def test_refusal_by_the_model_shows_no_image(client, topic, monkeypatch, reply):
    monkeypatch.setattr(llm, "chat", lambda *a: reply)
    body = ask(client, topic, "How is sound produced by a school bell?").json()
    assert not body["grounded"] and body["image"] is None


def test_invented_sentence_is_flagged(client, topic, monkeypatch):
    reply = "The bell vibrates. In a trumpet the brass mouthpiece buzzes."
    monkeypatch.setattr(llm, "chat", lambda *a: reply)
    body = ask(client, topic, "How is sound produced by a school bell?").json()
    assert [s["supported"] for s in body["sentences"]] == [True, False]


def test_text_file_renamed_to_pdf(client):
    assert upload(client, b"only text").status_code == 400


def test_scanned_pdf_stores_nothing(client, tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    response = upload(client, doc.tobytes())
    assert response.status_code == 422 and "scan" in response.json()["detail"]
    assert not (tmp_path / "data").exists()


def test_large_file(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_PDF_MB", 0)
    assert upload(client, b"%PDF-1.7").status_code == 413


def test_same_pdf_is_processed_once(client, pdf, topic, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: pytest.fail("processed again"))
    assert upload(client, pdf).json()["topicId"] == topic


def test_bad_and_unknown_topic(client):
    assert ask(client, "../../etc", "What is sound?").status_code == 400
    assert ask(client, "0" * 16, "What is sound?").status_code == 404
    assert client.get("/images/" + "0" * 16).status_code == 404


@pytest.mark.parametrize("question", ["", "    ", "x" * 5000])
def test_empty_or_long_question(client, topic, question):
    assert ask(client, topic, question).status_code == 422


def test_hindi_question_gets_a_clear_message(client, topic):
    response = ask(client, topic, "ध्वनि क्या है?")
    assert response.status_code == 422 and "English" in response.json()["detail"]


def test_upload_returns_pages_and_chunks(client, pdf):
    body = upload(client, pdf).json()
    assert body["pages"] == 1 and body["chunks"] == 2


def test_different_chapters_stay_separate(client, pdf, topic):
    doc = pymupdf.open(stream=pdf)
    doc[0].insert_text((50, 300), "Dogs can hear sounds that people cannot hear at all.")
    other = upload(client, doc.tobytes()).json()["topicId"]
    assert other != topic
    assert "Dogs" not in str(store.load(topic)[0]) and "Dogs" in str(store.load(other)[0])


def test_ollama_off_gives_503(client, topic, monkeypatch):
    def off(*args):
        raise llm.ModelUnavailable("Check that Ollama is running")

    monkeypatch.setattr(llm, "embed", off)
    response = ask(client, topic, "What is sound?")
    assert response.status_code == 503 and "Ollama" in response.json()["detail"]


def test_chapter_survives_a_restart(client, topic):
    store._read.cache_clear()  # a restart empties the memory but not the disk
    assert ask(client, topic, "How is sound produced by a bell?").status_code == 200


def test_images_and_pages(client, topic):
    assert len(client.get(f"/images/{topic}").json()) == 6
    page = client.get(f"/page/{topic}/1")
    assert page.headers["content-type"] == "image/png" and page.headers["x-page-width"]
    assert client.get(f"/page/{topic}/99").status_code == 404


def test_quiz_marks_each_point(client, topic, monkeypatch):
    made = {"question": "What makes sound?", "key_points": ["Objects vibrate", "It needs energy"]}
    monkeypatch.setattr(llm, "chat", lambda *a: made)
    quiz = client.post("/quiz", json={"topicId": topic, "chunkId": "c000"}).json()
    assert "key_points" not in quiz  # the answer is not given away

    monkeypatch.setattr(llm, "chat", lambda *a: {"covered": [True, False]})
    reply = {"topicId": topic, "quizId": quiz["quizId"], "reply": "Things vibrate"}
    body = client.post("/quiz/check", json=reply).json()
    assert body["result"] == "partial"
    assert [p["covered"] for p in body["points"]] == [True, False]

    reply["reply"] = "because of gravity"  # shares no word, so the model's yes is ignored
    assert client.post("/quiz/check", json=reply).json()["result"] == "missed"
