"""Pick the one diagram that fits an answer, or none."""

import json
import os

from . import config, llm

IMAGES_FILE = "data/images.json"
IMAGES_DIR = "static/images"


def load():
    with open(IMAGES_FILE, encoding="utf-8") as file:
        images = json.load(file)
    for image in images:
        if not os.path.exists(os.path.join(IMAGES_DIR, image["filename"])):
            raise FileNotFoundError(f"Missing diagram: {image['filename']}")
        image["url"] = f"/static/images/{image['filename']}"
    return images


def embed(images):
    return llm.embed(
        [
            f"search_document: {i['title']}. {', '.join(i['keywords'])}. {i['description']}"
            for i in images
        ]
    )


def pick(images, image_vectors, question_vector, answer_vector):
    """Score = 60% match with the question + 40% match with the answer.

    The question counts more because it says what the student wants to see. If even the
    best diagram scores low we return None: a wrong picture is worse than no picture.
    """
    scores = 0.6 * (image_vectors @ question_vector) + 0.4 * (image_vectors @ answer_vector)
    best = int(scores.argmax())
    if scores[best] < config.IMAGE_MIN_SIM:
        return None
    return {**images[best], "score": round(float(scores[best]), 3)}
