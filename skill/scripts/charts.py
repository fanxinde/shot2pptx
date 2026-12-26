#!/usr/bin/env python3
"""Native charts: one plan element that PowerPoint draws as a real chart.

The SVG and the Pillow preview have no chart engine, so this module lays the chart out
itself (axes, bars, lines, pie, legend, labels) from the element and hands the result to
both as primitives. PowerPoint places its own labels for the same data: the three outputs
agree on what is drawn, not to the pixel on where a tick label sits.

Element::

    {"id": "c1", "type": "chart", "chart": "column" | "bar" | "line" | "pie" | "doughnut" | "radar"
                                             | "combo" | "pie3d",
     "x": .., "y": .., "w": .., "h": ..,
     "categories": ["2019", "2020"],                      # slices for pie / doughnut / pie3d
     "series": [{"name": "收入", "values": [1.5, 2.0], "color": "#1F3864"}],   # None = no value
     "stacked": true, "area": true, "smooth": false,      # optional
     "value_axis": {"min": 0, "max": 100, "unit": 20, "format": "0%", "label_color": "#1A1A1A"},  # optional
     "legend": "bottom" | "right" | "none", "data_labels": true | "percent" | "category" | "category_percent",
     "colors": ["#1F3864", ..],                           # pie / doughnut / pie3d slices
     "font_size": 12, "gap_width": 150, "estimated": true, "z": 1}

Combo (columns + a line on a right-hand axis) — one element, one chart part::

    {"chart": "combo", "categories": [...],
     "series": [{"name": "床位", "kind": "bar", "values": [...], "color": "#1C9FD3",
                 "label_format": "0.00", "label_color": "#21718B"},
                {"name": "增速", "kind": "line", "values": [...], "color": "#EB8A21", "axis": "secondary",
                 "line_width": 3.5, "label_format": "0.00%", "label_pos": "right"}],
     "value_axis": {"min": 0, "max": 40, "unit": 5},
     "secondary_axis": {"min": -0.15, "max": 0.3, "unit": 0.05, "format": "0%;-0%"}}

3-D pie — a real ``pie3DChart`` part; the SVG/preview extrude it approximately::

    {"chart": "pie3d", "categories": [...], "colors": [...],
     "series": [{"name": "占比", "values": [...]}],
     "view3d": {"rotX": 30, "perspective": 30},
     "pie3d": {"ry_ratio": 0.46, "depth_ratio": 0.24}}   # preview-only projection hints
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence

KINDS = ("column", "bar", "line", "pie", "doughnut", "radar", "combo", "pie3d")
ALIASES = {"col": "column", "column": "column", "bar": "bar", "hbar": "bar", "line": "line", "pie": "pie",
           "doughnut": "doughnut", "donut": "doughnut", "radar": "radar", "combo": "combo",
           "combo_dual": "combo", "dual": "combo", "pie3d": "pie3d", "pie_3d": "pie3d", "3dpie": "pie3d"}
DEFAULT_COLOURS = ["#1F3864", "#C9A227", "#D97706", "#1F4E79", "#8A90A5", "#3B3B3B", "#2E7D32", "#3D889A",
                   "#C06A50", "#2E5A88"]
AXIS_GRAY = "#8A90A5"
GRID_GRAY = "#D1D1D6"
LABEL_INK = "#1A1A1A"
PT_PER_PX = 9600.0 / 12700.0           # EMU per pt / EMU per px at 96 dpi: px -> pt

Measure = Callable[[str, float], float]


def default_measure(text: str, size: float) -> float:
    """Rough text width when no real font is at hand."""
    w = 0.0
    for ch in text:
        o = ord(ch)
        w += 1.0 if o >= 0x2E80 else 0.62 if ch.isupper() else 0.52 if ch.isdigit() or ch.isalpha() else 0.3
    return w * size


def chart_kind(el: Dict) -> str:
    return ALIASES.get(str(el.get("chart", "column")).strip().lower(), "column")


def categories(el: Dict) -> List[str]:
    return [str(c) for c in el.get("categories", [])]


def series(el: Dict) -> List[Dict]:
    out = []
    for i, s in enumerate(el.get("series", [])):
        vals = [None if v is None else float(v) for v in s.get("values", [])]
        out.append({"name": str(s.get("name") or "series %d" % (i + 1)), "values": vals,
                    "color": s.get("color") or DEFAULT_COLOURS[i % len(DEFAULT_COLOURS)],
                    "stroke": s.get("stroke"), "stroke_width": s.get("stroke_width"),
                    "stroke_dash": s.get("stroke_dash"), "area": s.get("area"),
                    # combo: which plot the series belongs to and which axis it reads
                    "kind": str(s.get("kind") or "").strip().lower(),
                    "axis": str(s.get("axis") or "").strip().lower(),
                    "line_width": s.get("line_width"),
                    "label_format": s.get("label_format"), "label_color": s.get("label_color"),
                    "label_size": s.get("label_size"), "label_pos": s.get("label_pos")})
    return out


def line_series(el: Dict) -> List[Dict]:
    """The series a combo draws as a line (``"kind": "line"``); everything else is a column."""
    return [s for s in series(el) if s["kind"] == "line"]


def slice_colours(el: Dict, n: int) -> List[str]:
    """Slice colours: ``colors`` if planned, else the series colours when they differ, else the palette."""
    own = [s["color"] for s in series(el)]
    given = el.get("colors") or (own if len(set(own)) > 1 else [])
    return [(given or DEFAULT_COLOURS)[i % len(given or DEFAULT_COLOURS)] for i in range(n)]


def _shade(colour: str, factor: float) -> str:
    """Darken (factor < 1) a #RRGGBB colour: the side wall of a 3-D solid is a shaded face."""
    try:
        rgb = [max(0, min(255, int(int(colour[i:i + 2], 16) * factor))) for i in (1, 3, 5)]
        return "#%02X%02X%02X" % tuple(rgb)
    except Exception:
        return colour


def _nice_step(span: float, target: int) -> float:
    raw = span / target
    mag = 10.0 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
    norm = raw / mag
    return mag * (1 if norm < 1.5 else 2 if norm < 3.5 else 5 if norm < 7.5 else 10)


def value_range(el: Dict, kind: str):
    """(min, max, unit) of the value axis: as planned, else a nice range around the data."""
    ax = el.get("value_axis") or {}
    ser = series(el)
    if kind == "combo":
        # a combo's left axis sees the columns (and the primary-axis line), never the right-axis line
        ser = [s for s in ser if s["axis"] != "secondary"] or ser
    vals = [v for s in ser for v in s["values"] if v is not None]
    stacked = bool(el.get("stacked")) and kind in ("column", "bar", "line")
    if stacked:
        rows: Dict[int, float] = {}
        for s in ser:
            for i, v in enumerate(s["values"]):
                if v is not None:
                    rows[i] = rows.get(i, 0.0) + max(v, 0.0)
        hi_data = max(rows.values()) if rows else 1.0
        lo_data = min((min(vals) if vals else 0.0), 0.0)
    else:
        hi_data = max(vals) if vals else 1.0
        lo_data = min(vals) if vals else 0.0
    zero_based = kind in ("column", "bar", "radar", "combo") or lo_data >= 0.0 and lo_data <= 0.25 * max(abs(hi_data), 1e-9)
    lo = 0.0 if zero_based else lo_data
    hi = hi_data
    if kind in ("column", "bar", "combo"):
        hi = max(hi, 0.0)
    unit = float(ax.get("unit") or 0.0)
    if not unit:
        unit = _nice_step(max(hi - lo, abs(hi) * 0.05, 1e-9), 5)
    vmin = float(ax["min"]) if ax.get("min") is not None else (0.0 if lo >= 0 else math.floor(lo / unit) * unit)
    vmax = float(ax["max"]) if ax.get("max") is not None else math.ceil(hi / unit - 1e-9) * unit
    if vmax <= vmin:
        vmax = vmin + unit
    return vmin, vmax, unit


def secondary_range(el: Dict):
    """(min, max, unit) of a combo's right-hand axis (``secondary_axis``), else a tidy range."""
    ax = el.get("secondary_axis") or {}
    vals = [v for s in series(el) if s["axis"] == "secondary" for v in s["values"] if v is not None]
    if not vals:                                 # no series reads the right axis: mirror the data
        return value_range(el, "column")
    hi = max([0.0] + vals)
    lo = min([0.0] + vals)
    unit = float(ax.get("unit") or 0.0)
    if not unit:
        unit = _nice_step(max(hi - lo, abs(hi) * 0.05, 1e-9), 5)
    vmin = float(ax["min"]) if ax.get("min") is not None else math.floor(lo / unit) * unit
    vmax = float(ax["max"]) if ax.get("max") is not None else math.ceil(hi / unit - 1e-9) * unit
    if vmax <= vmin:
        vmax = vmin + unit
    return vmin, vmax, unit


def axis_format(el: Dict) -> str:
    return str((el.get("value_axis") or {}).get("format") or "General")


def format_number(v: float, fmt: str) -> str:
    """The Excel number formats a figure uses (anything else falls back to a compact number)."""
    if fmt in ("General", ""):
        if abs(v) >= 1e15:
            return f"{v:.4e}"
        return str(int(v)) if v == int(v) else f"{v:.6f}".rstrip("0").rstrip(".")
    quoted_pct = '"' in fmt and fmt.replace('"', "").endswith("%")   # e.g. 0"%" — literal %, no x100
    if quoted_pct:
        fmt = fmt.replace('"', "")[:-1]
        digits = {"0": 0, "0.0": 1, "0.00": 2}.get(fmt)
        core = f"{v:.{digits}f}" if digits is not None else format_number(v, fmt or "General")
        return core + "%"
    pct = fmt.endswith("%")
    if pct:
        v *= 100.0
        fmt = fmt[:-1]
    if fmt in ("#,##0", "#,##0.0", "#,##0.00"):
        s = f"{abs(v):.{len(fmt) - len('#,##0.') if '.' in fmt else 0}f}"
        whole, _, frac = s.partition(".")
        s = f"{int(whole):,}" + ("." + frac if frac else "")
        return ("-" if v < 0 else "") + s
    digits = {"0": 0, "0.0": 1, "0.00": 2, "0.000": 3}.get(fmt)
    if digits is None:
        return format_number(v, "") + ("%" if pct else "")
    return f"{v:.{digits}f}" + ("%" if pct else "")


def ticks(vmin: float, vmax: float, unit: float) -> List[float]:
    n = int(round((vmax - vmin) / unit))
    return [vmin + k * unit for k in range(n + 1) if vmin + k * unit <= vmax + unit * 1e-6]



def _smooth(points: List[Sequence[float]], per_seg: int = 8) -> List[Sequence[float]]:
    """Catmull-Rom spline through the points (many short segments)."""
    if len(points) < 3:
        return list(points)
    out = [points[0]]
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]
        p1, p2 = points[i], points[i + 1]
        p3 = points[min(i + 2, len(points) - 1)]
        for k in range(1, per_seg + 1):
            t = k / float(per_seg)
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[d] + (-p0[d] + p2[d]) * t + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t2
                                    + (-p0[d] + 3 * p1[d] - 3 * p2[d] + p3[d]) * t3) for d in (0, 1)))
    return out

# ------------------------------------------------------------------------------------------
# layout
# ------------------------------------------------------------------------------------------

def plot_rect(el: Dict, measure: Optional[Measure] = None) -> Dict:
    """The natural inner plot geometry the SVG layout uses, in plan px: px/py/pw/ph plus the
    axis/legend bands around it (pie/doughnut: the circle's bbox). align_plots.py pins these
    numbers as plot_inner so several charts on one page draw with the same plot size."""
    mw: Measure = measure or default_measure
    kind = chart_kind(el)
    cats = categories(el)
    ser = series(el)
    n = max([len(cats)] + [len(s["values"]) for s in ser] + [1])
    cats = cats + [""] * (n - len(cats)) if len(cats) < n else cats[:n]
    fs = float(el.get("font_size", 12))
    ds = float(el.get("data_label_size", fs))
    x, y, w, h = (float(el.get(k, 0)) for k in ("x", "y", "w", "h"))
    fmt = axis_format(el)
    labels = el.get("data_labels", False)
    legend = el.get("legend") or ("bottom" if kind in ("column", "bar", "line", "combo") and len(ser) > 1 else
                                  "right" if kind in ("pie", "doughnut", "pie3d") else "none")
    title = str(el.get("title") or "").strip()
    tfs = float(el.get("title_size") or (fs + 2.0))
    title_h = (tfs + 10.0) if title else 0.0

    def wrap_rows(widths, lw_max):
        row, rows_w = 0.0, [0.0]
        for it in widths:
            if row + it > lw_max and row > 0:
                row, _ = 0.0, rows_w.append(0.0)
            row += it
            rows_w[-1] = row
        return len(rows_w)

    if kind in ("pie", "doughnut", "pie3d"):
        legend_rows = 1
        if legend in ("bottom", "top", "top_right"):
            legend_rows = wrap_rows([mw(c, fs) + 36 for c in cats], w)
        lw_ = (max([mw(c, fs) for c in cats if c] + [fs]) + 40) if legend == "right" else 0.0
        top_h = legend_rows * (fs + 6.0) if legend in ("top", "top_right") else 0.0
        bx0 = x + (2.0 if not labels else 10.0)
        by0 = y + 4.0 + title_h + top_h
        bw = w - lw_ - (12.0 if labels else 6.0)
        bh = h - 8.0 - top_h - (legend_rows * (fs + 6.0) if legend == "bottom" else 0.0) - title_h
        if kind == "pie3d":
            bh = max(bh * 0.78, 4.0)                 # the extruded wall needs room under the top ellipse
        return {"px": bx0, "py": by0, "pw": bw, "ph": bh, "legend_w": lw_, "legend_rows": legend_rows}

    vmin, vmax, unit = value_range(el, kind)
    tk = ticks(vmin, vmax, unit)
    tick_w = max([mw(format_number(v, fmt), fs) for v in tk] + [fs * 0.8])
    cat_h = fs + 8.0 if not el.get("category_axis_hidden") else 0.0
    rot_lab = float(el.get("label_rot") or 0.0)
    if el.get("cat_labels_at_zero"):
        cat_h = 0.0                                  # labels sit inside the plot at the zero crossing
    elif rot_lab and kind not in ("bar", "pie", "doughnut", "pie3d", "radar"):
        # rotated tick labels stack along the box edge: the band is as tall as the longest label
        longest = max([len(str(c)) for c in cats if c] + [1])
        cat_h = max(cat_h, longest * fs * 0.62 + 10.0)
    legend_rows = 1
    legend_h = 0.0
    if legend in ("bottom", "top", "top_right"):
        legend_rows = wrap_rows([mw(s["name"], fs) + 36 for s in ser], w)
        legend_h = legend_rows * (fs + 6.0)
    legend_w = (max([mw(s["name"], fs) for s in ser] + [fs]) + 40.0) if legend == "right" else 0.0
    top_pad = 6.0 + title_h + ((ds + 3.0) if labels and kind != "bar" else 0.0)
    if kind == "bar":
        cat_w = max([mw(c, fs) for c in cats if c] + [fs]) + 8.0
        px, py = x + cat_w, y + 6.0 + title_h + legend_h
        pw = max(x + w - legend_w - 8.0 - px, 4.0)
        ph = max(y + h - (fs + 8.0) - (legend_h if legend == "bottom" else 0.0) - py, 4.0)
    else:
        px, py = x + tick_w + 8.0, y + top_pad + legend_h
        pw = max(x + w - 8.0 - legend_w - px, 4.0)
        ph = max(y + h - cat_h - (legend_h if legend == "bottom" else 0.0) - py, 4.0)
    return {"px": px, "py": py, "pw": pw, "ph": ph, "vmin": vmin, "vmax": vmax, "unit": unit,
            "tk": tk, "tick_w": tick_w, "cat_h": cat_h, "top_pad": top_pad,
            "legend_h": legend_h, "legend_rows": legend_rows, "legend_w": legend_w}


def primitives(el: Dict, measure: Optional[Measure] = None) -> Dict[str, list]:
    """The chart as primitives in plan px.

    rect (x, y, w, h, fill, stroke, stroke_w) · poly (rings, fill, opacity, stroke, stroke_w) ·
    line (x1, y1, x2, y2, color, width) · circle (cx, cy, r, fill, stroke, stroke_w) ·
    text (x, y, text, color, size, anchor, valign, bold)
    """
    mw: Measure = measure or default_measure
    kind = chart_kind(el)
    cats = categories(el)
    ser = series(el)
    n = max([len(cats)] + [len(s["values"]) for s in ser] + [1])
    cats = cats + [""] * (n - len(cats)) if len(cats) < n else cats[:n]
    fs = float(el.get("font_size", 12))
    ds = float(el.get("data_label_size", fs))
    x, y, w, h = (float(el.get(k, 0)) for k in ("x", "y", "w", "h"))
    P: Dict[str, list] = {"rect": [], "poly": [], "line": [], "circle": [], "text": []}
    labels = el.get("data_labels", False)
    fmt = axis_format(el)
    label_mode = "value" if labels is True else str(labels) if labels else ""
    lfmt = str((el.get("data_label_format") or fmt))
    legend = el.get("legend") or ("bottom" if kind in ("column", "bar", "line", "combo") and len(ser) > 1 else
                                  "right" if kind in ("pie", "doughnut", "pie3d") else "none")
    # the chart's own heading lives inside the frame: a title band is reserved at the top
    title = str(el.get("title") or "").strip()
    tfs = float(el.get("title_size") or (fs + 2.0))
    title_h = (tfs + 10.0) if title else 0.0
    if title:
        P["text"].append((x + w / 2.0, y + title_h * 0.5, title,
                          str(el.get("title_color") or el.get("label_color") or LABEL_INK), tfs, "middle", "middle", True))

    def legend_block(lx, ly, lw_max, align="left", frame=None):
        """Draw the legend from (lx, ly) within lw_max (align='right' right-aligns each row); returns its height.
        frame (a #RRGGBB) draws a thin border box around the drawn content, like the picture's legend box."""
        row_h = fs + 6.0
        pie_like = kind in ("pie", "doughnut", "pie3d")
        items = list(enumerate(ser if not pie_like else [{"name": c} for c in cats]))
        widths = [mw(s["name"], fs) + 36 for _, s in items]
        rows, row = [], []
        for (i, s), it in zip(items, widths):
            if row and sum(w2 for _, _, w2 in row) + it > lw_max + 0.5:
                rows.append(row)
                row = []
            row.append((i, s, it))
        if row:
            rows.append(row)
        bx0 = bx1 = None
        for r, row in enumerate(rows):
            rw = sum(it for _, _, it in row) - 10.0          # no trailing gap on the row's last item
            cx_ = (lx + lw_max - rw) if align == "right" else lx
            cy_ = ly + r * row_h + fs * 0.5
            for i, s, it in row:
                col = s["color"] if not pie_like else slice_colours(el, n)[i]
                if s.get("kind") == "line" or (kind == "line" and not pie_like):
                    P["line"].append((cx_, cy_, cx_ + 14, cy_, col, 2.0, None))
                    P["circle"].append((cx_ + 7, cy_, 2.5, col, None, 0))
                else:
                    P["rect"].append((cx_, cy_ - 4, 10, 8, col, None, 0))
                P["text"].append((cx_ + 19, cy_, s["name"], LABEL_INK, fs, "start", "middle", False))
                bx0 = cx_ if bx0 is None else min(bx0, cx_)
                bx1 = (cx_ + it - 10.0) if bx1 is None else max(bx1, cx_ + it - 10.0)
                cx_ += it
        if frame and bx0 is not None:
            by0 = ly + fs * 0.5 - 4.0
            by1 = ly + (len(rows) - 1) * row_h + fs * 0.5 + fs * 0.45
            P["rect"].append((bx0 - 7.0, by0 - 5.0, bx1 - bx0 + 14.0, by1 - by0 + 10.0, None, frame, 1.0))
        return len(rows) * row_h

    L = plot_rect(el, mw)
    if kind in ("pie", "doughnut", "pie3d"):
        lw_, legend_rows = L["legend_w"], L["legend_rows"]
        bx0, by0, bw, bh = L["px"], L["py"], L["pw"], L["ph"]
        p3 = el.get("pie3d") if isinstance(el.get("pie3d"), dict) else {}
        ry_k = float(p3.get("ry_ratio") or 0.45) if kind == "pie3d" else 1.0
        if kind == "pie3d":                 # the solid (top ellipse + wall) must fit the box height
            r = max(min(bw / 2.0, bh / (2.0 * ry_k + float(p3.get("depth_ratio") or 0.22))), 2.0)
        else:
            r = max(min(bw, bh) / 2.0, 2.0)
        if labels:
            r = max(min(r * 0.72, r - ds * 2.5), 2.0)
        depth = r * float(p3.get("depth_ratio") or 0.22) if kind == "pie3d" else 0.0
        cx, cy = bx0 + bw / 2.0, by0 + (bh - depth) / 2.0
        vals = [v for v in (ser[0]["values"] if ser else [])]
        vals = (vals + [0.0] * n)[:n]
        total = sum(v for v in vals if v and v > 0)
        cols = slice_colours(el, n)
        inner = r * float(el.get("hole", 0.5)) if kind == "doughnut" else 0.0
        if kind == "pie3d":
            # the visible side wall: the arcs of the lower half, extruded down by `depth`
            a0 = -90.0
            for i, v in enumerate(vals):
                sweep = 360.0 * (v if v and v > 0 else 0.0) / total if total else 0.0
                a1 = a0 + sweep
                vis0, vis1 = max(a0, 0.0), min(a1, 180.0)
                if vis1 > vis0 + 0.4:
                    steps = max(2, int((vis1 - vis0) / 4.0) + 1)
                    ang = [math.radians(vis0 + (vis1 - vis0) * k / steps) for k in range(steps + 1)]
                    top = [(cx + r * math.cos(a), cy + ry_k * r * math.sin(a)) for a in ang]
                    ring = top + [(px_, py_ + depth) for px_, py_ in reversed(top)]
                    P["poly"].append(([ring], _shade(cols[i], 0.8), 1.0, None, 0))
                a0 = a1
        a0 = -90.0
        for i, v in enumerate(vals):
            sweep = 360.0 * (v if v and v > 0 else 0.0) / total if total else 0.0
            a1 = a0 + sweep
            if sweep > 0.0:
                steps = max(2, int(sweep / 3.0) + 1)
                ang = [math.radians(a0 + sweep * k / steps) for k in range(steps + 1)]
                outer = [(cx, cy)] + [(cx + r * math.cos(a), cy + ry_k * r * math.sin(a)) for a in ang]
                rings = [outer]
                if inner > 0.0:
                    rings.append([(cx, cy)] + [(cx + inner * math.cos(a), cy + ry_k * inner * math.sin(a)) for a in reversed(ang)])
                P["poly"].append((rings, cols[i], 1.0, "#FFFFFF", 1.0))
            if labels and sweep > 0.5:
                mid = math.radians((a0 + a1) / 2.0)
                pct = (v or 0.0) / total if total else 0.0
                text = {"value": format_number(v or 0.0, lfmt), "percent": format_number(pct, "0.0%").replace(".0%", "%"),
                        "category": cats[i], "category_percent": ""}.get(label_mode)
                if label_mode == "category_percent":
                    text = "{} {:.0%}".format(cats[i], pct).replace(".0%", "%")
                if text:
                    c, s_ = math.cos(mid), math.sin(mid)
                    rx_, ry_ = r, ry_k * r                # the label ring follows the ellipse of the slice face
                    anchor = "start" if c > 0.15 else "end" if c < -0.15 else "middle"
                    reach = mw(text, ds) + 9.0
                    edge = bx0 + bw if legend == "right" else x + w
                    if c > 0.15 and cx + (rx_ + 6.0) * c + reach > edge + 4.0:
                        # no room between the slice and the box edge / legend: write it just inside the rim
                        rgb = [int(cols[i][j:j + 2], 16) / 255.0 for j in (1, 3, 5)]
                        ink = "#FFFFFF" if 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2] < 0.6 else LABEL_INK
                        P["text"].append((cx + (rx_ - 4.0) * c, cy + (ry_ - 4.0) * s_, text, ink, ds, "end", "middle", ink == "#FFFFFF"))
                        a0 = a1
                        continue
                    lx, ly = cx + (rx_ + 6.0) * c, cy + (ry_ + 6.0) * s_
                    P["line"].append((cx + (rx_ + 1.0) * c, cy + (ry_ + 1.0) * s_, lx, ly, AXIS_GRAY, 0.75, None))
                    P["text"].append((lx + (3 if c > 0.15 else -3 if c < -0.15 else 0), ly + s_ * 6.0, text, LABEL_INK, ds, anchor, "middle", False))
            a0 = a1
        if legend == "right":
            ly = cy - (fs + 6.0) * n / 2.0 + fs * 0.5
            for i, c in enumerate(cats):
                P["rect"].append((x + w - lw_ + 2, ly + i * (fs + 6.0) - 4, 10, 8, cols[i], None, 0))
                P["text"].append((x + w - lw_ + 21, ly + i * (fs + 6.0), c, LABEL_INK, fs, "start", "middle", False))
        elif legend == "bottom":
            legend_block(x + 2.0, y + h - legend_rows * (fs + 6.0), w - 4.0)
        elif legend in ("top", "top_right"):
            if legend == "top_right":                # PowerPoint parks it as a stack hugging the top-right corner
                cw = max([mw(c, fs) for c in cats if c] + [fs]) + 44.0
                legend_block(x + w - cw - 6.0, y + title_h + 4.0, cw, frame=el.get("legend_frame"))
            else:
                legend_block(x + 2.0, y + title_h + 2.0, w - 4.0)
        return P

    vmin, vmax, unit = L["vmin"], L["vmax"], L["unit"]
    tk, tick_w, cat_h = L["tk"], L["tick_w"], L["cat_h"]
    legend_rows, legend_h, legend_w, top_pad = L["legend_rows"], L["legend_h"], L["legend_w"], L["top_pad"]
    px, py, pw, ph = L["px"], L["py"], L["pw"], L["ph"]
    gap = float(el.get("gap_width", 150)) / 100.0
    inner = el.get("plot_inner")                       # explicit inner plot area, px inside the box
    if inner:
        px, py = x + float(inner[0]), y + float(inner[1])
        pw, ph = float(inner[2]), float(inner[3])

    vy = lambda v: py + ph - (v - vmin) / (vmax - vmin) * ph          # noqa: E731  value -> y
    vx = lambda v: px + (v - vmin) / (vmax - vmin) * pw               # noqa: E731  value -> x
    slot = (ph if kind == "bar" else pw) / n
    va_hidden = bool(el.get("value_axis_hidden"))      # tick labels of the value axis off
    show_grid = el.get("gridlines", True) is not False
    axis_col = str(el.get("axis_color") or AXIS_GRAY)
    cat_ticks = el.get("category_ticks", True) is not False
    if kind != "radar":
        for v in tk:
            if kind == "bar":
                if show_grid or v == vmin:
                    P["line"].append((vx(v), py, vx(v), py + ph, GRID_GRAY if v != vmin else axis_col, 1.0, None))
                if not va_hidden:
                    P["text"].append((vx(v), py + ph + 4.0, format_number(v, fmt), LABEL_INK, fs, "middle", "top", False))
            else:
                if show_grid or v == vmin:
                    P["line"].append((px, vy(v), px + pw, vy(v), GRID_GRAY if v != vmin else axis_col, 1.0, None))
                if not va_hidden:
                    P["text"].append((px - 5.0, vy(v), format_number(v, fmt), LABEL_INK, fs, "end", "middle", False))
        rot_lab = float(el.get("label_rot") or 0.0)
        rot_cat = bool(rot_lab) and kind not in ("bar", "pie", "doughnut", "radar")
        widest = max([mw(c, fs) for c in cats if c] + [0]) + 6.0
        # a rotated tick label only occupies ~one glyph of run width, so none of them is thinned out
        foot = (fs * 1.15 + 2.0) if rot_cat else (fs + 6.0 if kind == "bar" else widest)
        cat_unit = (el.get("category_axis") or {}).get("unit") if isinstance(el.get("category_axis"), dict) else None
        step = int(cat_unit) if cat_unit else max(1, int(math.ceil(foot / max(slot, 1.0))))
        for i, c in enumerate(cats):
            pos = i * slot + slot / 2.0
            if kind == "bar":
                if i % step == 0:
                    P["text"].append((px - 5.0, py + pos, c, LABEL_INK, fs, "end", "middle", False))
            else:
                if cat_ticks and not el.get("category_axis_hidden"):
                    P["line"].append((px + (i + 1) * slot, py + ph, px + (i + 1) * slot, py + ph + 3.0, axis_col, 1.0, None))
                if not el.get("category_axis_hidden") and (i % step == 0 or (i == n - 1 and n % step != 1)):
                    ly0 = vy(max(vmin, 0.0)) + 4.0 if el.get("cat_labels_at_zero") else py + ph + 4.0
                    item = (px + pos, ly0, c, LABEL_INK, fs, "middle", "top", False)
                    P["text"].append(item + (rot_lab,) if rot_cat else item)
        if kind == "bar":
            P["line"].append((px, py + ph, px + pw, py + ph, axis_col, 1.0, None))

    vy_sec = None
    if kind == "combo" and any(s["axis"] == "secondary" for s in ser):
        smin, smax, sunit = secondary_range(el)
        sax = el.get("secondary_axis") or {}
        sfmt = str(sax.get("format") or "General")
        scol = str(sax.get("label_color") or LABEL_INK)
        vy_sec = lambda v: py + ph - (v - smin) / (smax - smin) * ph          # noqa: E731
        for v in ticks(smin, smax, sunit):     # the right-hand axis is drawn, its gridlines are not repeated
            P["text"].append((px + pw + 5.0, vy_sec(v), format_number(v, sfmt), scol, fs, "start", "middle", False))

    def label(x_, y_, text, anchor="middle", color=None, size=None):
        P["text"].append((x_, y_, text, color or LABEL_INK, size or ds, anchor, "alphabetic", False))

    def chart_label(s, x_, y_, value, anchor="middle"):
        """A data label styled by its series: a combo may format/colour each plot differently."""
        label(x_, y_, format_number(value, str(s.get("label_format") or lfmt)), anchor,
              s.get("label_color"), float(s.get("label_size") or ds))

    def draw_bars(ser_list, orient):
        group = slot / (1.0 + gap)
        stacked = bool(el.get("stacked"))
        bwd = group / (1 if stacked else max(len(ser_list), 1))
        pos, neg = [0.0] * n, [0.0] * n              # one running stack per category, shared by the series
        for si, s in enumerate(ser_list):
            stk = s.get("stroke")
            stw = float(s.get("stroke_width") or 1.0) if stk else 0.0
            for i in range(n):
                v = s["values"][i] if i < len(s["values"]) else None
                if v is None:
                    continue
                if stacked:
                    base = pos[i] if v >= 0 else neg[i]
                    if v >= 0:
                        pos[i] += v
                    else:
                        neg[i] += v
                else:
                    base = max(vmin, 0.0)     # PowerPoint bases non-stacked columns at zero, not at the axis minimum
                lo_, hi_ = (base, base + v) if v >= 0 else (base + v, base)
                if orient == "column":
                    bx = px + i * slot + (slot - group) / 2.0 + (0.0 if stacked else si * bwd)
                    P["rect"].append((bx, vy(hi_), bwd, max(vy(lo_) - vy(hi_), 0.0), s["color"], stk, stw))
                    if labels:
                        if stacked:      # PowerPoint centres the labels of a stacked bar
                            chart_label(s, bx + bwd / 2.0, (vy(lo_) + vy(hi_)) / 2.0 + ds * 0.35, v)
                        else:
                            chart_label(s, bx + bwd / 2.0, vy(max(base, base + v) if v >= 0 else min(base, base + v)) - 3.0, v)
                else:
                    by = py + i * slot + (slot - group) / 2.0 + (0.0 if stacked else si * bwd)
                    P["rect"].append((vx(lo_), by, max(vx(hi_) - vx(lo_), 0.0), bwd, s["color"], stk, stw))
                    if labels:
                        if stacked:
                            chart_label(s, (vx(lo_) + vx(hi_)) / 2.0, by + bwd / 2.0 + ds * 0.35, v)
                        else:
                            chart_label(s, vx(hi_ if v >= 0 else lo_) + 4.0, by + bwd / 2.0, v, "start")

    def draw_lines(ser_list, vmap):
        marker = el.get("markers", n <= 40)
        for s in ser_list:
            line_w = float(s.get("line_width") or el.get("line_width", 2.0))
            pts = [(px + (i + 0.5) * slot, vmap(v) if v is not None else None) for i, v in enumerate(s["values"])]
            if el.get("area"):
                valid = [(i, p) for i, (p, v) in enumerate(zip(pts, s["values"])) if v is not None]
                if valid and max(v for v in s["values"] if v is not None) > vmin:
                    base = vmap(vmin)
                    rings = [[(valid[0][1][0], base)] + [p for _, p in valid] + [(valid[-1][1][0], base)]]
                    P["poly"].append((rings, s["color"], 0.35, None, 0))
            seg = []
            sdash = s.get("stroke_dash")
            line_off = bool(el.get("line_off"))          # markers-only: the source scatters, it does not connect
            for p, v in list(zip(pts, s["values"])) + [(None, "end")]:
                if v is None or p is None or p[1] is None:
                    if len(seg) > 1 and not line_off:
                        for a, b in zip(_smooth(seg, 8) if el.get("smooth") else seg,
                                        (_smooth(seg, 8) if el.get("smooth") else seg)[1:]):
                            P["line"].append((a[0], a[1], b[0], b[1], s["color"], line_w, sdash))
                    seg = []
                    continue
                seg.append(p)
            if marker:
                ms_ = float(el.get("marker_size", 5))
                tri = str(el.get("marker_shape") or "").lower().startswith("tri")
                for p, v in zip(pts, s["values"]):
                    if v is not None:
                        if tri:
                            P["poly"].append(([[[p[0], p[1] - ms_ * 0.62], [p[0] - ms_ * 0.58, p[1] + ms_ * 0.44],
                                                [p[0] + ms_ * 0.58, p[1] + ms_ * 0.44]]], s["color"], 1.0, "#FFFFFF", 0.75))
                        else:
                            P["circle"].append((p[0], p[1], ms_ / 2.0, s["color"], "#FFFFFF", 1.0))
            if labels:
                pos_ = str(s.get("label_pos") or "").lower()
                for p, v in zip(pts, s["values"]):
                    if v is None:
                        continue
                    if pos_ in ("r", "right"):
                        chart_label(s, p[0] + float(el.get("marker_size", 5)) / 2.0 + 4.0, p[1] + ds * 0.35, v, "start")
                    elif pos_ in ("b", "below"):
                        chart_label(s, p[0], p[1] + float(el.get("marker_size", 5)) / 2.0 + ds * 0.9, v)
                    else:
                        chart_label(s, p[0], p[1] - float(el.get("marker_size", 5)) / 2.0 - 3.0, v)

    if kind in ("column", "bar"):
        draw_bars(ser, kind)
    elif kind == "line":
        draw_lines(ser, vy)
    elif kind == "combo":
        draw_bars([s for s in ser if s["kind"] != "line"], "column")
        draw_lines([s for s in ser if s["kind"] == "line" and s["axis"] != "secondary"], vy)
        if vy_sec is not None:                    # the line that reads the right-hand axis
            draw_lines([s for s in ser if s["kind"] == "line" and s["axis"] == "secondary"], vy_sec)
    elif kind == "radar":
        cx, cy = px + pw / 2.0, py + ph / 2.0
        R = max(min(pw, ph) / 2.0 - fs * 0.9, 2.0)
        ang = [math.radians(-90.0 + 360.0 * i / n) for i in range(n)]
        ring_pts = lambda rr: [(cx + rr * math.cos(a), cy + rr * math.sin(a)) for a in ang]   # noqa: E731
        for v in tk:
            P["poly"].append(([ring_pts(R * (v - vmin) / (vmax - vmin))], None, 1.0, GRID_GRAY if v != vmin else AXIS_GRAY, 1.0))
        for a in ang:
            P["line"].append((cx, cy, cx + R * math.cos(a), cy + R * math.sin(a), GRID_GRAY, 1.0, None))
        for i, c in enumerate(cats):
            lx, ly = cx + (R + 6.0) * math.cos(ang[i]), cy + (R + 6.0) * math.sin(ang[i])
            ca = math.cos(ang[i])
            P["text"].append((lx, ly, c, LABEL_INK, fs, "middle" if abs(ca) < 0.3 else "start" if ca > 0 else "end",
                              "middle" if abs(ca) < 0.3 else "bottom" if math.sin(ang[i]) < 0 else "top", False))
        if not el.get("value_axis_hidden"):          # PowerPoint shows the value-axis tick labels unless switched off
            for v in tk:
                if v != vmin:
                    P["text"].append((cx + 3.0, cy - R * (v - vmin) / (vmax - vmin) - 2.0, format_number(v, fmt), LABEL_INK, fs * 0.9, "start", "alphabetic", False))
        for s in ser:
            pts = [(cx + R * (v - vmin) / (vmax - vmin) * math.cos(a), cy + R * (v - vmin) / (vmax - vmin) * math.sin(a))
                   for a, v in zip(ang, s["values"]) if v is not None]
            if len(pts) >= 3:
                fill_on = bool(s.get("area")) if s.get("area") is not None else bool(el.get("area"))
                op = float(el.get("area_opacity") or 0.45) if fill_on else 0.0
                P["poly"].append(([pts], s["color"], op, s["color"], 1.5))
                if el.get("markers", True):
                    for p in pts:
                        P["circle"].append((p[0], p[1], 2.5, s["color"], "#FFFFFF", 0.75))
    if legend == "right":
        legend_block(x + w - legend_w + 4.0, py + 6.0, legend_w - 4.0)
    elif legend == "bottom":
        # PowerPoint centres a bottom legend under the plot; draw it the same way
        leg_items = ser if kind not in ("pie", "doughnut", "pie3d") else [{"name": c} for c in cats]
        row_w = sum(mw(s["name"], fs) + 36 for s in leg_items) - 10.0
        legend_block(x + max(2.0, (w - row_w) / 2.0), y + h - legend_h + 2.0, w - 4.0)
    elif legend in ("top", "top_right"):
        if legend == "top_right":                    # PowerPoint parks it as a stack hugging the top-right corner
            cw = max([mw(s["name"], fs) for s in ser] + [fs]) + 44.0
            legend_block(x + w - cw - 6.0, y + title_h + 4.0, cw, frame=el.get("legend_frame"))
        else:
            legend_block(x + 2.0, y + title_h + 2.0, w - 4.0)
    if el.get("trendline") and kind in ("column", "bar", "line"):      # the chart's own regression line
        tl_col = str(el.get("trendline_color") or LABEL_INK)
        tl_w = float(el.get("trendline_width") or 1.5)
        for s in ser:
            pts = [(i, v) for i, v in enumerate(s["values"][:n]) if v is not None]
            if len(pts) < 2:
                continue
            mx = sum(i for i, _ in pts) / len(pts)
            my = sum(v for _, v in pts) / len(pts)
            den = sum((i - mx) ** 2 for i, _ in pts) or 1.0
            slope = sum((i - mx) * (v - my) for i, v in pts) / den
            inter = my - slope * mx
            P["line"].append((px, vy(slope * 0 + inter), px + pw, vy(slope * (n - 1) + inter),
                              tl_col, tl_w, el.get("trendline_dash")))
    return P
