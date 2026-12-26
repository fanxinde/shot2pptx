"""Report theme — a neutral, professional report style (opt-in).

The skill reproduces source colours 1:1 by default and uses no theme at all.
This theme is applied only when the user asks for a themed/restyled deck:
pass ``--theme report`` to the generators, and optionally run
``scripts/apply_theme_injection.py`` to map the plan's colours onto it.

Single source of truth
----------------------
Every colour, font, size and spacing value used by the generators lives here.
Rendering code must not hard-code colours; replace this file (or override it
with a theme JSON) to restyle the whole output.

- Colours are 6-digit uppercase RGB hex without ``#``, ready for
  ``python-pptx``'s ``RGBColor``.
- ``Theme.load(path)`` overrides any field from a JSON file, so a project can
  carry its own palette without forking the generator.

Palette logic
-------------
``PALETTE`` is the full allow-list: any colour a plan element or a chart
series may end up with. The four ordering tables below drive the automatic
colour injection (``scripts/apply_theme_injection.py``):

- ``KEY_PRIORITY``      dark ladder — text-only boxes and accent elements,
                        most important (largest area share) first.
- ``LIGHT_PRIORITY``    light ladder — boxes that hold pictures / icons,
                        palest first.
- ``LINE_IMPORTANT``    connector lines that carry the figure's meaning.
- ``LINE_SECONDARY``    every other connector line, in order of total length.

See ``references/palette.md`` for the rendered table.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields, asdict
from pathlib import Path
from typing import Any


# --------------------------------------------------------------------------
# Base palette — primary, neutrals and the two accents
# --------------------------------------------------------------------------
BLUE = "1F3864"               # primary deep blue｜titles, main chart series
BLUE_MID = "2E5A88"           # mid blue｜secondary series, table headers
BLUE_DEEP = "10233F"          # darkest blue｜heat-map top step
GRAY_DARK = "3B3B3B"          # dark gray｜section headings, body heading
AMBER = "C9A227"              # amber accent｜gold rules, restrained emphasis
ORANGE = "D97706"             # orange accent｜positive values, highlights
NAVY = "1F4E79"               # navy｜timeline keywords, comparison entities
BLUE_GRAY = "8A90A5"          # blue-gray｜notes, legends, secondary labels
LIGHT_GRAY = "BEC0C2"         # light gray｜header rules, chart title rules
BODY = "1A1A1A"               # near-black｜body text
FILL = "F5F5F5"               # light fill｜alternate table rows, panels
FILL_BLUE = "EEF3F8"          # pale blue fill｜callout boxes, emphasis rows
WHITE = "FFFFFF"              # page background

# Colours of the same families, used by charts and heat maps
BLUE_LT = "5B7FA6"            # lighter blue
BLUE_PALE_DEEP = "B0C8E0"     # deepest pale blue step
AMBER_LT = "D8B75A"           # light amber
AMBER_DARK = "A8811B"         # dark amber
AMBER_MID = "C09040"          # mid amber｜supply-chain / pyramid middle tier
AMBER_PALE = "E8DCB0"         # sand base｜architecture plates, transmission bands
ORANGE_LT = "E39A4A"          # light orange
ORANGE_PALE = "F3DDC9"        # pale orange｜stage banners
BRICK = "A23B2A"              # brick red｜alerts, event labels
BRICK_WARM = "C06A50"         # warm brick｜heat-map middle step
BRICK_DARK = "7A2318"         # dark brick｜heat-map top step
BRICK_PALE = "C09090"         # muted rose｜secondary grouping frames
NOTE_RED = "B3261E"           # red short note｜event dashed markers
SALMON = "F0A480"             # salmon｜highlight blocks
TEAL = "3D889A"               # teal｜comparison series only
TEAL_PALE = "90D0D0"          # pale teal｜map blocks, comparison frames
GREEN = "2E7D32"              # green｜negative / falling values
MUTE = "B9B8A6"               # muted olive｜supporting series
INK_DEEP = "101010"           # near-black deep panel

# Chart-layer tokens
CHART_INK = "313131"          # key values and chart body text
CHART_INK_SUB = "3E3E3E"      # secondary chart labels
GRID_GRAY = "D1D1D6"          # gridlines
TABLE_HEADER = "24476B"       # table header band

# Categorical series: primary → secondary → highlight → supporting
CATEGORICAL = [
    BLUE,          # 1F3864 primary
    BLUE_GRAY,     # 8A90A5 secondary
    NAVY,          # 1F4E79 secondary
    AMBER,         # C9A227 secondary
    BLUE_MID,      # 2E5A88 lighter primary
    MUTE,          # B9B8A6 supporting
    ORANGE,        # D97706 highlight
    TEAL,          # 3D889A comparison
    BRICK,         # A23B2A alert
    AMBER_LT,      # D8B75A light amber
]

# Dark ladder: consumed in rank order by text-only boxes and accents.
KEY_PRIORITY = [
    BLUE,          # 1F3864 primary
    AMBER,         # C9A227
    ORANGE,        # D97706
    NAVY,          # 1F4E79
    BLUE_GRAY,     # 8A90A5
    GRAY_DARK,     # 3B3B3B
    TEAL,          # 3D889A
    BLUE_MID,      # 2E5A88
    BRICK_WARM,    # C06A50
    ORANGE_LT,     # E39A4A
    AMBER_LT,      # D8B75A
    AMBER_DARK,    # A8811B
    MUTE,          # B9B8A6
    BRICK_DARK,    # 7A2318
]

# Light ladder: palest first, for boxes that hold pictures or icons.
LIGHT_PRIORITY = [
    FILL_BLUE,       # 1  EEF3F8
    FILL,            # 2  F5F5F5
    "F1F5F9",        # 3  paler blue tint
    "E7ECF2",        # 4  pale blue tint
    "D9E2F0",        # 5  pale navy
    ORANGE_PALE,     # 6  F3DDC9
    AMBER_PALE,      # 7  E8DCB0
    BLUE_PALE_DEEP,  # 8  B0C8E0
    TEAL_PALE,       # 9  90D0D0
    LIGHT_GRAY,      # 10 BEC0C2
    SALMON,          # 11 F0A480
    BRICK_PALE,      # 12 C09090
]

# Connector-line ladders (rule 4): the largest line identity is "important",
# the rest are "secondary" and take the gray ladder in order of length.
LINE_IMPORTANT = [BLUE, BRICK_WARM, NOTE_RED, BLUE_MID, BRICK_DARK]
LINE_SECONDARY = [GRAY_DARK, BLUE_GRAY, LIGHT_GRAY]

# Full allow-list — a colour outside this set is re-mapped by the injector.
PALETTE = {
    BLUE, BLUE_MID, BLUE_DEEP, BLUE_LT, BLUE_PALE_DEEP, BLUE_GRAY,
    GRAY_DARK, BODY, INK_DEEP, LIGHT_GRAY, WHITE, FILL, FILL_BLUE,
    AMBER, AMBER_LT, AMBER_DARK, AMBER_MID, AMBER_PALE,
    ORANGE, ORANGE_LT, ORANGE_PALE,
    BRICK, BRICK_WARM, BRICK_DARK, BRICK_PALE, NOTE_RED, SALMON,
    TEAL, TEAL_PALE, GREEN, NAVY, MUTE,
    CHART_INK, CHART_INK_SUB, GRID_GRAY, TABLE_HEADER,
    "D9E2F0", "E7ECF2", "F1F5F9",
}


@dataclass
class Theme:
    """One complete visual spec; field names are the theme-JSON keys."""

    name: str = "report"

    # ---- colours -------------------------------------------------------
    primary: str = BLUE               # main colour (headings, primary series)
    primary_dark: str = GRAY_DARK     # secondary headings
    primary_mid: str = BLUE_MID       # primary variant
    primary_light: str = LIGHT_GRAY   # hairline connectors
    primary_pale: str = FILL_BLUE     # pale emphasis fill
    navy_pale: str = "D9E2F0"         # pale navy panel
    blue_pale_deep: str = BLUE_PALE_DEEP
    gold_pale: str = AMBER_PALE
    orange_pale: str = ORANGE_PALE
    rose_pale: str = BRICK_PALE
    teal_pale: str = TEAL_PALE
    amber: str = AMBER_MID
    salmon: str = SALMON
    chart_ink: str = CHART_INK
    chart_ink_sub: str = CHART_INK_SUB
    grid_gray: str = GRID_GRAY
    table_header: str = TABLE_HEADER
    accent_gold: str = AMBER          # amber divider
    accent_orange: str = ORANGE       # arrows / highlights
    accent_red: str = BLUE            # timeline, key conclusions
    accent_green: str = GREEN         # negative values
    accent_teal: str = TEAL           # comparison series
    ink: str = BODY                   # body text
    ink_sub: str = GRAY_DARK          # secondary text
    gray_mid: str = BLUE_GRAY         # notes / axis / source / legend
    gray_line: str = LIGHT_GRAY       # dividers / node strokes
    gray_bg: str = FILL               # alternate row fill
    white: str = WHITE

    # ---- fonts ---------------------------------------------------------
    # CJK goes to a:ea, latin/digits to a:latin. The first font of the chain
    # that is installed on the machine is the one PowerPoint uses.
    font_cn: str = "黑体"
    font_en: str = "Arial"
    bold_title: bool = True
    bold_body: bool = False

    # ---- type sizes (pt) -----------------------------------------------
    fs_diagram_title: float = 30.0
    fs_section: float = 13.0
    fs_node: float = 11.0
    fs_node_sub: float = 9.0
    fs_body: float = 10.0
    fs_legend: float = 8.5
    fs_source: float = 8.0
    fs_min: float = 7.0

    # ---- stroke widths (pt) --------------------------------------------
    lw_hair: float = 0.75
    lw_normal: float = 1.25
    lw_bold: float = 1.75
    lw_axis: float = 2.5

    # ---- spacing / radii (inches) --------------------------------------
    pad_page: float = 0.542
    pad_panel: float = 0.14
    gap_node: float = 0.12
    gap_section: float = 0.22
    gap_lane: float = 0.10
    radius: float = 0.06
    corner_radius_frac: float = 0.10

    # ---- canvas --------------------------------------------------------
    slide_w: float = 13.333            # 16:9
    slide_h: float = 7.5
    margin_top: float = 0.26
    title_band_h: float = 0.75
    source_band_h: float = 0.26

    # ---- colour ladders (see module docstring) -------------------------
    categorical: list = field(default_factory=lambda: list(CATEGORICAL))
    key_priority: list = field(default_factory=lambda: list(KEY_PRIORITY))
    light_priority: list = field(default_factory=lambda: list(LIGHT_PRIORITY))
    line_important: list = field(default_factory=lambda: list(LINE_IMPORTANT))
    line_secondary: list = field(default_factory=lambda: list(LINE_SECONDARY))

    # ------------------------------------------------------------------
    def color(self, key: str, index: int | None = None) -> str:
        """Look up a colour; with ``index`` cycle through the categorical series."""
        if index is not None:
            return self.categorical[index % len(self.categorical)]
        if hasattr(self, key):
            return getattr(self, key)
        return key  # a literal hex value passes through

    # ------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path | None) -> "Theme":
        """Override defaults from a JSON file; unknown keys are ignored.

        Both nested (``{"colors": {...}}``) and flat key names are accepted.
        """
        t = cls()
        if not path:
            return t
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"theme file not found: {p}")
        raw = json.loads(p.read_text(encoding="utf-8") or "{}")
        flat: dict[str, Any] = {}
        for k, v in raw.items():
            if isinstance(v, dict):
                flat.update(v)
            else:
                flat[k] = v
        valid = {f.name for f in fields(cls)}
        alias = {
            "primary_color": "primary", "main_color": "primary",
            "accent_color": "accent_orange", "bg": "gray_bg",
            "text_color": "ink", "text_sub": "ink_sub",
            "font": "font_cn", "font_cn_name": "font_cn",
            "series": "categorical", "colors": "categorical", "priority": "key_priority",
            "line_red": "line_important", "line_gray": "line_secondary",
            "table_header_red": "table_header",
        }
        for k, v in flat.items():
            key = alias.get(k, k)
            if key in valid and v is not None:
                setattr(t, key, v)
        if isinstance(t.categorical, str):
            t.categorical = [t.categorical]
        # accept "#RRGGBB" in an external spec
        for f in fields(cls):
            v = getattr(t, f.name)
            if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
                setattr(t, f.name, v[1:].upper())
        t.categorical = [
            c[1:].upper() if isinstance(c, str) and c.startswith("#") else c
            for c in t.categorical
        ]
        return t

    # ------------------------------------------------------------------
    def to_json(self) -> dict:
        return asdict(self)


DEFAULT = Theme()
