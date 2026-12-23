import numpy as np

from app import search

TEXTS = ["Loud music is played.", "A rarefaction has low pressure.", "Pressure and pressure waves."]
CHUNKS = [{"section": "", "text": text} for text in TEXTS]


def test_rare_word_wins():
    assert search.word_scores("What is rarefaction pressure?", TEXTS).argmax() == 1


def test_plural_matches_singular():
    assert search.word_scores("rarefactions", TEXTS)[1] > 0


def test_hybrid_lifts_the_exact_word():
    vectors = np.eye(3)
    question_vector = np.array([0.6, 0.5, 0.4])  # meaning alone prefers chunk 0
    assert search.find("rarefactions", question_vector, CHUNKS, vectors, "meaning")[0][0] == 0
    assert search.find("rarefactions", question_vector, CHUNKS, vectors, "hybrid")[0][0] == 1
