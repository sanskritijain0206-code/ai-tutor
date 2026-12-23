"""The web server. It checks every request, calls the other files and returns JSON."""

import re
from functools import lru_cache
from typing import Annotated

import pymupdf
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from . import chunker, config, extract, images, llm, quiz, rag, store

app = FastAPI(title="AI Tutor that proves its answers")
app.mount("/static", StaticFiles(directory="static"), name="static")

IMAGES = images.load()

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class ChatRequest(BaseModel):
    topicId: str
    question: Text


class QuizRequest(BaseModel):
    topicId: str
    chunkId: str


class QuizReply(BaseModel):
    topicId: str
    quizId: str
    reply: Text


@app.exception_handler(llm.ModelUnavailable)
def model_unavailable(request: Request, error: llm.ModelUnavailable):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(ValueError)
def bad_id(request: Request, error: ValueError):
    return JSONResponse({"detail": str(error)}, status_code=400)


@lru_cache(maxsize=1)
def image_vectors():
    """Made on first use, so the server can start even when Ollama is off."""
    return images.embed(IMAGES)


def get_topic(topic_id):
    topic = store.load(topic_id)
    if topic is None:
        raise HTTPException(404, "This chapter was not found. Please upload the PDF first.")
    return topic


def get_chunk(topic_id, chunk_id):
    chunks, _ = get_topic(topic_id)
    for chunk in chunks:
        if chunk["id"] == chunk_id:
            return chunk
    raise HTTPException(404, "This passage was not found.")


def describe(topic_id, chunks):
    sections = list(dict.fromkeys(c["section"] for c in chunks))
    pages = extract.count_pages(store.pdf_path(topic_id))
    return {"topicId": topic_id, "pages": pages, "chunks": len(chunks), "sections": sections}


@app.get("/", include_in_schema=False)
def home():
    return FileResponse("static/index.html")


@app.post("/upload")
def upload(file: UploadFile):
    limit = config.MAX_PDF_MB * 1024 * 1024
    data = file.file.read(limit + 1)  # never read more than we need to reject it
    if len(data) > limit:
        raise HTTPException(413, f"This PDF is larger than {config.MAX_PDF_MB} MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "This file is not a real PDF.")

    topic_id = store.make_topic_id(data)
    if store.load(topic_id) is None:
        try:
            pages = extract.extract_pages(data)
        except ValueError as error:
            raise HTTPException(422, str(error))
        chunks = chunker.chunk_pages(pages)
        if not chunks:
            raise HTTPException(422, "No usable text was found in this PDF.")
        store.save(topic_id, data, chunks, rag.embed_chunks(chunks))
    return describe(topic_id, store.load(topic_id)[0])


@app.post("/chat")
def chat(body: ChatRequest):
    chunks, vectors = get_topic(body.topicId)
    if not re.search("[a-z]", body.question, re.IGNORECASE):  # for example, Hindi script
        raise HTTPException(422, "Please ask your question in English.")
    result = rag.answer(body.question, chunks, vectors)
    image = None
    if result["grounded"]:
        image = images.pick(IMAGES, image_vectors(), *result["vectors"])
    return {
        "answer": result["answer"],
        "grounded": result["grounded"],
        "sentences": result["sentences"],
        "image": image,
        "sources": result["sources"],
        "score": round(result["score"], 3),
    }


@app.get("/images/{topic_id}")
def list_images(topic_id: str):
    get_topic(topic_id)
    return IMAGES


@app.get("/page/{topic_id}/{number}")
def page_picture(topic_id: str, number: int):
    """One page of the uploaded chapter as a picture, to show as proof."""
    get_topic(topic_id)
    with extract.PDF_LOCK, pymupdf.open(store.pdf_path(topic_id)) as doc:
        if not 1 <= number <= doc.page_count:
            raise HTTPException(404, "This page does not exist.")
        page = doc[number - 1]
        picture = page.get_pixmap(dpi=150).tobytes("png")
        width, height = page.rect.width, page.rect.height
    # The browser needs the page size to place the highlighter over the right lines.
    headers = {"X-Page-Width": str(width), "X-Page-Height": str(height)}
    return Response(picture, media_type="image/png", headers=headers)


@app.post("/quiz")
def quiz_question(body: QuizRequest):
    return quiz.create(body.topicId, get_chunk(body.topicId, body.chunkId))


@app.post("/quiz/check")
def quiz_check(body: QuizReply):
    get_topic(body.topicId)
    result = quiz.check(body.topicId, body.quizId, body.reply)
    if result is None:
        raise HTTPException(404, "This quiz question was not found.")
    return result
