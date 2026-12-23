"""Find the chunks that best match a question, in two ways, and combine them.

By meaning: compares vectors. Finds "loudness" for "how strong is a sound".
By words:   BM25. Finds the exact term, such as "rarefaction".
"""

import math
import re
from collections import Counter

import numpy as np

from . import config

COMMON = set(
    "a an and are as at be by can do does for from how in is it its of on or that the "
    "this to use using was we what when where which who why will with work you example".split()
)


def key_words(text):
    """Lower-case words without common ones; a final "s" is cut so plurals match."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in COMMON]


def word_scores(question, texts):
    """BM25: a chunk scores higher when it has the question's rare words, more often."""
    docs = [Counter(key_words(text)) for text in texts]
    lengths = [sum(doc.values()) for doc in docs]
    average = sum(lengths) / len(lengths) or 1
    scores = np.zeros(len(docs))
    for word in set(key_words(question)):
        found_in = sum(word in doc for doc in docs)
        rarity = math.log(1 + (len(docs) - found_in + 0.5) / (found_in + 0.5))
        for i, doc in enumerate(docs):
            count = doc[word]
            scores[i] += rarity * count * 2.5 / (count + 1.5 * (0.25 + 0.75 * lengths[i] / average))
    return scores


def find(question, question_vector, chunks, vectors, mode=None, k=None):
    """Return ([index of best chunk, next best, ...], best meaning score)."""
    mode, k = mode or config.SEARCH_MODE, k or config.TOP_K
    meaning = vectors @ question_vector  # cosine similarity, as all lengths are 1
    combined = _points(meaning)
    if mode == "hybrid":
        words = word_scores(question, [f"{c['section']} {c['text']}" for c in chunks])
        combined = combined + np.where(words > 0, _points(words), 0)
    best = np.argsort(-combined, kind="stable")[:k]
    return [int(i) for i in best], float(meaning.max())


def _points(scores):
    """Turn scores into points by rank: 1/61 for 1st, 1/62 for 2nd, and so on.

    The two searches use different scales, so we add ranks and not raw scores.
    This is called Reciprocal Rank Fusion; 60 is its usual constant.
    """
    order = np.argsort(-scores, kind="stable")
    points = np.empty(len(scores))
    points[order] = 1 / (60 + np.arange(1, len(scores) + 1))
    return points
