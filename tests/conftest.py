"""Fake models, so the tests are quick and run without Ollama."""

import hashlib
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config, llm, main, store


def fake_embed(texts):
    """Texts that share words get similar vectors."""
    vectors = np.full((len(texts), 512), 1e-6, dtype="float32")
    for row, text in zip(vectors, texts):
        for word in re.findall(r"[a-z]{4,}", text.lower().split(": ", 1)[-1]):
            row[int(hashlib.md5(word[:6].encode()).hexdigest(), 16) % 512] += 1
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(config, "MIN_SIM", 0.2)
    monkeypatch.setattr(config, "IMAGE_MIN_SIM", 0.2)
    monkeypatch.setattr(llm, "embed", fake_embed)
    monkeypatch.setattr(llm, "chat", lambda *a: "Sound is produced by vibrating objects.")
    main.image_vectors.cache_clear()
    store._read.cache_clear()
    yield TestClient(main.app)
    main.image_vectors.cache_clear()
