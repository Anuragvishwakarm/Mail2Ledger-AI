"""
Text reading modules. Each one takes file bytes and returns PageText objects:
the words on a page with their boxes. Later modules (OCR in D3, layout in D4,
field extraction in D5) use the same shape, so any one can be replaced.
"""

from dataclasses import dataclass, field


class ReadError(Exception):
    """A user-safe reason why a document cannot be read (shown on the Documents page)."""


@dataclass
class Word:
    text: str
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 as fractions of page size, top-left origin
    confidence: float = 1.0
    line: int = -1  # OCR line id (used to measure page tilt); not stored

    def as_json(self):
        return {"t": self.text, "b": [round(v, 5) for v in self.box], "c": round(self.confidence, 3)}


@dataclass
class PageText:
    page_number: int
    width: float
    height: float
    text: str
    words: list[Word] = field(default_factory=list)
