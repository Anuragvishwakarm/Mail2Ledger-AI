"""
Layout understanding (our own, rule-based, explainable).

Input:  the words of one page with their boxes (from the PDF itself or from OCR),
        or plain text for invoices written inside an email.
Output: a JSON-ready dict:

    lines        visual lines in reading order, top to bottom, left to right
    blocks       groups of nearby lines (an address, a heading, the items table...)
    fields       label/value pairs: "Invoice No: SST-0418", "Taxable Value  16,200.00",
                 "Bill To:" followed by the lines under it
    tables       rows and columns found under a header row (Description, Qty, Rate...)
    ignored      words left out: watermark letters and very unsure OCR marks

All boxes are fractions (0 to 1) of the page, like the words. Field extraction (D5)
reads this output, and a trained layout model can replace this module later as long
as it returns the same shape.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from statistics import median

LAYOUT_VERSION = 1

HEADER_WORDS = {
    "#",
    "s.no",
    "sno",
    "sr",
    "sr.",
    "no",
    "no.",
    "sl",
    "description",
    "particulars",
    "item",
    "items",
    "product",
    "goods",
    "services",
    "hsn",
    "sac",
    "hsn/sac",
    "hsn/sac code",
    "qty",
    "quantity",
    "uom",
    "unit",
    "units",
    "rate",
    "price",
    "mrp",
    "gst",
    "gst%",
    "%",
    "tax",
    "taxable",
    "cgst",
    "sgst",
    "igst",
    "disc",
    "disc.",
    "discount",
    "amount",
    "amt",
    "total",
    "value",
}
NUMBER_RE = re.compile(r"^[₹$€£]?\(?-?\d[\d,]*(\.\d+)?\)?%?[€£]?$|^[€£]?\(?-?\d{1,3}(\.\d{3})*(,\d+)?\)?%?[€£]?$")
AMOUNTISH_RE = re.compile(r"\d")
# "Label:" inside a segment; the label starts with a letter and is short.
COLON_LABEL_RE = re.compile(r"(?:(?<=\s)|^)([A-Za-z#][A-Za-z0-9 .&/#()'-]{0,40}?)\s*:\s*")
STRAY_END_RE = re.compile(r"^(\d[\d,]*(?:\.\d+)?)[:;'`’,.]+$")  # "1:" -> "1", "2'" -> "2"


@dataclass
class W:
    i: int  # index in the page's word list
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    c: float

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2

    @property
    def cy(self):
        return (self.y0 + self.y1) / 2

    @property
    def h(self):
        return self.y1 - self.y0


@dataclass
class Segment:
    words: list[W]

    @property
    def text(self):
        return " ".join(w.text for w in self.words)

    @property
    def x0(self):
        return min(w.x0 for w in self.words)

    @property
    def x1(self):
        return max(w.x1 for w in self.words)

    @property
    def y0(self):
        return min(w.y0 for w in self.words)

    @property
    def y1(self):
        return max(w.y1 for w in self.words)


@dataclass
class Row:
    words: list[W]
    segments: list[Segment] = field(default_factory=list)

    @property
    def text(self):
        return " ".join(w.text for w in self.words)

    @property
    def y0(self):
        return min(w.y0 for w in self.words)

    @property
    def y1(self):
        return max(w.y1 for w in self.words)

    @property
    def x0(self):
        return min(w.x0 for w in self.words)

    @property
    def x1(self):
        return max(w.x1 for w in self.words)


def clean_token(text: str) -> str:
    """Remove OCR marks stuck to numbers: "1:" -> "1"."""
    m = STRAY_END_RE.match(text)
    return m.group(1) if m else text


def is_number(text: str) -> bool:
    return bool(NUMBER_RE.match(text.replace(" ", "")))


def norm_label(text: str) -> str:
    """'Invoice No.:' -> 'invoice no'. Letters of every language are kept ('Fälligkeitsdatum')."""
    text = unicodedata.normalize("NFC", text).lower().replace(":", " ")
    return re.sub(r"\s{2,}", " ", re.sub(r"[^\w%#/ ]+|_", "", text)).strip()


def header_words() -> set[str]:
    """Table header words: the built-in English ones plus those of every language file (L3)."""
    from ..rules import get

    return HEADER_WORDS | get().header_words


# --- Geometry helpers (internal units: page points or pixels) ------------------------------


class Page:
    def __init__(self, words: list[dict], width: float, height: float):
        self.width = width or 1000.0
        self.height = height or 1000.0
        self.all = [
            W(
                i,
                w["t"],
                w["b"][0] * self.width,
                w["b"][1] * self.height,
                w["b"][2] * self.width,
                w["b"][3] * self.height,
                float(w.get("c", 1.0)),
            )
            for i, w in enumerate(words)
            if w.get("t", "").strip()
        ]
        heights = [w.h for w in self.all] or [10.0]
        self.h = max(median(heights), 1e-6)
        self.ignored = [w.i for w in self.all if self._is_noise(w)]
        ignored = set(self.ignored)
        self.words = [w for w in self.all if w.i not in ignored]

    def _is_noise(self, w: W) -> bool:
        if w.h > 3.5 * self.h:  # giant watermark letters ("SAMPLE", "PAID") or stamps
            return True
        return w.c < 0.5 and len(w.text) <= 3  # a tiny, very unsure OCR mark

    def box(self, items) -> list[float]:
        x0 = min(i.x0 for i in items)
        y0 = min(i.y0 for i in items)
        x1 = max(i.x1 for i in items)
        y1 = max(i.y1 for i in items)
        return [
            round(x0 / self.width, 5),
            round(y0 / self.height, 5),
            round(x1 / self.width, 5),
            round(y1 / self.height, 5),
        ]


def _tilt(words: list[W], h: float) -> float:
    """Slope of the text (dy per dx), from each word and its right-hand neighbour on the same line."""
    slopes = []
    by_x = sorted(words, key=lambda w: w.x0)
    for a in by_x:
        best = None
        for b in by_x:
            if b is a or b.x0 < a.x1 - 0.2 * h or b.x0 - a.x1 > 3 * h:
                continue
            if abs(b.cy - a.cy) > 0.6 * h:
                continue
            if best is None or b.x0 < best.x0:
                best = b
        if best is not None and best.cx - a.cx > h:
            slopes.append((best.cy - a.cy) / (best.cx - a.cx))
    if len(slopes) < 5:
        return 0.0
    tilt = median(slopes)
    return tilt if abs(tilt) < 0.2 else 0.0


def _split_segments(page: Page, words: list[W], gap: float = 1.1) -> list[list[W]]:
    segs = [[words[0]]]
    for prev, cur in zip(words, words[1:], strict=False):
        if cur.x0 - prev.x1 > gap * page.h:
            segs.append([cur])
        else:
            segs[-1].append(cur)
    return segs


def _rows(page: Page) -> list[Row]:
    if not page.words:
        return []
    tilt = _tilt(page.words, page.h)

    def level(w):
        return w.cy - tilt * w.cx

    rows: list[list[W]] = []
    for w in sorted(page.words, key=level):
        if rows:
            last = rows[-1]
            if abs(level(w) - sum(level(x) for x in last) / len(last)) <= 0.5 * page.h:
                last.append(w)
                continue
        rows.append([w])
    out = []
    for r in rows:
        r.sort(key=lambda w: w.x0)
        # A gap wider than a letter height is a column gap, not a space between words.
        out.append(Row(r, [Segment(s) for s in _split_segments(page, r)]))
    return out


# --- Blocks ------------------------------------------------------------------------------------


def _blocks(page: Page, rows: list[Row], skip: set[int]) -> list[list[tuple[int, Segment]]]:
    """
    Group segments that sit under each other with a small gap (left edges close or overlapping).
    Rows of two columns interleave (the seller's address on the left, "Invoice No" on the right),
    so a block may continue across a row that belongs to the other column.
    """
    blocks: list[list[tuple[int, Segment]]] = []
    for ri, row in enumerate(rows):
        if ri in skip:
            continue
        extended: set[int] = set()
        for seg in row.segments:
            home = None
            for b in reversed(blocks):
                last_ri, last = b[-1]
                if id(b) in extended or last_ri == ri or ri - last_ri > 3:
                    continue
                gap = seg.y0 - last.y1
                aligned = abs(seg.x0 - last.x0) < 2 * page.h or (seg.x0 < last.x1 and last.x0 < seg.x1)
                if -0.3 * page.h < gap < 1.2 * page.h and aligned:
                    home = b
                    break
            if home is None:
                home = []
                blocks.append(home)
            home.append((ri, seg))
            extended.add(id(home))
    blocks.sort(key=lambda b: (b[0][1].y0, b[0][1].x0))
    return blocks


# --- Label / value pairs --------------------------------------------------------------------------


def _split_colon_labels(page: Page, seg: Segment, ri: int) -> list[dict]:
    """'GSTIN: 27AA... State: Maharashtra (27)' -> two pairs, with word boxes."""
    words = seg.words
    pairs = []
    # Find label ends: words ending with ':' (or a lone ':' word).
    ends = [k for k, w in enumerate(words) if w.text.endswith(":")]
    if not ends:
        return pairs
    starts = []
    for e in ends:
        # The label is the run of alphabetic-ish words before the colon, at most 4 words,
        # and never the value of the previous label.
        s = e
        while s - 1 >= 0 and e - (s - 1) < 4 and _label_word(words[s - 1].text):
            s -= 1
        starts.append(s)
    for n, (s, e) in enumerate(zip(starts, ends, strict=True)):
        label_words = words[s : e + 1]
        value_end = starts[n + 1] if n + 1 < len(starts) else len(words)
        value_words = words[e + 1 : value_end]
        if n + 1 < len(starts) and starts[n + 1] <= e:
            continue
        label = " ".join(w.text for w in label_words).rstrip(":").strip()
        if not re.search(r"[A-Za-z]", label):
            continue
        pairs.append(
            {
                "key": label,
                "value": " ".join(clean_token(w.text) for w in value_words),
                "row": ri,
                "key_box": page.box(label_words),
                "value_box": page.box(value_words) if value_words else None,
                "_value_x": value_words[0].x0 if value_words else None,
                "_label_words": label_words,
            }
        )
    return pairs


def _label_word(text: str) -> bool:
    """A word that can be part of a label: not a code, number or the end of another label."""
    if text.endswith(":") or is_number(text):
        return False
    return sum(ch.isdigit() for ch in text) <= 1


def _looks_like_label(text: str) -> bool:
    letters = sum(ch.isalpha() for ch in text)
    return letters >= 2 and letters >= 0.5 * len(text.replace(" ", "")) and len(text.split()) <= 6


def _fields(page: Page, rows: list[Row], table_rows: set[int]) -> list[dict]:
    fields = []
    for ri, row in enumerate(rows):
        if ri in table_rows:
            continue
        segs = row.segments
        for si, seg in enumerate(segs):
            pairs = _split_colon_labels(page, seg, ri)
            for p in pairs:
                if not p["value"]:
                    # "Invoice No:" with its value in the next column of the same row
                    if si + 1 < len(segs) and not segs[si + 1].text.endswith(":"):
                        nxt = segs[si + 1]
                        p["value"] = " ".join(clean_token(w.text) for w in nxt.words)
                        p["value_box"] = page.box(nxt.words)
                    else:
                        # "Bill To:" with the value on the lines below it
                        below = _lines_below(page, rows, ri, seg.x0, table_rows)
                        if below:
                            p["value"] = "\n".join(s.text for s in below)
                            p["value_box"] = page.box([w for s in below for w in s.words])
                if p["value"]:
                    fields.append(p)
        # "Taxable Value     16,200.00": a label segment followed by an amount segment
        for si in range(len(segs) - 1):
            left, right = segs[si], segs[si + 1]
            if ":" in left.text or not _looks_like_label(left.text):
                continue
            value = " ".join(clean_token(w.text) for w in right.words)
            if is_number(value.replace(" ", "")) or (AMOUNTISH_RE.search(value) and len(right.words) <= 2):
                fields.append(
                    {
                        "key": left.text,
                        "value": value,
                        "row": ri,
                        "key_box": page.box(left.words),
                        "value_box": page.box(right.words),
                    }
                )
    for f in fields:
        f.pop("_value_x", None)
        f.pop("_label_words", None)
        f["label"] = norm_label(f["key"])
    return fields


def _lines_below(page: Page, rows: list[Row], ri: int, x0: float, table_rows: set[int]) -> list[Segment]:
    out: list[Segment] = []
    last_y1 = rows[ri].y1
    for rj in range(ri + 1, min(ri + 7, len(rows))):
        if rj in table_rows:
            break
        seg = next((s for s in rows[rj].segments if abs(s.x0 - x0) < 2 * page.h), None)
        if seg is None or seg.y0 - last_y1 > 1.2 * page.h or ":" in " ".join(w.text for w in seg.words[:3]):
            break  # a gap, or the next label ("GSTIN: ...") starts
        out.append(seg)
        last_y1 = seg.y1
    return out


# --- Tables -----------------------------------------------------------------------------------------


def _header_cells(page: Page, row: Row) -> list[list[W]] | None:
    words = header_words()
    hits = sum(1 for w in row.words if w.text.lower().strip(":.") in words)
    if hits < 3 or hits < 0.6 * len(row.words):
        return None
    cells: list[list[W]] = [[row.words[0]]]
    for prev, cur in zip(row.words, row.words[1:], strict=False):
        # "GST %" and "Unit Price" stay together; separate headers have a clear gap.
        if cur.x0 - prev.x1 < 0.45 * page.h:
            cells[-1].append(cur)
        else:
            cells.append([cur])
    return cells if len(cells) >= 3 else None


def _tables(page: Page, rows: list[Row]) -> tuple[list[dict], set[int]]:
    tables = []
    used: set[int] = set()
    ri = 0
    while ri < len(rows):
        cells = _header_cells(page, rows[ri])
        if not cells:
            ri += 1
            continue
        header = [" ".join(w.text for w in c) for c in cells]
        centres = [((c[0].x0 + c[-1].x1) / 2) for c in cells]
        bounds = [
            (
                -1e9 if k == 0 else (cells[k - 1][-1].x1 + cells[k][0].x0) / 2,
                1e9 if k == len(cells) - 1 else (cells[k][-1].x1 + cells[k + 1][0].x0) / 2,
            )
            for k in range(len(cells))
        ]
        first_data_x = bounds[1][1] if len(bounds) > 2 else bounds[0][1]  # the "#"/description area
        body: list[list[str]] = []
        body_words: list[W] = []
        last_y1 = rows[ri].y1
        rj = ri + 1
        while rj < len(rows):
            row = rows[rj]
            if row.y0 - last_y1 > 2.5 * page.h:
                break
            if not any(w.x0 < first_data_x for w in row.words):
                break  # nothing in the item columns: totals below the table
            row_cells = [[] for _ in cells]

            def column_of(x, bounds=bounds):
                return next(k for k, (a, b) in enumerate(bounds) if a <= x < b)

            for seg in _split_segments(page, row.words):
                if all(is_number(clean_token(w.text)) for w in seg):
                    for w in seg:  # numbers are placed one by one ("10 1,250.00" is Qty + Rate)
                        row_cells[column_of(w.cx)].append(clean_token(w.text))
                else:  # text is left-aligned: its first word decides the column
                    row_cells[column_of(seg[0].x0 + 0.5 * page.h)].extend(clean_token(w.text) for w in seg)
            texts = [" ".join(c) for c in row_cells]
            has_number = any(is_number(t.replace(" ", "")) for t in texts if t)
            filled = sum(1 for t in texts if t)
            if not has_number and filled <= 2 and body:
                # A wrapped description line: add it to the cell above.
                for k, t in enumerate(texts):
                    if t:
                        body[-1][k] = (body[-1][k] + " " + t).strip()
            elif filled >= 2 and has_number:
                body.append(texts)
            else:
                break
            body_words.extend(row.words)
            used.add(rj)
            last_y1 = row.y1
            rj += 1
        if body:
            used.add(ri)
            tables.append(
                {
                    "box": page.box(rows[ri].words + body_words),
                    "header": header,
                    "header_labels": [norm_label(h) for h in header],
                    "column_centres": [round(c / page.width, 5) for c in centres],
                    "rows": body,
                }
            )
        ri = max(rj, ri + 1)
    return tables, used


# --- Public API ------------------------------------------------------------------------------------------


def analyse_words(words: list[dict], width: float, height: float) -> dict:
    page = Page(words, width, height)
    rows = _rows(page)
    tables, table_rows = _tables(page, rows)
    fields = _fields(page, rows, table_rows)
    blocks = _blocks(page, rows, table_rows)
    lines = [
        {
            "text": " ".join(clean_token(w.text) for w in r.words),
            "box": page.box(r.words),
            "words": [w.i for w in r.words],
            "segments": [s.text for s in r.segments],
        }
        for r in rows
    ]
    return {
        "version": LAYOUT_VERSION,
        "lines": lines,
        "blocks": sorted(
            [
                {
                    "kind": "text",
                    "box": page.box([w for _, s in b for w in s.words]),
                    "text": "\n".join(s.text for _, s in b),
                }
                for b in blocks
            ]
            + [{"kind": "table", "box": t["box"], "text": " | ".join(t["header"])} for t in tables],
            key=lambda b: (b["box"][1], b["box"][0]),
        ),
        "fields": fields,
        "tables": tables,
        "ignored": page.ignored,
    }


def analyse_text(text: str) -> dict:
    """Email text: no positions, so use the text itself ('Label: value' and 'a | b | c' rows)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    fields = []
    tables = []
    current: list[list[str]] | None = None
    for n, line in enumerate(lines):
        if " | " in line:
            cells = [c.strip() for c in line.split(" | ")]
            if current is None:
                current = [cells]
                tables.append(
                    {
                        "box": None,
                        "header": cells,
                        "header_labels": [norm_label(c) for c in cells],
                        "column_centres": [],
                        "rows": [],
                    }
                )
            else:
                tables[-1]["rows"].append(cells)
                if len(cells) == 2 and _looks_like_label(cells[0]) and AMOUNTISH_RE.search(cells[1]):
                    fields.append(
                        {
                            "key": cells[0],
                            "value": cells[1],
                            "row": n,
                            "key_box": None,
                            "value_box": None,
                            "label": norm_label(cells[0]),
                        }
                    )
            continue
        current = None
        for m in re.finditer(
            r"([A-Za-z#][A-Za-z0-9 .&/#()'-]{0,40}?)\s*:\s*([^:]+?)(?=\s+[A-Za-z#][A-Za-z0-9 .&/#()'-]{0,40}?\s*:|$)",
            line,
        ):
            key, value = m.group(1).strip(), m.group(2).strip()
            if value:
                fields.append(
                    {"key": key, "value": value, "row": n, "key_box": None, "value_box": None, "label": norm_label(key)}
                )
    # A one-row "table" is just a line with pipes, not a table.
    tables = [t for t in tables if t["rows"]]
    return {
        "version": LAYOUT_VERSION,
        "lines": [{"text": line, "box": None, "words": [], "segments": [line]} for line in lines],
        "blocks": [],
        "fields": fields,
        "tables": tables,
        "ignored": [],
    }
