"""Save each uploaded chapter in its own folder: data/<topicId>/.

chapter.pdf   the original file, used to show the page as proof
chunks.json   the text chunks
vectors.npy   one vector per chunk, in the same order
"""

import hashlib
import json
import os
import re
import shutil
import tempfile
from functools import lru_cache

import numpy as np

from . import config


def make_topic_id(pdf_bytes):
    """The same file with the same settings gets the same id, so it is processed once."""
    settings = f"{config.EMBED_MODEL}-{config.CHUNK_WORDS}-{config.OVERLAP_WORDS}"
    return hashlib.sha256(pdf_bytes + settings.encode()).hexdigest()[:16]


def topic_dir(topic_id):
    """Only our own ids are allowed, so an id like ../../etc cannot leave the folder."""
    if not re.fullmatch(r"[0-9a-f]{16}", topic_id):
        raise ValueError("Invalid topicId")
    return os.path.join(config.DATA_DIR, topic_id)


def save(topic_id, pdf_bytes, chunks, vectors):
    """Write to a temporary folder first, so a crash never leaves a half-saved chapter."""
    final = topic_dir(topic_id)
    os.makedirs(config.DATA_DIR, exist_ok=True)
    draft = tempfile.mkdtemp(dir=config.DATA_DIR)
    with open(os.path.join(draft, "chapter.pdf"), "wb") as file:
        file.write(pdf_bytes)
    with open(os.path.join(draft, "chunks.json"), "w", encoding="utf-8") as file:
        json.dump(chunks, file, ensure_ascii=False)
    np.save(os.path.join(draft, "vectors.npy"), vectors)
    try:
        os.rename(draft, final)
    except OSError:  # the same file was saved by another request a moment ago
        shutil.rmtree(draft)


@lru_cache(maxsize=8)
def _read(folder):
    with open(os.path.join(folder, "chunks.json"), encoding="utf-8") as file:
        chunks = json.load(file)
    return chunks, np.load(os.path.join(folder, "vectors.npy"))


def load(topic_id):
    """Return (chunks, vectors), or None if this chapter was never uploaded."""
    folder = topic_dir(topic_id)
    return _read(folder) if os.path.isdir(folder) else None


def pdf_path(topic_id):
    return os.path.join(topic_dir(topic_id), "chapter.pdf")
