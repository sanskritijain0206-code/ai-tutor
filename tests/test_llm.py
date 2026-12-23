import httpx
import numpy as np
import pytest

from app import config, llm


def test_ollama_off_gives_clear_error(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    with pytest.raises(llm.ModelUnavailable, match="Ollama is running"):
        llm.embed(["hello"])


def test_vectors_have_length_one(monkeypatch):
    def fake_post(url, json, timeout):
        reply = {"embeddings": [[3.0, 4.0], [0.0, 2.0]]}
        return httpx.Response(200, json=reply, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    vectors = llm.embed(["a", "b"])
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
