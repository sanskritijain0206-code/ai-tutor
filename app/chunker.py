"""Cut the chapter into chunks of about 140 words that never break a sentence.

Every chunk keeps its sentences, and every sentence remembers the exact lines it was
printed on ("places"), so the page can be highlighted later.
"""

import re

from . import config

HEADING = re.compile(r"^\d{1,2}\.\d{1,2}(\.\d{1,2})?\s+[A-Z].{2,80}$")
END_SECTIONS = ("What you have learnt", "Exercises")  # headings without a number

# A full stop ends a sentence, except after a digit ("1. Which") or initial ("J. Maxwell").
SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\d\.)(?<![A-Z]\.)\s+(?=[A-Z(“‘])")
# These always start something new, even if the line before had no full stop.
NEW_ITEM = re.compile(r"^(•|Fig\.? ?\d|Table \d|Activity|Example \d|\d{1,2}\. )")
# The book's own questions ask but do not tell, so they are poor search results.
BOOK_QUESTION = re.compile(r"^(\d{1,2}\.|\([a-z]\)).*\?$")

MAX_SENTENCE = 80  # words; tables have no full stops, so cut them here
MIN_NEW_WORDS = 25  # a leftover smaller than this joins the chunk before it


def _count(sentences):
    return sum(len(s["text"].split()) for s in sentences)


def _tidy_heading(text):
    """Turn "11.3.1 ECHO" into "11.3.1 Echo"."""
    number, name = text.split(" ", 1)
    return f"{number} {name.capitalize()}" if name.isupper() else text


def _sections(pages):
    """Group lines under their headings: [(section name, [line, ...]), ...]."""
    lines = [{**line, "page": page["page"]} for page in pages for line in page["lines"]]
    sections = [("Introduction", [])]
    skip = 0  # lines already used as part of a heading
    for i, line in enumerate(lines):
        if skip:
            skip -= 1
            continue
        # A heading can be printed over up to three short lines.
        joined = [" ".join(x["text"] for x in lines[i : i + n]) for n in (1, 2, 3)]
        end = next((n for n, text in enumerate(joined) if text in END_SECTIONS), None)
        if end is not None:
            sections.append((joined[end], []))
            skip = end
        elif HEADING.match(line["text"]):
            runs_on = i + 1 < len(lines) and lines[i + 1]["text"].isupper()
            sections.append((_tidy_heading(joined[1] if runs_on else joined[0]), []))
            skip = 1 if runs_on else 0
        else:
            sections[-1][1].append(line)
    return sections


def _sentences(lines):
    """Join lines into sentences. Each sentence keeps the places it was printed at."""
    done, words, places = [], [], []

    def finish():
        nonlocal words, places
        text = re.sub(r"(\w)- (?=\w)", r"\1-", " ".join(words))  # "well- defined"
        if text and not BOOK_QUESTION.match(text):
            done.append({"text": text, "places": places})
        words, places = [], []

    for line in lines:
        if NEW_ITEM.match(line["text"]):
            finish()
        parts = SENTENCE_END.split(line["text"])
        for number, part in enumerate(parts):
            words.append(part)
            places.append({"page": line["page"], "bbox": line["bbox"]})
            ended = number < len(parts) - 1 or re.search(r"(?<!\d)[.!?]$", part)
            if ended or len(" ".join(words).split()) > MAX_SENTENCE:
                finish()
    finish()
    return done


def _overlap(sentences, limit):
    """The last few sentences of a chunk, repeated at the start of the next one."""
    tail = []
    for sentence in reversed(sentences):
        if _count(tail) >= limit:
            break
        tail.insert(0, sentence)
    return tail


def chunk_pages(pages, target=config.CHUNK_WORDS, overlap=config.OVERLAP_WORDS):
    """Return [{"id", "section", "text", "pages", "sentences"}, ...]."""
    groups = []  # (section, sentences) for each chunk
    for section, lines in _sections(pages):
        if section == "Exercises":
            continue
        first_in_section = len(groups)
        current, new = [], []
        for sentence in _sentences(lines):
            current.append(sentence)
            new.append(sentence)
            if _count(current) >= target:
                groups.append((section, current))
                current, new = _overlap(current, overlap), []
        if new and _count(new) < MIN_NEW_WORDS and len(groups) > first_in_section:
            groups[-1][1].extend(new)
        elif new:
            groups.append((section, current))

    chunks = []
    for number, (section, sentences) in enumerate(groups):
        chunks.append(
            {
                "id": f"c{number:03d}",
                "section": section,
                "text": " ".join(s["text"] for s in sentences),
                "pages": sorted({place["page"] for s in sentences for place in s["places"]}),
                "sentences": sentences,
            }
        )
    return chunks
