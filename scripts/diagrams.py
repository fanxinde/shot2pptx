#!/usr/bin/env python3
"""funnel and pyramid plan elements — PowerPoint has NO chart type for either (a funnel
exists only as a chartex part python-pptx cannot write, a pyramid is SmartArt), so this
module lays one out from the values: one plan element, every tier a real editable shape
with its centred label. All three outputs draw the same tiers from here.

    {"id": "f1", "type": "funnel" | "pyramid", "x": .., "y": .., "w": .., "h": ..,
     "values": [40, 25, 15, 8],                    # top to bottom, as the picture reads
     "labels": ["访问", "注册", "试用", "付费"],     # optional, one per tier, centred
     "colors": ["#1F3864", "#C9A227", ..],         # one per tier (defaults to the palette)
     "gap": 2,                                     # px between tiers
     "heights": [123, 115, 109, 105],              # optional px tier heights, scaled to fit
     "labels_outside": true,                       # labels to the right of each tier
     "font_size": 12, "label_color": "#FFFFFF", "stroke": null, "z": 2}

funnel: widest tier on top, widths shrink linearly to w/n. pyramid: a centred apex —
tier 0 is a triangle, the tiers below grow linearly to the full width.

Timeline, flywheel and org (architecture) diagrams are the same idea — PowerPoint has no
chart part for them either — so they live here too:

    {"id": "t1", "type": "timeline", "x": .., "y": .., "w": .., "h": ..,
     "events": [{"label": "2002 成立", "t": 0.05, "side": "up"}, ..],   # t along the axis 0..1
     "marker_size": 5, "stem": 18, "axis_color": "#3B3B3B", "font_size": 12}

    {"id": "w1", "type": "flywheel", "x": .., "y": .., "w": .., "h": ..,
     "segments": 4, "colors": [..], "hole": 0.55, "direction": "cw" | "ccw",
     "labels": [..], "hub_label": "数据飞轮", "arrow_gap": 14, "font_size": 12}

    {"id": "o1", "type": "org", "x": .., "y": .., "w": .., "h": ..,
     "nodes": [{"id": "n1", "label": "CEO", "parent": null, "color": "#1F3864"}, ..],
     "box_w": 120, "box_h": 40, "gap_x": 16, "gap_y": 34, "line_color": "#8A90A5", "font_size": 12}
"""
from __future__ import annotations

import math
from typing import Dict, List

from charts import DEFAULT_COLOURS, LABEL_INK

POLY = List[List[List[float]]]     # [[(x, y), ..], ..] per tier
DIAGRAM_TYPES = ("funnel", "pyramid", "timeline", "flywheel", "org")


def tiers(el: Dict) -> List[Dict]:
    """Per tier: polygon points, fill colour and label placement."""
    kind = str(el.get("type", "funnel"))
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    w, h = float(el.get("w", 0)), float(el.get("h", 0))
    values = [v for v in el.get("values", [])]
    n = max(len(values), 1)
    gap = float(el.get("gap", 2) or 0)
    hs = (h - gap * (n - 1)) / n
    heights = [float(v) for v in (el.get("heights") or [])]
    if len(heights) != n or sum(heights) <= 0:
        heights = []                                  # default: equal heights
    else:
        k = hs * n / sum(heights)                     # px, scaled to fill h - gap*(n-1)
        heights = [v * k for v in heights]
    cx = x + w / 2
    colours = list(el.get("colors") or []) or [DEFAULT_COLOURS[i % len(DEFAULT_COLOURS)] for i in range(n)]
    labels = [str(v) for v in (el.get("labels") or [])]
    outside = bool(el.get("labels_outside"))
    fs = float(el.get("font_size", 12))
    ink = el.get("label_color") or LABEL_INK
    out = []
    for i in range(n):
        if heights:
            top, hs_i = y + gap * i + sum(heights[:i]), heights[i]
        else:
            top, hs_i = y + i * (hs + gap), hs
        y0, y1 = top, top + hs_i
        if kind == "pyramid":
            w_top, w_bot = w * (y0 - y) / h, w * (y1 - y) / h   # straight silhouette edges
            pts = [(cx - w_top / 2, y0), (cx + w_top / 2, y0), (cx + w_bot / 2, y1), (cx - w_bot / 2, y1)]
            if w_top <= 0.01:
                pts = [(cx, y0), (cx + w_bot / 2, y1), (cx - w_bot / 2, y1)]     # the apex
        else:
            w_top, w_bot = w * (y + h - y0) / h, w * (y + h - y1) / h
            pts = [(cx - w_top / 2, y0), (cx + w_top / 2, y0), (cx + w_bot / 2, y1), (cx - w_bot / 2, y1)]
            if w_bot <= 0.01:
                pts = [(cx - w_top / 2, y0), (cx + w_top / 2, y0), (cx, y1)]     # the funnel tip
        text = labels[i] if i < len(labels) else ""
        # keep the label INSIDE its tier: the text sits at the tier's vertical middle, so the
        # usable width is the mid-band width; shrink to a 60% floor. When the tier is narrower
        # than even that (apex/tip), the label stays centred on the axis at the tier's mid
        # height — a label hung beside the figure reads as lost.
        tfs = fs
        if text and not outside:
            w_in = max((w_top + w_bot) / 2.0 * 0.9, 8.0)
            need = fs * max(len(text), 1)
            tfs = min(fs, max(fs * w_in / need, fs * 0.75))
        if outside:
            tx, anchor = x + w + 8, "start"
            if x >= w / 2:                       # labels_outside: hang beside the figure
                tx, anchor = x - 8, "end"
            ty = (y0 + y1) / 2
            tfs = fs
        else:
            tx, anchor = cx, "middle"
            ty = y0 + hs_i / 2
        out.append({"points": pts, "color": colours[i % len(colours)], "label": text, "fs": tfs,
                    "tx": tx, "ty": ty, "anchor": anchor, "box": (min(p[0] for p in pts), y0,
                                                                  max(p[0] for p in pts) - min(p[0] for p in pts), hs_i)})
    if not outside:                                # one uniform label size across the whole figure
        fit = [t["fs"] for t in out]
        if fit:
            u = min(fit)
            for t in out:
                t["fs"] = u
    return out


def ink_on(fill: str) -> str:
    """Label ink that reads on a tier of this fill: white on dark colours, label ink on light ones."""
    h = str(fill).lstrip("#")
    try:
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return LABEL_INK
    return "#FFFFFF" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 150 else LABEL_INK


def primitives(el: Dict, measure=None) -> Dict[str, list]:
    """The diagram as primitives (SVG and the Pillow preview): tiers for a funnel or
    pyramid, axis/stems/dots for a timeline, ring sectors and arrowheads for a flywheel,
    boxes and orthogonal connectors for an org tree. ``measure`` is accepted for drop-in
    compatibility with the chart branch code."""
    k = str(el.get("type", "funnel"))
    if k == "timeline":
        return _timeline(el)
    if k == "flywheel":
        return _flywheel(el)
    if k == "org":
        return _org(el)
    P: Dict[str, list] = {"poly": [], "rect": [], "line": [], "circle": [], "text": []}
    stroke = el.get("stroke")
    sw = float(el.get("stroke_width", 0) or 0)
    fs = float(el.get("font_size", 12))
    ink = el.get("label_color") or LABEL_INK
    for t in tiers(el):
        P["poly"].append(([t["points"]], t["color"], 1.0, stroke, sw))
        if t["label"]:
            ink_t = ink if el.get("label_color") else (ink_on(t["color"]) if t["anchor"] == "middle" else LABEL_INK)
            P["text"].append((t["tx"], t["ty"], t["label"], ink_t, t.get("fs", fs), t["anchor"], "middle", False))
    return P


def tier_area(el: Dict) -> List[float]:
    """Filled area per tier, for ranking colours by size."""
    w = float(el.get("w", 0))
    h = float(el.get("h", 0))
    n = max(len(el.get("values", [])), 1)
    gap = float(el.get("gap", 2) or 0)
    hs = (h - gap * (n - 1)) / n
    heights = [float(v) for v in (el.get("heights") or [])]
    if len(heights) != n or sum(heights) <= 0:
        heights = [hs] * n
    else:
        k = hs * n / sum(heights)
        heights = [v * k for v in heights]
    pyramid = str(el.get("type", "funnel")) == "pyramid"
    areas = []
    top = float(el.get("y", 0))
    for i in range(n):
        y0 = top + gap * i + sum(heights[:i])
        y1 = y0 + heights[i]
        if pyramid:
            w_top, w_bot = w * (y0 - top) / h, w * (y1 - top) / h
        else:
            w_top, w_bot = w * (top + h - y0) / h, w * (top + h - y1) / h
        areas.append((w_top + w_bot) / 2 * heights[i])
    return areas


def _timeline(el: Dict) -> Dict[str, list]:
    P: Dict[str, list] = {"poly": [], "rect": [], "line": [], "circle": [], "text": []}
    x, y, w, h = (float(el.get(k, 0)) for k in ("x", "y", "w", "h"))
    fs = float(el.get("font_size", 12))
    col = el.get("axis_color") or "#3B3B3B"
    ax = y + h / 2.0
    P["line"].append((x, ax, x + w, ax, col, 1.25, None))
    # arrowhead at the forward end of the axis (time flows left -> right)
    ah, ay = x + w, ax
    P["poly"].append([[[(ah - 11.0, ay - 4.5), (ah, ay), (ah - 11.0, ay + 4.5), (ah - 11.0, ay - 4.5)]], col, 1.0, None, 0.0])
    marker = float(el.get("marker_size", 5))
    stem = float(el.get("stem", 18))
    for ev in el.get("events") or []:
        t_ = max(0.0, min(1.0, float(ev.get("t", 0))))
        ex = x + t_ * w
        up = str(ev.get("side", "up")) != "down"
        sy = ax - stem if up else ax + stem
        P["circle"].append((ex, ax, marker, "#FFFFFF", col, 1.25))
        P["line"].append((ex, ax - marker if up else ax + marker, ex, sy, col, 1.0, None))
        ty = sy - fs * 0.35 if up else sy + fs * 1.05
        P["text"].append((ex, ty, str(ev.get("label", "")), el.get("label_color") or LABEL_INK,
                          fs, "middle", "alphabetic", False))
    return P


def _ring(cx, cy, r_out, r_in, a0, a1, steps=24):
    outer = [(cx + r_out * math.cos(math.radians(a)), cy + r_out * math.sin(math.radians(a)))
             for a in [a0 + (a1 - a0) * i / steps for i in range(steps + 1)]]
    inner = [(cx + r_in * math.cos(math.radians(a)), cy + r_in * math.sin(math.radians(a)))
             for a in [a0 + (a1 - a0) * i / steps for i in range(steps + 1)]][::-1]
    return outer + inner


def _flywheel(el: Dict) -> Dict[str, list]:
    P: Dict[str, list] = {"poly": [], "rect": [], "line": [], "circle": [], "text": []}
    x, y, w, h = (float(el.get(k, 0)) for k in ("x", "y", "w", "h"))
    fs = float(el.get("font_size", 12))
    cx, cy = x + w / 2.0, y + h / 2.0
    r = max(min(w, h) / 2.0, 2.0)
    hole = float(el.get("hole", 0.55))
    n = max(int(el.get("segments", 4)), 2)
    colours = list(el.get("colors") or []) or [DEFAULT_COLOURS[i % len(DEFAULT_COLOURS)] for i in range(n)]
    cw = str(el.get("direction", "cw")).lower() != "ccw"
    arc = 360.0 / n - float(el.get("arrow_gap", 14))
    for i in range(n):
        if cw:
            a0, a1 = -90 + i * 360.0 / n, -90 + i * 360.0 / n + arc
            lead, turn = a1, 6.0
        else:
            a1, a0 = -90 - i * 360.0 / n, -90 - i * 360.0 / n - arc
            lead, turn = a0, -6.0
        col = colours[i % len(colours)]
        P["poly"].append(([_ring(cx, cy, r, r * hole, a0, a1)], col, 1.0, None, 0))
        if el.get("arrow", True):
            am = math.radians(lead + turn)
            b1 = (cx + (r - 3) * math.cos(math.radians(lead)), cy + (r - 3) * math.sin(math.radians(lead)))
            b2 = (cx + (r * hole + 3) * math.cos(math.radians(lead)), cy + (r * hole + 3) * math.sin(math.radians(lead)))
            tip = (cx + r * math.cos(am), cy + r * math.sin(am))
            P["poly"].append(([[b1, b2, tip]], col, 1.0, None, 0))
    labels = [str(v) for v in (el.get("labels") or [])]
    lr = r * hole + (r - r * hole) / 2.0
    for i, lab in enumerate(labels):
        a = math.radians(-90 + (i + 0.5) * 360.0 / n)
        P["text"].append((cx + lr * math.cos(a), cy + lr * math.sin(a), lab,
                          el.get("label_color") or "#FFFFFF", fs, "middle", "middle", False))
    if el.get("hub_label"):
        P["text"].append((cx, cy, str(el["hub_label"]), el.get("hub_color") or LABEL_INK,
                          fs * 1.1, "middle", "middle", False))
    return P


def org_layout(el: Dict) -> Dict[str, Dict]:
    """Every node's box {"x", "y", "w", "h"}: children row by row, a parent centred over them."""
    nodes = el.get("nodes") or []
    by_id = {n.get("id"): n for n in nodes}
    children: Dict[str, list] = {}
    for n in nodes:
        children.setdefault(n.get("parent"), []).append(n)
    depth: Dict[str, int] = {}

    def dep(n):
        if n.get("id") not in depth:
            p = by_id.get(n.get("parent"))
            depth[n["id"]] = 0 if p is None else dep(p) + 1
        return depth[n["id"]]

    bw, bh = float(el.get("box_w", 120)), float(el.get("box_h", 40))
    gx, gy = float(el.get("gap_x", 16)), float(el.get("gap_y", 34))
    x0, y0 = float(el.get("x", 0)), float(el.get("y", 0))
    cursor = [0.0]
    place: Dict[str, float] = {}

    def walk(n):
        kids = sorted(children.get(n.get("id")) or [], key=lambda k: str(k.get("id")))
        if not kids:
            place[n["id"]] = cursor[0]
            cursor[0] += bw + gx
            return
        for k in kids:
            walk(k)
        xs = [place[k["id"]] for k in kids]
        place[n["id"]] = (min(xs) + max(xs) + bw) / 2.0 - bw / 2.0

    for n in nodes:
        if n.get("parent") not in by_id:
            walk(n)
    out = {}
    for n in nodes:
        out[n["id"]] = {"x": x0 + place[n["id"]], "y": y0 + dep(n) * (bh + gy), "w": bw, "h": bh}
    return out


def _org(el: Dict) -> Dict[str, list]:
    P: Dict[str, list] = {"poly": [], "rect": [], "line": [], "circle": [], "text": []}
    fs = float(el.get("font_size", 12))
    lcol = el.get("label_color") or "#FFFFFF"
    boxes = org_layout(el)
    for n in el.get("nodes") or []:
        b = boxes[n["id"]]
        P["rect"].append((b["x"], b["y"], b["w"], b["h"], n.get("color") or "#1F3864", None, 0))
        P["text"].append((b["x"] + b["w"] / 2.0, b["y"] + b["h"] / 2.0, str(n.get("label", "")),
                          lcol, fs, "middle", "middle", False))
    by_id = {n.get("id"): n for n in (el.get("nodes") or [])}
    lcol2 = el.get("line_color") or "#8A90A5"
    for n in el.get("nodes") or []:
        p = by_id.get(n.get("parent"))
        if not p:
            continue
        cb, pb = boxes[n["id"]], boxes[p["id"]]
        x1, y1 = cb["x"] + cb["w"] / 2.0, cb["y"]
        x0, y0 = pb["x"] + pb["w"] / 2.0, pb["y"] + pb["h"]
        my = (y0 + y1) / 2.0
        for a, b in (((x0, y0), (x0, my)), ((x0, my), (x1, my)), ((x1, my), (x1, y1))):
            P["line"].append((a[0], a[1], b[0], b[1], lcol2, 1.25, None))
    return P


def flat(el: Dict):
    """(kind, item) pairs in one fixed order (poly, rect, line, circle, text) so the PPTX
    writer and the read-back walk the parts of a diagram exactly alike."""
    P = primitives(el)
    for kind in ("poly", "rect", "line", "circle", "text"):
        for item in P[kind]:
            yield kind, item
