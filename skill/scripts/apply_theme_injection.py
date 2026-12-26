#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Theme colour injection — map every source colour onto the theme palette.

Optional by design: the deliverable reproduces the source colours 1:1 and this
script is NOT run unless the user asked for a themed/restyled deck. When it is
run, the four rules below guarantee that every output lands in the palette.

Four rules (kept in one place so all outputs agree):

1. **Pictures keep their colours.** Cropped icons and logos are untouched;
   only fills, strokes and text colours written in the plan are mapped.
2. **Every colour ends up inside the palette** (``themes/report_theme.py``).
3. **A box takes the dark or the light ladder depending on its content.**
   Colour identities are ranked by the filled area they cover. A box holding
   a picture or an icon takes ``LIGHT_PRIORITY`` (palest first), so the icon
   art keeps its own colours on a pale surface. Text-only boxes, block
   arrows, bullets and coloured labels take ``KEY_PRIORITY`` (largest area
   gets the first entry). An empty box follows the source tone.
4. **Lines: important ones in the primary colour, the rest gray.** An
   identity made of connector lines only skips the ladders: the largest
   line group takes ``LINE_IMPORTANT``, every other one the gray ladder
   ``LINE_SECONDARY`` in order of total length. ``"important": true`` /
   ``"secondary": true`` in the plan override the size ranking.

Pure white stays white, near-black text stays near-black, and a contrast
guard turns text/icons on a dark panel white when their tone is too close.

The script prints the ranking; copy it into ``qa_report.md``. Re-running is a
no-op.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "themes"))
sys.path.insert(0, _HERE)
from report_theme import PALETTE, Theme  # noqa: E402

PALETTE_ORDER = sorted(PALETTE)
try:
    import diagrams  # noqa: E402
except ImportError:      # diagrams is optional for colour-only runs
    diagrams = None


try:                                 # real areas and outlines for preset shapes
    import preset_shapes
    preset_shapes_available = True
except Exception:
    preset_shapes_available = False

COLOR_KEYS = ("fill", "stroke", "color", "border_color")
BOX_TYPES = ("rect", "polygon", "circle")
MERGE_DIST = 2500        # plan colours this close are one tone (pastel tiers differ by more)
DARK_PANEL_LUM = 0.26    # below this a panel counts as dark
INK, GRAY = "#1A1A1A", "#3B3B3B"
BLUEGRAY, PANEL_STROKE = "#8A90A5", "#BEC0C2"


# ---------------------------------------------------------------------------
# colour helpers
# ---------------------------------------------------------------------------


def hex6(color) -> str | None:
    """'RRGGBB' (uppercase, no '#') for '#rrggbb' / 'rrggbb', else None."""
    v = color.strip("#").upper() if isinstance(color, str) else ""
    return v if len(v) == 6 and all(c in "0123456789ABCDEF" for c in v) else None


def rgb_of(v: str) -> tuple:
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def luminance(rgb) -> float:
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def lum(v: str) -> float:
    return luminance(rgb_of(v))


def cdist(a, b) -> float:
    """Perceptual (redmean-weighted) RGB distance."""
    rm = (a[0] + b[0]) / 2
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return (2 + rm / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rm) / 256) * db * db


def same_identity(a, b) -> bool:
    """One source colour identity gets one target colour; different semantic
    colours stay apart and take different palette entries."""
    return cdist(a, b) <= MERGE_DIST


def role_of(rgb) -> str:
    """'white' | 'ink' | 'identity'. Only pure white and near-black keep a fixed
    role; gray panels (E8E8E8, E2E3E5) are visible colour and are ranked."""
    if max(rgb) - min(rgb) <= 10:
        v = max(rgb) / 255.0
        if v >= 0.97:
            return "white"
        if v < 0.35:
            return "ink"
    return "identity"


def role_target(rgb, key) -> str:
    """Fixed role for true neutrals and gray text, by attribute."""
    if role_of(rgb) == "white":
        return "#FFFFFF"
    if role_of(rgb) == "ink":
        return INK if key in ("color", "border_color") else GRAY
    return GRAY if max(rgb) / 255.0 < 0.62 else BLUEGRAY          # gray text


# ---------------------------------------------------------------------------
# plan geometry
# ---------------------------------------------------------------------------


def chart_colour_slots(el):
    """(value, share of the plot, setter) for every series and slice colour of a chart element.
    The share is the part of the chart box the series paints (its values over all values),
    so a series ranks by the area it really covers."""
    w, h = float(el.get("w", 0) or 0), float(el.get("h", 0) or 0)
    if el.get("type") in ("funnel", "pyramid"):
        areas = diagrams.tier_area(el) or [1.0]
        total = sum(areas) or 1.0
        cols = el.get("colors") or []
        return [(c, w * h * a / total, (lambda new, i=i: el["colors"].__setitem__(i, new)))
                for i, (c, a) in enumerate(zip(cols, areas))]
    if el.get("type") == "flywheel" and isinstance(el.get("colors"), list):
        cols = el["colors"]
        return [(c, w * h / len(cols), (lambda new, i=i: el["colors"].__setitem__(i, new)))
                for i, c in enumerate(cols)]
    if el.get("type") == "org":
        nodes = [n for n in (el.get("nodes") or []) if isinstance(n, dict) and n.get("color")]
        bw = float(el.get("box_w", 120) or 120)
        bh = float(el.get("box_h", 40) or 40)
        return [(n["color"], bw * bh, (lambda new, n=n: n.__setitem__("color", new))) for n in nodes]
    ser = el.get("series") or []
    nums = lambda s: [abs(float(v)) for v in (s.get("values") or []) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    sums = [sum(nums(s)) for s in ser]
    total = sum(sums) or 1.0
    out = []
    by_series = not isinstance(el.get("colors"), list)        # a slice palette replaces the series colour
    for s, own in zip(ser, sums):
        if by_series and isinstance(s, dict) and s.get("color"):
            out.append((s["color"], w * h * (own / total if len(ser) > 1 else 1.0),
                        (lambda new, s=s: s.__setitem__("color", new))))
    if isinstance(el.get("colors"), list):
        vals = [v for v in (ser[0].get("values") or []) if isinstance(v, (int, float))] if ser and isinstance(ser[0], dict) else []
        vsum = sum(abs(float(v)) for v in vals) or 1.0
        for i, c in enumerate(el["colors"]):
            share = abs(float(vals[i])) / vsum if i < len(vals) else 1.0 / max(len(el["colors"]), 1)
            out.append((c, w * h * share, (lambda new, i=i: el["colors"].__setitem__(i, new))))
    return out


def plan_color_slots(plan):
    """Yield (value, element, key) for every colour attribute; the canvas background counts as a fill."""
    for el in plan.get("elements", []):
        for key in COLOR_KEYS:
            if key in el:
                yield el.get(key), el, key
        if el.get("type") in ("chart", "funnel", "pyramid", "flywheel", "org"):
            for value, area, _setter in chart_colour_slots(el):
                yield value, {"type": "chart", "area": area}, "fill"
    cv = plan.get("canvas", {})
    yield cv.get("background"), {"type": "rect", "w": cv.get("width", 1), "h": cv.get("height", 1)}, "fill"


LEGACY_SHAPES = ("chevron", "pentagon", "home_plate")   # old step bars, kept as they were


def _is_preset(el) -> bool:
    """A rect drawn from ``preset_shapes`` (a legacy step bar only when its ``adj`` is a list)."""
    return bool(
        preset_shapes_available and el.get("type") == "rect" and preset_shapes.supports(el.get("shape"))
        and (el.get("shape") not in LEGACY_SHAPES or isinstance(el.get("adj"), list))
    )


def el_area(el) -> float:
    """Filled area used for ranking. A preset's box is not its body (a block arc's box is
    the whole ellipse, a triangle fills half its box), so that area is the measured
    outline, not the box."""
    if _is_preset(el):
        return max(preset_shapes.area(el), 1.0)
    if "area" in el:
        return max(float(el["area"]), 1.0)
    w = float(el.get("w", 0) or 0)
    h = float(el.get("h", 0) or 0)
    pts = el.get("points")
    if pts:
        w = max(p[0] for p in pts) - min(p[0] for p in pts)
        h = max(p[1] for p in pts) - min(p[1] for p in pts)
    if not w or not h:
        w = abs(float(el.get("x2", 0)) - float(el.get("x1", 0))) or 1
        h = abs(float(el.get("y2", 0)) - float(el.get("y1", 0))) or 1
    return max(w * h, 1.0)


def line_length(el) -> float:
    pts = el.get("points")
    if isinstance(pts, list) and len(pts) > 1:
        return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    return math.dist((float(el.get("x1", 0)), float(el.get("y1", 0))),
                     (float(el.get("x2", 0)), float(el.get("y2", 0))))


def centre(el) -> tuple:
    if el.get("points"):
        pts = el["points"]
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return float(el.get("x", 0)) + float(el.get("w", 0)) / 2, float(el.get("y", 0)) + float(el.get("h", 0)) / 2


def _in_ring(pts, cx, cy) -> bool:
    """Ray-casting point-in-polygon."""
    inside = False
    for i in range(len(pts)):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
        if (y0 > cy) != (y1 > cy) and cx < (x1 - x0) * (cy - y0) / ((y1 - y0) or 1e-9) + x0:
            inside = not inside
    return inside


def contains(el, cx, cy) -> bool:
    t = el.get("type")
    if t == "circle":
        rx = max(float(el.get("rx", el.get("r", 0))), 1e-6)
        ry = max(float(el.get("ry", el.get("r", 0))), 1e-6)
        return ((cx - float(el.get("cx", 0))) / rx) ** 2 + ((cy - float(el.get("cy", 0))) / ry) ** 2 <= 1
    pts = el.get("points")
    if pts:
        return _in_ring(pts, cx, cy)
    if _is_preset(el):
        # A preset's box is not its body (a block arc's box is the whole ellipse): test the
        # outline; a hole (donut, frame) is not part of the shape.
        return preset_shapes.contains_point(el, cx, cy)
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    return x <= cx <= x + float(el.get("w", 0)) and y <= cy <= y + float(el.get("h", 0))


def top_z(el) -> float:
    """Stacking level of an element; text and images without an explicit z sit on top."""
    return float(el["z"]) if "z" in el else (1e9 if el.get("type") in ("text", "image", "chart", "funnel", "pyramid", "timeline", "flywheel", "org") else 0.0)


def underlying_fill(plan, cx, cy, z) -> str | None:
    """Highest filled shape below z that contains (cx, cy), as 'RRGGBB'."""
    best = None
    for el in plan.get("elements", []):
        if el.get("type") not in BOX_TYPES or float(el.get("z", 0)) >= z:
            continue
        v = hex6(el.get("fill"))
        if v is not None and contains(el, cx, cy) and (best is None or float(el.get("z", 0)) > float(best.get("z", 0))):
            best = el
    return hex6(best["fill"]) if best else None


def box_content(plan, colors) -> str | None:
    """'image' | 'text' | None — what sits inside the boxes filled with one of ``colors``."""
    flags = set()
    for el in plan.get("elements", []):
        v = hex6(el.get("fill"))
        if el.get("type") not in BOX_TYPES or v is None or v not in colors:
            continue
        for other in plan.get("elements", []):
            t = other.get("type")
            # text / images without an explicit z sit above the boxes — they are the content
            below = "z" in other and float(other["z"]) <= float(el.get("z", 0))
            if other is el or t not in ("text", "image") or below:
                continue
            if contains(el, *centre(other)):
                flags.add("image" if t == "image" else "text")
    return "image" if "image" in flags else "text" if "text" in flags else None


def logo_asset_files(plan) -> set:
    """File stems of brand marks; they are never recoloured."""
    out = set()
    for a in plan.get("assets", []):
        text = f"{a.get('id', '')} {a.get('reason', '')} {a.get('file', '')}".lower()
        if a.get("file") and (a.get("keep_source_color") or a.get("recolor") is False or "logo" in text):
            out.add(Path(a["file"]).stem)
    return out


# ---------------------------------------------------------------------------
# colour identities
# ---------------------------------------------------------------------------


def usage_tag(el) -> str:
    t = el.get("type", "")
    if t == "text":
        return "text"
    if t == "polygon" or el.get("shape") in ("chevron", "pentagon", "home_plate"):
        return "arrow" if t == "polygon" else "step-shape"
    return {"line": "line", "circle": "dot", "rect": "box", "table": "table", "chart": "chart"}.get(t, "shape")


def collect_identities(plan):
    """Every colour that is neither pure white / near-black nor gray text."""
    usages = {}
    for value, el, key in plan_color_slots(plan):
        v = hex6(value)
        if v is None or v in PALETTE:
            continue
        rgb = rgb_of(v)
        if role_of(rgb) != "identity" or (key in ("color", "border_color") and max(rgb) - min(rgb) <= 10):
            continue
        u = usages.setdefault(v, {"v": v, "rgb": rgb, "area": 0.0, "length": 0.0,
                                  "n": 0, "tags": set(), "types": set(), "hints": set()})
        u["area"] += el_area(el)
        u["n"] += 1
        u["tags"].add(usage_tag(el))
        u["types"].add(el.get("type", ""))
        if el.get("type") == "line":
            u["length"] += line_length(el)
        if el.get("important"):
            u["hints"].add("important")
        if el.get("secondary"):
            u["hints"].add("secondary")
    return list(usages.values())


def rank_identities(usages) -> list:
    """Merge same-tone colours into identities, then sort by area (report order)."""
    ids = []
    for u in sorted(usages, key=lambda u: u["rgb"]):
        for k in ids:
            if same_identity(k["rgb"], u["rgb"]):
                n = k["n"] + u["n"]
                k["rgb"] = tuple((k["rgb"][i] * k["n"] + u["rgb"][i] * u["n"]) / n for i in range(3))
                k.update(n=n, area=k["area"] + u["area"], length=k["length"] + u["length"],
                         tags=k["tags"] | u["tags"], types=k["types"] | u["types"],
                         hints=k["hints"] | u["hints"])
                k["colors"].append(u["v"])
                break
        else:
            ids.append({**u, "tags": set(u["tags"]), "types": set(u["types"]),
                        "hints": set(u["hints"]), "colors": [u["v"]]})
    total = sum(k["area"] for k in ids) or 1.0
    for k in ids:
        k["share"] = k["area"] / total
    ids.sort(key=lambda k: -k["area"])
    return ids


def classify(plan, ids) -> None:
    """Rule 3: which ladder an identity takes, from what sits inside its boxes."""
    for k in ids:
        tags = k["tags"]
        if tags and tags <= {"line", "dot"}:
            k["kind"], k["label"] = "line", "line"
            continue
        content = box_content(plan, set(k["colors"]))
        if content == "image":
            k["kind"], k["label"] = "image", "light, box with image"
        elif "chart" in tags:
            k["kind"], k["label"] = "text", "dark, chart series"
        elif "table" in tags:
            k["kind"], k["label"] = "text", "dark, table"
        elif content == "text":
            k["kind"], k["label"] = "text", "dark, text box"
        elif "box" in tags:
            if luminance(k["rgb"]) >= 0.6:
                k["kind"], k["label"] = "empty_light", "light, empty light box"
            else:
                k["kind"], k["label"] = "empty_dark", "dark, empty dark box"
        else:
            k["kind"], k["label"] = "accent", "dark, accent"


def apply_targets(plan, target):
    touched, roles = 0, set()
    for el in plan.get("elements", []):
        for key in COLOR_KEYS:
            if key not in el:
                continue
            v = hex6(el[key])
            if v is None or v in PALETTE:
                continue
            if v in target:
                new = target[v]["color"] if key == "color" else target[v]["stroke" if key == "border_color" else key]
            else:
                new = role_target(rgb_of(v), key)
                roles.add(f"#{v}->{new}")
            if new.lower() != ("#" + v).lower():
                el[key] = new
                touched += 1
        if el.get("type") in ("chart", "funnel", "pyramid", "flywheel", "org"):
            # series / slice / tier / node colours follow the dark ladder like the fills
            # of boxes (funnel and pyramid tiers are ranked by area, see chart_colour_slots)
            for v, _area, setter in chart_colour_slots(el):
                v6 = hex6(v)
                if v6 is None or v6 in PALETTE:
                    continue
                new = target[v6]["fill"] if v6 in target else role_target(rgb_of(v6), "fill")
                if new.lower() != ("#" + v6).lower():
                    setter(new)
                    touched += 1
    cv = plan.get("canvas", {})
    v = hex6(cv.get("background"))
    if v is not None and v not in PALETTE:
        cv["background"] = target[v]["fill"] if v in target else role_target(rgb_of(v), "fill")
        touched += 1
    return touched, roles


def add_box_strokes(plan, light):
    """Light boxes get the panel stroke when the plan gives them none."""
    for el in plan.get("elements", []):
        if el.get("type") == "rect" and isinstance(el.get("fill"), str) and el["fill"].upper() in {"#" + c for c in light} and not el.get("stroke"):
            el["stroke"], el["stroke_width"] = PANEL_STROKE, el.get("stroke_width", 0.75)


def contrast_guard(plan):
    """Text / icons / small shapes on a dark panel of a near-identical tone turn white."""
    logo_ids = {a.get("id") for a in plan.get("assets", []) if a.get("file") and Path(a["file"]).stem in logo_asset_files(plan)}
    fixed = []
    for el in plan.get("elements", []):
        t = el.get("type")
        if t == "text":
            # text and its panel in nearly the same tone: white on a dark panel, ink otherwise
            v, f = hex6(el.get("color")), underlying_fill(plan, *centre(el), top_z(el))
            if v and f and abs(lum(v) - lum(f)) < 0.22:
                el["color"] = "#FFFFFF" if lum(f) < DARK_PANEL_LUM else INK
                fixed.append(f"{el.get('id')}: #{v} on #{f} -> {el['color']}")
        elif t in BOX_TYPES and hex6(el.get("fill")) is not None:
            f = underlying_fill(plan, *centre(el), top_z(el))
            own = hex6(el["fill"])
            if f and lum(f) < DARK_PANEL_LUM and own != f and abs(lum(own) - lum(f)) < 0.12:
                el["fill"] = "#FFFFFF"
                if hex6(el.get("stroke")) is not None:
                    el["stroke"] = "#FFFFFF"
                fixed.append(f"{el.get('id')} on #{f} -> #FFFFFF")
        elif t == "image" and el.get("asset_id") not in logo_ids:
            f = underlying_fill(plan, *centre(el), top_z(el))
            if f and lum(f) < DARK_PANEL_LUM:
                fixed.append(f"{el.get('id')} on #{f} -> icon turns white")
    return fixed


def leftover(plan) -> set:
    return {v for value, _el, _key in plan_color_slots(plan) if (v := hex6(value)) is not None and v not in PALETTE}


def _dedupe_chart_targets(plan, target):
    """Two series of one chart may never share a colour (unreadable): a colliding
    series re-picks the palette colour farthest from those already used."""
    pool = PALETTE_ORDER
    fixed = 0
    for el in plan.get("elements", []):
        if el.get("type") not in ("chart", "funnel", "pyramid", "flywheel", "org"):
            continue
        slots = []
        for value, _area, _setter in chart_colour_slots(el):
            v = hex6(value)
            if v is not None:
                slots.append((v, (target.get(v) or {}).get("fill") or ("#" + v)))
        if len(slots) < 2:
            continue
        used = {f.lower() for _, f in slots[:1]}
        for v, fill in slots[1:]:
            if fill.lower() in used:
                best_c, best_d = None, -1.0
                for c in pool:
                    cand = "#" + c
                    if cand.lower() in used:
                        continue
                    d = min(cdist(rgb_of(c.lstrip("#").upper()), rgb_of(u.lstrip("#").upper())) for u in used)
                    if d > best_d:
                        best_c, best_d = cand, d
                if best_c is None:
                    continue
                target[v] = {"fill": best_c, "stroke": best_c,
                             "color": "#FFFFFF" if luminance(rgb_of(best_c.lstrip("#"))) < 0.5 else "#1A1A1A"}
                used.add(best_c.lower())
                fixed += 1
            else:
                used.add(fill.lower())
    return fixed


def _unify_line_colours(plan, target):
    """Line consistency inside one figure: when most lines share one colour, near-black
    lines follow it (a 1 px thin line is often measured as near-black)."""
    from collections import Counter
    lines = [e for e in plan.get("elements", []) if e.get("type") == "line"]
    if len(lines) < 3:
        return 0
    cur = {}
    for e in lines:
        v = hex6(e.get("stroke"))
        if v is None:
            continue
        cur[e.get("id")] = ((target.get(v) or {}).get("stroke") or ("#" + v)).lower()
    neutrals = {"#1a1a1a", "#3b3b3b", "#ffffff", "#f5f5f5"}
    coloured = [f for f in cur.values() if f not in neutrals]
    if len(coloured) < 2 or len(coloured) < len(cur) // 2:
        return 0
    top, n = Counter(coloured).most_common(1)[0]
    if n < 2:
        return 0
    fixed = 0
    for e in lines:
        f = cur.get(e.get("id"))
        v = hex6(e.get("stroke"))
        if f and f in neutrals and v is not None:
            target[v] = {"fill": top, "stroke": top, "color": top}
            fixed += 1
    return fixed


def _ladder(values) -> list:
    return [c for c in (hex6(x) for x in values or []) if c]


def inject(plan, theme, priority=None) -> tuple:
    dark = _ladder(priority or theme.key_priority) or ["1F3864"]
    light = _ladder(theme.light_priority) or ["F5F5F5"]
    line_imp = _ladder(theme.line_important) or [dark[0]]
    line_sec = _ladder(theme.line_secondary) or ["3B3B3B"]

    ids = rank_identities(collect_identities(plan))
    classify(plan, ids)
    target, report = {}, []
    dark_i = light_i = imp_i = sec_i = 0

    # rule 3 — boxes and accents; "important": true leads the dark ladder
    ordered = sorted([k for k in ids if k["kind"] != "line"],
                     key=lambda k: (0 if "important" in k["hints"] else 1, -k["area"]))
    for k in ordered:
        light_ladder = k["kind"] in ("image", "empty_light")
        ladder = light if light_ladder else dark
        if light_ladder:
            color, step = ladder[light_i % len(ladder)], light_i + 1
            light_i += 1
        else:
            color, step = ladder[dark_i % len(ladder)], dark_i + 1
            dark_i += 1
        for v in k["colors"]:
            target[v] = {"fill": "#" + color, "stroke": "#" + color, "color": "#" + color}
        shown = " ".join("#" + c for c in k["colors"])
        hint = ", plan hint: important" if "important" in k["hints"] else ""
        report.append(f"  share={k['share'] * 100:5.1f}% {shown} -> #{color} "
                      f"({'light' if light_ladder else 'dark'} ladder {step}, {k['label']}{hint})")

    # rule 4 — connector lines: largest group important, the rest gray by length
    lines = sorted([k for k in ids if k["kind"] == "line"], key=lambda k: -k["length"])
    for n, k in enumerate(lines):
        if "secondary" in k["hints"]:
            important = False
        elif "important" in k["hints"] or n == 0:
            important = True
        else:
            important = False
        if important:
            color, step = line_imp[imp_i % len(line_imp)], imp_i + 1
            imp_i += 1
        else:
            color, step = line_sec[sec_i % len(line_sec)], sec_i + 1
            sec_i += 1
        for v in k["colors"]:
            target[v] = {"fill": "#" + color, "stroke": "#" + color, "color": "#" + color}
        shown = " ".join("#" + c for c in k["colors"])
        kind = "LINE important" if important else "LINE secondary"
        report.append(f"  share={k['share'] * 100:5.1f}% {shown} -> #{color} "
                      f"({kind} {step}, {k['length']:.0f} px)")

    dedup = _dedupe_chart_targets(plan, target)
    if dedup:
        report.append(f"  chart colour collisions re-picked: {dedup}")
    line_fix = _unify_line_colours(plan, target)
    if line_fix:
        report.append(f"  line colours unified to majority: {line_fix}")

    touched, roles = apply_targets(plan, target)
    add_box_strokes(plan, light)
    fixed = contrast_guard(plan)

    summary = ["mapping: source colour identities ranked by filled area onto the theme ladders"]
    summary += report or ["  (no colour identities in the plan)"]
    if roles:
        summary.append("neutrals by role: " + ", ".join(sorted(roles)))
    if fixed:
        summary.append("contrast guard: " + "; ".join(fixed))
    left = leftover(plan)
    if left:
        summary.append("non-palette colours left in plan: " + ", ".join("#" + c for c in sorted(left)))
    return touched, summary, target


def main():
    ap = argparse.ArgumentParser(description="Theme colour injection (see the module docstring for the four rules)")
    ap.add_argument("plan")
    ap.add_argument("--assets", default=None, help="assets dir; reported only, pictures keep their colours")
    ap.add_argument("--priority", default=None,
                    help='dark ladder override, most important first: "1F3864,C9A227,..."')
    ap.add_argument("--theme-file", type=Path, default=None,
                    help="theme JSON override (keys: priority, light_priority, line_important, line_secondary)")
    args = ap.parse_args()

    plan_path = Path(args.plan)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    theme = Theme.load(args.theme_file)
    priority = [c.strip().lstrip("#").upper() for c in args.priority.split(",") if c.strip()] if args.priority else None

    touched, summary, _target = inject(plan, theme, priority)
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Theme injection: {touched} plan attributes mapped")
    for line in summary:
        print(line)

    if args.assets:
        files = sorted(Path(args.assets).glob("*.png"))
        logos = logo_asset_files(plan)
        if logos:
            print("logos kept in source colours: " + ", ".join(sorted(f.name for f in files if f.stem in logos)))
        print(f"{len(files)} assets kept in source colours (icons and logos are content, not palette)")


if __name__ == "__main__":
    sys.exit(main())
