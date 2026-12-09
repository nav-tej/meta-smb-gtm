#!/usr/bin/env python3
"""Benchmark extract_page_metadata on hostile unclosed-tag HTML shapes (Dec 8).

Reproduces Claude's measurement method: each shape repeated to the target byte size
with no closing `>`, wrapped in `<html><body>...</body></html>`, then timed with
`time.perf_counter()` on `extract_page_metadata(html, page_url=...)`.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utils.sitemap import extract_page_metadata  # noqa: E402

# Shapes from the Dec 8 brief (64 KB table + 128 KB table + unclosed specials).
CORE_SHAPES: tuple[tuple[str, str], ...] = (
    ("<div ", "<div "),
    ('<div class="', '<div class="'),
    ('<div class="bio ...', '<div class="bio '),
    ("<li ", "<li "),
    ('<li class="', '<li class="'),
    ("<nav ", "<nav "),
    ("<header ", "<header "),
    ("<footer ", "<footer "),
    ("<a ", "<a "),
    ("<figure ", "<figure "),
    ("<section ", "<section "),
    ("<article ", "<article "),
    ("<script ", "<script "),
    ("<style ", "<style "),
    ("<button ", "<button "),
    ("<p ", "<p "),
    ("<h1 ", "<h1 "),
    ("<h2 ", "<h2 "),
    ("<h3 ", "<h3 "),
    ("<nav (unclosed)", "SINGLE_NAV"),
    ("<!-- (unclosed)", "SINGLE_COMMENT"),
)

# Extended shapes (remaining tags + `class="` variants + comment/attr edge cases).
EXTENDED_SHAPES: tuple[tuple[str, str], ...] = (
    ('<nav class="', '<nav class="'),
    ('<header class="', '<header class="'),
    ('<footer class="', '<footer class="'),
    ('<a class="', '<a class="'),
    ('<a href="', '<a href="'),
    ('<figure class="', '<figure class="'),
    ('<section class="', '<section class="'),
    ('<article class="', '<article class="'),
    ('<script class="', '<script class="'),
    ('<style class="', '<style class="'),
    ('<button class="', '<button class="'),
    ('<p class="', '<p class="'),
    ('<h1 class="', '<h1 class="'),
    ('<h2 class="', '<h2 class="'),
    ('<h3 class="', '<h3 class="'),
    ("<blockquote ", "<blockquote "),
    ("<title ", "<title "),
    ("<meta ", "<meta "),
    ("<address ", "<address "),
    ("<!-- ", "<!-- "),
)


def make_hostile_html(pattern: str, size_bytes: int) -> str:
    if pattern == '<div class="bio ':
        prefix = '<div class="bio '
        reps = max(1, (size_bytes - len(prefix)) // 4)
        body = prefix + ("bio " * reps)
    elif pattern == "SINGLE_NAV":
        prefix = "<nav "
        reps = max(1, (size_bytes - len(prefix)) // 2)
        body = prefix + ("x " * reps)
    elif pattern == "SINGLE_COMMENT":
        prefix = "<!-- "
        reps = max(1, (size_bytes - len(prefix)) // 2)
        body = prefix + ("x " * reps)
    else:
        reps = max(1, size_bytes // len(pattern))
        body = pattern * reps
    return f"<html><body>{body}</body></html>"


def bench_size(
    size_kb: int,
    *,
    page_url: str,
    threshold: float,
    shapes: tuple[tuple[str, str], ...],
    verbose: bool = False,
) -> list[tuple[str, float]]:
    size_bytes = size_kb * 1024
    rows: list[tuple[str, float]] = []
    for label, pattern in shapes:
        doc = make_hostile_html(pattern, size_bytes)
        t0 = time.perf_counter()
        extract_page_metadata(doc, page_url=page_url)
        dt = time.perf_counter() - t0
        rows.append((label, dt))
        if verbose:
            print(f"  [{size_kb} KB] {label:<22} {dt:>7.3f}s", flush=True)
    print(f"\n=== {size_kb} KB ({page_url}) ===", flush=True)
    print(f"| {'Shape':<22} | {'Time (s)':>8} |", flush=True)
    print(f"|{'-' * 24}|{'-' * 10}|", flush=True)
    shown = 0
    for label, dt in sorted(rows, key=lambda r: -r[1]):
        if dt >= threshold:
            print(f"| `{label}`{' ' * max(0, 20 - len(label))} | {dt:>7.3f}s |", flush=True)
            shown += 1
    if shown == 0:
        max_label, max_dt = max(rows, key=lambda r: r[1])
        print(
            f"| (all < {threshold:.2f}s; max `{max_label}`) | {max_dt:>7.3f}s |",
            flush=True,
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark extract_page_metadata on hostile HTML.")
    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=[64, 512],
        help="Payload sizes in KB (default: 64 512)",
    )
    parser.add_argument(
        "--url",
        default="https://seller.example/about",
        help="page_url passed to extract_page_metadata",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Show all shapes including fast (<0.15s) ones",
    )
    parser.add_argument(
        "--extended",
        action="store_true",
        help="Also include all class= variants and extra tags",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print each row as it finishes",
    )
    args = parser.parse_args()
    threshold = 0.0 if args.all else 0.15
    shapes = CORE_SHAPES + EXTENDED_SHAPES if args.extended else CORE_SHAPES
    for kb in args.sizes:
        bench_size(kb, page_url=args.url, threshold=threshold, shapes=shapes, verbose=args.verbose)


if __name__ == "__main__":
    main()
