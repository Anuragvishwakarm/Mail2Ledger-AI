"""
Mail2Ledger accuracy evaluation (milestone L1).

Reads every sample in evaluation/samples/answer_key.json with the CURRENT app reading code
(read-only: no database, no Gmail, nothing is saved in the app), then extracts the values
twice:

    app       today's extraction rules (the production code, unchanged)  = BEFORE
    proposed  evaluation/proposed_rules.py (experiment, not in the app)   = AFTER

and compares both with the answer key. Each score is reported separately, and every
failure on a scan or photo is marked as caused by OCR or by the extraction rules.

Run from the project folder, with the backend virtual environment active:

    python evaluation/evaluate.py                     # all samples
    python evaluation/evaluate.py --only de uk        # some folders only
    python evaluation/evaluate.py --label my-laptop   # name used for the report files
    python evaluation/evaluate.py --reco-arch parseq  # pick the OCR text model (for L2 tests)

The functions at the top need no Django, so tests can import them directly.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import statistics
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SAMPLES = HERE / "samples"
REPORTS = HERE / "reports"
sys.path.insert(0, str(HERE))

import language_detect
import ocr_engines
import proposed_rules
import taxid_checks

RULE_SETS = ("app", "proposed")
KEY_FIELDS = (
    "number",
    "date",
    "due_date",
    "seller_name",
    "buyer_name",
    "subtotal",
    "total",
)
CATEGORIES = ("key_fields", "currency", "country", "tax_lines", "tax_ids", "line_items")

# --- Text metrics -----------------------------------------------------------------------------


def norm_text(text: str) -> str:
    """Unicode NFC, one space between words, no blank lines. Case is kept."""
    text = unicodedata.normalize("NFC", text or "")
    return " ".join(text.split())


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb))
            )
        previous = current
    return previous[-1]


def cer(reference: str, read: str) -> float:
    """Character error rate: edits needed / length of the reference (0 = perfect)."""
    ref, hyp = norm_text(reference), norm_text(read)
    if not ref:
        return 0.0 if not hyp else 1.0
    return levenshtein(ref, hyp) / len(ref)


WORD_EDGE = re.compile(r"^[^\w€£$%]+|[^\w€£$%]+$")


def words_of(text: str) -> list[str]:
    out = []
    for w in norm_text(text).split(" "):
        w = WORD_EDGE.sub("", w)
        if w:
            out.append(w)
    return out


def word_recall(reference: str, read: str) -> float:
    """Share of reference words (counted with repeats) that also appear, exactly, in the read text."""
    ref = words_of(reference)
    if not ref:
        return 1.0
    pool: dict[str, int] = {}
    for w in words_of(read):
        pool[w] = pool.get(w, 0) + 1
    hits = 0
    for w in ref:
        if pool.get(w, 0) > 0:
            pool[w] -= 1
            hits += 1
    return hits / len(ref)


def accented_words(text: str) -> list[str]:
    return [w for w in words_of(text) if any(ord(c) > 127 and c.isalpha() for c in w)]


def accent_recall(reference: str, read: str) -> float | None:
    """Like word_recall, but only for words with letters such as ä ö ü ß é è ç."""
    ref = accented_words(reference)
    if not ref:
        return None
    return word_recall(" ".join(ref), read)


def must_read_hits(must: list[str], read: str) -> list[str]:
    """The must-read strings that were found (exact, case kept, spaces ignored)."""
    squashed = norm_text(read).replace(" ", "")
    return [m for m in must if m.replace(" ", "") in squashed]


# --- Comparing values -------------------------------------------------------------------------


def same_text(a, b) -> bool:
    def squash(x):
        return re.sub(r"[\s.\-/]", "", unicodedata.normalize("NFC", str(x))).upper()

    if a in (None, "") or b in (None, ""):
        return False
    return squash(a) == squash(b)


def same_amount(expected, found, tolerance: float = 0.01) -> bool:
    if expected is None or found is None:
        return False
    try:
        return abs(float(expected) - float(found)) <= tolerance
    except (TypeError, ValueError):
        return False


def same_name(expected: str | None, found: str | None) -> bool:
    """Company names: same text, ignoring case, spaces and punctuation. Accents must be right."""
    if not expected or not found:
        return False

    def squash(x):
        return re.sub(r"[^\wÀ-ÿ&]", "", unicodedata.normalize("NFC", x)).lower()

    return squash(expected) == squash(found)


def from_app(d: dict) -> dict:
    """Today's app output -> the common shape used for scoring."""

    def tid(v):
        return {"value": v} if v else None

    return {
        "number": d.get("number"),
        "date": d.get("date"),
        "due_date": d.get("due_date"),
        "seller_name": d.get("seller_name"),
        "buyer_name": d.get("buyer_name"),
        "seller_tax_id": tid(d.get("seller_tax_id") or d.get("seller_gstin")),
        "buyer_tax_id": tid(d.get("buyer_tax_id") or d.get("buyer_gstin")),
        "subtotal": d.get("taxable_value"),
        "total": d.get("total"),
        "currency": d.get("currency"),
        # Since L4 the app keeps a list of tax lines; older versions only had the Indian columns.
        "tax_lines": d["tax_lines"]
        if "tax_lines" in d
        else [
            {"type": k.upper(), "rate": None, "amount": d[k]}
            for k in ("cgst", "sgst", "igst", "cess")
            if d.get(k) is not None
        ],
        "line_items": [{"amount": i.get("amount")} for i in d.get("line_items") or []],
    }


def score(expected: dict, found: dict) -> dict:
    """
    -> {category: {item: {"expected", "found", "ok"}}}. Categories: key_fields, currency,
    tax_lines, tax_ids, line_items. Items the answer key leaves empty are skipped.
    """
    fields = expected.get("fields", {})
    out: dict[str, dict] = {c: {} for c in CATEGORIES}

    for key in KEY_FIELDS:
        want = (fields.get(key) or {}).get("value")
        if want in (None, ""):
            continue
        got = found.get(key)
        if key in ("subtotal", "total"):
            ok = same_amount(want, got)
        elif key.endswith("_name"):
            ok = same_name(want, got)
        else:
            ok = same_text(want, got)
        out["key_fields"][key] = {"expected": want, "found": got, "ok": ok}

    if expected.get("country"):
        out["country"]["country"] = {
            "expected": expected["country"],
            "found": found.get("country"),
            "ok": expected["country"] == found.get("country"),
        }
    out["currency"]["currency"] = {
        "expected": expected.get("currency"),
        "found": found.get("currency"),
        "ok": expected.get("currency") == found.get("currency"),
    }

    unused = list(found.get("tax_lines") or [])
    for n, line in enumerate(expected.get("tax_lines") or [], start=1):
        match = None
        for cand in unused:
            rate_ok = (
                line.get("rate") is None
                or cand.get("rate") is None
                or same_amount(line["rate"], cand["rate"])
            )
            if (
                cand.get("type") == line["type"]
                and rate_ok
                and same_amount(line["amount"], cand.get("amount"))
            ):
                match = cand
                break
        if match:
            unused.remove(match)
        label = (
            f"{line['type']} {line['rate']}%"
            if line.get("rate") is not None
            else line["type"]
        )
        out["tax_lines"][f"{n}. {label}"] = {
            "expected": line["amount"],
            "found": match.get("amount") if match else None,
            "ok": match is not None,
        }

    for side in ("seller_tax_id", "buyer_tax_id"):
        want = fields.get(side) or {}
        if not want.get("value"):
            continue
        got = (found.get(side) or {}).get("value")
        status = taxid_checks.check(want["type"], got) if got else None
        out["tax_ids"][side] = {
            "expected": want["value"],
            "found": got,
            "ok": same_text(want["value"], got),
            "type": want["type"],
            "format": status["format"] if status else None,
            "checksum": status["checksum"] if status else None,
            "official": "not_checked",
        }

    want_items = (
        len(expected["line_items"])
        if "line_items" in expected
        else expected.get("line_items_count")
    )
    if want_items:
        got_items = found.get("line_items") or []
        out["line_items"]["count"] = {
            "expected": want_items,
            "found": len(got_items),
            "ok": want_items == len(got_items),
        }
    return out


def attribute(file_score: dict, twin_score: dict | None, kind: str) -> dict:
    """
    Mark each failed item with its cause:
      rules - it also fails on the digital PDF (exact text), so the extraction rules are wrong
      ocr   - it works on the digital PDF but fails on the scan/photo, so OCR misread the text
    """
    causes = {}
    for cat, items in file_score.items():
        for item, r in items.items():
            if r["ok"]:
                continue
            if kind == "digital_pdf" or twin_score is None:
                causes[f"{cat}.{item}"] = "rules"
            else:
                twin_ok = twin_score.get(cat, {}).get(item, {}).get("ok", False)
                causes[f"{cat}.{item}"] = "ocr" if twin_ok else "rules"
    return causes


# --- Reading with the app code (needs Django) --------------------------------------------------


def setup_django(settings_module: str, reco_arch: str | None) -> None:
    sys.path.insert(0, str(ROOT / "backend"))
    os.chdir(
        ROOT / "backend"
    )  # so the app finds backend/.env and backend/data like runserver does
    if reco_arch:
        os.environ["OCR_RECO_ARCH"] = reco_arch
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module)
    import django

    django.setup()


def _current_engine():
    from apps.documents.reading import ocr

    return ocr._engine


def read_file(path: Path, kind: str) -> tuple[list, str, float]:
    """-> (pages with layout, full text, seconds). Nothing is saved. Word confidences are in pages[i]["words"]."""
    from apps.documents import jobs
    from apps.documents.reading.ocr import read_with_ocr
    from apps.documents.reading.pdf_text import read_pdf
    from django.conf import settings

    data = path.read_bytes()
    start = time.perf_counter()
    if kind == "digital_pdf":
        pages, _count, has_text = read_pdf(data, settings.DOCUMENT_MAX_PAGES)
        method = "pdf_text"
        if not has_text:
            raise RuntimeError(
                f"{path.name}: expected a digital PDF but it has no text"
            )
    else:
        pages = read_with_ocr(
            data,
            "pdf" if path.suffix.lower() == ".pdf" else "image",
            settings.DOCUMENT_MAX_PAGES,
        )
        method = "ocr"
    out = []
    for p in pages:
        words = [w.as_json() for w in p.words]
        out.append(
            {
                "page_number": p.page_number,
                "text": p.text,
                "words": words,
                "layout": jobs.page_layout(method, p.text, words, p.width, p.height),
            }
        )
    seconds = time.perf_counter() - start  # reading + layout, like the app does it
    return out, "\n".join(p.text for p in pages), seconds


def peak_ram_mb() -> float | None:
    """Highest RAM this process used so far, in MB (no extra packages needed)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        try:
            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            psapi = ctypes.WinDLL("psapi")
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(Counters),
                wintypes.DWORD,
            ]
            if psapi.GetProcessMemoryInfo(
                kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
            ):
                return round(counters.PeakWorkingSetSize / 1e6, 1)
        except OSError:
            return None
        return None
    try:
        import resource  # Linux / macOS

        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / 1024 if sys.platform != "darwin" else kb / 1e6, 1)
    except ImportError:
        return None


# --- Running everything --------------------------------------------------------------------


def evaluate(key: dict, only: list[str] | None) -> dict:
    from apps.documents import extraction as app_rules

    results: dict[str, dict] = {}
    twin_text: dict[str, str] = {}
    ordered = sorted(
        key.items(), key=lambda kv: kv[1]["kind"] != "digital_pdf"
    )  # twins first
    for name, expected in ordered:
        if only and name.split("/")[0] not in only:
            continue
        pages, text, seconds = read_file(SAMPLES / name, expected["kind"])
        if expected["kind"] == "digital_pdf":
            twin_text[name] = text
        row = {
            "kind": expected["kind"],
            "language": expected["language"],
            "country": expected["country"],
            "heldout": bool(expected.get("heldout")),
            "heldout_set": expected.get("heldout_set"),
            "purpose": expected["purpose"],
            "twin": expected.get("twin"),
            "pages": len(pages),
            "seconds": round(seconds, 2),
            "seconds_per_page": round(seconds / max(len(pages), 1), 2),
        }
        engine = _current_engine()
        if hasattr(engine, "upgrades"):
            row["accent_upgrades"] = [
                f"{u[0]} -> {u[1]} ({u[2]}/{u[3]})" for u in engine.upgrades
            ]
            row["accent_upgrades_not_used"] = [
                f"{u[0]} -> {u[1]} ({u[2]}/{u[3]})" for u in engine.rejected
            ]
            engine.upgrades.clear()
            engine.rejected.clear()
        row["language_detected"] = language_detect.detect_all(
            text
        )  # a hint only, never the country
        conf = [w["c"] for p in pages for w in p["words"]]
        if conf and expected["kind"] != "digital_pdf":
            row["mean_confidence"] = round(
                statistics.fmean(conf), 4
            )  # shown only, never used as accuracy
        must = expected.get("must_read") or []
        hits = must_read_hits(must, text)
        row["must_read"] = {
            "found": len(hits),
            "total": len(must),
            "missing": [m for m in must if m not in hits],
        }
        twin = expected.get("twin")
        if twin and twin in twin_text:
            acc = accent_recall(twin_text[twin], text)
            row["ocr"] = {
                "char_accuracy": round(1 - cer(twin_text[twin], text), 4),
                "word_accuracy": round(word_recall(twin_text[twin], text), 4),
                "accented_word_accuracy": None if acc is None else round(acc, 4),
            }
        if "extraction" in expected["purpose"]:
            row["rules"] = {}
            for rule_set in RULE_SETS:
                about = {}
                if rule_set != "app":
                    found = proposed_rules.extract(pages)
                elif hasattr(
                    app_rules, "extract_all"
                ):  # L3 and later: country, yellow marks
                    data, about = app_rules.extract_all(pages)
                    found = from_app(data) | {"country": about.get("country")}
                else:
                    found = from_app(app_rules.extract(pages))
                row["rules"][rule_set] = {
                    "score": score(expected, found),
                    "warnings": found.get("warnings", []),
                    "country": found.get("country"),
                    "uncertain": about.get("uncertain", {}),
                    "language": about.get("language"),
                }
        results[name] = row
        print(
            f"  {name:42s} {row['seconds']:6.2f}s  must-read {len(hits)}/{len(must)}",
            flush=True,
        )

    for row in results.values():  # causes need the twin's result
        for rule_set, r in row.get("rules", {}).items():
            twin_row = results.get(row["twin"]) if row["twin"] else None
            twin_score = (
                twin_row["rules"][rule_set]["score"]
                if twin_row and "rules" in twin_row
                else None
            )
            r["causes"] = attribute(r["score"], twin_score, row["kind"])
    return dict(sorted(results.items()))


def tally(rows: list[dict], rule_set: str, category: str) -> list[int]:
    ok = total = 0
    for r in rows:
        items = r.get("rules", {}).get(rule_set, {}).get("score", {}).get(category, {})
        total += len(items)
        ok += sum(1 for v in items.values() if v["ok"])
    return [ok, total]


def causes_of(rows: list[dict], rule_set: str) -> dict[str, int]:
    out = {"ocr": 0, "rules": 0}
    for r in rows:
        for cause in r.get("rules", {}).get(rule_set, {}).get("causes", {}).values():
            out[cause] += 1
    return out


COUNTRY_NAMES = {
    "IN": "India",
    "DE": "Germany",
    "GB": "UK",
    "AT": "Austria",
    "CA": "Canada",
    "FR": "France",
}


def group_name(r: dict) -> str:
    if r.get("heldout_set"):
        return f"{COUNTRY_NAMES[r['country']]} new test ({r['heldout_set']})"
    return COUNTRY_NAMES[r["country"]] + (" held-out" if r["heldout"] else "")


def summarise(results: dict) -> dict:
    groups: dict[str, list] = {}
    for r in results.values():
        groups.setdefault(group_name(r), []).append(r)
    summary: dict = {"ocr": {}, "extraction": {}, "causes": {}}

    def avg(values):
        values = [v for v in values if v is not None]
        return round(statistics.fmean(values), 4) if values else None

    for g, rows in groups.items():
        scans = [r for r in rows if r["kind"] != "digital_pdf"]
        if scans:
            summary["ocr"][g] = {
                "files": len(scans),
                "char_accuracy": avg(
                    r.get("ocr", {}).get("char_accuracy") for r in scans
                ),
                "word_accuracy": avg(
                    r.get("ocr", {}).get("word_accuracy") for r in scans
                ),
                "accented_word_accuracy": avg(
                    r.get("ocr", {}).get("accented_word_accuracy") for r in scans
                ),
                "must_read": [
                    sum(r["must_read"]["found"] for r in scans),
                    sum(r["must_read"]["total"] for r in scans),
                ],
                "mean_confidence": avg(r.get("mean_confidence") for r in scans),
                "seconds_per_page": avg(r["seconds_per_page"] for r in scans),
            }
        for part, subset in (
            ("digital PDF", [r for r in rows if r["kind"] == "digital_pdf"]),
            ("scan/photo", scans),
        ):
            subset = [r for r in subset if "rules" in r]
            if subset:
                summary["extraction"][f"{g}, {part}"] = {
                    rule_set: {cat: tally(subset, rule_set, cat) for cat in CATEGORIES}
                    for rule_set in RULE_SETS
                }
        if any("rules" in r for r in rows):
            summary["causes"][g] = {
                rule_set: causes_of(rows, rule_set) for rule_set in RULE_SETS
            }
    digital = [
        r["seconds_per_page"] for r in results.values() if r["kind"] == "digital_pdf"
    ]
    scans = [
        r["seconds_per_page"] for r in results.values() if r["kind"] != "digital_pdf"
    ]
    summary["speed"] = {
        "digital_seconds_per_page": avg(digital),
        "scan_seconds_per_page": avg(scans),
        "scan_slowest_seconds": max(scans) if scans else None,
    }
    rows = [r for r in results.values() if "rules" in r]
    summary["overall"] = {}
    for rule_set in RULE_SETS:
        summary["overall"][rule_set] = {
            cat: tally(rows, rule_set, cat) for cat in CATEGORIES
        }
        summary["overall"][rule_set]["causes"] = causes_of(rows, rule_set)
    summary["language"] = {}
    for detector in ("langdetect", "lingua"):
        answered = [
            r
            for r in results.values()
            if (r.get("language_detected") or {}).get(detector)
        ]
        ok = sum(
            1 for r in answered if r["language_detected"][detector] == r["language"]
        )
        summary["language"][detector] = [ok, len(results)] if answered else None
    return summary


# --- Report ----------------------------------------------------------------------------------

SHORT_NAMES = {
    "key_fields": "Important fields",
    "currency": "Currency",
    "country": "Country",
    "tax_lines": "Tax lines",
    "tax_ids": "Tax IDs",
    "line_items": "Line items",
}
CATEGORY_NAMES = {
    "key_fields": "Important fields (number, dates, seller, buyer, subtotal, total)",
    "currency": "Currency (ISO code)",
    "country": "Country (from evidence, never from language)",
    "tax_lines": "Tax lines (type + rate + amount)",
    "tax_ids": "Tax IDs read correctly",
    "line_items": "Line item count",
}


def pct(v) -> str:
    return "-" if v is None else f"{v * 100:.1f}%"


def frac(pair) -> str:
    ok, total = pair
    if not total:
        return "-"
    return f"{ok}/{total} ({ok / total * 100:.0f}%)"


def _cell(v: dict, cause: str | None) -> str:
    f = v["found"]
    shown = "-" if f in (None, "") else str(f).replace("|", "/").replace("\n", " ")
    return f"✓ {shown}" if v["ok"] else f"✗ {shown} *({cause or 'rules'})*"


def write_markdown(report: dict, path: Path) -> None:
    m, s = report["machine"], report["summary"]
    lines = [
        f"# Accuracy report: {report['label']}",
        "",
        f"Run {report['run_at']} on {m['system']} ({m['cpu']}, {m['cpus']} CPUs), Python {m['python']}.",
        f"OCR engine: {report['ocr_engine']}. App extraction rules version: {report['extraction_version']}.",
        "",
        "- **App** = the app's own extraction rules in this version (since L3: language files and country rules).",
        "- **L1 proposed** = the L1 experiment in `evaluation/proposed_rules.py` (tested here only, not in the app).",
        "- Both use exactly the same text from the same OCR / PDF reading.",
        "- **Held-out** invoices were made after the proposed rules were written, with other wording and",
        "  layout, to check that the rules were not just fitted to the first samples.",
        "",
        "## 1. Overall",
        "",
        "| Score | App | L1 proposed |",
        "|---|---|---|",
    ]
    for cat, label in CATEGORY_NAMES.items():
        lines.append(
            f"| {label} | {frac(s['overall']['app'][cat])} | {frac(s['overall']['proposed'][cat])} |"
        )
    ca, cp = s["overall"]["app"]["causes"], s["overall"]["proposed"]["causes"]
    lines.append(
        f"| Failures caused by extraction rules | {ca['rules']} | {cp['rules']} |"
    )
    lines.append(f"| Failures caused by OCR | {ca['ocr']} | {cp['ocr']} |")

    lines += [
        "",
        "## 2. OCR text accuracy (scans and photos compared with the digital PDF text)",
        "",
        "OCR confidence is not used as an accuracy score. These numbers compare the OCR text with the real text.",
        "",
        "| Group | Files | Character accuracy | Word accuracy | Accented words (ä ö ü ß é …) | Must-read values |",
        "|---|---|---|---|---|---|",
    ]
    for g, o in s["ocr"].items():
        lines.append(
            f"| {g} | {o['files']} | {pct(o['char_accuracy'])} | {pct(o['word_accuracy'])} | "
            f"{pct(o['accented_word_accuracy'])} | {o['must_read'][0]}/{o['must_read'][1]} |"
        )

    lines += [
        "",
        "## 3. Extraction by country and file type (App → L1 proposed)",
        "",
        "| Group | " + " | ".join(SHORT_NAMES[c] for c in CATEGORY_NAMES) + " |",
        "|---|" + "---|" * len(CATEGORY_NAMES),
    ]
    for g, e in s["extraction"].items():
        cells = [
            f"{frac(e['app'][c])} → {frac(e['proposed'][c])}" for c in CATEGORY_NAMES
        ]
        lines.append(f"| {g} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "## 4. What caused the failures",
        "",
        "*Rules* = the value is also wrong on the digital PDF, whose text is exact, so the extraction rules are at fault.",
        "*OCR* = the value is right on the digital PDF but wrong on the scan/photo, so OCR misread it.",
        "",
        "| Group | App: rules | App: OCR | L1 proposed: rules | L1 proposed: OCR |",
        "|---|---|---|---|---|",
    ]
    for g, c in s["causes"].items():
        lines.append(
            f"| {g} | {c['app']['rules']} | {c['app']['ocr']} | {c['proposed']['rules']} | {c['proposed']['ocr']} |"
        )

    lines += [
        "",
        "## 5. Tax ID validation",
        "",
        "Format and checksum are checked offline. **Official registration is not checked** (it would send the ID",
        "to a government service). See `TAX_ID_VALIDATION.md`.",
        "",
        "| Tax ID in the answer key | Type | Format | Checksum | Official |",
        "|---|---|---|---|---|",
    ]
    for value, (id_type, st) in sorted(report["tax_id_key"].items()):
        lines.append(
            f"| {value} | {id_type} | {'OK' if st['format'] else 'wrong'} | "
            f"{'OK' if st['checksum'] else 'wrong'} | not checked |"
        )

    sp = s["speed"]
    ram = report["peak_ram_mb"]
    lines += [
        "",
        "## 5b. Language detection (a hint only, never used to decide the country)",
        "",
    ]
    for detector, res in s.get("language", {}).items():
        lines.append(f"- {detector}: " + (frac(res) if res else "not installed"))
    lines += [
        "",
        "## 6. Speed and memory",
        "",
        f"- Loading the OCR models (once): {report['model_load_seconds']} s",
        f"- Digital PDF: {sp['digital_seconds_per_page']} s per page",
        f"- Scan / photo (OCR): {sp['scan_seconds_per_page']} s per page on average, slowest {sp['scan_slowest_seconds']} s",
        f"- Peak RAM of the whole run: {ram if ram is not None else '-'} MB",
        f"- Total run time: {report['total_seconds']} s",
        "",
        "## 7. Each file",
        "",
    ]
    for name, r in report["results"].items():
        bits = [r["kind"], f"{r['seconds']} s"]
        if "ocr" in r:
            o = r["ocr"]
            bits.append(
                f"characters {pct(o['char_accuracy'])}, words {pct(o['word_accuracy'])}"
            )
            if o["accented_word_accuracy"] is not None:
                bits.append(f"accented words {pct(o['accented_word_accuracy'])}")
        bits.append(f"must-read {r['must_read']['found']}/{r['must_read']['total']}")
        lines += [
            f"### {name}{' (held-out)' if r['heldout'] else ''}",
            "",
            "; ".join(bits) + ".",
        ]
        if r.get("accent_upgrades"):
            lines.append(
                "Accents added by the combined engine: "
                + ", ".join(r["accent_upgrades"])
            )
        if r.get("accent_upgrades_not_used"):
            lines.append(
                "Accent candidates NOT used (too few in this document): "
                + ", ".join(r["accent_upgrades_not_used"])
            )
        if r["must_read"]["missing"]:
            lines.append(
                "OCR did not read: "
                + ", ".join(f"`{x}`" for x in r["must_read"]["missing"])
            )
        if "rules" in r and r["rules"]["app"].get("uncertain"):
            lines.append(
                "Marked yellow by the app (please check): "
                + "; ".join(
                    f"{k}: {v}" for k, v in r["rules"]["app"]["uncertain"].items()
                )
            )
        if "rules" in r:
            a, p = r["rules"]["app"], r["rules"]["proposed"]
            lines += [
                "",
                "| Item | Expected | App | L1 proposed |",
                "|---|---|---|---|",
            ]
            for cat in CATEGORIES:
                for item, va in a["score"][cat].items():
                    vp = p["score"][cat][item]
                    k = f"{cat}.{item}"
                    label = (
                        item
                        if cat in ("key_fields", "tax_ids", "currency")
                        else f"{cat.replace('_', ' ')}: {item}"
                    )
                    lines.append(
                        f"| {label} | {va['expected']} | {_cell(va, a['causes'].get(k))} | "
                        f"{_cell(vp, p['causes'].get(k))} |"
                    )
            for side, t in p["score"]["tax_ids"].items():
                if t["found"]:
                    checksum = (
                        "OK"
                        if t["checksum"]
                        else ("wrong" if t["checksum"] is False else "not tried")
                    )
                    lines.append(
                        f"\nL1 proposed, {side} `{t['found']}`: format {'OK' if t['format'] else 'wrong'}, "
                        f"checksum {checksum}, official registration not checked."
                    )
            if p["warnings"]:
                lines.append("\nL1 proposed, warnings: " + "; ".join(p["warnings"]))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Mail2Ledger accuracy evaluation (read-only)"
    )
    parser.add_argument(
        "--only", nargs="*", help="sample folders to run, e.g. de uk ca fr india"
    )
    parser.add_argument(
        "--label", default=None, help="report name (default: report-<OCR model>)"
    )
    parser.add_argument(
        "--reco-arch",
        default=None,
        help="OCR text model name (default: the app setting)",
    )
    parser.add_argument(
        "--settings", default="config.settings.dev", help="Django settings module"
    )
    parser.add_argument(
        "--ocr",
        default="current",
        choices=ocr_engines.ENGINES,
        help="OCR engine to test (L2 side-by-side)",
    )
    args = parser.parse_args(argv)

    key = json.loads((SAMPLES / "answer_key.json").read_text(encoding="utf-8"))
    setup_django(args.settings, args.reco_arch)
    from apps.documents import extraction as app_rules

    label = args.label or f"report-{args.ocr}"
    print(f"Loading the {args.ocr} OCR engine ...", flush=True)
    start = time.perf_counter()
    engine = ocr_engines.use(
        args.ocr
    )  # load the OCR models once, so the first file's time is fair
    model_load = round(time.perf_counter() - start, 1)
    print(f"Evaluating with {engine} ...", flush=True)
    results = evaluate(key, args.only)

    tax_id_key = {}
    for e in key.values():
        for side in ("seller_tax_id", "buyer_tax_id"):
            v = e["fields"].get(side) or {}
            if v.get("value"):
                tax_id_key[v["value"]] = (
                    v["type"],
                    taxid_checks.check(v["type"], v["value"]),
                )

    report = {
        "label": label,
        "run_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "ocr_engine": engine,
        "ocr_name": args.ocr,
        "ocr_characters": ocr_engines.vocab_has(args.ocr, "äöüßÄÖÜéèàçœ€£₹$"),
        "extraction_version": getattr(app_rules, "EXTRACTION_VERSION", None),
        "machine": {
            "system": f"{platform.system()} {platform.release()}",
            "cpu": platform.processor() or platform.machine(),
            "cpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "model_load_seconds": model_load,
        "total_seconds": round(time.perf_counter() - start, 1),
        "peak_ram_mb": peak_ram_mb(),
        "tax_id_key": tax_id_key,
        "summary": summarise(results),
        "results": results,
    }
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{label}.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_markdown(report, REPORTS / f"{label}.md")
    print(f"Report: evaluation/reports/{label}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
