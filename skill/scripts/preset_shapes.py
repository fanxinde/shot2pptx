#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Native PowerPoint preset shapes for the layout-plan vocabulary.

A ``rect`` element may carry ``"shape": "<preset>"``. A supported preset is written
as a real ``prstGeom`` into the PPTX, so the yellow adjustment handles and the
shape's own name stay editable. SVG and the Pillow preview have no presets, so
every preset drawn here needs the same outline as well.

Where the geometry comes from
--------------------------
PowerPoint ships about 180 presets and python-pptx enumerates all of their names
(``MSO_SHAPE``), so nothing has to be added for the *PPTX* side: a preset is always
the true native shape there, whatever is written below. What the PPTX does not give
are the outlines for SVG, the Pillow preview and the shape recogniser
(``fit_shape.py``), and those live in this file.

Two kinds of entries share one interface (``outline`` / ``svg_path`` /
``adjustments``):

* ``block_arc``, its cropped variant and ``left_right_arrow`` — hand-written and
  once compared with a real DrawingML renderer;
* the generic table ``PRESETS`` — one small function per preset returning its outline
  as lines and true ellipse arcs, written after the preset definitions of ECMA-376
  Part 1, 20.1.10. These outlines were NOT compared with an Office render (no office
  suite is part of the workflow); they are what the recogniser matches a source
  against, so a preset that fits a PowerPoint-drawn source with IoU >= 0.99 is also
  evidence that its outline is right.

Plan attributes (source px)
---------------------------
``x, y, w, h``   the shape's box before rotation
``rot``          clockwise rotation in degrees about the box centre (optional)
``adj``          the preset's adjustment handles as fractions (``val 50000`` -> 0.5);
                 a preset keeps PowerPoint's default for a value that is left out
``angles``      ``[start, end]`` in degrees for ``block_arc`` / ``pie`` / ``chord``
                 (0 = 3 o'clock, 90 = 6 o'clock, clockwise)
legacy helpers: ``block_arc`` takes ``thickness`` in px; ``left_right_arrow`` takes
``shaft`` (shaft height / h) and ``head`` (px).

Names are the OOXML preset names (``rightArrow``, ``chevron``, ``star5`` ...) plus a
few snake_case aliases (``block_arc``, ``left_right_arrow``, ``right_arrow`` ...).
"""
from __future__ import annotations

import cmath
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

ALIASES = {
    "block_arc": "blockArc",
    "left_right_arrow": "leftRightArrow",
    "up_down_arrow": "upDownArrow",
    "right_arrow": "rightArrow",
    "left_arrow": "leftArrow",
    "up_arrow": "upArrow",
    "down_arrow": "downArrow",
    "oval": "ellipse",
    "rounded_rectangle": "roundRect",
    "right_triangle": "rtTriangle",
    "home_plate": "homePlate",
}


def canonical(shape_name: Any) -> Any:
    return ALIASES.get(shape_name, shape_name) if isinstance(shape_name, str) else shape_name


def preset_names() -> List[str]:
    """Every preset all three renderers can draw (canonical names)."""
    return list(PRESETS)


def adj_defaults(shape_name: str) -> List[float]:
    return list(PRESETS[canonical(shape_name)]["adj"])


def _box(el: Dict[str, Any]) -> Tuple[float, float, float, float]:
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    return x, y, x + float(el.get("w", 0)), y + float(el.get("h", 0))


def _turn(pts: List[Tuple[float, float]], el: Dict[str, Any]) -> List[Tuple[float, float]]:
    """Rotate points about the box centre by the element's ``rot`` (clockwise degrees)."""
    deg = float(el.get("rot", 0) or 0) % 360.0
    if not deg:
        return pts
    l, t, r, b = _box(el)
    cx, cy = (l + r) / 2.0, (t + b) / 2.0
    k = complex(math.cos(math.radians(deg)), math.sin(math.radians(deg)))
    return [(cx + (complex(x - cx, y - cy) * k).real, cy + (complex(x - cx, y - cy) * k).imag) for x, y in pts]


# ---------------------------------------------------------------------------
# block arc (compared with a real DrawingML renderer)
# ---------------------------------------------------------------------------


def _arc_angles(el: Dict[str, Any]) -> Tuple[float, float]:
    a = el.get("angles") or [180.0, 270.0]
    return float(a[0]) % 360.0, float(a[1]) % 360.0


def _ellipse_pt(cx: float, cy: float, rx: float, ry: float, deg: float) -> Tuple[float, float]:
    """Point seen at the true (polar) angle ``deg`` from the centre.

    DrawingML measures arc angles to the point itself (the ray from the centre), not
    to the ellipse's parametric angle. Both agree on a circle and differ on a stretched
    box; checked against a real DrawingML renderer on a 220x150 box.
    """
    t = math.radians(deg)
    k = 1.0 / math.hypot(ry * math.cos(t), rx * math.sin(t))
    return cx + rx * ry * k * math.cos(t), cy + rx * ry * k * math.sin(t)


def _param_sweep(rx: float, ry: float, start: float, sweep: float) -> float:
    """Parametric sweep (0..360) between two true angles; on a stretched ellipse this is what
    SVG's arc flags are measured in."""
    a0 = math.atan2(rx * math.sin(math.radians(start)), ry * math.cos(math.radians(start)))
    a1 = math.atan2(rx * math.sin(math.radians(start + sweep)), ry * math.cos(math.radians(start + sweep)))
    return math.degrees((a1 - a0) % (2 * math.pi))


def _svg_flags(rx: float, ry: float, start: float, sweep: float) -> Tuple[int, int]:
    """(large-arc, sweep) for an SVG arc that is the DrawingML arc ``sweep`` from ``start``.

    Clockwise DrawingML sweeps run forward (sweep flag 1) and take the large arc past 180;
    a counter-clockwise sweep of the same two endpoints runs back the other way (flag 0),
    so it is the long arc when the forward way is the short one.
    """
    pos = _param_sweep(rx, ry, start, sweep)
    return (1 if pos > 180.0 else 0, 1) if sweep >= 0 else (0 if pos > 180.0 else 1, 0)


def _arc_steps(start: float, sweep: float) -> List[float]:
    """Flatten a sweep of ``sweep`` degrees into ~1.5-degree steps."""
    n = max(2, int(math.ceil(abs(sweep) / 1.5)))
    return [start + sweep * i / n for i in range(n + 1)]


def block_arc_radii(el: Dict[str, Any]) -> Tuple[float, float, float, float, float]:
    """(cx, cy, r_out, r_in, thickness_px) of the ring."""
    l, t, r, b = _box(el)
    w, h = r - l, b - t
    ss = min(w, h)
    thick = float(el.get("thickness", ss / 4.0))
    thick = max(0.0, min(thick, ss / 2.0))          # DrawingML pins a3 to 50000
    cx, cy = l + w / 2.0, t + h / 2.0
    return cx, cy, w / 2.0, max(0.0, w / 2.0 - thick), thick


def block_arc_sweep(el: Dict[str, Any]) -> Tuple[float, float]:
    """(start, clockwise sweep) in degrees, like DrawingML's stAng / swAng."""
    start, end = _arc_angles(el)
    sweep = (end - start) % 360.0
    return start, sweep


def _block_arc_outline(el: Dict[str, Any]) -> List[List[Tuple[float, float]]]:
    cx, cy, ro_x, ri_x, thick = block_arc_radii(el)
    l, t, r, b = _box(el)
    ro_y, ri_y = (b - t) / 2.0, max(0.0, (b - t) / 2.0 - thick)
    start, sweep = block_arc_sweep(el)
    outer = [_ellipse_pt(cx, cy, ro_x, ro_y, a) for a in _arc_steps(start, sweep)]
    inner = [_ellipse_pt(cx, cy, ri_x, ri_y, a) for a in reversed(_arc_steps(start, sweep))]
    return [outer + inner]


def _block_arc_svg(el: Dict[str, Any]) -> str:
    cx, cy, ro_x, ri_x, thick = block_arc_radii(el)
    l, t, r, b = _box(el)
    ro_y, ri_y = (b - t) / 2.0, max(0.0, (b - t) / 2.0 - thick)
    start, sweep = block_arc_sweep(el)
    x0, y0 = _ellipse_pt(cx, cy, ro_x, ro_y, start)
    x1, y1 = _ellipse_pt(cx, cy, ro_x, ro_y, start + sweep)
    x2, y2 = _ellipse_pt(cx, cy, ri_x, ri_y, start + sweep)
    x3, y3 = _ellipse_pt(cx, cy, ri_x, ri_y, start)
    lo, so = _svg_flags(ro_x, ro_y, start, sweep)
    li, si = _svg_flags(ri_x, ri_y, start + sweep, -sweep)
    f = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")
    return (
        f"M{f(x0)},{f(y0)}"
        f"A{f(ro_x)},{f(ro_y)} 0 {lo} {so} {f(x1)},{f(y1)}"
        f"L{f(x2)},{f(y2)}"
        f"A{f(ri_x)},{f(ri_y)} 0 {li} {si} {f(x3)},{f(y3)}"
        "Z"
    )


def _block_arc_adjustments(el: Dict[str, Any]) -> List[Tuple[str, int]]:
    l, t, r, b = _box(el)
    ss = min(r - l, b - t)
    start, sweep = block_arc_sweep(el)
    thick = block_arc_radii(el)[4]
    return [
        ("adj1", int(round(start * 60000))),                   # stAng
        ("adj2", int(round((start + sweep) * 60000)) % 21600000),  # istAng
        ("adj3", int(round(thick / ss * 100000)) if ss else 0),  # thickness
    ]


# ---------------------------------------------------------------------------
# block arc cropped by straight cuts (a flat baseline and / or a flat centre gap)
#
# PowerPoint's block arc can only end on radial lines. When the source ring is
# cropped by straight lines that do not pass through the centre (a baseline under the
# ring, a gap beside it), a radial end would tilt by a few degrees and the bottom is
# no longer horizontal. The plan then adds ``"cut": {"x_max": .., "y_max": ..}`` and the
# shape is written as a custom geometry made of two true arcs and two lines.
# ---------------------------------------------------------------------------


def _ang(cx: float, cy: float, p: Tuple[float, float]) -> float:
    return math.degrees(math.atan2(p[1] - cy, p[0] - cx)) % 360.0


def _sweep(a0: float, a1: float) -> float:
    """Smallest signed sweep (degrees, clockwise positive) from angle a0 to a1."""
    return (a1 - a0 + 180.0) % 360.0 - 180.0


def block_arc_cut(el: Dict[str, Any]) -> Optional[dict]:
    """Geometry of a cropped block arc, or None when the element has no ``cut``.

    Supported configuration: one vertical and one horizontal cut whose corner lies in
    the ring's hole and whose lines cut the ring on the far side from the centre
    (centre below the baseline and beside the gap), the usual cropped-ring figure.
    Raises ``ValueError`` for anything else.
    """
    cut = el.get("cut")
    if cut is None:
        return None
    if not isinstance(cut, dict):
        raise ValueError("block_arc cut must be an object like {\"x_max\": 362.9, \"y_max\": 316.4}")
    sx = -1.0 if "x_max" in cut else (1.0 if "x_min" in cut else 0.0)
    sy = -1.0 if "y_max" in cut else (1.0 if "y_min" in cut else 0.0)
    if not sx or not sy:
        raise ValueError("block_arc cut needs one x cut (x_max or x_min) and one y cut (y_max or y_min)")
    cx, cy, ro_x, ri_x, thick = block_arc_radii(el)
    l, t, r, b = _box(el)
    ro_y = (b - t) / 2.0
    ri_y = max(0.0, ro_y - thick)
    xc = float(cut["x_max"] if sx < 0 else cut["x_min"])
    yc = float(cut["y_max"] if sy < 0 else cut["y_min"])
    dx, dy = -sx * (cx - xc), -sy * (cy - yc)   # > 0: the centre lies beyond the cut lines (sx, sy point to the visible side)
    if dx < 0 or dy < 0 or (dx / max(ri_x, 1e-9)) ** 2 + (dy / max(ri_y, 1e-9)) ** 2 >= 1.0:
        raise ValueError("block_arc cut: only a corner cut through the hole is supported "
                         "(both cut lines on the far side of the centre)")
    root = lambda v: math.sqrt(max(0.0, 1.0 - v))
    ho = ro_x * root((dy / ro_y) ** 2)             # outer half-chord along the horizontal cut
    vo = ro_y * root((dx / ro_x) ** 2)             # outer half-chord along the vertical cut
    hi = ri_x * root((dy / ri_y) ** 2) if ri_y else 0.0
    vi = ri_y * root((dx / ri_x) ** 2) if ri_x else 0.0
    P_h, P_v = (cx + sx * ho, yc), (xc, cy + sy * vo)      # outer circle on each cut line
    Q_h, Q_v = (cx + sx * hi, yc), (xc, cy + sy * vi)      # inner circle on each cut line
    th_h, th_v, th_qv, th_qh = (_ang(cx, cy, p) for p in (P_h, P_v, Q_v, Q_h))
    sw_o = _sweep(th_h, th_v)                      # outer arc: horizontal cut -> vertical cut
    sw_i = _sweep(th_qv, th_qh)                    # inner arc: back from the vertical to the horizontal cut

    def on_outer(th: float) -> bool:
        s = _sweep(th_h, th)
        return 0.0 <= s <= sw_o if sw_o > 0 else sw_o <= s <= 0.0

    xs, ys = [P_h[0], P_v[0]], [P_h[1], P_v[1]]
    for th, px in ((0.0, cx + ro_x), (180.0, cx - ro_x)):        # leftmost / rightmost point of the ellipse
        if on_outer(th):
            xs.append(px)
    for th, py in ((90.0, cy + ro_y), (270.0, cy - ro_y)):        # lowest / highest point of the ellipse
        if on_outer(th):
            ys.append(py)
    outer = [_ellipse_pt(cx, cy, ro_x, ro_y, a) for a in _arc_steps(th_h, sw_o)]
    inner = [_ellipse_pt(cx, cy, ri_x, ri_y, a) for a in _arc_steps(th_qv, sw_i)]
    return {
        "outer": (th_h, sw_o), "inner": (th_qv, sw_i),
        "P_h": P_h, "P_v": P_v, "Q_h": Q_h, "Q_v": Q_v,
        "bbox": (min(xs), min(ys), max(xs), max(ys)),
        "ring": outer + inner,                  # closed polygon: along the outer arc, back along the inner
        "radii": (ro_x, ro_y, ri_x, ri_y),
    }


def _cut_svg(el: Dict[str, Any], g: dict) -> str:
    ro_x, ro_y, ri_x, ri_y = g["radii"]
    f = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")
    pt = lambda p: f"{f(p[0])},{f(p[1])}"
    lo, so = _svg_flags(ro_x, ro_y, *g["outer"])
    li, si = _svg_flags(ri_x, ri_y, *g["inner"])
    return (f"M{pt(g['P_h'])}A{f(ro_x)},{f(ro_y)} 0 {lo} {so} {pt(g['P_v'])}"
            f"L{pt(g['Q_v'])}A{f(ri_x)},{f(ri_y)} 0 {li} {si} {pt(g['Q_h'])}Z")


def _cut_outline(g: dict) -> List[List[Tuple[float, float]]]:
    return [g["ring"]]


def custgeom_xml(el: Dict[str, Any], emu_per_px: float) -> str:
    """``<a:custGeom>`` (without namespace declarations) of a cropped block arc.

    Two true ``arcTo`` arcs and two lines — the geometry PowerPoint itself writes for a
    shape made from 合并形状 — so the baseline and the gap edge are exactly straight and
    the arcs stay perfect. Coordinates are EMU relative to the shape's own bounding box.
    """
    g = block_arc_cut(el)
    if g is None:
        raise ValueError("custgeom_xml needs a block_arc with a cut")
    l, t, r, b = g["bbox"]
    E = emu_per_px
    ro_x, ro_y, ri_x, ri_y = (int(round(v * E)) for v in g["radii"])
    W, H = max(1, int(round((r - l) * E))), max(1, int(round((b - t) * E)))
    X = lambda p: int(round((p[0] - l) * E))
    Y = lambda p: int(round((p[1] - t) * E))
    arc = lambda rad, spec: ('<a:arcTo wR="%d" hR="%d" stAng="%d" swAng="%d"/>'
                             % (rad[0], rad[1], int(round(spec[0] % 360.0 * 60000)), int(round(spec[1] * 60000))))
    a_o = arc((ro_x, ro_y), g["outer"])
    a_i = arc((ri_x, ri_y), g["inner"])
    return ('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
            f'<a:rect l="0" t="0" r="{W}" b="{H}"/>'
            f'<a:pathLst><a:path w="{W}" h="{H}">'
            f'<a:moveTo><a:pt x="{X(g["P_h"])}" y="{Y(g["P_h"])}"/></a:moveTo>{a_o}'
            f'<a:lnTo><a:pt x="{X(g["Q_v"])}" y="{Y(g["Q_v"])}"/></a:lnTo>{a_i}'
            f'<a:close/></a:path></a:pathLst></a:custGeom>')


def cut_bbox(el: Dict[str, Any]) -> Optional[Tuple[float, float, float, float]]:
    """l, t, r, b of a cropped block arc in plan px (None when there is no cut)."""
    g = block_arc_cut(el)
    return g["bbox"] if g else None


# ---------------------------------------------------------------------------
# left-right block arrow (compared with a real DrawingML renderer)
# ---------------------------------------------------------------------------


def _arrow_metrics(el: Dict[str, Any]):
    l, t, r, b = _box(el)
    w, h = r - l, b - t
    ss = min(w, h)
    adj = el.get("adj")
    if adj:                                                                   # [shaft / h, head / min(w, h)]
        shaft, head = float(adj[0]), float(adj[1]) * ss
    else:
        shaft, head = float(el.get("shaft", 0.5)), float(el.get("head", ss / 2.0))
    shaft = min(max(shaft, 0.0), 1.0)
    head = min(max(head, 0.0), w / 2.0)        # adj2 is pinned to 100000 * w / ss
    dx1 = head
    y1 = h * shaft / 2.0
    return l, t, r, b, w, h, ss, dx1, y1


def _left_right_arrow_outline(el: Dict[str, Any]) -> List[List[Tuple[float, float]]]:
    l, t, r, b, w, h, ss, dx1, y1 = _arrow_metrics(el)
    vc = t + h / 2.0
    x1, x2 = l + dx1, r - dx1
    return [[
        (l, vc), (x1, t), (x1, vc - y1), (x2, vc - y1), (x2, t),
        (r, vc), (x2, b), (x2, vc + y1), (x1, vc + y1), (x1, b),
    ]]


def _left_right_arrow_svg(el: Dict[str, Any]) -> str:
    ring = _left_right_arrow_outline(el)[0]
    return "M" + "L".join(f"{x:.3f},{y:.3f}" for x, y in ring) + "Z"


def _left_right_arrow_adjustments(el: Dict[str, Any]) -> List[Tuple[str, int]]:
    l, t, r, b, w, h, ss, dx1, y1 = _arrow_metrics(el)
    return [
        ("adj1", int(round(y1 * 2.0 / h * 100000)) if h else 50000),   # shaft height / h
        ("adj2", int(round(dx1 / ss * 100000)) if ss else 50000),      # head length / min(w, h)
    ]


# ---------------------------------------------------------------------------
# generic presets
#
# An outline is a list of closed rings; a ring is a list of commands
#   ("M", x, y) | ("L", x, y) | ("A", cx, cy, rx, ry, start_deg, sweep_deg)
# where the arc runs clockwise for a positive sweep (true angles, like ``arcTo``).
# A preset function gets ``(l, t, r, b, A)``: the box and the adjustment
# fractions with the defaults filled in.
# ---------------------------------------------------------------------------


def _poly(*pts) -> list:
    pts = [(float(x), float(y)) for x, y in pts]
    return [("M", *pts[0])] + [("L", *p) for p in pts[1:]]


def _ss(l, t, r, b) -> float:
    return min(r - l, b - t)


def _clip(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return min(max(float(v), lo), hi)


def _ellipse_ring(cx: float, cy: float, rx: float, ry: float) -> list:
    """One ring: two half arcs, like the ``ellipse`` preset."""
    if rx <= 0.0 or ry <= 0.0:
        return _poly((cx - rx, cy - ry), (cx + rx, cy - ry), (cx + rx, cy + ry), (cx - rx, cy + ry))
    return [("M", cx - rx, cy), ("A", cx, cy, rx, ry, 180.0, 180.0), ("A", cx, cy, rx, ry, 0.0, 180.0)]


def _g_rect(l, t, r, b, A):
    return [_poly((l, t), (r, t), (r, b), (l, b))]


def _g_round_rect(l, t, r, b, A):
    """``roundRect``: adj = corner radius / min(w, h), pinned to 0.5."""
    q = _ss(l, t, r, b) * _clip(A[0], 0.0, 0.5)
    if q <= 0.0:
        return _g_rect(l, t, r, b, A)
    ring = [("M", l + q, t), ("L", r - q, t)]
    for (cx, cy, st), nxt in zip(((r - q, t + q, -90.0), (r - q, b - q, 0.0), (l + q, b - q, 90.0), (l + q, t + q, 180.0)),
                                 ((r, b - q), (l + q, b), (l, t + q), None)):
        ring.append(("A", cx, cy, q, q, st, 90.0))
        if nxt:
            ring.append(("L", *nxt))
    return [ring]


def _g_round2_same_rect(l, t, r, b, A):
    """``round2SameRect``: the top two corners rounded, the bottom two square.
    adj1 = top-left radius / min(w, h), adj2 = top-right radius / min(w, h), both pinned to 0.5."""
    q1 = _ss(l, t, r, b) * _clip(A[0], 0.0, 0.5)
    q2 = _ss(l, t, r, b) * _clip(A[1], 0.0, 0.5)
    ring = [("M", l + q1, t), ("L", r - q2, t)]
    if q2 > 0.0:
        ring.append(("A", r - q2, t + q2, q2, q2, -90.0, 90.0))
    else:
        ring.append(("L", r, t))
    ring.append(("L", r, b))
    ring.append(("L", l, b))
    if q1 > 0.0:
        ring.append(("L", l, t + q1))
        ring.append(("A", l + q1, t + q1, q1, q1, 180.0, 90.0))
    else:
        ring.append(("L", l, t))
    return [ring]


def _g_ellipse(l, t, r, b, A):
    return [_ellipse_ring((l + r) / 2.0, (t + b) / 2.0, (r - l) / 2.0, (b - t) / 2.0)]


def _g_donut(l, t, r, b, A):
    """``donut``: adj = ring thickness, as a fraction of min(w, h)."""
    cx, cy, hx, hy = (l + r) / 2.0, (t + b) / 2.0, (r - l) / 2.0, (b - t) / 2.0
    d = _ss(l, t, r, b) * _clip(A[0], 0.0, 0.5)
    return [_ellipse_ring(cx, cy, hx, hy), _ellipse_ring(cx, cy, hx - d, hy - d)]


def _sector(el):
    l, t, r, b = _box(el)
    cx, cy, hx, hy = (l + r) / 2.0, (t + b) / 2.0, (r - l) / 2.0, (b - t) / 2.0
    start, end = _arc_angles(el) if el.get("angles") else (0.0, 270.0)
    return cx, cy, hx, hy, start, (end - start) % 360.0 or 360.0


def _g_pie(l, t, r, b, A, el):
    cx, cy, hx, hy, start, sweep = _sector(el)
    px, py = _ellipse_pt(cx, cy, hx, hy, start)
    return [[("M", cx, cy), ("L", px, py), ("A", cx, cy, hx, hy, start, sweep)]]


def _g_chord(l, t, r, b, A, el):
    cx, cy, hx, hy, start, sweep = _sector(el)
    if not el.get("angles"):
        start, sweep = 45.0, 225.0
    px, py = _ellipse_pt(cx, cy, hx, hy, start)
    return [[("M", px, py), ("A", cx, cy, hx, hy, start, sweep)]]


def _g_triangle(l, t, r, b, A):
    """``triangle`` (isosceles): adj = base inset / w at each end (default 0 = full base)."""
    x1 = (r - l) * _clip(A[0], 0.0, 0.5)
    return [_poly(((l + r) / 2.0, t), (r - x1, b), (l + x1, b))]


def _g_right_triangle(l, t, r, b, A):
    """``rtTriangle``: adj = the first leg as a fraction of the box (0 = the whole box)."""
    a = _clip(A[0], 0.0, 0.5)
    return [_poly((l + (r - l) * a, t), (r, b), (l, b))]


def _g_diamond(l, t, r, b, A):
    """``diamond``: adj = waist inset / (w, h), 0.5 -> the widest diamond."""
    a = _clip(A[0], 0.0, 0.5)
    w, h = r - l, b - t
    return [_poly((l, t + h / 2.0), (l + w * a, t), (r, t + h / 2.0), (l + w * a, b))]


def _g_parallelogram(l, t, r, b, A):
    """``parallelogram``: adj = slant / min(w, h)."""
    d = _ss(l, t, r, b) * _clip(A[0], 0.0, (r - l) / max(_ss(l, t, r, b), 1e-9))
    return [_poly((l + d, t), (r, t), (r - d, b), (l, b))]


def _g_trapezoid(l, t, r, b, A):
    """``trapezoid``: adj = 2 * top inset / min(w, h) (narrow top)."""
    ss = _ss(l, t, r, b)
    x1 = ss * _clip(A[0], 0.0, 0.5 * (r - l) / max(ss, 1e-9)) / 2.0
    return [_poly((l + x1, t), (r - x1, t), (r, b), (l, b))]


def _regular(n: int, first_deg: float):
    def fn(l, t, r, b, A):
        pts = [cmath.rect(1.0, math.radians(first_deg + 360.0 * k / n)) for k in range(n)]
        xs, ys = [p.real for p in pts], [p.imag for p in pts]
        sx = (r - l) / (max(xs) - min(xs)) if max(xs) > min(xs) else (r - l)
        sy = (b - t) / (max(ys) - min(ys))
        return [_poly(*[(l + (x - min(xs)) * sx, t + (y - min(ys)) * sy) for x, y in zip(xs, ys)])]
    return fn


def _g_hexagon(l, t, r, b, A):
    """``hexagon``: adj = cut / min(w, h); 0.25 gives the regular hexagon in a square."""
    ss = _ss(l, t, r, b)
    x1 = ss * _clip(A[0], 0.0, 0.5 * (r - l) / max(ss, 1e-9))
    vc = (t + b) / 2.0
    return [_poly((l, vc), (l + x1, t), (r - x1, t), (r, vc), (r - x1, b), (l + x1, b))]


def _g_octagon(l, t, r, b, A):
    """``octagon``: adj = corner cut / min(w, h); 0.25 gives the regular octagon in a square."""
    c = _ss(l, t, r, b) * _clip(A[0], 0.0, 0.5)
    return [_poly((l + c, t), (r - c, t), (r, t + c), (r, b - c), (r - c, b), (l + c, b), (l, b - c), (l, t + c))]


def _g_chevron(l, t, r, b, A):
    """``chevron``: adj = notch depth / min(w, h). ECMA-376: the point sits on the
    right edge (the middle-right vertex is ``(r, vc)``) and the notch cuts into the
    left edge — the same direction as PowerPoint's own CHEVRON and the legacy
    ``chevron_points`` helper in plan_to_svg.py / render_preview.py."""
    ss = _ss(l, t, r, b)
    d = ss * _clip(A[0], 0.0, 0.5 * (r - l) / max(ss, 1e-9))
    vc = (t + b) / 2.0
    return [_poly((l, t), (r - d, t), (r, vc), (r - d, b), (l, b), (l + d, vc))]


def _g_home_plate(l, t, r, b, A):
    """``homePlate``: adj = point depth / min(w, h)."""
    ss = _ss(l, t, r, b)
    d = ss * _clip(A[0], 0.0, (r - l) / max(ss, 1e-9))
    vc = (t + b) / 2.0
    return [_poly((l, t), (r - d, t), (r, vc), (r - d, b), (l, b))]


def _star(n: int):
    def fn(l, t, r, b, A):
        k = 2.0 * _clip(A[0], 0.0, 0.5)        # inner radius / outer radius
        raw = []
        for j in range(n):
            raw.append(cmath.rect(1.0, math.radians(-90.0 + 360.0 * j / n)))
            raw.append(cmath.rect(k, math.radians(-90.0 + 360.0 * (j + 0.5) / n)))
        xs, ys = [p.real for p in raw], [p.imag for p in raw]
        sx = (r - l) / (max(xs) - min(xs))
        sy = (b - t) / (max(ys) - min(ys))
        return [_poly(*[(l + (x - min(xs)) * sx, t + (y - min(ys)) * sy) for x, y in zip(xs, ys)])]
    return fn


def _g_plus(l, t, r, b, A):
    """``mathPlus``: adj = arm thickness / min(w, h)."""
    d = _ss(l, t, r, b) * _clip(A[0], 0.0, 0.5) / 2.0
    hc, vc = (l + r) / 2.0, (t + b) / 2.0
    x1, x2, y1, y2 = hc - d, hc + d, vc - d, vc + d
    return [_poly((l, y1), (x1, y1), (x1, t), (x2, t), (x2, y1), (r, y1),
                  (r, y2), (x2, y2), (x2, b), (x1, b), (x1, y2), (l, y2))]


def _g_right_brace(l, t, r, b, A):
    """``rightBrace`` (ECMA-376): adj1 = curl size / ss, adj2 = notch position / h.

    The stroked geometry is the centreline curve of the ECMA path (PowerPoint strokes
    the same open curve: its fill="none" path). The ring here runs forward and then
    retraces itself backwards, so the closed-ring stroke draws only the curly curve
    (no straight closing edge) and the fill stays a zero-area region.
    """
    w, h = r - l, b - t
    ss = min(w, h)
    if w <= 0 or h <= 0 or ss <= 0:
        return [_poly((l, t), (r, t), (r, b), (l, b))]
    a2 = _clip(A[1], 0.0, 1.0)
    max_a1 = min(1.0 - a2, a2) / 2.0 * h / ss
    a1 = _clip(A[0], 0.0, max_a1)
    wd2 = w / 2.0
    hc = l + wd2
    y1 = ss * a1
    y3 = t + h * a2
    y2, y4 = y3 - y1, b - y1
    ring = [("M", l, t),
            ("A", l, t + y1, wd2, y1, 270.0, 90.0),
            ("L", hc, y2),
            ("A", r, y2, wd2, y1, 180.0, -90.0),
            ("A", r, y3 + y1, wd2, y1, 270.0, -90.0),
            ("L", hc, y4),
            ("A", l, y4, wd2, y1, 0.0, 90.0),
            ("A", l, y4, wd2, y1, 90.0, -90.0),
            ("L", hc, y3 + y1),
            ("A", r, y3 + y1, wd2, y1, 180.0, 90.0),
            ("A", r, y2, wd2, y1, 90.0, 90.0),
            ("L", hc, t + y1),
            ("A", l, t + y1, wd2, y1, 0.0, -90.0)]
    return [ring]


def _arrow(heading_deg: float, two_way: bool = False):
    """Block arrow(s) along ``heading`` (0 = right, 90 = down, clockwise).
    A = [shaft thickness / box thickness, head length / min(w, h)], where the box thickness is
    measured across the arrow (w for an up / down arrow, h for a left / right arrow)."""
    def fn(l, t, r, b, A):
        hx, hy = (r - l) / 2.0, (b - t) / 2.0
        ss = 2.0 * min(hx, hy)
        across = round(heading_deg % 180.0) == 90          # heads along the box height: length and thickness swap
        half_len, half_thick = (hy, hx) if across else (hx, hy)
        shaft = half_thick * _clip(A[0])
        head = min(ss * _clip(A[1]), half_len, 2.0 * half_len - 1e-6)
        if two_way:
            pts = [(-half_len + head, -shaft), (half_len - head, -shaft), (half_len - head, -half_thick),
                   (half_len, 0.0), (half_len - head, half_thick), (half_len - head, shaft),
                   (-half_len + head, shaft), (-half_len + head, half_thick), (-half_len, 0.0),
                   (-half_len + head, -half_thick)]
        else:
            pts = [(-half_len, -shaft), (half_len - head, -shaft), (half_len - head, -half_thick),
                   (half_len, 0.0), (half_len - head, half_thick), (half_len - head, shaft), (-half_len, shaft)]
        k = cmath.exp(1j * math.radians(heading_deg))        # (length across, thickness) turned by the heading
        cx, cy = (l + r) / 2.0, (t + b) / 2.0
        return [_poly(*[(cx + (complex(x, y) * k).real, cy + (complex(x, y) * k).imag) for x, y in pts])]
    return fn


def _g_notched_arrow(l, t, r, b, A):
    """``notchedRightArrow``: A = [shaft height / h, head length / min(w, h)]; the tail
    (left) end carries a triangular notch whose depth equals half the shaft height,
    per the ECMA-376 Part 1, 20.1.10 preset definition."""
    ss = _ss(l, t, r, b)
    shaft = (b - t) * _clip(A[0]) / 2.0                     # half shaft height
    head = ss * _clip(A[1], 0.0, (r - l) / max(ss, 1e-9))   # head length
    vc = (t + b) / 2.0
    x2 = r - head
    return [_poly((l, vc - shaft), (x2, vc - shaft), (x2, t), (r, vc),
                  (x2, b), (x2, vc + shaft), (l, vc + shaft), (l + shaft, vc))]


def _g_frame(l, t, r, b, A):
    """``frame``: adj = border / min(w, h)."""
    q = _ss(l, t, r, b) * _clip(A[0], 0.0, 0.5)
    if q <= 0.0:
        return _g_rect(l, t, r, b, A)
    return [_poly((l, t), (r, t), (r, b), (l, b)),
            [("M", l + q, t + q), ("L", l + q, b - q), ("L", r - q, b - q), ("L", r - q, t + q)]]


def _g_corner(l, t, r, b, A):
    """``corner``: adj = arm thickness / min(w, h)."""
    x1 = _ss(l, t, r, b) * _clip(A[0])
    return [_poly((l, t), (r, t), (r, t + x1), (l + x1, t + x1), (l + x1, b), (l, b))]


def _g_left_brace(l, t, r, b, A):
    """``leftBrace``: adj = band thickness / min(w, h) (the preset's single ``adj``).

    The centre line runs: horizontal stub at the top-right tip, quarter-circle hook
    down onto the spine, down the spine, a quarter circle into the left cusp at the
    middle, mirrored below; the band is the centre line offset by half the thickness
    along its normal. The PPTX side writes the true native ``leftBrace`` preset with
    the same ``adj``; this outline (arc-approximated) is only for SVG and the preview.
    """
    w, h = r - l, b - t
    ss = min(w, h)
    x1 = ss * _clip(A[0], 0.0, 1.0)
    cy = (t + b) / 2.0
    R = min(4.0 * x1, max(0.0, w - x1), h / 4.0)
    if x1 <= 0.0 or R <= 0.0:
        return [_poly((l, t), (r, t), (r, b), (l, b))]
    spine = l + R
    half = max(x1 / 2.0, 0.15)

    def arc(cx, cy0, a0, a1, n=12):
        return [(cx + R * math.cos(math.radians(a)), cy0 + R * math.sin(math.radians(a)))
                for a in (a0 + (a1 - a0) * i / n for i in range(n + 1))]

    def seg(p0, p1, step=3.0):
        d = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        n = max(1, int(d / step))
        return [(p0[0] + (p1[0] - p0[0]) * i / n, p0[1] + (p1[1] - p0[1]) * i / n) for i in range(n + 1)]

    cl = [(r, t + half)]
    cl += seg(cl[-1], (spine + R, t + half))[1:]
    cl += arc(spine + R, t + half + R, 270.0, 180.0)[1:]           # top hook -> spine
    cl += seg((spine, t + half + R), (spine, cy - R))[1:]          # down the spine
    cl += arc(l, cy - R, 0.0, 90.0)[1:]                            # into the left cusp
    cl += arc(l, cy + R, 270.0, 360.0)[1:]                         # cusp -> lower spine
    cl += seg((spine, cy + R), (spine, b - half - R))[1:]
    cl += arc(spine + R, b - half - R, 180.0, 270.0)[1:]           # bottom hook -> stub
    cl += seg(cl[-1], (r, b - half))[1:]

    band: List[Tuple[float, float]] = []
    back: List[Tuple[float, float]] = []
    for i, (x, y) in enumerate(cl):
        if i == 0:
            dx, dy = cl[1][0] - x, cl[1][1] - y
        else:
            dx, dy = x - cl[i - 1][0], y - cl[i - 1][1]
        n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n, dx / n
        band.append((x + nx * half, y + ny * half))
        back.append((x - nx * half, y - ny * half))
    pts = band + back[::-1]
    return [[("M",) + pts[0]] + [("L",) + p for p in pts[1:]]]


def _guides_plain(A, el=None):
    """``adj`` / ``adj1..adjN`` guides in 100000ths of an integer."""
    a = list(A)
    if len(a) == 1:
        return [("adj", int(round(a[0] * 100000)))]
    return [("adj%d" % (i + 1), int(round(v * 100000))) for i, v in enumerate(a)]


def _guides_swap(A, el=None):
    """``upArrow`` / ``downArrow``: adj1 is the head, adj2 the shaft (the other way round
    to the horizontal arrows)."""
    return _guides_plain([A[1], A[0]])


def _guides_angles(A, el):
    cx, cy, hx, hy, start, sweep = _sector(el)
    return [("adj1", int(round(start * 60000))), ("adj2", int(round((start + sweep) % 360.0 * 60000)))]


# canonical name -> {mso: MSO_SHAPE member, adj: defaults, fn: outline, fit: recognisable, guides}
PRESETS: Dict[str, dict] = {}


def _add(name, mso, defaults, fn, fit=True, guides=_guides_plain):
    PRESETS[name] = {"mso": mso, "adj": list(defaults), "fn": fn, "fit": fit, "guides": guides}


_add("blockArc", "BLOCK_ARC", [], None, fit=False)
_add("leftRightArrow", "LEFT_RIGHT_ARROW", [0.5, 0.5], _arrow(0.0, two_way=True))   # outline: GEOMETRY (legacy)
_add("rect", "RECTANGLE", [], _g_rect)
_add("roundRect", "ROUNDED_RECTANGLE", [0.16667], _g_round_rect)
_add("round2SameRect", "ROUND_2_SAME_RECTANGLE", [0.16667, 0.16667], _g_round2_same_rect, fit=False)
_add("ellipse", "OVAL", [], _g_ellipse)
_add("donut", "DONUT", [0.25], _g_donut)
_add("pie", "PIE", [], _g_pie, fit=False, guides=_guides_angles)
_add("chord", "CHORD", [], _g_chord, fit=False, guides=_guides_angles)
_add("triangle", "ISOSCELES_TRIANGLE", [0.0], _g_triangle)
_add("rtTriangle", "RIGHT_TRIANGLE", [0.0], _g_right_triangle)
_add("diamond", "DIAMOND", [0.5], _g_diamond)
_add("parallelogram", "PARALLELOGRAM", [0.25], _g_parallelogram)
_add("trapezoid", "TRAPEZOID", [0.25], _g_trapezoid)
_add("pentagon", "REGULAR_PENTAGON", [], _regular(5, -90.0))
_add("hexagon", "HEXAGON", [0.25], _g_hexagon)
_add("heptagon", "HEPTAGON", [], _regular(7, 0.0))
_add("octagon", "OCTAGON", [0.25], _g_octagon)
_add("decagon", "DECAGON", [], _regular(10, 0.0))
_add("chevron", "CHEVRON", [0.5], _g_chevron)
_add("homePlate", "PENTAGON", [0.5], _g_home_plate)
for _n, _d in ((4, 0.19098), (5, 0.19098), (6, 0.25), (7, 0.19098), (8, 0.375), (10, 0.23375), (12, 0.375), (16, 0.19098), (24, 0.19098), (32, 0.19098)):
    _add(f"star{_n}", f"STAR_{_n}_POINT", [_d], _star(_n), fit=_n <= 8)
_add("mathPlus", "MATH_PLUS", [0.23520], _g_plus)
_add("rightBrace", "RIGHT_BRACE", [0.08333, 0.5], _g_right_brace)
_add("rightArrow", "RIGHT_ARROW", [0.5, 0.5], _arrow(0.0))
_add("notchedRightArrow", "NOTCHED_RIGHT_ARROW", [0.5, 0.5], _g_notched_arrow, fit=False)
_add("leftArrow", "LEFT_ARROW", [0.5, 0.5], _arrow(180.0))
_add("upArrow", "UP_ARROW", [0.5, 0.5], _arrow(-90.0), guides=_guides_swap)
_add("downArrow", "DOWN_ARROW", [0.5, 0.5], _arrow(90.0), guides=_guides_swap)
_add("upDownArrow", "UP_DOWN_ARROW", [0.5, 0.5], _arrow(90.0, two_way=True))
_add("frame", "FRAME", [0.125], _g_frame)
_add("corner", "CORNER", [0.25], _g_corner)
_add("leftBrace", "LEFT_BRACE", [0.08333], _g_left_brace, fit=False)

# ---------------------------------------------------------------------------
# flattening / SVG
# ---------------------------------------------------------------------------


def _flatten(rings: list) -> List[List[Tuple[float, float]]]:
    """Rings of commands -> closed polygons (arcs sampled about every 1.5 degrees)."""
    out = []
    for ring in rings:
        pts = []
        for c in ring:
            if c[0] in ("M", "L"):
                pts.append((float(c[1]), float(c[2])))
            elif c[0] == "A":
                _, cx, cy, rx, ry, st, sw = c
                if rx <= 0.0 or ry <= 0.0 or abs(sw) < 1e-9:
                    pts.append((cx, cy))
                    continue
                pts.extend(_ellipse_pt(cx, cy, rx, ry, a) for a in _arc_steps(st, sw)[1:])
        if len(pts) >= 3:
            out.append(pts)
    return out


def _svg_rings(rings: list) -> str:
    f = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")
    pt = lambda x, y: f"{f(x)},{f(y)}"
    out = []
    for ring in rings:
        out.append("M" + pt(ring[0][1], ring[0][2]))
        for c in ring[1:]:
            if c[0] == "L":
                out.append("L" + pt(c[1], c[2]))
            elif c[0] == "A":
                _, cx, cy, rx, ry, st, sw = c
                ex, ey = _ellipse_pt(cx, cy, rx, ry, st + sw)
                if rx <= 0.0 or ry <= 0.0 or abs(sw) < 1e-9:
                    out.append("L" + pt(ex, ey))
                    continue
                la, sf = _svg_flags(rx, ry, st, sw)
                out.append(f"A{f(rx)},{f(ry)} 0 {la} {sf} {pt(ex, ey)}")
        out.append("Z")
    return "".join(out)


def _adj_values(el: Dict[str, Any], name: str) -> List[float]:
    """The element's ``adj`` with the preset's defaults filled in."""
    spec = PRESETS[name]
    A = [float(v) for v in (el.get("adj") or [])][:len(spec["adj"])]
    return A + list(spec["adj"][len(A):])


def _generic_rings(el: Dict[str, Any]) -> list:
    name = canonical(el.get("shape"))
    spec = PRESETS[name]
    l, t, r, b = _box(el)
    if name == "pie":
        return _g_pie(l, t, r, b, [], el)
    if name == "chord":
        return _g_chord(l, t, r, b, [], el)
    return spec["fn"](l, t, r, b, _adj_values(el, name))


def _generic_outline(el: Dict[str, Any]) -> List[List[Tuple[float, float]]]:
    return [_turn(ring, el) for ring in _flatten(_generic_rings(el))]


def _generic_svg(el: Dict[str, Any]) -> str:
    return _svg_rings(_generic_rings(el))


def _generic_adjustments(el: Dict[str, Any]) -> List[Tuple[str, int]]:
    name = canonical(el.get("shape"))
    return PRESETS[name]["guides"](_adj_values(el, name), el)


GEOMETRY = {
    "blockArc": {"outline": _block_arc_outline, "svg": _block_arc_svg, "adjustments": _block_arc_adjustments},
    "leftRightArrow": {
        "outline": _left_right_arrow_outline,
        "svg": _left_right_arrow_svg,
        "adjustments": _left_right_arrow_adjustments,
    },
}

# preset -> python-pptx MSO_SHAPE member (aliases included)
PRESET_MSO = {name: spec["mso"] for name, spec in PRESETS.items()}
for _alias, _target in ALIASES.items():
    if _target in PRESET_MSO:
        PRESET_MSO[_alias] = PRESET_MSO[_target]


def supports(shape_name: Any) -> bool:
    """True when the preset can be drawn by all three renderers."""
    return isinstance(shape_name, str) and canonical(shape_name) in PRESETS


def mso_shape(shape_name: Any):
    """``MSO_SHAPE`` member for a supported preset, else None."""
    if not supports(shape_name):
        return None
    from pptx.enum.shapes import MSO_SHAPE
    return getattr(MSO_SHAPE, PRESET_MSO[canonical(shape_name)])


SIMPLE_FIRST = ("rect", "ellipse", "roundRect", "triangle", "rtTriangle", "diamond", "parallelogram", "trapezoid",
                "pentagon", "hexagon", "heptagon", "octagon", "decagon", "chevron", "homePlate", "donut", "mathPlus",
                "star4", "star5", "star6", "star7", "star8", "rightArrow", "leftArrow", "upArrow", "downArrow",
                "leftRightArrow", "upDownArrow", "frame", "corner")


def fit_names() -> List[str]:
    """Presets the recogniser (``fit_shape.py``) tries, simplest first (a tie goes to the earlier one,
    so a box never loses to an arrow whose handles were pulled flat)."""
    return [n for n in SIMPLE_FIRST if n in PRESETS and PRESETS[n]["fit"]]


def _in_poly(pts: List[Tuple[float, float]], x: float, y: float) -> bool:
    """Even-odd test of one ring (ray casting)."""
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        (x0, y0), (x1, y1) = pts[i], pts[j]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-9) + x0:
            inside = not inside
        j = i
    return inside


def outline(el: Dict[str, Any]) -> List[List[Tuple[float, float]]]:
    """Closed rings of the preset as polygons (for the Pillow preview and point tests).
    A hole (donut, frame) is its own ring: membership is even-odd over all rings."""
    name = canonical(el.get("shape"))
    if name == "blockArc":
        cut = block_arc_cut(el)
        return _cut_outline(cut) if cut else GEOMETRY[name]["outline"](el)
    rings = GEOMETRY[name]["outline"](el) if name in GEOMETRY else _generic_outline(el)
    return [_turn(ring, el) for ring in rings] if name in GEOMETRY else rings


def svg_path(el: Dict[str, Any]) -> str:
    """SVG path data of the preset (holes need ``fill-rule="evenodd"``)."""
    name = canonical(el.get("shape"))
    if name == "blockArc":
        cut = block_arc_cut(el)
        return _cut_svg(el, cut) if cut else GEOMETRY[name]["svg"](el)
    return GEOMETRY[name]["svg"](el) if name in GEOMETRY else _generic_svg(el)


def svg_transform(el: Dict[str, Any]) -> Optional[str]:
    """``rotate(..)`` for a rotated preset, else None (the path data is unrotated)."""
    deg = float(el.get("rot", 0) or 0) % 360.0
    if not deg:
        return None
    l, t, r, b = _box(el)
    return f"rotate({deg:g} {(l + r) / 2.0:.3f} {(t + b) / 2.0:.3f})"


def adjustments(el: Dict[str, Any]) -> List[Tuple[str, int]]:
    """Raw ``a:gd`` guides (name, value) for ``<a:avLst>``."""
    name = canonical(el.get("shape"))
    return GEOMETRY[name]["adjustments"](el) if name in GEOMETRY else _generic_adjustments(el)


def area(el: Dict[str, Any]) -> float:
    """Filled area in px: the largest ring minus the rings inside it."""
    sizes = []
    for pts in outline(el):
        s = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                    for i in range(len(pts)))) / 2.0
        sizes.append(s)
    if not sizes:
        return float(el.get("w", 0) or 0) * float(el.get("h", 0) or 0)
    return max(sizes) - sum(sorted(sizes)[:-1])


def contains_point(el: Dict[str, Any], x: float, y: float) -> bool:
    """Even-odd point test on the preset's outline (holes are not part of the shape)."""
    inside = False
    for pts in outline(el):
        if _in_poly(pts, x, y):
            inside = not inside
    return inside
