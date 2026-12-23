"""Turn a chapter PDF into clean lines of text, in the order a person reads them.

Each line keeps its position (bbox = left, top, right, bottom) on the page.
The position is what lets "See source" highlight the exact passage later.
"""

import re
import threading

import pymupdf

# PyMuPDF must not be used by two requests at the same moment, so they take turns.
PDF_LOCK = threading.Lock()

# Whole lines that say nothing about the topic: headers, footers, page numbers,
# lone bullets and the decorative "Chapter" and "Question" lettering in this book.
NOISE = re.compile(
    r"^(Reprint \d{4}-\d{2}|SCIENCE|SOUND|OUND|C hapter.*|Q|uestions?|•|\d{1,3})$",
    re.IGNORECASE,
)

MIN_CHARS = 200  # less text than this means the PDF is probably a scan
SAME_ROW = 3  # pieces whose tops differ by less than this are on one row


def _read_pieces(page):
    """Get each piece of text with its position and its side of the page."""
    middle = page.rect.width / 2
    pieces = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):  # image blocks have no lines
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            left, _, right, _ = line["bbox"]
            if left >= middle - 20:
                side = "right"
            elif right > middle + 20:
                side = "wide"  # crosses the middle, so it is not in a column
            else:
                side = "left"
            if text:
                pieces.append({"text": text, "bbox": list(line["bbox"]), "side": side})
    return pieces


def _join_rows(pieces):
    """Join pieces on the same row and side: "Air" + "346" becomes "Air 346"."""
    rows = []
    for piece in sorted(pieces, key=lambda p: p["bbox"][1]):
        for row in rows:
            same_side = row[0]["side"] == piece["side"]
            if same_side and abs(row[0]["bbox"][1] - piece["bbox"][1]) < SAME_ROW:
                row.append(piece)
                break
        else:
            rows.append([piece])

    lines = []
    for row in rows:
        row.sort(key=lambda p: p["bbox"][0])
        words, end = [], None
        for piece in row:
            if end is not None and piece["bbox"][0] < end - 5:
                # Bold text is printed several times in one spot. Keep the longest copy.
                words[-1] = max(words[-1], piece["text"], key=len)
                end = max(end, piece["bbox"][2])
            else:
                words.append(piece["text"])
                end = piece["bbox"][2]
        boxes = [p["bbox"] for p in row]
        lines.append(
            {
                "text": " ".join(words),
                "bbox": [
                    min(b[0] for b in boxes),
                    min(b[1] for b in boxes),
                    max(b[2] for b in boxes),
                    max(b[3] for b in boxes),
                ],
                "side": row[0]["side"],
            }
        )
    return lines


def _reading_order(lines):
    """Left column, then right column, then any full-width text below them."""
    lines = sorted(lines, key=lambda line: line["bbox"][1])
    sections, current, in_wide = [], [], False
    for line in lines:
        if line["side"] == "wide" and not in_wide:
            # Full-width text starts. A heading or bullet that sits below the
            # right column belongs to it, not to the left column.
            columns_end = max(
                (x["bbox"][3] for x in current if x["side"] == "right"), default=float("inf")
            )
            sections.append([x for x in current if x["bbox"][1] < columns_end])
            current = [x for x in current if x["bbox"][1] >= columns_end]
            in_wide = True
        elif line["side"] == "right" and in_wide:
            sections.append(current)  # back to two columns
            current, in_wide = [], False
        current.append(line)
    sections.append(current)

    ordered = []
    for section in sections:
        ordered += [x for x in section if x["side"] != "right"]
        ordered += [x for x in section if x["side"] == "right"]
    return ordered


def extract_pages(pdf):
    """Read a PDF, given as a file path or as bytes.

    Return [{"page": 1, "text": "...", "lines": [{"text", "bbox", "side"}]}, ...]."""
    with PDF_LOCK:
        try:
            doc = pymupdf.open(stream=pdf) if isinstance(pdf, bytes) else pymupdf.open(pdf)
        except Exception as error:
            raise ValueError("This file could not be opened as a PDF.") from error
        with doc:
            if doc.needs_pass:
                raise ValueError("This PDF is locked with a password.")
            pages = _read_pages(doc)

    if sum(len(page["text"]) for page in pages) < MIN_CHARS:
        raise ValueError("No readable text found. This PDF may be a scan.")
    return pages


def count_pages(path):
    with PDF_LOCK, pymupdf.open(path) as doc:
        return doc.page_count


def _read_pages(doc):
    pages, seen = [], set()
    for number, page in enumerate(doc, start=1):
        lines = _join_rows(_read_pieces(page))
        lines = _reading_order([x for x in lines if not NOISE.match(x["text"])])
        text = "\n".join(line["text"] for line in lines)
        if text and text not in seen:  # skip empty pages and repeated pages
            seen.add(text)
            pages.append({"page": number, "text": text, "lines": lines})
    return pages
