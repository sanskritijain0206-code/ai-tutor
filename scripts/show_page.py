"""Print the clean text of one page.

Run from the project folder: python -m scripts.show_page Sound.pdf 5
"""

import sys

from app.extract import extract_pages

pdf_path, wanted = sys.argv[1], int(sys.argv[2])
for page in extract_pages(pdf_path):
    if page["page"] == wanted:
        print(page["text"])
