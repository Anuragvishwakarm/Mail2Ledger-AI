"""
L2 side-by-side OCR benchmark. NOT part of the app; it changes nothing in the app.

Runs evaluate.py once per OCR engine, each in its own Python process (so the RAM numbers are
fair), then writes evaluation/reports/L2-comparison.md with:
  - OCR accuracy per language (characters, words, accented words, must-read values)
  - extraction results with each engine (today's app rules and the proposed rules)
  - speed per page and peak RAM, compared with the current engine
  - the L2 pass rule, checked engine by engine

    python evaluation/ocr_benchmark.py                      # all engines
    python evaluation/ocr_benchmark.py --engines current combined
    python evaluation/ocr_benchmark.py --compare-only       # rebuild the comparison from saved runs
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"
sys.path.insert(0, str(HERE))

import ocr_engines

ENGLISH = ("UK", "UK held-out", "Canada", "India")
OTHER = ("Germany", "Germany held-out", "France")
# Pass rule from the plan: as accurate as today on English and Indian samples, clearly better
# on German and French. "As accurate" allows 0.2 points of rounding noise on character/word scores.
TOLERANCE = 0.002


def run(engine: str, label: str, settings: str) -> None:
    cmd = [
        sys.executable,
        str(HERE / "evaluate.py"),
        "--ocr",
        engine,
        "--label",
        label,
        "--settings",
        settings,
    ]
    print(f"\n=== {engine} ===", flush=True)
    subprocess.run(cmd, check=True)


def load(label: str) -> dict:
    return json.loads((REPORTS / f"{label}.json").read_text(encoding="utf-8"))


def pct(v) -> str:
    return "-" if v is None else f"{v * 100:.1f}%"


def frac(pair) -> str:
    ok, total = pair
    return "-" if not total else f"{ok}/{total} ({ok / total * 100:.0f}%)"


def ratio(new, old) -> str:
    if not new or not old:
        return "-"
    return f"{new / old:.2f}×"


def verdict(base: dict, other: dict) -> list[tuple[str, bool, str]]:
    """The L2 pass rule, item by item: (check, passed, detail)."""
    checks = []
    bo, oo = base["summary"]["ocr"], other["summary"]["ocr"]
    for g in ENGLISH:
        if g not in bo:
            continue
        for k in ("char_accuracy", "word_accuracy"):
            ok = (oo[g][k] or 0) >= (bo[g][k] or 0) - TOLERANCE
            checks.append(
                (
                    f"{g}: {k.replace('_', ' ')} not lower",
                    ok,
                    f"{pct(bo[g][k])} → {pct(oo[g][k])}",
                )
            )
        ok = oo[g]["must_read"][0] >= bo[g]["must_read"][0]
        checks.append(
            (
                f"{g}: must-read values not lower",
                ok,
                f"{bo[g]['must_read']} → {oo[g]['must_read']}",
            )
        )
    for g in OTHER:
        if g not in bo:
            continue
        b_acc, o_acc = (
            bo[g]["accented_word_accuracy"] or 0,
            oo[g]["accented_word_accuracy"] or 0,
        )
        checks.append(
            (
                f"{g}: accented words clearly better (+5 points or more)",
                o_acc > b_acc + 0.05,
                f"{pct(b_acc)} → {pct(o_acc)}",
            )
        )
    for rule_set in ("app", "proposed"):
        b = base["summary"]["overall"][rule_set]
        o = other["summary"]["overall"][rule_set]
        for cat in ("key_fields", "currency", "tax_lines", "tax_ids", "line_items"):
            ok = o[cat][0] >= b[cat][0]
            checks.append(
                (
                    f"Extraction ({rule_set} rules): {cat.replace('_', ' ')} not lower",
                    ok,
                    f"{frac(b[cat])} → {frac(o[cat])}",
                )
            )
    return checks


def write(labels: dict[str, str]) -> Path:
    runs = {
        e: load(lbl) for e, lbl in labels.items() if (REPORTS / f"{lbl}.json").exists()
    }
    if "current" not in runs:
        raise SystemExit(
            "The current engine's run is missing; run without --compare-only first."
        )
    engines = list(runs)
    base = runs["current"]
    m = base["machine"]
    L = [
        "# L2: OCR engines side by side",
        "",
        f"Machine: {m['system']} ({m['cpu']}, {m['cpus']} CPUs), Python {m['python']}.",
        "",
    ]
    for e in engines:
        L.append(f"- **{e}**: {runs[e]['ocr_engine']}")
    L += [
        "",
        "Nothing in the app was changed. Each engine ran in its own process on the same samples.",
        "OCR confidence is shown for information only; it is never used as an accuracy score.",
        "",
        "## 1. OCR accuracy per language (scans and photos vs. the real text)",
        "",
        "| Group | Score | " + " | ".join(engines) + " |",
        "|---|---|" + "---|" * len(engines),
    ]
    for g in base["summary"]["ocr"]:
        for key, name in (
            ("char_accuracy", "Characters"),
            ("word_accuracy", "Words"),
            ("accented_word_accuracy", "Accented words"),
            ("must_read", "Must-read values"),
            ("mean_confidence", "Mean confidence (info)"),
        ):
            vals = []
            for e in engines:
                v = runs[e]["summary"]["ocr"].get(g, {}).get(key)
                vals.append(f"{v[0]}/{v[1]}" if key == "must_read" and v else pct(v))
            if key == "accented_word_accuracy" and all(v == "-" for v in vals):
                continue
            L.append(f"| {g} | {name} | " + " | ".join(vals) + " |")

    L += ["", "## 2. Extraction with each engine (all 30 files)", ""]
    for rule_set, title in (
        ("app", "Today's app rules"),
        ("proposed", "Proposed rules from L1"),
    ):
        L += [
            f"**{title}**",
            "",
            "| Score | " + " | ".join(engines) + " |",
            "|---|" + "---|" * len(engines),
        ]
        for cat, name in (
            ("key_fields", "Important fields"),
            ("currency", "Currency"),
            ("tax_lines", "Tax lines"),
            ("tax_ids", "Tax IDs"),
            ("line_items", "Line items"),
        ):
            L.append(
                f"| {name} | "
                + " | ".join(
                    frac(runs[e]["summary"]["overall"][rule_set][cat]) for e in engines
                )
                + " |"
            )
        L.append(
            "| Failures caused by OCR | "
            + " | ".join(
                str(runs[e]["summary"]["overall"][rule_set]["causes"]["ocr"])
                for e in engines
            )
            + " |"
        )
        L.append("")

    L += [
        "## 3. Speed and memory",
        "",
        "| | " + " | ".join(engines) + " |",
        "|---|" + "---|" * len(engines),
        "| Model loading (once) | "
        + " | ".join(f"{runs[e]['model_load_seconds']} s" for e in engines)
        + " |",
        "| Scan / photo, s per page | "
        + " | ".join(
            f"{runs[e]['summary']['speed']['scan_seconds_per_page']} ({ratio(runs[e]['summary']['speed']['scan_seconds_per_page'], base['summary']['speed']['scan_seconds_per_page'])})"
            for e in engines
        )
        + " |",
        "| Slowest page | "
        + " | ".join(
            f"{runs[e]['summary']['speed']['scan_slowest_seconds']} s" for e in engines
        )
        + " |",
        "| Peak RAM | "
        + " | ".join(
            f"{runs[e]['peak_ram_mb']} MB ({ratio(runs[e]['peak_ram_mb'], base['peak_ram_mb'])})"
            for e in engines
        )
        + " |",
        "",
        "## 4. Pass rule (from the plan)",
        "",
        "The new engine must be at least as accurate as today's on English and Indian samples, clearly better",
        "on German and French, and not much slower on your laptop (the speed limit is agreed after these numbers).",
        "",
    ]
    for e in engines:
        if e == "current":
            continue
        checks = verdict(base, runs[e])
        failed = [c for c in checks if not c[1]]
        L += [
            f"### {e}: "
            + (
                "passes all accuracy checks"
                if not failed
                else f"fails {len(failed)} of {len(checks)} accuracy checks"
            ),
            "",
            "| Check | Result | current → " + e + " |",
            "|---|---|---|",
        ]
        L += [
            f"| {name} | {'pass' if ok else '**FAIL**'} | {detail} |"
            for name, ok, detail in checks
        ]
        sp = runs[e]["summary"]["speed"]["scan_seconds_per_page"]
        L += [
            "",
            (
                f"Speed: {ratio(sp, base['summary']['speed']['scan_seconds_per_page'])} the current engine's time "
                f"per scanned page; RAM {ratio(runs[e]['peak_ram_mb'], base['peak_ram_mb'])}. "
                "You decide if this is acceptable."
            ),
            "",
        ]
    import language_detect

    short = language_detect.short_text_check()
    L += [
        "## 5. Language detection (a hint only, never used to decide the country)",
        "",
        "| Detector | Whole sample invoices | Short invoice texts (headers, footers) |",
        "|---|---|---|",
    ]
    for det, res in base["summary"].get("language", {}).items():
        st = short.get(det)
        short_txt = (
            "not installed"
            if not st
            else f"{st[0]}/{st[1]}" + (f", wrong: {st[2]}" if st[2] else "")
        )
        L.append(f"| {det} | {frac(res) if res else 'not installed'} | {short_txt} |")
    out = REPORTS / "L2-comparison.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    (REPORTS / "L2-comparison.json").write_text(
        json.dumps(
            {
                e: {
                    "label": labels[e],
                    "summary": runs[e]["summary"],
                    "peak_ram_mb": runs[e]["peak_ram_mb"],
                    "model_load_seconds": runs[e]["model_load_seconds"],
                }
                for e in engines
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="L2 side-by-side OCR benchmark (read-only)"
    )
    parser.add_argument(
        "--engines",
        nargs="*",
        default=list(ocr_engines.ENGINES),
        choices=ocr_engines.ENGINES,
    )
    parser.add_argument("--settings", default="config.settings.dev")
    parser.add_argument("--prefix", default="l2", help="report file prefix")
    parser.add_argument("--compare-only", action="store_true")
    args = parser.parse_args(argv)
    engines = ["current"] + [e for e in args.engines if e != "current"]
    labels = {e: f"{args.prefix}-{e}" for e in engines}
    if not args.compare_only:
        for e in engines:
            run(e, labels[e], args.settings)
    out = write(labels)
    print(f"\nComparison: evaluation/reports/{out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
