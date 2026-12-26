#!/usr/bin/env python3
"""Theme loader for the shot2pptx generators.

Resolves a theme from either a built-in name (e.g. ``report``) or a JSON
override file. Built-in themes live in ``<skill>/themes/*.py`` and must
expose a ``Theme`` dataclass with a ``DEFAULT`` instance and a
``load(json_path)`` classmethod.

No theme is used unless one is asked for: without ``--theme`` / ``--theme-file``
the generators reproduce the plan's colours exactly (faithful 1:1 output).

The theme is applied ONLY to elements that lack explicit style attributes
(new/placeholder/supplementary elements). Elements with explicit colours
keep them, so a faithful redraw is never re-coloured by the theme.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

THEMES_DIR = Path(__file__).resolve().parent.parent / "themes"


def _import_theme_module(name: str) -> ModuleType:
    path = THEMES_DIR / f"{name}_theme.py"
    if not path.exists():
        available = sorted(p.stem.replace("_theme", "") for p in THEMES_DIR.glob("*_theme.py"))
        raise SystemExit(f"Unknown theme '{name}'. Available: {', '.join(available) or 'none'}")
    spec = importlib.util.spec_from_file_location(f"theme_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # required for dataclass introspection
    spec.loader.exec_module(module)
    return module


def load_theme(name: str | None = None, json_path: str | Path | None = None):
    """Return a Theme instance.

    - ``--theme report``                    -> built-in ``themes/report_theme.py`` DEFAULT
    - ``--theme-file overrides.json``       -> built-in report dataclass + JSON overrides
    - ``--theme report --theme-file o.json`` -> named module + JSON overrides
    - neither                               -> None (faithful: plan colours kept as-is)
    """
    if not name and not json_path:
        return None
    module = _import_theme_module(name) if name else _import_theme_module("report")
    theme = module.Theme.load(json_path) if json_path else module.DEFAULT
    return theme


def hex(val: str | None, fallback: str) -> str:
    """Normalize a color to '#RRGGBB' form for SVG/plan use."""
    if not val:
        return f"#{fallback}" if not fallback.startswith("#") else fallback
    v = str(val).strip()
    if v == "none":
        return v
    if not v.startswith("#"):
        v = "#" + v
    if len(v) == 4:
        v = "#" + "".join(c * 2 for c in v[1:])
    return v.upper()


class ThemeAdapter:
    """Resolves per-element styling: explicit plan values win, theme fills gaps.

    Single source of truth shared by plan_to_pptx.py, plan_to_svg.py and
    render_preview.py, so QA previews match the generated PPTX exactly.

    Role contract (applied only when the attribute is absent):
        text  role=title   -> color=primary, bold
        text  role=section -> color=primary_dark, bold
        text  role=accent  -> color=accent_orange
        text  role=note    -> color=gray_mid
        rect  role=panel   -> fill=gray_bg, stroke=gray_line
        line  role=divider -> stroke=accent_gold
        line  role=connector -> stroke=primary_light
    """

    def __init__(self, theme):
        self.theme = theme

    # ---- text -----------------------------------------------------------
    def text_color(self, el) -> str:
        if el.get("color"):
            # Normalize explicit plan colors too: PPT tolerates bare hex,
            # SVG/Browsers treat "1F3864" as invalid and fall back to black.
            return hex(el["color"], "000000")
        if not self.theme:
            return "#000000"
        role = el.get("role")
        return {
            "title": self.theme.primary,
            "section": self.theme.primary_dark,
            "accent": self.theme.accent_orange,
            "note": self.theme.gray_mid,
        }.get(role, self.theme.ink)

    def text_font(self, el) -> str:
        if el.get("font_family"):
            return el["font_family"]
        return self.theme.font_cn if self.theme else "Microsoft YaHei"

    def text_bold(self, el) -> bool:
        if el.get("font_weight") is not None:
            return int(el["font_weight"] or 400) >= 600
        if self.theme:
            return bool(self.theme.bold_title) if el.get("role") in ("title", "section") else bool(self.theme.bold_body)
        return False

    # ---- shapes ---------------------------------------------------------
    def rect_fill(self, el) -> str:
        if el.get("fill"):
            return hex(el["fill"], "FFFFFF")
        if el.get("shape") in ("leftBrace", "rightBrace"):
            return "none"                      # braces are line figures: the colour goes on the stroke
        if el.get("color"):                    # other colour-only shapes (block arrows) take ``color`` as fill
            return hex(el["color"], "FFFFFF")
        if self.theme and el.get("role") == "panel":
            return hex(self.theme.gray_bg, "F5F5F5")
        return "#FFFFFF"

    def rect_stroke(self, el) -> str:
        if el.get("stroke"):
            return hex(el["stroke"], "000000")
        if el.get("shape") in ("leftBrace", "rightBrace") and el.get("color"):
            return hex(el["color"], "000000")  # brace ink is the line colour, never a fill
        if self.theme and el.get("role") == "panel":
            return hex(self.theme.gray_line, "BEC0C2")
        return "none"

    def line_stroke(self, el, fallback: str) -> str:
        stroke = el.get("stroke") or el.get("color")
        if stroke:
            return hex(stroke, fallback.lstrip("#") or "000000")
        if self.theme:
            role = el.get("role")
            if role == "divider":
                return hex(self.theme.accent_gold, "C9A227")
            if role == "connector":
                return hex(self.theme.primary_light, "BEC0C2")
            return hex(self.theme.gray_line, "BEC0C2")
        return fallback

    # ---- misc -----------------------------------------------------------
    def dash_attr(self, el) -> dict:
        """SVG stroke-dasharray for the stroke_dash plan attribute."""
        d = el.get("stroke_dash")
        if d == "dash":
            return {"stroke-dasharray": "8,4"}
        if d == "dot":
            return {"stroke-dasharray": "2,3"}
        if d == "sysdash":
            return {"stroke-dasharray": "6,3"}
        if d == "sysdot":
            return {"stroke-dasharray": "6,6"}
        return {}

    def fonts(self):
        """(latin, ea) when themed, else (None, None)."""
        if self.theme:
            return self.theme.font_en, self.theme.font_cn
        return None, None
