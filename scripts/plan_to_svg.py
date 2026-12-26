#!/usr/bin/env python3
"""Generate a high-fidelity SVG from layout_plan.json.

This generator intentionally supports a controlled subset of SVG so the result
can later be mapped to PowerPoint native objects. Unsupported effects should be
represented as image assets or fallback groups.

Theme support (``--theme NAME`` / ``--theme-file X.json``): the theme only
fills attributes that the plan leaves unspecified (new/placeholder elements);
explicit colors are never overridden. See plan_to_pptx.py for the role contract.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
from pathlib import Path
from typing import Any, Dict

import charts
import diagrams
import preset_shapes
import theme_loader
from theme_loader import ThemeAdapter


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def attrs(data: Dict[str, Any]) -> str:
    def _fmt(v: Any) -> Any:
        # Bare 6-hex colors are valid for PPT but not for SVG/browsers.
        if isinstance(v, str) and len(v) == 6 and all(c in "0123456789ABCDEFabcdef" for c in v):
            return "#" + v
        return v
    return " ".join(f'{k}="{esc(_fmt(v))}"' for k, v in data.items() if v is not None)


def chevron_points(el) -> str:
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    w, h = float(el.get("w", 0)), float(el.get("h", 0))
    adj = min(max(float(el.get("adj", 0.5) or 0.5), 0.0), 1.0)
    inset = h * adj
    if el.get("shape") == "pentagon":
        return f"{x},{y} {x + w - inset},{y} {x + w},{y + h / 2} {x + w - inset},{y + h} {x},{y + h}"
    return f"{x},{y} {x + w - inset},{y} {x + w},{y + h / 2} {x + w - inset},{y + h} {x},{y + h} {x + inset},{y + h / 2}"


def style_common(el: Dict[str, Any], th: ThemeAdapter) -> Dict[str, Any]:
    d: Dict[str, Any] = {}
    # SVG's default fill is BLACK; PPT treats an unspecified fill as transparent.
    # Always emit the fill explicitly so the two renderers agree.
    d["fill"] = th.rect_fill(el)
    is_brace = el.get("shape") in ("leftBrace", "rightBrace")
    if "stroke" in el or is_brace or el.get("role") == "panel":
        d["stroke"] = th.rect_stroke(el)
    if "stroke_width" in el or is_brace:
        d["stroke-width"] = el.get("stroke_width", 1.5)
    if "opacity" in el:
        d["opacity"] = el["opacity"]
    d.update(th.dash_attr(el))
    return d


def image_href(path: Path) -> str:
    data = path.read_bytes()
    mime = "image/png"
    if path.suffix.lower() in [".jpg", ".jpeg"]:
        mime = "image/jpeg"
    if path.suffix.lower() == ".webp":
        mime = "image/webp"
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


def render_text(el: Dict[str, Any], th: ThemeAdapter) -> str:
    x = float(el.get("x", 0))
    y = float(el.get("y", 0))
    w = float(el.get("w", 0))
    h = float(el.get("h", 0))
    font_size = float(el.get("font_size", 24))
    line_spacing = float(el.get("line_spacing", 1.15))
    color = th.text_color(el)
    # Match the PPTX converter's latin/ea font split: browsers apply the list
    # per glyph, so latin/digits resolve to Arial and CJK falls through to the CJK face.
    latin, ea = th.fonts()
    ff = el.get("font_family")
    if ff:
        # Explicit plan font wins over the theme (gap-fill only, per contract);
        # keep the theme chain behind it as per-glyph fallback.
        family = f"{ff}, {latin}, {ea or 'sans-serif'}, sans-serif" if latin else f"{ff}, sans-serif"
    elif latin:
        family = f"{latin}, {ea or 'sans-serif'}, sans-serif"
    else:
        family = f"{th.text_font(el)}, sans-serif"
    weight = 700 if th.text_bold(el) else el.get("font_weight", 400)
    align = el.get("align", "left")
    anchor = {"left": "start", "justify": "start", "center": "middle", "right": "end"}.get(align, "start")
    tx = x if anchor == "start" else x + w / 2 if anchor == "middle" else x + w
    base_attrs = {
        "id": el.get("id"),
        "font-family": family,
        "font-size": font_size,
        "fill": color,
        "data-editability": el.get("editability", "editable"),
    }
    if el.get("italic"):
        base_attrs["font-style"] = "italic"
    rot = el.get("rot")
    if rot:
        # clockwise degrees about the box centre, same convention as the PPTX rot
        rcx = x + w / 2.0
        rcy = float(el.get("y", 0)) + float(el.get("h", 0)) / 2.0
        base_attrs["transform"] = f"rotate({float(rot)} {rcx:.2f} {rcy:.2f})"

    paras = el.get("paras")
    if paras:
        # Rich model, mirroring plan_to_pptx: one <text> per visual line; a
        # justified line that is not the paragraph's last gets textLength so
        # browsers stretch inter-glyph spacing exactly like PowerPoint justify
        # with soft breaks. Runs emit as weight-carrying tspans.
        chunks = []
        ycur = y
        first_para = True
        for para in paras:
            if not first_para:
                ycur += float(para.get("space_before", 0) or 0)
            first_para = False
            lines = para.get("lines", [])
            for li, line in enumerate(lines):
                stretched = align == "justify" and li < len(lines) - 1 and w > 0
                tattrs = dict(base_attrs)
                tattrs["x"] = tx
                tattrs["y"] = ycur + font_size
                tattrs["text-anchor"] = anchor
                if stretched:
                    tattrs["textLength"] = w
                    tattrs["lengthAdjust"] = "spacing"
                spans = []
                for rd in line:
                    rd_weight = 700 if (rd.get("bold", False) or weight == 700) else weight
                    rd_style = ' font-style="italic"' if (rd.get("italic", False) or el.get("italic", False)) else ""
                    spans.append(f'<tspan font-weight="{rd_weight}"{rd_style}>{html.escape(str(rd.get("t", "")))}</tspan>')
                chunks.append(f"<text {attrs(tattrs)}>" + "".join(spans) + "</text>")
                ycur += font_size * line_spacing
        return "".join(chunks)

    lines = str(el.get("text", "")).split("\n")
    tattrs = dict(base_attrs)
    valign = el.get("valign", "middle")       # 源图文字绝大多数为形状内垂直居中
    block_h = font_size * (1 + (len(lines) - 1) * line_spacing)
    if valign == "middle" and h > block_h:
        y += (h - block_h) / 2.0
    elif valign == "bottom" and h > block_h:
        y += h - block_h
    tattrs["x"] = tx
    tattrs["y"] = y + font_size
    tattrs["text-anchor"] = anchor
    tattrs["font-weight"] = weight
    tspans = []
    for i, line in enumerate(lines):
        dy = 0 if i == 0 else font_size * line_spacing
        tspans.append(f'<tspan x="{esc(tx)}" dy="{esc(dy)}">{html.escape(line)}</tspan>')
    return f"<text {attrs(tattrs)}>" + "".join(tspans) + "</text>"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("work/assets"))
    parser.add_argument("--out", type=Path, default=Path("work/reconstruction.svg"))
    parser.add_argument("--theme", type=str, default=None, help="built-in theme name, e.g. default")
    parser.add_argument("--theme-file", type=Path, default=None, help="JSON overrides for the theme")
    args = parser.parse_args()

    theme = theme_loader.load_theme(args.theme, args.theme_file)
    th = ThemeAdapter(theme)

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    canvas = plan["canvas"]
    width = canvas["width"]
    height = canvas["height"]
    bg = canvas.get("background", "#FFFFFF")

    asset_map = {a.get("id"): a for a in plan.get("assets", [])}
    elements = sorted(plan.get("elements", []), key=lambda e: e.get("z", 0))

    chunks = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect id="_background" x="0" y="0" width="{width}" height="{height}" fill="{esc(bg)}"/>'
    ]

    for el in elements:
        t = el.get("type")
        common = {"id": el.get("id"), "data-editability": el.get("editability", "editable")}
        if t == "rect" and el.get("shape") in ("chevron", "pentagon", "home_plate") \
                and not isinstance(el.get("adj"), list):
            a = {**common, "points": chevron_points(el), **style_common(el, th)}
            chunks.append(f"<polygon {attrs(a)}/>")
        elif t == "rect" and preset_shapes.supports(el.get("shape")):
            # Recognised PowerPoint preset: same geometry as the prstGeom in the PPTX.
            a = {**common, "d": preset_shapes.svg_path(el), "fill-rule": "evenodd", "stroke-linejoin": "miter",
                 "transform": preset_shapes.svg_transform(el), **style_common(el, th)}
            chunks.append(f"<path {attrs(a)}/>")
        elif t == "rect":
            a = {
                **common,
                "x": el.get("x", 0), "y": el.get("y", 0),
                "width": el.get("w", 0), "height": el.get("h", 0),
                "rx": el.get("rx", 0), "ry": el.get("rx", 0),
                **style_common(el, th),
            }
            chunks.append(f"<rect {attrs(a)}/>")
        elif t == "polygon":
            pts = " ".join(f"{float(p[0])},{float(p[1])}" for p in el.get("points", []))
            a = {**common, "points": pts, **style_common(el, th)}
            chunks.append(f"<polygon {attrs(a)}/>")
        elif t == "circle":
            if "rx" in el or "ry" in el:
                a = {
                    **common,
                    "cx": el.get("cx", el.get("x", 0)), "cy": el.get("cy", el.get("y", 0)),
                    "rx": el.get("rx", el.get("r", 0)), "ry": el.get("ry", el.get("r", 0)),
                    **style_common(el, th),
                }
                chunks.append(f"<ellipse {attrs(a)}/>")
            else:
                a = {**common, "cx": el.get("cx", el.get("x", 0)), "cy": el.get("cy", el.get("y", 0)), "r": el.get("r", 0), **style_common(el, th)}
                chunks.append(f"<circle {attrs(a)}/>")
        elif t == "line" and len(el.get("points") or []) >= 3:
            a = {**common, "stroke": th.line_stroke(el, "#000000")}
            if "stroke_width" in el:
                a["stroke-width"] = el["stroke_width"]
            a.update(th.dash_attr(el))
            if el.get("arrow_end"):
                a["marker-end"] = "url(#arrow)"
            if el.get("arrow_start"):
                a["marker-start"] = "url(#arrow_rev)"
            pts = " ".join(f"{float(px):.2f},{float(py):.2f}" for px, py in el["points"])
            chunks.append(f"<polyline {attrs(a)} points='{pts}' fill='none'/>")
        elif t == "line":
            a = {
                **common,
                "x1": el.get("x1", 0), "y1": el.get("y1", 0),
                "x2": el.get("x2", 0), "y2": el.get("y2", 0),
                "stroke": th.line_stroke(el, "#000000"),
            }
            if "stroke_width" in el:
                a["stroke-width"] = el["stroke_width"]
            if "opacity" in el:
                a["opacity"] = el["opacity"]
            a.update(th.dash_attr(el))
            if el.get("arrow_end"):
                a["marker-end"] = "url(#arrow)"
            if el.get("arrow_start"):
                a["marker-start"] = "url(#arrow_rev)"
            if el.get("route") == "elbow":      # bentConnector3: horizontal-first Z at the planned fraction
                adj = float(el.get("elbow_adj", 0.5))
                xm = float(a["x1"]) + (float(a["x2"]) - float(a["x1"])) * adj
                pts = f'{a["x1"]},{a["y1"]} {xm},{a["y1"]} {xm},{a["y2"]} {a["x2"]},{a["y2"]}'
                a.update({"points": pts})
                for k in ("x1", "y1", "x2", "y2"):
                    a.pop(k, None)
                chunks.append(f"<polyline {attrs(a)} fill='none'/>")
            else:
                chunks.append(f"<line {attrs(a)}/>")
        elif t == "text":
            chunks.append(render_text(el, th))
        elif t == "image":
            asset = asset_map.get(el.get("asset_id"), {})
            file = asset.get("file") or el.get("file")
            href = ""
            if file:
                path = args.assets / file
                if path.exists():
                    href = image_href(path)
                else:
                    href = file
            a = {
                **common,
                "x": el.get("x", 0), "y": el.get("y", 0),
                "width": el.get("w", 0), "height": el.get("h", 0),
                "href": href,
                "preserveAspectRatio": el.get("preserveAspectRatio", "none"),
            }
            chunks.append(f"<image {attrs(a)}/>")
        elif t == "path":
            a = {**common, "d": el.get("d", ""), **style_common(el, th)}
            chunks.append(f"<path {attrs(a)}/>")
        elif t == "chart" or t in diagrams.DIAGRAM_TYPES:
            # a native chart part or a composite diagram: both lay out as the same primitives
            P = charts.primitives(el) if t == "chart" else diagrams.primitives(el)
            tlatin, tea = th.fonts()
            a = {**common, "font-family": f"{tlatin}, {tea}, sans-serif" if tlatin else "Arial, Microsoft YaHei, sans-serif"}
            if el.get("rot"):                          # the whole frame rotates about its centre, as in PPT
                a["transform"] = "rotate({:.2f} {:.2f} {:.2f})".format(
                    float(el["rot"]), float(el.get("x", 0)) + float(el.get("w", 0)) / 2.0,
                    float(el.get("y", 0)) + float(el.get("h", 0)) / 2.0)
            chunks.append(f"<g {attrs(a)}>")
            for rx, ry, rw, rh, fill, stroke, sw in P["rect"]:
                chunks.append(f'<rect x="{rx:.2f}" y="{ry:.2f}" width="{max(rw, 0.0):.2f}" height="{max(rh, 0.0):.2f}" '
                              f'fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{sw}"/>')
            for rings, fill, opacity, stroke, sw in P["poly"]:
                dpath = " ".join("M " + " L ".join(f"{px:.2f},{py:.2f}" for px, py in ring) + " Z" for ring in rings)
                chunks.append(f'<path d="{dpath}" fill="{fill or "none"}" fill-rule="evenodd" fill-opacity="{opacity}" '
                              f'stroke="{stroke or "none"}" stroke-width="{sw}" stroke-linejoin="round"/>')
            for x1, y1, x2, y2, color, lw, dash in P["line"]:
                extra = ' stroke-dasharray="6 4"' if dash else ""
                chunks.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}" stroke-width="{lw}"{extra}/>')
            for ccx, ccy, cr, fill, stroke, sw in P["circle"]:
                chunks.append(f'<circle cx="{ccx:.2f}" cy="{ccy:.2f}" r="{cr:.2f}" fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{sw}"/>')
            anchors = {"start": "start", "middle": "middle", "end": "end"}
            bases = {"middle": "central", "center": "central", "top": "text-before-edge"}
            for item in P["text"]:
                tx, ty, text, color, size, anchor, valign, bold = item[:8]
                trot = float(item[8]) if len(item) > 8 and item[8] else 0.0
                weight = ' font-weight="bold"' if bold else ""
                rot_attr = f' transform="rotate({trot:.2f} {tx:.2f} {ty:.2f})"' if trot else ""
                chunks.append(f'<text x="{tx:.2f}" y="{ty:.2f}" text-anchor="{anchors.get(anchor, "start")}" '
                              f'dominant-baseline="{bases.get(valign, "auto")}" font-size="{size}" fill="{color}"{weight}{rot_attr}>{html.escape(str(text))}</text>')
            chunks.append("</g>")
        elif t == "table":
            # Draw table grid and text as simple SVG. PPT generation handles tables separately.
            x, y, w, h = [float(el.get(k, 0)) for k in ["x", "y", "w", "h"]]
            rows, cols = int(el.get("rows", 1)), int(el.get("cols", 1))
            border = el.get("border_color", "#D1D5DB")
            chunks.append(f'<g id="{esc(el.get("id", "table"))}" data-editability="editable">')
            for r in range(rows + 1):
                yy = y + h * r / rows
                chunks.append(f'<line x1="{x}" y1="{yy}" x2="{x+w}" y2="{yy}" stroke="{esc(border)}" stroke-width="1"/>')
            for c in range(cols + 1):
                xx = x + w * c / cols
                chunks.append(f'<line x1="{xx}" y1="{y}" x2="{xx}" y2="{y+h}" stroke="{esc(border)}" stroke-width="1"/>')
            cell_text = el.get("cell_text", [])
            fs = float(el.get("font_size", 18))
            tlatin, tea = th.fonts()
            tfam = f"{tlatin}, {tea}, sans-serif" if tlatin else "Arial, Microsoft YaHei, sans-serif"
            for r, row in enumerate(cell_text):
                for c, text in enumerate(row):
                    tx = x + w * c / cols + 8
                    ty = y + h * r / rows + fs + 8
                    chunks.append(f'<text x="{tx}" y="{ty}" font-family="{tfam}" font-size="{fs}" fill="#111111">{html.escape(str(text))}</text>')
            chunks.append("</g>")
        else:
            # Unknown element types are ignored in SVG generation to avoid breaking output.
            chunks.append(f"<!-- skipped unsupported element: {html.escape(str(el.get('id', 'unknown')))} type={html.escape(str(t))} -->")

    # Arrow markers (only referenced when a line declares arrow_end/arrow_start).
    chunks.insert(1, (
        '<defs>'
        '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>'
        '<marker id="arrow_rev" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M10,0 L0,5 L10,10 z" fill="context-stroke"/></marker>'
        '</defs>'
    ))
    chunks.append("</svg>")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out_text = "\n".join(chunks)
    args.out.write_text(out_text, encoding="utf-8")

    # Parity self-check: PPT treats an unspecified fill as white, SVG as black.
    # Every shape must carry an explicit fill, and text must use the theme's
    # latin+CJK font chain, otherwise the SVG drifts from the PPTX deliverable.
    import re as _re
    problems = []
    for tag in ("rect", "circle", "ellipse", "polygon", "path"):
        for m in _re.findall(rf"<{tag}\b[^>]*>", out_text):
            if "fill=" not in m:
                problems.append(m[:120])
    if th.fonts()[0]:
        for m in _re.findall(r'<text\b[^>]*font-family="([^"]*)"', out_text):
            if th.fonts()[0] not in m:
                problems.append(f"text font-family mismatch: {m}")
    # Bare hex colors (e.g. fill="1F3864") are invalid SVG: browsers ignore
    # them and fall back to black fill / no stroke, so the SVG would drift
    # from the PPTX deliverable. Catch them here.
    for attr in ("fill", "stroke"):
        for m in _re.findall(rf'{attr}="(?!#|none|url\()[0-9A-Fa-f]{{3,8}}"', out_text):
            problems.append(f"bare hex {attr} value (missing #): {m}")
    if problems:
        print(f"WARNING: {len(problems)} element(s) deviate from PPT defaults:")
        for p in problems[:5]:
            print("  ", p)
    print(str(args.out))


if __name__ == "__main__":
    main()
