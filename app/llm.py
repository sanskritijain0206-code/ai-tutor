"""The only file that talks to Ollama: embed() makes vectors, chat() writes answers."""

import json

import httpx
import numpy as np

from . import config


class ModelUnavailable(Exception):
    """Ollama is off, too slow, or missing a model. The API will turn this into a 503."""


def _post(path, body, timeout):
    try:
        response = httpx.post(config.OLLAMA_URL + path, json=body, timeout=timeout)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise ModelUnavailable(
            "The AI model is not available. Check that Ollama is running "
            "and both models are downloaded."
        ) from error
    return response.json()


def embed(texts):
    """Return one vector per text, each scaled to length 1.

    With length 1, a plain dot product equals cosine similarity.
    """
    rows = []
    for start in range(0, len(texts), 16):  # small batches keep each request quick
        body = {"model": config.EMBED_MODEL, "input": texts[start : start + 16]}
        rows += _post("/api/embed", body, 120)["embeddings"]
    vectors = np.array(rows, dtype="float32")
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def chat(system, user, schema=None):
    """Send the rules (system) and the request (user), and return the reply.

    With a JSON schema, Ollama must reply in that shape and we return a dict.
    """
    body = {
        "model": config.CHAT_MODEL,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 4096},  # 0 = same answer every time
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if schema:
        body["format"] = schema
    reply = _post("/api/chat", body, 180)["message"]["content"].strip()
    if not schema:
        return reply
    try:
        return json.loads(reply)
    except json.JSONDecodeError as error:
        raise ModelUnavailable("The AI model gave an unclear reply. Please try again.") from error
