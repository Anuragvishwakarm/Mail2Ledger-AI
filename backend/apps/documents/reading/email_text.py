"""
Invoices written inside the email: turn the HTML (or plain text) into readable text,
keeping table rows on one line with " | " between cells (BeautifulSoup, MIT).
Email text has no page positions, so words have no boxes.
"""

import re

from bs4 import BeautifulSoup

from . import PageText

BLOCK_TAGS = ["p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header", "footer"]
MAX_CHARS = 200_000


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "head", "title", "meta", "noscript"]):
        tag.decompose()
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            cells = [c for c in cells if c]
            if cells:
                rows.append(" | ".join(cells))
        table.replace_with(soup.new_string("\n" + "\n".join(rows) + "\n"))
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = soup.get_text()
    text = re.sub(r"[ \t\xa0]+", " ", text)
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)
    return text[:MAX_CHARS]


def read_email(data: bytes, mime_type: str) -> PageText:
    raw = _decode(data)
    text = html_to_text(raw) if mime_type == "text/html" else re.sub(r"\n{3,}", "\n\n", raw.strip())[:MAX_CHARS]
    return PageText(page_number=1, width=0, height=0, text=text, words=[])
