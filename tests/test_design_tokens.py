"""DESIGN.md (style C) is the source of the design tokens; tokens.css must carry the same values,
and the colour pairs the system promises must meet WCAG AA."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "DESIGN.md"
TOKENS = ROOT / "src" / "api" / "static" / "tokens.css"


def _front_matter() -> dict:
    text = DESIGN.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert match, "DESIGN.md needs YAML front matter"
    return yaml.safe_load(match.group(1))


def _css_vars() -> dict[str, str]:
    css = TOKENS.read_text(encoding="utf-8")
    pattern = r"--gs-([a-z0-9-]+):\s*([^;]+);"
    return {m.group(1): m.group(2).strip() for m in re.finditer(pattern, css)}


def _luminance(hex_color: str) -> float:
    rgb = [int(hex_color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_tokens_css_mirrors_design_md() -> None:
    fm = _front_matter()
    css = _css_vars()
    for name, value in fm["colors"].items():
        assert css.get(f"color-{name}", "").lower() == value.lower(), name
    for name, value in fm["rounded"].items():
        assert css.get(f"rounded-{name}") == value, name
    for name, value in fm["spacing"].items():
        assert css.get(f"space-{name}") == value, name
    assert css["font"].startswith('"Figtree"')
    assert all(fm["typography"][role]["family"] == "Figtree" for role in ("display", "body"))


def test_promised_colour_pairs_meet_aa() -> None:
    c = _front_matter()["colors"]
    pairs = [
        ("ink", "surface"),
        ("muted", "surface"),
        ("ink", "stone"),
        ("ink", "mint"),
        ("primary-ink", "primary"),
        ("primary", "surface"),
        ("warning", "warning-surface"),
        ("error", "error-surface"),
        ("ink", "selected"),
    ]
    for fg, bg in pairs:
        assert _contrast(c[fg], c[bg]) >= 4.5, (fg, bg, round(_contrast(c[fg], c[bg]), 2))


def test_fonts_are_self_hosted_not_google() -> None:
    css = TOKENS.read_text(encoding="utf-8")
    assert "fonts.googleapis.com" not in css and "fonts.gstatic.com" not in css
    assert css.count("/static/fonts/figtree-latin-") == 3
