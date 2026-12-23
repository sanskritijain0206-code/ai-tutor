import pymupdf
import pytest

from app.extract import extract_pages

LEFT = [f"Left line {i} about how sound travels in air." for i in range(6)]
RIGHT = [f"Right line {i} about echoes and reflection." for i in range(6)]


def make_pdf(path, draw):
    doc = pymupdf.open()
    draw(doc.new_page())
    doc.save(path)
    return str(path)


def two_columns(page):
    page.insert_text((280, 30), "SCIENCE")
    page.insert_text((50, 70), "11.1 Production of Sound")
    page.insert_text((50, 70), "11.1 Production of Sound")  # bold printed twice
    for i in range(6):  # drawn row by row, so the raw order mixes the columns
        page.insert_text((50, 100 + i * 20), LEFT[i], fontsize=9)
        page.insert_text((320, 100 + i * 20), RIGHT[i], fontsize=9)
    page.insert_text((290, 800), "131")


def test_repeated_bold_label_keeps_the_full_line(tmp_path):
    def draw(page):
        two_columns(page)
        page.insert_text((50, 300), "Fig. 1:")
        page.insert_text((50.2, 300), "Fig. 1: Low pitch")
        page.insert_text((50.4, 300), "Fig. 1:")

    text = extract_pages(make_pdf(tmp_path / "a.pdf", draw))[0]["text"]
    assert text.count("Fig. 1:") == 1
    assert "Fig. 1: Low pitch" in text


def test_reads_left_column_then_right(tmp_path):
    page = extract_pages(make_pdf(tmp_path / "a.pdf", two_columns))[0]
    assert page["text"].split("\n") == ["11.1 Production of Sound"] + LEFT + RIGHT


def test_position_points_at_the_line(tmp_path):
    path = make_pdf(tmp_path / "a.pdf", two_columns)
    line = extract_pages(path)[0]["lines"][3]
    with pymupdf.open(path) as doc:
        assert doc[0].get_textbox(line["bbox"]).strip() == line["text"]


def test_page_without_text_is_refused(tmp_path):
    with pytest.raises(ValueError, match="scan"):
        extract_pages(make_pdf(tmp_path / "blank.pdf", lambda page: None))


def test_fake_pdf_is_refused(tmp_path):
    fake = tmp_path / "fake.pdf"
    fake.write_text("this is only text")
    with pytest.raises(ValueError):
        extract_pages(str(fake))


def test_short_number_in_a_table_is_kept(tmp_path):
    def draw(page):
        two_columns(page)
        page.insert_text((50, 300), "Air")
        page.insert_text((200, 300), "346")

    text = extract_pages(make_pdf(tmp_path / "a.pdf", draw))[0]["text"]
    assert "Air 346" in text
    assert "131" not in text  # the page number is still removed


def test_full_width_text_comes_after_both_columns(tmp_path):
    def draw(page):
        two_columns(page)
        page.insert_text((50, 400), "Summary")
        page.insert_text(
            (50, 420), "This full width line runs across the middle of the whole page."
        )

    lines = extract_pages(make_pdf(tmp_path / "a.pdf", draw))[0]["text"].split("\n")
    assert lines[-3:-1] == [RIGHT[-1], "Summary"]


def test_repeated_page_is_skipped(tmp_path):
    doc = pymupdf.open()
    for _ in range(2):
        two_columns(doc.new_page())
    doc.save(tmp_path / "twice.pdf")
    assert [p["page"] for p in extract_pages(str(tmp_path / "twice.pdf"))] == [1]
