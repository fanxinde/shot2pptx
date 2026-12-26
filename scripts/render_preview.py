#!/usr/bin/env python3
"""Render layout_plan.json back to a PNG with Pillow for visual QA.

No PowerPoint/LibreOffice needed. Supports the same element set as
plan_to_pptx.py: rect (+ chevron/pentagon), line (+ dash, arrowheads are
drawn as small triangles), circle, text, image assets.

Optionally stacks the source screenshot above the rendered preview for a
side-by-side QA comparison image.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import charts
import diagrams
import preset_shapes
import theme_loader
from theme_loader import ThemeAdapter

FONT_CANDIDATES = [
    ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"),   # 微软雅黑
    ("C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simhei.ttf"),  # 黑体
    ("C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/simsun.ttc"),  # 宋体
]


def pick_font_path():
    for reg, bold in FONT_CANDIDATES:
        if Path(reg).exists():
            return reg, bold
    return None, None


def font_name_to_file(name: str):
    """Map a common CJK font name to a local font file, best effort."""
    n = (name or "").lower()
    table = {
        "黑体": ("C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simhei.ttf"),
        "simhei": ("C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simhei.ttf"),
        "微软雅黑": ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"),
        "microsoft yahei": ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"),
        "宋体": ("C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/simsun.ttc"),
        "楷体": ("C:/Windows/Fonts/simkai.ttf", "C:/Windows/Fonts/simkai.ttf"),
        "kaiti": ("C:/Windows/Fonts/simkai.ttf", "C:/Windows/Fonts/simkai.ttf"),
        "arial": ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    }
    return table.get(n, (None, None))


def parse_color(v, default=(0, 0, 0)):
    if v in (None, "none"):
        return None
    s = str(v).lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def chevron_points(el):
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    w, h = float(el.get("w", 0)), float(el.get("h", 0))
    adj = min(max(float(el.get("adj", 0.5) or 0.5), 0.0), 1.0)
    inset = h * adj
    if el.get("shape") == "pentagon":
        return [(x, y), (x + w - inset, y), (x + w, y + h / 2), (x + w - inset, y + h), (x, y + h)]
    return [(x, y), (x + w - inset, y), (x + w, y + h / 2), (x + w - inset, y + h), (x, y + h), (x + inset, y + h / 2)]


def arrow_triangle(p0, p1, size_px):
    """Small triangle at p1 pointing along p0->p1."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ang = math.atan2(dy, dx)
    a1, a2 = ang + math.radians(150), ang - math.radians(150)
    return [
        p1,
        (p1[0] + size_px * math.cos(a1), p1[1] + size_px * math.sin(a1)),
        (p1[0] + size_px * math.cos(a2), p1[1] + size_px * math.sin(a2)),
    ]


def render(plan: dict, assets_dir: Path, scale: float = 2.0, th: ThemeAdapter | None = None) -> Image.Image:
    th = th or ThemeAdapter(None)
    W, H = float(plan["canvas"]["width"]), float(plan["canvas"]["height"])
    im = Image.new("RGB", (int(W * scale), int(H * scale)), parse_color(plan["canvas"].get("background", "#FFFFFF"), (255, 255, 255)))
    d = ImageDraw.Draw(im)
    amap = {a.get("id"): a for a in plan.get("assets", [])}

    reg_path, bold_path = pick_font_path()
    cache = {}

    def getfont(size_px, bold, name=None):
        key = (round(size_px * scale), bold, name)
        if key not in cache:
            fp = None
            if name:
                reg2, bold2 = font_name_to_file(name)
                fp = (bold2 if bold and bold2 else reg2) if reg2 else None
            if not fp:
                fp = (bold_path if bold and bold_path else reg_path)
            if fp and Path(fp).exists():
                cache[key] = ImageFont.truetype(fp, max(6, key[0]))
            else:
                cache[key] = ImageFont.load_default()
        return cache[key]

    def S(v):
        return float(v) * scale

    for el in sorted(plan.get("elements", []), key=lambda e: e.get("z", 0)):
        t = el.get("type")
        if t == "rect":
            if el.get("shape") in ("chevron", "pentagon", "home_plate") \
                    and not isinstance(el.get("adj"), list):
                pts = [(S(px), S(py)) for px, py in chevron_points(el)]
                d.polygon(pts, fill=parse_color(th.rect_fill(el), (255, 255, 255)),
                          outline=parse_color(th.rect_stroke(el)),
                          width=max(1, int(float(el.get("stroke_width", 0) or 0) * scale)))
                continue
            if preset_shapes.supports(el.get("shape")):
                # Recognised PowerPoint preset: fill its outline like the PPTX prstGeom.
                fill = parse_color(th.rect_fill(el), (255, 255, 255))
                stroke = parse_color(th.rect_stroke(el))
                lw = max(1, int(float(el.get("stroke_width", 0) or 0) * scale))
                rings = [[(S(px), S(py)) for px, py in ring] for ring in preset_shapes.outline(el)]
                if len(rings) > 1:
                    # a shape with a hole (donut, frame): the fill is even-odd over its rings
                    paint_evenodd(im, rings, fill)
                    if stroke is not None:
                        for ring in rings:
                            paint_ring(d, ring, None, stroke, lw)
                else:
                    for ring in rings:
                        paint_ring(d, ring, fill, stroke, lw)
                continue
            x0, y0 = S(el.get("x", 0)), S(el.get("y", 0))
            x1, y1 = S(float(el.get("x", 0)) + float(el.get("w", 0))), S(float(el.get("y", 0)) + float(el.get("h", 0)))
            fill = parse_color(th.rect_fill(el), (255, 255, 255))
            stroke = parse_color(th.rect_stroke(el))
            width = max(1, int(float(el.get("stroke_width", 0) or 0) * scale))
            if el.get("rx"):
                d.rounded_rectangle([x0, y0, x1, y1], radius=S(el["rx"]), fill=fill, outline=stroke, width=width)
            else:
                d.rectangle([x0, y0, x1, y1], fill=fill, outline=stroke, width=width)
        elif t == "polygon":
            pts = [(S(float(p[0])), S(float(p[1]))) for p in el.get("points", [])]
            if len(pts) >= 3:
                fill = parse_color(th.rect_fill(el), (255, 255, 255))
                stroke = parse_color(th.rect_stroke(el))
                lw = max(1, int(float(el.get("stroke_width", 0) or 0) * scale))
                if fill != (255, 255, 255) or el.get("fill"):
                    d.polygon(pts, fill=fill)   # an explicit white fill is a real fill (PPT draws it)
                if stroke is not None:
                    # Pillow's polygon(outline=, width=) ignores ``width``; emulate
                    # the PPT freeform stroke edge-by-edge with round joints.
                    if lw <= 1:
                        d.polygon(pts, outline=stroke, width=1)
                    else:
                        r = lw / 2.0
                        for i in range(len(pts)):
                            p0, p1 = pts[i], pts[(i + 1) % len(pts)]
                            if abs(p0[0] - p1[0]) < 0.3 and abs(p0[1] - p1[1]) < 0.3:
                                continue
                            d.line([p0, p1], fill=stroke, width=lw)
                            for p in (p0, p1):
                                d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=stroke)
        elif t == "line" and len(el.get("points") or []) >= 3:
            pts = [(S(px), S(py)) for px, py in el["points"]]
            stroke = parse_color(th.line_stroke(el, "#000000"), (0, 0, 0))
            lw = max(1, int(float(el.get("stroke_width", 1) or 1) * scale))
            dash = el.get("stroke_dash")
            for a_, b_ in zip(pts, pts[1:]):
                if dash in ("dash", "sysdash", "dot", "sysdot"):
                    _draw_dashed(d, a_, b_, stroke, lw, dash)
                else:
                    d.line([a_, b_], fill=stroke, width=lw)
            if el.get("arrow_end"):
                d.polygon(arrow_triangle(pts[-2], pts[-1], lw * 3.5), fill=stroke)
            if el.get("arrow_start"):
                d.polygon(arrow_triangle(pts[1], pts[0], lw * 3.5), fill=stroke)
        elif t == "line":
            p0, p1 = (S(el.get("x1", 0)), S(el.get("y1", 0))), (S(el.get("x2", 0)), S(el.get("y2", 0)))
            stroke = parse_color(th.line_stroke(el, "#000000"), (0, 0, 0))
            lw = max(1, int(float(el.get("stroke_width", 1) or 1) * scale))
            dash = el.get("stroke_dash")
            if el.get("route") == "elbow":      # bentConnector3: horizontal-first Z at the planned fraction
                mx = p0[0] + (p1[0] - p0[0]) * float(el.get("elbow_adj", 0.5))
                pts = [p0, (mx, p0[1]), (mx, p1[1]), p1]
                for a_, b_ in zip(pts, pts[1:]):
                    if dash in ("dash", "sysdash", "dot", "sysdot"):
                        _draw_dashed(d, a_, b_, stroke, lw, dash)
                    else:
                        d.line([a_, b_], fill=stroke, width=lw)
                if el.get("arrow_end"):
                    d.polygon(arrow_triangle(pts[2], p1, lw * 3.5), fill=stroke)
                if el.get("arrow_start"):
                    d.polygon(arrow_triangle(pts[1], p0, lw * 3.5), fill=stroke)
            else:
                if dash in ("dash", "sysdash", "dot", "sysdot"):
                    _draw_dashed(d, p0, p1, stroke, lw, dash)
                else:
                    d.line([p0, p1], fill=stroke, width=lw)
                if el.get("arrow_end"):
                    d.polygon(arrow_triangle(p0, p1, lw * 3.5), fill=stroke)
                if el.get("arrow_start"):
                    d.polygon(arrow_triangle(p1, p0, lw * 3.5), fill=stroke)
        elif t == "circle":
            cx, cy, r = S(el.get("cx", el.get("x", 0))), S(el.get("cy", el.get("y", 0))), S(el.get("r", 0))
            rx, ry = S(el.get("rx", el.get("r", 0))), S(el.get("ry", el.get("r", 0)))
            d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=parse_color(th.rect_fill(el), (255, 255, 255)),
                      outline=parse_color(th.rect_stroke(el)), width=max(1, int(float(el.get("stroke_width", 0) or 0) * scale)))
        elif t == "text":
            color = parse_color(th.text_color(el), (0, 0, 0))
            fs = float(el.get("font_size", 24))
            el_bold = th.text_bold(el)
            fname = th.text_font(el)
            x, y = S(el.get("x", 0)), S(el.get("y", 0))
            align = el.get("align", "left")
            line_spacing = float(el.get("line_spacing", 1.15))
            _rot = el.get("rot")
            if _rot:
                # draw the block straight onto an overlay, then rotate about the box
                # centre (PIL rotates counter-clockwise; plan rot is clockwise)
                _overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
                _d_save = d
                d = ImageDraw.Draw(_overlay)
            # faux-bold stroke only where no bold file exists (a real bold plus a stroke is too heavy):
            # 2 % of the size adds about half a stem to a CJK glyph
            if fname:
                _reg, bold_file = font_name_to_file(fname)
                has_bold = bool(bold_file)
            else:
                has_bold = bool(bold_path)
            bold_sw = 0 if has_bold else max(1, int(round(0.02 * fs * scale)))

            def draw_runs(runs, pen_x, yy, box_w, stretched):
                chars = []
                for rd in runs:
                    f = getfont(fs, bool(rd.get("bold", False)) or el_bold, fname)
                    for ch in str(rd.get("t", "")):
                        chars.append((ch, f))
                if not chars:
                    return
                widths = [max(f.getlength(ch), 0.4) for ch, f in chars]
                total = sum(widths)

                def is_lat(ch):
                    return ch.isascii() and (ch.isalnum() or ch in "%.-+")

                gap = 0.0
                if stretched and len(chars) > 1 and total < box_w:
                    # PowerPoint-like justify: extra space goes to inter-character
                    # gaps, never INSIDE a latin/digit token (words stay tight).
                    slots = sum(
                        1 for i in range(len(chars) - 1)
                        if not (is_lat(chars[i][0]) and is_lat(chars[i + 1][0]))
                    )
                    denom = slots if slots > 0 else (len(chars) - 1)
                    gap = (box_w - total) / denom
                if align == "center" and not stretched:
                    pen_x += (box_w - total) / 2
                elif align == "right" and not stretched:
                    pen_x += box_w - total
                for i, ((ch, f), wch) in enumerate(zip(chars, widths)):
                    sw = bold_sw if f is getfont(fs, True, fname) else 0
                    d.text((pen_x, yy), ch, font=f, fill=color, anchor="la", stroke_width=sw, stroke_fill=color)
                    advance = wch
                    if gap > 0 and i < len(chars) - 1 and not (is_lat(ch) and is_lat(chars[i + 1][0])):
                        advance += gap
                    pen_x += advance

            # Faux-italic: render the line straight, then shear the top to the right.
            def draw_line_italic(px, py, line, f, sw):
                k = 0.22
                pad = int(fs * k * 1.2 * scale) + 8
                wpx = int(f.getlength(line)) + 2 * pad + 4
                hpx = int(fs * 1.6 * scale) + 6
                tmp = Image.new("RGBA", (wpx, hpx), (0, 0, 0, 0))
                td = ImageDraw.Draw(tmp)
                td.text((pad, 0), line, font=f, fill=color, anchor="la", stroke_width=sw, stroke_fill=color)
                tmp = tmp.transform((wpx + int(k * hpx) + 2, hpx), Image.Transform.AFFINE,
                                    (1, k, -k * hpx, 0, 1, 0))
                im.paste(tmp, (int(px - pad), int(py)), tmp)

            paras = el.get("paras")
            if paras:
                ycur = y
                first_para = True
                for para in paras:
                    if not first_para:
                        ycur += S(float(para.get("space_before", 0) or 0))
                    first_para = False
                    lines = para.get("lines", [])
                    for li, line in enumerate(lines):
                        yy = ycur + li * fs * line_spacing * scale
                        stretched = align == "justify" and li < len(lines) - 1
                        draw_runs(line, x, yy, S(el.get("w", 0)), stretched)
                    ycur += len(lines) * fs * line_spacing * scale
            else:
                sw = bold_sw if el_bold else 0
                lines_all = str(el.get("text", "")).split(chr(10))
                for i, line in enumerate(lines_all):
                    block_h = len(lines_all) * fs * line_spacing
                    _va = el.get("valign", "middle")
                    if _va == "center":
                        _va = "middle"
                    _h_src = float(el.get("h", 0) or 0)
                    _yoff = 0.0
                    if _va == "middle" and _h_src > block_h:
                        _yoff = (_h_src - block_h) / 2.0
                    elif _va == "bottom" and _h_src > block_h:
                        _yoff = _h_src - block_h
                    yy = y + _yoff * scale + i * fs * line_spacing * scale
                    f = getfont(fs, el_bold, fname)
                    if el.get("italic"):
                        draw_line_italic(x, yy, line, f, sw)
                    elif align == "center":
                        d.text((x + S(el.get("w", 0)) / 2, yy), line, font=f, fill=color, anchor="ma", stroke_width=sw, stroke_fill=color)
                    elif align == "right":
                        d.text((x + S(el.get("w", 0)), yy), line, font=f, fill=color, anchor="ra", stroke_width=sw, stroke_fill=color)
                    else:
                        d.text((x, yy), line, font=f, fill=color, anchor="la", stroke_width=sw, stroke_fill=color)
            if _rot:
                d = _d_save
                rcx = S(el.get("x", 0)) + S(el.get("w", 0)) / 2.0
                rcy = S(el.get("y", 0)) + S(el.get("h", 0)) / 2.0
                rot_im = _overlay.rotate(-float(_rot), resample=Image.BICUBIC, center=(rcx, rcy))
                im.paste(rot_im, (0, 0), rot_im)
        elif t == "chart" or t in diagrams.DIAGRAM_TYPES:
            # a native chart part or a composite diagram: the same primitives the SVG draws
            _rot = el.get("rot")
            if _rot:                                   # rotate the whole frame like PowerPoint does
                _overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
                _d_save = d
                d = ImageDraw.Draw(_overlay)
            _mfonts = {}
            def _measure(text, size):
                # plan-space width: getfont is scale-scaled, layout must stay in plan px (legend geometry)
                key = round(float(size))
                if key not in _mfonts:
                    fp = reg_path
                    _mfonts[key] = ImageFont.truetype(fp, max(6, key)) if fp and Path(fp).exists() else ImageFont.load_default()
                return d.textlength(text, font=_mfonts[key])
            chart = (charts if t == "chart" else diagrams).primitives(el, _measure)
            cols = lambda c: parse_color(c) if c else None                      # noqa: E731
            surface = _overlay if _rot else im         # even-odd fills must land on the rotating surface
            for rx, ry, rw, rh, fill, stroke, sw in chart["rect"]:
                d.rectangle([S(rx), S(ry), S(rx + rw), S(ry + rh)], fill=cols(fill), outline=cols(stroke),
                            width=max(1, int(round(S(sw)))) if stroke and sw > 0 else 0)
            for rings, fill, opacity, stroke, sw in chart["poly"]:
                pts = [[(S(px), S(py)) for px, py in ring] for ring in rings]
                if fill is not None:
                    if opacity >= 1.0:
                        paint_evenodd(surface, pts, cols(fill))
                    else:
                        paint_evenodd_alpha(surface, pts, cols(fill), opacity)
                if stroke is not None:
                    for ring in pts:
                        paint_ring(d, ring, None, cols(stroke), max(1, int(round(S(sw)))))
            for x1, y1, x2, y2, color, lw, dash in chart["line"]:
                if dash:
                    _dashed_chart_line(d, S(x1), S(y1), S(x2), S(y2), cols(color),
                                       max(1, int(round(S(lw)))), (S(6.0), S(4.0)))
                else:
                    d.line([S(x1), S(y1), S(x2), S(y2)], fill=cols(color), width=max(1, int(round(S(lw)))))
            for ccx, ccy, cr, fill, stroke, sw in chart["circle"]:
                d.ellipse([S(ccx - cr), S(ccy - cr), S(ccx + cr), S(ccy + cr)], fill=cols(fill), outline=cols(stroke),
                          width=max(1, int(round(S(sw)))) if stroke and sw > 0 else 0)
            vanchor = {"top": "a", "middle": "m", "center": "m", "alphabetic": "s"}
            hanchor = {"start": "l", "middle": "m", "end": "r"}
            for item in chart["text"]:
                tx, ty, text, color, size, anchor, valign, bold = item[:8]
                trot = float(item[8]) if len(item) > 8 and item[8] else 0.0
                astroke = max(1, int(round(0.02 * size * scale))) if bold and not bold_path else 0    # as for text elements
                pil_anchor = hanchor.get(anchor, "l") + vanchor.get(valign, "s")
                if trot:
                    # rotated chart tick label: draw into a tile, spin it (pptx rot is clockwise), paste about the anchor
                    font = getfont(size, bold)
                    bx0, by0, bx1, by1 = font.getbbox(str(text), anchor=pil_anchor, stroke_width=astroke)
                    pad = 2 + astroke
                    tw, th2 = int(bx1 - bx0) + 2 * pad, int(by1 - by0) + 2 * pad
                    tile = Image.new("RGBA", (max(1, tw), max(1, th2)), (0, 0, 0, 0))
                    ImageDraw.Draw(tile).text((pad - bx0, pad - by0), str(text), font=font, fill=cols(color),
                                              anchor=pil_anchor, stroke_width=astroke, stroke_fill=cols(color))
                    pil_angle = -trot                                       # PIL rotates CCW for positive angles
                    rad = math.radians(pil_angle)
                    c_, s_ = math.cos(rad), math.sin(rad)
                    corners = [(0, 0), (tw, 0), (0, th2), (tw, th2)]
                    mapped = [(c_ * p0 + s_ * p1, -s_ * p0 + c_ * p1) for p0, p1 in corners]
                    ax_, ay_ = c_ * pad + s_ * pad - min(p[0] for p in mapped), -s_ * pad + c_ * pad - min(p[1] for p in mapped)
                    spun = tile.rotate(pil_angle, resample=Image.BICUBIC, expand=1)
                    im.paste(spun, (int(round(S(tx) - ax_)), int(round(S(ty) - ay_))), spun)
                    continue
                d.text((S(tx), S(ty)), str(text), font=getfont(size, bold), fill=cols(color),
                       anchor=pil_anchor,
                       stroke_width=astroke, stroke_fill=cols(color))
            if _rot:
                d = _d_save
                rcx = S(el.get("x", 0)) + S(el.get("w", 0)) / 2.0
                rcy = S(el.get("y", 0)) + S(el.get("h", 0)) / 2.0
                rot_im = _overlay.rotate(-float(_rot), resample=Image.BICUBIC, center=(rcx, rcy))
                im.paste(rot_im, (0, 0), rot_im)
        elif t == "image":
            asset = amap.get(el.get("asset_id"), {})
            file = asset.get("file") or el.get("file")
            if file:
                p = assets_dir / file
                if not p.exists():
                    p = Path(file)
                if p.exists():
                    tile = Image.open(p).convert("RGBA")
                    box = (S(el.get("x", 0)), S(el.get("y", 0)), S(float(el.get("x", 0)) + float(el.get("w", 0))), S(float(el.get("y", 0)) + float(el.get("h", 0))))
                    tile_r = tile.resize((max(1, int(box[2] - box[0])), max(1, int(box[3] - box[1]))))
                    if tile_r.mode == "RGBA":
                        im.paste(tile_r, (int(box[0]), int(box[1])), tile_r)
                    else:
                        im.paste(tile_r, (int(box[0]), int(box[1])))
    return im


def _dashed_chart_line(d, x1, y1, x2, y2, fill, width, pat=(6.0, 4.0)):
    """A dashed straight line for native-chart primitives (Pillow has no dash)."""
    import math
    length = math.hypot(x2 - x1, y2 - y1)
    if length <= 0:
        return
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    on, off = float(pat[0]), float(pat[1])
    t = 0.0
    i = 0
    while t < length:
        seg = on if i % 2 == 0 else off
        t2 = min(t + seg, length)
        if i % 2 == 0:
            d.line([x1 + ux * t, y1 + uy * t, x1 + ux * t2, y1 + uy * t2], fill=fill, width=width)
        t = t2
        i += 1


def paint_evenodd(im: Image.Image, rings, fill) -> None:
    """Fill the area inside an odd number of ``rings`` (holes stay empty) with ``fill``."""
    if fill is None or not rings:
        return
    from PIL import ImageChops
    xs = [p[0] for ring in rings for p in ring]
    ys = [p[1] for ring in rings for p in ring]
    l, t = int(math.floor(min(xs))) - 2, int(math.floor(min(ys))) - 2
    r_, b_ = int(math.ceil(max(xs))) + 2, int(math.ceil(max(ys))) + 2
    if r_ <= l or b_ <= t:
        return
    k = 3                                   # supersample the mask, then average it into an alpha
    acc = None
    for ring in rings:
        m = Image.new("1", ((r_ - l) * k, (b_ - t) * k), 0)
        ImageDraw.Draw(m).polygon([(k * (x - l), k * (y - t)) for x, y in ring], fill=1)
        acc = m if acc is None else ImageChops.logical_xor(acc, m)   # every further ring toggles its inside
    mask = acc.convert("L").resize((r_ - l, b_ - t), Image.BOX)
    im.paste(tuple(fill), (l, t, r_, b_), mask)


def paint_evenodd_alpha(im: Image.Image, rings, fill, opacity: float) -> None:
    """Like ``paint_evenodd``, but blends the colour with the picture (``opacity`` 0..1)."""
    if fill is None or not rings or opacity <= 0.0:
        return
    from PIL import ImageChops
    xs = [p[0] for ring in rings for p in ring]
    ys = [p[1] for ring in rings for p in ring]
    l, t = int(math.floor(min(xs))) - 2, int(math.floor(min(ys))) - 2
    r_, b_ = int(math.ceil(max(xs))) + 2, int(math.ceil(max(ys))) + 2
    if r_ <= l or b_ <= t:
        return
    k = 3
    acc = None
    for ring in rings:
        m = Image.new("1", ((r_ - l) * k, (b_ - t) * k), 0)
        ImageDraw.Draw(m).polygon([(k * (x - l), k * (y - t)) for x, y in ring], fill=1)
        acc = m if acc is None else ImageChops.logical_xor(acc, m)
    mask = acc.convert("L").resize((r_ - l, b_ - t), Image.BOX).point(lambda v: int(v * opacity))
    solid = Image.new("RGB", (r_ - l, b_ - t), tuple(fill))
    im.paste(solid, (l, t), mask)


def paint_ring(d: ImageDraw.ImageDraw, pts, fill, stroke, lw: int) -> None:
    """Fill one closed ring; with a stroke, emulate a centred PPT stroke edge by edge."""
    if fill is not None:
        d.polygon(pts, fill=fill)
    if stroke is not None:
        if lw <= 1:
            d.polygon(pts, outline=stroke, width=1)
            return
        r = lw / 2.0
        # A dense curve ring (e.g. the 241-point ellipse) has a sub-0.3 px step on
        # every segment; the per-edge loop below would skip all of them and draw
        # nothing. One polyline with round joints draws the same centred stroke.
        _n = len(pts)
        _short = sum(1 for i in range(_n)
                     if abs(pts[i][0] - pts[(i + 1) % _n][0]) < 0.3
                     and abs(pts[i][1] - pts[(i + 1) % _n][1]) < 0.3)
        if _short > _n * 0.9:
            d.line(list(pts) + [pts[0]], fill=stroke, width=lw, joint="curve")
            return
        for i in range(len(pts)):
            p0, p1 = pts[i], pts[(i + 1) % len(pts)]
            if abs(p0[0] - p1[0]) < 0.3 and abs(p0[1] - p1[1]) < 0.3:
                continue
            d.line([p0, p1], fill=stroke, width=lw)
            for p in (p0, p1):
                d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=stroke)


def _draw_dashed(d, p0, p1, color, lw, dash):
    total = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if total <= 0:
        return
    on, off = (6, 6) if dash == "sysdot" else (3, 3) if dash == "dot" else (8, 5)
    n = int(total // (on + off)) + 1
    ux, uy = (p1[0] - p0[0]) / total, (p1[1] - p0[1]) / total
    dist = 0.0
    for _ in range(n):
        if dist >= total:
            break
        seg = min(on, total - dist)
        d.line([(p0[0] + ux * dist, p0[1] + uy * dist), (p0[0] + ux * (dist + seg), p0[1] + uy * (dist + seg))], fill=color, width=lw)
        dist += on + off


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("work/assets"))
    parser.add_argument("--out", type=Path, default=Path("work/preview.png"))
    parser.add_argument("--scale", type=float, default=2.0)
    parser.add_argument("--theme", type=str, default=None, help="built-in theme name, e.g. default")
    parser.add_argument("--theme-file", type=Path, default=None, help="JSON overrides for the theme")
    parser.add_argument("--compare", type=Path, default=None, help="source screenshot to stack above the preview")
    parser.add_argument("--compare-out", type=Path, default=None, help="side-by-side comparison image path")
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    theme = theme_loader.load_theme(args.theme, args.theme_file)
    im = render(plan, args.assets, args.scale, ThemeAdapter(theme))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    im.save(args.out)
    print(str(args.out))

    if args.compare:
        src = Image.open(args.compare).convert("RGB")
        width = max(src.width, im.width)
        canvas = Image.new("RGB", (width, src.height + im.height + 24), (240, 240, 240))
        canvas.paste(src, (0, 0))
        canvas.paste(im, (0, src.height + 24))
        out = args.compare_out or args.out.with_name("qa_compare.png")
        canvas.save(out)
        print(str(out))


if __name__ == "__main__":
    main()
