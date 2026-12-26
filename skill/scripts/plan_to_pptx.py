#!/usr/bin/env python3
"""Generate an editable PPTX from layout_plan.json.

This is the preferred converter because the plan preserves semantics better than
arbitrary SVG. It maps supported plan elements to native PowerPoint objects and
uses image assets for complex regions.

Extensions over the original converter (merged from validated production work):
- ``--theme NAME`` / ``--theme-file X.json``  style injection for NEW/placeholder
  elements only: explicit colors in the plan are never overridden.
- ``shape``: ``chevron`` | ``pentagon`` on rect elements (step bars).
- ``arrow_end`` / ``arrow_start``: triangle arrowheads on line connectors.
- ``stroke_dash``: ``dash`` | ``dot`` | ``solid`` on lines and shapes.
- Text boxes get zero internal margins (plans position text boxes, not insets).
- Optional ``line_spacing`` on text elements.
- With a theme active, CJK/latin fonts are split (a:ea = theme.font_cn,
  a:latin = theme.font_en) so Chinese decks keep the themed typeface.

Theme application contract (role-based, gap-fill only):
    text  role=title   -> color=primary, bold            (size kept if given)
    text  role=section -> color=primary_dark, bold
    text  role=accent  -> color=accent_orange
    text  role=note    -> color=gray_mid
    rect  role=panel   -> fill=gray_bg, stroke=gray_line (only when absent)
    line  role=divider -> stroke=accent_gold
    line  role=connector -> stroke=primary_light
Text without explicit color falls back to theme ``ink``; font falls back to
theme ``font_cn``. Without a theme the legacy defaults are used unchanged.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Tuple

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE, \
    XL_TICK_LABEL_POSITION, XL_TICK_MARK
from pptx.chart.data import CategoryChartData
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn

import charts
import diagrams
import preset_shapes
import theme_loader
from theme_loader import ThemeAdapter

LEGACY_SHAPES = ("chevron", "pentagon", "home_plate")


def hex_to_rgb(value: str | None, default: Tuple[int, int, int] = (0, 0, 0)) -> RGBColor:
    if not value or value == "none":
        return RGBColor(*default)
    value = str(value).strip()
    if value.startswith("#"):
        value = value[1:]
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        return RGBColor(int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    except Exception:
        return RGBColor(*default)


DASH_MAP = {
    "dash": MSO_LINE_DASH_STYLE.DASH,
    "sysdash": MSO_LINE_DASH_STYLE.DASH_DOT,
    "longdash": MSO_LINE_DASH_STYLE.LONG_DASH,
    "dot": MSO_LINE_DASH_STYLE.ROUND_DOT,
    "sysdot": MSO_LINE_DASH_STYLE.SQUARE_DOT,
    "solid": MSO_LINE_DASH_STYLE.SOLID,
}


class Mapper:
    def __init__(self, canvas_w: float, canvas_h: float, slide_w_in: float = 13.333333):
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self.slide_w = Inches(slide_w_in)
        self.slide_h = int(self.slide_w * canvas_h / canvas_w)
        self.pt_per_px = (slide_w_in * 72.0) / canvas_w

    def x(self, px: float):
        return int(self.slide_w * float(px) / self.canvas_w)

    def y(self, px: float):
        return int(self.slide_h * float(px) / self.canvas_h)

    def w(self, px: float):
        return int(self.slide_w * float(px) / self.canvas_w)

    def h(self, px: float):
        return int(self.slide_h * float(px) / self.canvas_h)

    def pt(self, px: float):
        # The factor makes image-pixel typography visually close on standard 16:9 decks.
        return Pt(max(1, float(px) * self.pt_per_px))


def apply_fill(shape, fill_value: str | None):
    if fill_value is None or fill_value == "none":
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = hex_to_rgb(fill_value, (255, 255, 255))


def apply_line(shape, stroke: str | None, stroke_width_pt: float | None, dash: str | None = None):
    if stroke is None or stroke == "none":
        shape.line.fill.background()
        return
    shape.line.color.rgb = hex_to_rgb(stroke)
    if stroke_width_pt is not None:
        shape.line.width = Pt(max(0.25, stroke_width_pt))
    if dash and dash != "solid":
        style = DASH_MAP.get(dash)
        if style is not None:
            shape.line.dash_style = style


def add_arrowhead(shape, end: bool = True, start: bool = False):
    ln = shape.line._get_or_add_ln()
    if end:
        ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    if start:
        ln.append(ln.makeelement(qn("a:headEnd"), {"type": "triangle", "w": "med", "len": "med"}))


def set_run_fonts(run, latin: str, ea: str):
    """Split CJK vs latin typefaces on a run (latin first so a:ea can follow)."""
    run.font.name = latin  # creates a:latin in schema-valid position
    rPr = run._r.get_or_add_rPr()
    ea_el = rPr.find(qn("a:ea"))
    if ea_el is None:
        ea_el = rPr.makeelement(qn("a:ea"), {"typeface": ea})
        rPr.find(qn("a:latin")).addnext(ea_el)
    else:
        ea_el.set("typeface", ea)


def shadow_off(shape) -> None:
    """Drop the theme effect that python-pptx's default shape style refers to.

    ``add_shape`` / ``add_connector`` emit ``<a:effectRef idx="2">``, i.e. the theme's
    outer shadow, so every generated shape opened with a soft drop shadow although the
    preview (which has no effects) looked clean. The plan can ask for it with
    ``"shadow": true``.
    """
    if shape is None:
        return
    style = shape._element.find(qn("p:style"))
    if style is not None:
        ref = style.find(qn("a:effectRef"))
        if ref is not None:
            ref.set("idx", "0")


def set_adjustments(shape, values) -> None:
    """Write raw ``a:gd`` guides into ``<a:prstGeom><a:avLst>`` (exact DrawingML values)."""
    geom = shape._element.spPr.prstGeom
    av = geom.find(qn("a:avLst"))
    if av is None:
        av = geom.makeelement(qn("a:avLst"), {})
        geom.append(av)
    for gd in list(av):
        av.remove(gd)
    for name, val in values:
        gd = av.makeelement(qn("a:gd"), {"name": name, "fmla": f"val {int(val)}"})
        av.append(gd)


def add_cut_block_arc(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    """Block arc cropped by straight cuts (flat baseline, flat centre gap).

    The preset can only end on radial lines, so this is a custom geometry of two true
    ``arcTo`` arcs and two lines — the arcs stay perfect and the cuts stay straight.
    """
    l, t, r, b = preset_shapes.cut_bbox(el)
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, m.x(l), m.y(t), m.w(r - l), m.h(b - t))
    xml = preset_shapes.custgeom_xml(el, float(m.slide_w) / m.canvas_w)
    geom = parse_xml(xml.replace("<a:custGeom>", "<a:custGeom %s>" % nsdecls("a"), 1))
    spPr = shape._element.spPr
    old = spPr.find(qn("a:prstGeom"))
    old.getparent().replace(old, geom)
    apply_fill(shape, th.rect_fill(el))
    apply_line(shape, th.rect_stroke(el), float(el.get("stroke_width", 0) or 0) * m.pt_per_px, el.get("stroke_dash"))
    if not el.get("shadow"):
        shadow_off(shape)
    return shape


def add_rect(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    if el.get("shape") == "block_arc" and el.get("cut"):
        try:
            return add_cut_block_arc(slide, m, el, th)
        except ValueError as exc:
            print(f"WARNING: {el.get('id')}: {exc}; drawn as a plain block arc")
    x, y, w, h = m.x(el.get("x", 0)), m.y(el.get("y", 0)), m.w(el.get("w", 0)), m.h(el.get("h", 0))
    radius = float(el.get("rx", 0) or 0)
    shape_name = el.get("shape")
    # a legacy step bar has a scalar ``adj``; with a list ``adj`` the same name is the preset
    legacy = shape_name in LEGACY_SHAPES and not isinstance(el.get("adj"), list)
    preset = preset_shapes.mso_shape(shape_name) if not legacy else None
    if legacy:
        shape_type = {"chevron": MSO_SHAPE.CHEVRON, "pentagon": MSO_SHAPE.PENTAGON, "home_plate": MSO_SHAPE.PENTAGON}[shape_name]
    elif preset is not None:
        # Recognised preset (block arc, block arrow, ...): native prstGeom, handles stay editable.
        shape_type = preset
    elif shape_name:
        # A preset without SVG/preview geometry would desync the three outputs: plain rect + warning.
        print(f"WARNING: unsupported preset '{shape_name}' on {el.get('id')} drawn as a rectangle; add it to preset_shapes.py")
        shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    else:
        shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, x, y, w, h)
    if preset is not None:
        set_adjustments(shape, preset_shapes.adjustments(el))
    elif not shape_name and radius > 0:
        # a rounded card: the plan's corner radius, not the template's default 1/6 of the short side
        ss = min(abs(w), abs(h))
        if ss:
            set_adjustments(shape, [("adj", int(round(min(radius * float(m.slide_w) / m.canvas_w / ss, 0.5) * 100000)))])
    if el.get("rot"):
        shape.rotation = float(el["rot"])
    if el.get("adj") is not None:
        try:
            shape.adjustments[0] = float(el["adj"])
        except Exception:
            pass
    apply_fill(shape, th.rect_fill(el))
    dash = el.get("stroke_dash")
    stroke_w = float(el.get("stroke_width", 0) or 0)
    if not stroke_w and el.get("shape") in ("leftBrace", "rightBrace") and th.rect_stroke(el) != "none":
        stroke_w = 1.5                                # a coloured brace is a line figure
    apply_line(shape, th.rect_stroke(el), stroke_w * m.pt_per_px, dash)
    if not el.get("shadow"):
        shadow_off(shape)
    return shape


def add_polygon(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    """Freeform polygon from absolute ``points`` [[x, y], ...] in source px."""
    pts = [(float(p[0]), float(p[1])) for p in el.get("points", [])]
    if len(pts) < 3:
        return None
    scale = float(m.slide_w) / m.canvas_w  # EMU per source px (uniform: aspect locked)
    # Local units are whole numbers and python-pptx rounds every vertex to one. Feeding source
    # px there would snap each vertex to the pixel grid (up to 0.5 px); EMU keep sub-px vertices.
    builder = slide.shapes.build_freeform(pts[0][0] * scale, pts[0][1] * scale, scale=1.0)
    builder.add_line_segments([(px * scale, py * scale) for px, py in pts[1:]], close=True)
    shape = builder.convert_to_shape()
    apply_fill(shape, th.rect_fill(el))
    apply_line(shape, th.rect_stroke(el), float(el.get("stroke_width", 0) or 0) * m.pt_per_px, el.get("stroke_dash"))
    if not el.get("shadow"):
        shadow_off(shape)
    return shape


def add_line(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    # "route": "elbow" is a real bentConnector3 (the 轴形箭头连接符), not two joined straight lines;
    # its adjustment stays at the default 0.5, which is where the SVG and the preview bend it too
    pts = el.get("points") or []
    if len(pts) >= 3:
        # a bent arrow with more bends than bentConnector3 can express: ONE open freeform
        # polyline (continuous, native tailEnd/headEnd arrowheads), never spliced segments
        build = slide.shapes.build_freeform(m.x(pts[0][0]), m.y(pts[0][1]), scale=1.0)
        build.add_line_segments([(m.x(px), m.y(py)) for px, py in pts[1:]], close=False)
        shape = build.convert_to_shape()
        shape.fill.background()                    # an open line figure never fills (PPT would theme-fill it)
        apply_line(shape, th.line_stroke(el, "#000000"), float(el.get("stroke_width", 1) or 1) * m.pt_per_px, el.get("stroke_dash"))
        if el.get("arrow_end") or el.get("arrow_start"):
            add_arrowhead(shape, end=bool(el.get("arrow_end")), start=bool(el.get("arrow_start")))
        if not el.get("shadow"):
            shadow_off(shape)
        return shape
    ctype = 2 if el.get("route") == "elbow" else 1
    shape = slide.shapes.add_connector(
        ctype,
        m.x(el.get("x1", 0)),
        m.y(el.get("y1", 0)),
        m.x(el.get("x2", 0)),
        m.y(el.get("y2", 0)),
    )
    adj = el.get("elbow_adj")                          # bentConnector3's bend position, fraction of the span
    if adj is not None and el.get("route") == "elbow":
        geom = shape._element.spPr.find(qn("a:prstGeom"))
        av = geom.find(qn("a:avLst"))
        if av is None:
            av = geom.makeelement(qn("a:avLst"), {})
            geom.append(av)
        for child in list(av):
            av.remove(child)
        av.append(av.makeelement(qn("a:gd"), {"name": "adj1", "fmla": "val %d" % int(float(adj) * 100000)}))
    sp_pr = shape._element.spPr                    # connectors are lines: fill stays empty, only the line is coloured
    if sp_pr.find(qn("a:noFill")) is None:
        nofill = sp_pr.makeelement(qn("a:noFill"), {})
        ln_el = sp_pr.find(qn("a:ln"))
        ln_el.addprevious(nofill) if ln_el is not None else sp_pr.append(nofill)
    apply_line(shape, th.line_stroke(el, "#000000"), float(el.get("stroke_width", 1) or 1) * m.pt_per_px, el.get("stroke_dash"))
    if el.get("arrow_end") or el.get("arrow_start"):
        add_arrowhead(shape, end=bool(el.get("arrow_end")), start=bool(el.get("arrow_start")))
    if not el.get("shadow"):
        shadow_off(shape)
    return shape


def add_circle(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    cx = float(el.get("cx", el.get("x", 0)))
    cy = float(el.get("cy", el.get("y", 0)))
    r = float(el.get("r", 0))
    rx = float(el.get("rx", r))  # optional ellipse radii
    ry = float(el.get("ry", r))
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, m.x(cx - rx), m.y(cy - ry), m.w(2 * rx), m.h(2 * ry))
    apply_fill(shape, th.rect_fill(el))
    apply_line(shape, th.rect_stroke(el), float(el.get("stroke_width", 0) or 0) * m.pt_per_px, el.get("stroke_dash"))
    if not el.get("shadow"):
        shadow_off(shape)
    return shape


def add_text(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    box = slide.shapes.add_textbox(m.x(el.get("x", 0)), m.y(el.get("y", 0)), m.w(el.get("w", 1)), m.h(el.get("h", 1)))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = bool(el.get("wrap", True))
    # Plans position text boxes directly; default PowerPoint insets shift text.
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    valign = str(el.get("valign", "middle"))   # 源图文字绝大多数为形状内垂直居中
    if valign == "center":
        valign = "middle"                      # 代理常用词汇归一
    tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "center": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}.get(valign, MSO_ANCHOR.MIDDLE)
    align = str(el.get("align", "left"))
    align_map = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}
    line_spacing = el.get("line_spacing")
    latin, ea = th.fonts()
    color = th.text_color(el)
    font = th.text_font(el)
    bold = th.text_bold(el)
    font_size = float(el.get("font_size", 24))

    run_specs = []  # (run, bold) in creation order
    paras = el.get("paras")
    if paras:
        # Rich model: paragraphs -> lines joined by soft breaks (<a:br/>) -> runs.
        # justify stretches soft-break lines to the box width; the paragraph's
        # final line stays ragged, matching CJK research-report typography.
        for pi, para in enumerate(paras):
            p = tf.paragraphs[0] if pi == 0 else tf.add_paragraph()
            for li, line in enumerate(para.get("lines", [])):
                if li > 0:
                    br = p._p.makeelement(qn("a:br"), {})
                    br.append(br.makeelement(qn("a:rPr"), {"lang": "zh-CN", "sz": str(int(round(font_size * 100)))}))
                    end_pr = p._p.find(qn("a:endParaRPr"))
                    if end_pr is not None:
                        end_pr.addprevious(br)
                    else:
                        p._p.append(br)
                for rd in line:
                    r = p.add_run()
                    r.text = str(rd.get("t", ""))
                    run_specs.append((r, bool(rd.get("bold", False)) or bold, bool(rd.get("italic", False))))
            if pi > 0:
                p.space_before = Pt(max(0.0, float(para.get("space_before", 0) or 0)) * m.pt_per_px)
    else:
        lines = str(el.get("text", "")).split("\n")
        p = tf.paragraphs[0]
        p.text = lines[0] if lines else ""
        for extra in lines[1:]:
            p = tf.add_paragraph()
            p.text = extra

    for pi, p in enumerate(tf.paragraphs):
        p.alignment = align_map.get(align, PP_ALIGN.LEFT)
        p.space_after = Pt(0)
        if pi == 0:
            p.space_before = Pt(0)
        if line_spacing:
            p.line_spacing = float(line_spacing)
    for run, run_bold, run_italic in run_specs:
        _style_run(run, m, el, th, run_bold, run_italic)
    if not paras:
        for p in tf.paragraphs:
            for run in p.runs:
                _style_run(run, m, el, th, bold)
    if el.get("rot"):
        box.rotation = float(el["rot"])
    return box


def _style_run(run, m: Mapper, el: Dict[str, Any], th: ThemeAdapter, bold: bool, italic: bool = False):
    latin, ea = th.fonts()
    font = th.text_font(el)
    if el.get("font_family"):
        # Explicit plan font wins over the theme (gap-fill only, per contract).
        set_run_fonts(run, el["font_family"], el["font_family"])
    elif latin:
        set_run_fonts(run, latin, ea or latin)
    else:
        run.font.name = font
    run.font.size = m.pt(float(el.get("font_size", 24)))
    run.font.bold = bold
    run.font.italic = bool(italic) or bool(el.get("italic", False))
    run.font.color.rgb = hex_to_rgb(th.text_color(el))


def add_image(slide, m: Mapper, el: Dict[str, Any], assets_dir: Path, asset_map: Dict[str, Any]):
    asset = asset_map.get(el.get("asset_id"), {})
    file = asset.get("file") or el.get("file")
    if not file:
        return None
    path = assets_dir / file
    if not path.exists():
        # Also allow absolute or plan-relative file paths.
        path = Path(file)
    if not path.exists():
        return None
    return slide.shapes.add_picture(str(path), m.x(el.get("x", 0)), m.y(el.get("y", 0)), m.w(el.get("w", 0)), m.h(el.get("h", 0)))


def add_table(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    rows = int(el.get("rows", 1))
    cols = int(el.get("cols", 1))
    shape = slide.shapes.add_table(rows, cols, m.x(el.get("x", 0)), m.y(el.get("y", 0)), m.w(el.get("w", 1)), m.h(el.get("h", 1)))
    table = shape.table
    cell_text = el.get("cell_text", [])
    latin, ea = th.fonts()
    font = th.text_font(el)
    color = el.get("color") or (th.text_color({}) if th else "#111111")
    for r in range(rows):
        for c in range(cols):
            text = ""
            if r < len(cell_text) and c < len(cell_text[r]):
                text = str(cell_text[r][c])
            cell = table.cell(r, c)
            cell.text = text
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    if latin:
                        set_run_fonts(run, latin, ea or latin)
                    else:
                        run.font.name = font
                    run.font.size = m.pt(float(el.get("font_size", 18)))
                    run.font.color.rgb = hex_to_rgb(color)
    return shape


def _font_px(el: Dict[str, Any], key: str, default: float) -> float:
    return float(el.get(key) or default)


def _style_chart_font(font, m: Mapper, px: float, color: str, th: ThemeAdapter, bold: bool = False,
                      family: str = "") -> None:
    """Full text properties on a chart font object (size, colour, latin + CJK typeface):
    a chart font that leaves the typeface out falls back to the deck theme, not to the chart.
    An explicit plan ``font_family`` wins over the theme, exactly as for a text run."""
    latin, ea = (family, family) if family else th.fonts()
    font.size = m.pt(px)
    font.bold = bold
    font.color.rgb = hex_to_rgb(color, (0x1A, 0x1A, 0x1A))
    if latin:
        font.name = latin
    rPr = font._rPr
    if ea:
        ea_el = rPr.find(qn("a:ea"))
        latin_el = rPr.find(qn("a:latin"))
        if ea_el is None:
            if latin_el is not None:
                latin_el.addnext(rPr.makeelement(qn("a:ea"), {"typeface": ea}))
            else:
                rPr.append(rPr.makeelement(qn("a:ea"), {"typeface": ea}))
        else:
            ea_el.set("typeface", ea)


def _no_frame(parent, tag: str) -> None:
    """No fill and no outline on a chart element (``c:chartSpace`` or ``c:plotArea``)."""
    spPr = parent.find(qn(tag))
    if spPr is None:
        spPr = parent.makeelement(qn(tag), {})
        after = parent.find(qn("c:chart")) if tag == "c:spPr" and parent.tag == qn("c:chartSpace") else None
        if after is not None:
            after.addnext(spPr)
        else:
            parent.append(spPr)
    for child in list(spPr):
        spPr.remove(child)
    spPr.append(spPr.makeelement(qn("a:noFill"), {}))
    ln = spPr.makeelement(qn("a:ln"), {})
    ln.append(ln.makeelement(qn("a:noFill"), {}))
    spPr.append(ln)


def add_chart(slide, m: Mapper, el: Dict[str, Any], th: ThemeAdapter):
    """A real PowerPoint chart (editable data, native axes and legend) from a plan chart element."""
    kind = charts.chart_kind(el)
    stacked = bool(el.get("stacked"))
    ser = charts.series(el)
    cats = charts.categories(el)
    markers = bool(el.get("markers", len(cats) <= 40))
    table = {
        ("column", False): XL_CHART_TYPE.COLUMN_CLUSTERED, ("column", True): XL_CHART_TYPE.COLUMN_STACKED,
        ("bar", False): XL_CHART_TYPE.BAR_CLUSTERED, ("bar", True): XL_CHART_TYPE.BAR_STACKED,
        ("line", False): XL_CHART_TYPE.LINE_MARKERS if markers else XL_CHART_TYPE.LINE,
        ("line", True): XL_CHART_TYPE.LINE_STACKED,          # markers come from the series
        ("pie", False): XL_CHART_TYPE.PIE, ("doughnut", False): XL_CHART_TYPE.DOUGHNUT,
        ("radar", False): XL_CHART_TYPE.RADAR_FILLED if el.get("area") else XL_CHART_TYPE.RADAR_MARKERS,
        # combo starts as a column chart holding every series (so the workbook has all the data) and
        # is split into <c:barChart> + <c:lineChart> in _combo_split; pie3d is a pie renamed to pie3DChart
        ("combo", False): XL_CHART_TYPE.COLUMN_CLUSTERED, ("pie3d", False): XL_CHART_TYPE.PIE,
    }
    if kind == "line" and el.get("area"):
        table[("line", stacked)] = XL_CHART_TYPE.AREA_STACKED if stacked else XL_CHART_TYPE.AREA
    lfmt = str(el.get("data_label_format") or charts.axis_format(el))
    data = CategoryChartData()
    data.categories = cats
    for s in ser:
        data.add_series(s["name"], s["values"], number_format=lfmt)
    frame = slide.shapes.add_chart(table[(kind, stacked)], m.x(el.get("x", 0)), m.y(el.get("y", 0)),
                                  m.w(el.get("w", 1)), m.h(el.get("h", 1)), data)
    if el.get("rot"):                                  # the whole chart frame rotates about its centre
        rot_xfrm = frame._element.find(qn("p:xfrm"))
        if rot_xfrm is not None:
            rot_xfrm.set("rot", str(int(round(float(el["rot"]) * 60000))))
    chart = frame.chart
    cs = chart._chartSpace
    for corner in cs.findall(qn("c:roundedCorners")):
        corner.set("val", "0")
    _no_frame(cs, "c:spPr")
    _no_frame(cs.find(qn("c:chart")).find(qn("c:plotArea")), "c:spPr")
    ink = el.get("label_color") or charts.LABEL_INK
    fs = _font_px(el, "font_size", 12.0)
    ds = _font_px(el, "data_label_size", fs)
    family = str(el.get("font_family") or "")
    _style_chart_font(chart.font, m, fs, ink, th, family=family)
    title_text = str(el.get("title") or "").strip()
    if title_text:                                     # the title lives INSIDE the chart, never outside it
        chart.has_title = True
        tf = chart.chart_title.text_frame
        tf.text = title_text
        _style_chart_font(tf.paragraphs[0].font, m, _font_px(el, "title_size", fs + 2.0),
                          str(el.get("title_color") or ink), th, bold=True, family=family)
    else:
        chart.has_title = False

    inner = el.get("plot_inner")                       # pin the inner plot area (px inside the frame)
    if inner:
        plot_area = cs.find(qn("c:chart")).find(qn("c:plotArea"))
        layout = plot_area.find(qn("c:layout"))
        if layout is None:
            layout = parse_xml('<c:layout %s/>' % nsdecls("c"))
            plot_area.insert(0, layout)                # CT_PlotArea: layout is its first child, never the chart's
        for child in list(layout):
            layout.remove(child)                       # an existing empty/other layout is replaced
        man = parse_xml('<c:manualLayout %s/>' % nsdecls("c"))
        layout.append(man)
        fw, fh = float(el.get("w", 1.0)), float(el.get("h", 1.0))
        for tag, val in (("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge"),
                         ("x", "%.6f" % (float(inner[0]) / fw)), ("y", "%.6f" % (float(inner[1]) / fh)),
                         ("w", "%.6f" % (float(inner[2]) / fw)), ("h", "%.6f" % (float(inner[3]) / fh))):
            man.append(parse_xml('<c:%s %s val="%s"/>' % (tag, nsdecls("c"), val)))

    def rgb_of(hex_value, fallback=(0x1A, 0x1A, 0x1A)):
        return hex_to_rgb(str(hex_value), fallback)

    plot = chart.plots[0]
    labels = el.get("data_labels", False)
    label_text = {"value": (True, False, False), "percent": (False, True, False), "category": (False, False, True),
                  "category_percent": (False, True, True), "": (True, False, False)}
    if kind not in ("pie", "doughnut", "pie3d"):
        vmin, vmax, unit = charts.value_range(el, kind)
        va, ca = chart.value_axis, chart.category_axis
        va_hidden = bool(el.get("value_axis_hidden"))
        axis_col = rgb_of(str(el.get("axis_color") or charts.AXIS_GRAY))
        # ticks sit on the white plot, not on the series: label_color (the segment labels) must not reach them
        ax_ink = (el.get("value_axis") or {}).get("label_color") or charts.LABEL_INK
        va.minimum_scale = vmin
        va.maximum_scale = vmax
        va.major_unit = unit
        va.has_major_gridlines = el.get("gridlines", True) is not False
        if va.has_major_gridlines:
            va.major_gridlines.format.line.color.rgb = rgb_of(charts.GRID_GRAY)
            va.major_gridlines.format.line.width = m.pt(0.75)
        va.format.line.fill.background()
        if va_hidden:
            va.tick_label_position = XL_TICK_LABEL_POSITION.NONE
            va.major_tick_mark = XL_TICK_MARK.NONE
        else:
            va.tick_labels.number_format = charts.axis_format(el)
            va.tick_labels.number_format_is_linked = False
            _style_chart_font(va.tick_labels.font, m, fs, ax_ink, th, family=family)
        ca.format.line.color.rgb = axis_col
        ca.format.line.width = m.pt(0.75)
        ca.has_major_gridlines = False
        if el.get("category_axis_hidden"):
            ca.tick_label_position = XL_TICK_LABEL_POSITION.NONE
            ca.major_tick_mark = XL_TICK_MARK.NONE
        elif el.get("category_ticks") is False:
            ca.major_tick_mark = XL_TICK_MARK.NONE
            _style_chart_font(ca.tick_labels.font, m, fs, ax_ink, th, family=family)
        else:
            _style_chart_font(ca.tick_labels.font, m, fs, ax_ink, th, family=family)
    if el.get("cat_labels_at_zero") and kind not in ("pie", "doughnut", "pie3d", "radar"):
        ca.tick_label_position = XL_TICK_LABEL_POSITION.NEXT_TO_AXIS   # labels at the 0 crossing, like the picture
    cat_ax = el.get("category_axis") or {}
    if isinstance(cat_ax, dict) and cat_ax.get("unit"):   # the picture's tick density, e.g. every 6th year
        for tag in ("c:tickLblSkip", "c:tickMarkSkip"):
            for old in ca._element.findall(qn(tag)):
                ca._element.remove(old)
            skip = ca._element.makeelement(qn(tag), {"val": str(int(cat_ax["unit"]))})
            noml = ca._element.find(qn("c:noMultiLvlLbl"))
            if noml is not None:
                noml.addprevious(skip)
            else:
                ca._element.append(skip)

    if kind in ("column", "bar", "combo"):
        plot.gap_width = int(el.get("gap_width", 150))
        plot.overlap = 100 if stacked else int(el.get("overlap", 0))
        plot.vary_by_categories = False
    if kind in ("pie", "doughnut", "pie3d"):
        plot.vary_by_categories = True
        points = plot.series[0].points if len(plot.series) else []
        for i, pt in enumerate(points):
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = rgb_of(charts.slice_colours(el, max(len(cats), len(ser[0]["values"]) if ser else 0))[i])
    for s, ps in zip(ser, plot.series):
        col = rgb_of(s["color"])
        if kind == "combo" and s["kind"] == "line":
            # the line half of a combo: _combo_split moves this series into a <c:lineChart> and
            # rewrites its spPr; nothing to fill as a bar here
            ps.format.fill.background()
        elif kind == "line" and not el.get("area"):
            if el.get("line_off"):                 # markers-only approximation of a scatter series
                ps.format.line.fill.background()
            else:
                ps.format.line.color.rgb = col
                ps.format.line.width = m.pt(float(el.get("line_width", 2.0)))
            val = "1" if el.get("smooth") else "0"  # the line-chart template ships its own c:smooth; keep exactly ours
            for old_sm in ps._element.findall(qn("c:smooth")):
                ps._element.remove(old_sm)
            ps._element.append(ps._element.makeelement(qn("c:smooth"), {"val": val}))
            for lg in ps._element.getparent().findall(qn("c:smooth")):
                lg.set("val", val)                 # the lineChart-level default must not disagree
            dsh = s.get("stroke_dash")
            if dsh and dsh != "solid" and dsh in DASH_MAP:
                ps.format.line.dash_style = DASH_MAP[dsh]
            tri = str(el.get("marker_shape") or "").lower().startswith("tri")
            ps.marker.style = (XL_MARKER_STYLE.TRIANGLE if tri else XL_MARKER_STYLE.CIRCLE) if markers else XL_MARKER_STYLE.NONE
            if markers:
                ps.marker.size = max(2, min(72, int(round(float(el.get("marker_size", 5)) * m.pt_per_px))))
                ps.marker.format.fill.solid()
                ps.marker.format.fill.fore_color.rgb = col
                ps.marker.format.line.color.rgb = rgb_of("#FFFFFF")
        elif kind == "radar":
            fill_on = bool(s.get("area")) if s.get("area") is not None else bool(el.get("area"))
            ps.format.line.color.rgb = col
            ps.format.line.width = m.pt(1.5)
            if not fill_on:
                ps.format.fill.background()    # filled-radar series need an explicit noFill or PPT themes them
            if fill_on:
                # filled radar: translucent fill like the preview (charts.py draws area_opacity, default 0.45)
                ps.format.fill.solid()
                ps.format.fill.fore_color.rgb = col
                srgb = ps.format.fill.fore_color._xFill.find(".//" + qn("a:srgbClr"))
                if srgb is not None:
                    alpha = srgb.makeelement(qn("a:alpha"),
                                             {"val": str(int(round(float(el.get("area_opacity") or 0.45) * 100000)))})
                    srgb.append(alpha)
            markers = bool(el.get("markers", True))
            ps.marker.style = XL_MARKER_STYLE.CIRCLE if markers else XL_MARKER_STYLE.NONE
            if markers:
                ps.marker.size = max(2, min(72, int(round(float(el.get("marker_size", 5)) * m.pt_per_px))))
                ps.marker.format.fill.solid()
                ps.marker.format.fill.fore_color.rgb = col
                ps.marker.format.line.color.rgb = rgb_of("#FFFFFF")
        else:
            ps.format.fill.solid()
            ps.format.fill.fore_color.rgb = col
            stk = s.get("stroke")
            if stk:
                ps.format.line.color.rgb = rgb_of(stk)
                ps.format.line.width = m.pt(float(s.get("stroke_width") or 1.0))
            else:
                ps.format.line.fill.background()
    if labels and kind != "combo":                     # a combo formats its labels per series, below
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.number_format = lfmt
        dl.number_format_is_linked = False
        _style_chart_font(dl.font, m, ds, ink, th, family=family)
        mode = "value" if labels is True else str(labels)
        parts = label_text.get(mode, (True, False, False))
        if kind in ("pie", "doughnut", "pie3d"):
            dl.show_category_name, dl.show_percentage, dl.show_value = parts[2], parts[1], parts[0]
            dl.show_leader_lines = True
            dl.position = XL_LABEL_POSITION.BEST_FIT
        else:
            dl.show_value, dl.show_percentage, dl.show_category_name = parts[0], parts[1], parts[2]
            dl.show_leader_lines = True
            dl.position = (XL_LABEL_POSITION.CENTER if stacked else XL_LABEL_POSITION.OUTSIDE_END) if kind in ("column", "bar") \
                else XL_LABEL_POSITION.ABOVE
    if el.get("trendline") and kind in ("column", "bar", "line"):       # python-pptx lacks a trendline API
        tl_hex = str(el.get("trendline_color") or charts.LABEL_INK).lstrip("#").upper()
        tl_emu = int(m.pt(float(el.get("trendline_width") or 1.5)))
        for s in chart.series:
            node = parse_xml(
                '<c:trendline %s><c:spPr><a:ln w="%d" cap="rnd"><a:solidFill><a:srgbClr val="%s"/>'
                '</a:solidFill></a:ln></c:spPr><c:trendlineType val="linear"/></c:trendline>'
                % (nsdecls("c", "a"), tl_emu, tl_hex))
            cat = s._element.find(qn("c:cat"))
            if cat is not None:
                cat.addprevious(node)                      # schema order: trendline sits before c:cat
    rot = el.get("label_rot")                          # axis tick label rotation, degrees (e.g. -90 = vertical)
    if rot:
        for ax in (chart.category_axis if kind not in ("pie", "doughnut", "pie3d", "radar") else None, va):
            if ax is None:
                continue
            txPr = ax._element.find(qn("c:txPr"))
            if txPr is not None:
                bodyPr = txPr.find(qn("a:bodyPr"))
                if bodyPr is not None:
                    bodyPr.set("rot", str(int(round(float(rot) * 60000))))
    legend = el.get("legend") or ("bottom" if kind in ("column", "bar", "line", "combo") and len(ser) > 1 else
                                  "right" if kind in ("pie", "doughnut", "pie3d") else "none")
    if legend != "none":
        chart.has_legend = True
        chart.legend.position = {"bottom": XL_LEGEND_POSITION.BOTTOM, "right": XL_LEGEND_POSITION.RIGHT,
                                 "left": XL_LEGEND_POSITION.LEFT, "top": XL_LEGEND_POSITION.TOP,
                                 "top_right": XL_LEGEND_POSITION.TOP}.get(legend, XL_LEGEND_POSITION.RIGHT)
        if legend in ("right", "top_right"):           # pin the XML value (RIGHT is the OOXML default, python-pptx omits it)
            for lp in cs.iter(qn("c:legendPos")):
                lp.set("val", "tr" if legend == "top_right" else "r")
        chart.legend.include_in_layout = False
        # the legend sits on the slide background, not on a series fill: never inherit a
        # light label_color that would vanish on the white page
        _style_chart_font(chart.legend.font, m, fs, str(el.get("legend_color") or charts.LABEL_INK), th, family=family)
        if el.get("legend_frame"):                     # a thin border box around the legend, as in the picture
            leg = cs.find(qn("c:chart")).find(qn("c:legend"))   # c:legend lives under c:chart, not chartSpace
            if leg is not None:
                for old in leg.findall(qn("c:spPr")):
                    leg.remove(old)
                spPr = parse_xml('<c:spPr %s><a:ln w="12700"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:ln></c:spPr>'
                                 % (nsdecls("c", "a"), str(el["legend_frame"]).lstrip("#").upper()))
                txPr = leg.find(qn("c:txPr"))
                if txPr is not None:
                    txPr.addprevious(spPr)
                else:
                    leg.append(spPr)
    else:
        chart.has_legend = False
    if kind == "doughnut" and el.get("hole"):          # python-pptx has no hole-size API
        hole_el = cs.find(qn("c:chart")).find(qn("c:plotArea")).find(".//" + qn("c:doughnutChart"))
        if hole_el is not None:
            hs = hole_el.find(qn("c:holeSize"))
            if hs is None:
                hs = hole_el.makeelement(qn("c:holeSize"), {})
                hole_el.append(hs)
            hs.set("val", str(int(round(float(el["hole"]) * 100))))
    if kind == "combo":
        _combo_split(cs, el, m, ser, labels, lfmt, ink, ds, th)
    elif kind == "pie3d":
        _pie3d_part(cs, el)
    frame.name = str(el.get("id") or "chart")
    return frame


def _label_colour(series_el: Dict[str, Any], fallback: str) -> str:
    return str(series_el.get("label_color") or fallback)


def _combo_split(cs, el: Dict[str, Any], m: Mapper, ser, labels, lfmt, ink, fs, th):
    """Turn the column chart python-pptx built into a true combo: ``<c:barChart>`` + ``<c:lineChart>``.

    Every series was created as a column so the embedded workbook holds the data of both plots
    ("Edit Data" in PowerPoint shows the real numbers). The line series are then moved into a
    lineChart of their own, a right-hand value axis is added when a series reads ``secondary``,
    and each series carries its own number format / colour for its data labels.
    """
    chart_el = cs.find(qn("c:chart"))
    plot_area = chart_el.find(qn("c:plotArea"))
    bar = plot_area.find(qn("c:barChart"))
    if bar is None:
        return
    bar_sers = bar.findall(qn("c:ser"))
    line_idx = [i for i, s in enumerate(ser) if s["kind"] == "line"]
    if not line_idx:
        return
    # per-series label formats rule here: a plot-level <c:dLbls> would override them
    family = str(el.get("font_family") or "")
    for old in bar.findall(qn("c:dLbls")):
        bar.remove(old)
    for i, sp in enumerate(bar_sers):
        if labels and i not in line_idx:
            sp.append(_dlabels_xml(ser[i], lfmt, ink, fs, th, m, "outEnd", family))
    bar_ax = [a.get("val") for a in bar.findall(qn("c:axId"))]
    sec_used = any(ser[i]["axis"] == "secondary" for i in line_idx)
    sec_cat_id, sec_val_id = "900001", "900002"
    groups: Dict[str, list] = {}
    for i in line_idx:
        groups.setdefault("secondary" if ser[i]["axis"] == "secondary" else "primary", []).append(i)
    plots = []
    for axis_group, idxs in groups.items():
        lc = parse_xml('<c:lineChart %s><c:grouping val="standard"/><c:varyColors val="0"/></c:lineChart>'
                       % nsdecls("c", "a"))
        for i in idxs:
            lc.append(_line_ser(bar_sers[i], i, ser[i], labels, lfmt, ink, fs, th, m, family))
        lc.append(parse_xml('<c:marker %s val="1"/>' % nsdecls("c")))
        lc.append(parse_xml('<c:smooth %s val="0"/>' % nsdecls("c")))
        ax_ids = (sec_cat_id, sec_val_id) if axis_group == "secondary" else tuple(bar_ax)
        for ax in ax_ids:
            lc.append(parse_xml('<c:axId %s val="%s"/>' % (nsdecls("c"), ax)))
        plots.append(lc)
    anchor = bar
    for lc in plots:                                   # plot order: the columns stay first
        anchor.addnext(lc)
        anchor = lc
    for i in line_idx:                                 # the series live in the lineChart now
        bar.remove(bar_sers[i])
    if sec_used:
        smin, smax, sunit = charts.secondary_range(el)
        sax = el.get("secondary_axis") or {}
        sfmt = str(sax.get("format") or "General")
        scol = str(sax.get("label_color") or charts.LABEL_INK)
        cat_ax = parse_xml(
            '<c:catAx %s><c:axId val="%s"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
            '<c:delete val="1"/><c:axPos val="b"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/>'
            '<c:tickLblPos val="nextTo"/><c:spPr><a:ln><a:noFill/></a:ln></c:spPr>'
            '<c:crossAx val="%s"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblAlgn val="ctr"/>'
            '<c:lblOffset val="100"/><c:noMultiLvlLbl val="0"/></c:catAx>'
            % (nsdecls("c", "a"), sec_cat_id, sec_val_id))
        val_ax = parse_xml(
            '<c:valAx %s><c:axId val="%s"/><c:scaling><c:orientation val="minMax"/>'
            '<c:max val="%s"/><c:min val="%s"/></c:scaling><c:delete val="0"/><c:axPos val="r"/>'
            '<c:numFmt formatCode="%s" sourceLinked="0"/><c:majorTickMark val="none"/>'
            '<c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/>'
            '<c:spPr><a:ln><a:noFill/></a:ln></c:spPr>%s'
            '<c:crossAx val="%s"/><c:crosses val="max"/><c:crossBetween val="between"/>'
            '<c:majorUnit val="%s"/></c:valAx>'
            % (nsdecls("c", "a"), sec_val_id, smax, smin, sfmt,
               _txpr_xml(th, fs, scol, m, family), sec_cat_id, sunit))
        tail = plot_area.find(qn("c:spPr"))
        for ax in (cat_ax, val_ax):
            if tail is not None:
                tail.addprevious(ax)                   # schema order: axes come before the plot-area spPr
            else:
                plot_area.append(ax)


def _txpr_xml(th: ThemeAdapter, size_px: float, colour: str, m: Mapper, family: str = "") -> str:
    """A <c:txPr> naming the deck typeface (chart text must never fall back to the Office theme)."""
    latin, ea = (family, family) if family else th.fonts()
    faces = ('<a:latin typeface="%s"/><a:ea typeface="%s"/>' % (latin, ea or latin)) if latin else ""
    return ('<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="%d"><a:solidFill>'
            '<a:srgbClr val="%s"/></a:solidFill>%s</a:defRPr>'
            '</a:pPr><a:endParaRPr lang="zh-CN"/></a:p></c:txPr>'
            % (max(100, int(round(float(size_px) * m.pt_per_px * 100))), str(colour).lstrip("#").upper(), faces))


def _dlabels_xml(s, lfmt: str, ink: str, fs: float, th: ThemeAdapter, m: Mapper, pos: str, family: str = ""):
    """A per-series <c:dLbls>: the series' own number format and colour, one switch per label mode."""
    size_px = float(s.get("label_size") or fs)
    fmt = str(s.get("label_format") or lfmt)
    return parse_xml(
        '<c:dLbls %s><c:numFmt formatCode="%s" sourceLinked="0"/>'
        '<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>%s'
        '<c:dLblPos val="%s"/><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/>'
        '<c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>'
        % (nsdecls("c", "a"), fmt, _txpr_xml(th, size_px, _label_colour(s, ink), m, family), pos))


def _line_ser(src, idx: int, s, labels, lfmt: str, ink: str, fs: float, th: ThemeAdapter, m: Mapper,
              family: str = ""):
    """A <c:lineChart> series built from the column series python-pptx created (keeps the data refs)."""
    width = int(m.pt(float(s.get("line_width") or 2.0)))
    ser_el = parse_xml('<c:ser %s><c:idx val="%d"/><c:order val="%d"/></c:ser>'
                       % (nsdecls("c", "a"), idx, idx))
    node = src.find(qn("c:tx"))                      # the series name
    if node is not None:
        ser_el.append(node)
    ser_el.append(parse_xml(
        '<c:spPr %s><a:ln w="%d" cap="rnd"><a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:round/></a:ln></c:spPr>'
        % (nsdecls("c", "a"), width, str(s["color"]).lstrip("#").upper())))
    ser_el.append(parse_xml('<c:marker %s><c:symbol val="none"/></c:marker>' % nsdecls("c")))
    if labels:
        pos = {"r": "r", "right": "r", "b": "b", "below": "b", "l": "l", "left": "l", "ctr": "ctr", "center": "ctr"}.get(
            str(s.get("label_pos") or "").lower(), "t")
        ser_el.append(_dlabels_xml(s, lfmt, ink, fs, th, m, pos, family))
    for tag in ("c:cat", "c:val"):                   # categories and values (cached, as planned)
        node = src.find(qn(tag))
        if node is not None:
            ser_el.append(node)
    ser_el.append(parse_xml('<c:smooth %s val="0"/>' % nsdecls("c")))
    return ser_el


def _pie3d_part(cs, el: Dict[str, Any]):
    """Rename the pie part into a real 3-D pie: <c:pie3DChart> plus the plan's <c:view3D>."""
    chart_el = cs.find(qn("c:chart"))
    plot_area = chart_el.find(qn("c:plotArea"))
    pie = plot_area.find(qn("c:pieChart"))
    if pie is None:
        return
    pie.tag = qn("c:pie3DChart")
    for tag in ("c:firstSliceAng", "c:holeSize"):     # pie3DChart has neither
        for old in pie.findall(qn(tag)):
            pie.remove(old)
    view = el.get("view3d") if isinstance(el.get("view3d"), dict) else {}
    rot_x = float(view.get("rotX", 30))
    rot_y = float(view.get("rotY", 0))
    persp = float(view.get("perspective", 30))
    node = parse_xml('<c:view3D %s><c:rotX val="%d"/><c:rotY val="%d"/><c:rAngAx val="%d"/>'
                     '<c:perspective val="%d"/></c:view3D>'
                     % (nsdecls("c"), int(round(rot_x)), int(round(rot_y)),
                        0 if view.get("rAngAx") in (None, 0, False) else 1, int(round(persp))))
    plot_area.addprevious(node)                        # schema order: view3D precedes the plotArea



def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("work/assets"))
    parser.add_argument("--out", type=Path, default=Path("work/reconstructed.pptx"))
    parser.add_argument("--slide-width", type=float, default=13.333333)
    parser.add_argument("--theme", type=str, default=None, help="built-in theme name, e.g. default")
    parser.add_argument("--theme-file", type=Path, default=None, help="JSON overrides for the theme")
    args = parser.parse_args()

    theme = theme_loader.load_theme(args.theme, args.theme_file)
    th = ThemeAdapter(theme)

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    canvas = plan["canvas"]
    m = Mapper(float(canvas["width"]), float(canvas["height"]), args.slide_width)

    prs = Presentation()
    prs.slide_width = m.slide_w
    prs.slide_height = m.slide_h
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # Background as native filled rectangle.
    bg_color = canvas.get("background", "#FFFFFF")
    # The slide background (p:bg) AND a full-page rectangle at z-order 0 both carry the
    # canvas colour, so the page is painted edge to edge in every viewer while the rect
    # itself always sits UNDER the content (it is added before any element).  The slide
    # size stays exactly at the source canvas aspect: never raise it to 16:9 -- that
    # stretches the page away from the mapped geometry and leaves a dead band below the
    # content (a white board) on wide sources.
    try:
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = hex_to_rgb(bg_color, (255, 255, 255))
    except Exception:
        pass
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    apply_fill(bg, bg_color)
    apply_line(bg, "none", None)
    shadow_off(bg)

    asset_map = {a.get("id"): a for a in plan.get("assets", [])}
    elements = sorted(plan.get("elements", []), key=lambda e: e.get("z", 0))

    for el in elements:
        t = el.get("type")
        sh = None
        if t == "rect":
            sh = add_rect(slide, m, el, th)
        elif t == "polygon":
            sh = add_polygon(slide, m, el, th)
        elif t == "line":
            sh = add_line(slide, m, el, th)
        elif t == "circle":
            sh = add_circle(slide, m, el, th)
        elif t == "text":
            sh = add_text(slide, m, el, th)
        elif t == "image":
            sh = add_image(slide, m, el, args.assets, asset_map)
        elif t == "table":
            sh = add_table(slide, m, el, th)
        elif t in ("funnel", "pyramid"):
            eid = str(el.get("id"))
            sh = None                             # one plan element, many shapes: none carries the element id
            for i, tier in enumerate(diagrams.tiers(el)):
                tier_el = {**el, "id": f"{eid}_t{i}", "points": [list(p) for p in tier["points"]],
                           "fill": tier["color"], "stroke": el.get("stroke")}
                poly = add_polygon(slide, m, tier_el, th)
                if poly is not None:
                    poly.name = f"{eid}_t{i}"
                if tier["label"]:
                    bx, by, bw, bh = tier["box"]
                    bw = max(bw, 8 + 0.72 * len(str(tier["label"])) * float(tier.get("fs", el.get("font_size", 12))))
                    lbl_ink = el.get("label_color") or (diagrams.ink_on(tier["color"]) if tier["anchor"] == "middle"
                                                        else charts.LABEL_INK)
                    box = add_text(slide, m, {**el, "id": f"{eid}_label{i}",
                                              "x": tier["tx"] - bw / 2, "y": tier["ty"] - bh / 2, "w": bw, "h": bh,
                                              "text": tier["label"], "font_size": tier.get("fs", el.get("font_size", 12)),
                                              "color": lbl_ink, "align": "center",
                                              "valign": "middle"}, th)
                    box.name = f"{eid}_label{i}"
        elif t == "chart":
            sh = add_chart(slide, m, el, th)
        elif t in ("timeline", "flywheel", "org"):
            # one plan element, many native shapes: each part is named f"{id}_p{n}"
            eid = str(el.get("id"))
            sh = None
            idx = 0
            for kind_, item in diagrams.flat(el):
                if kind_ == "poly":
                    rings, fill, opacity, stroke, sw = item
                    for r_i, ring in enumerate(rings):
                        name = f"{eid}_p{idx}_{r_i}"
                        poly = add_polygon(slide, m, {**el, "id": name, "points": [list(p) for p in ring],
                                                      "fill": fill, "stroke": stroke, "stroke_width": sw}, th)
                        if poly is not None:
                            poly.name = name
                elif kind_ == "rect":
                    rx, ry, rw, rh, fill, stroke, sw = item
                    name = f"{eid}_p{idx}"
                    r_ = add_rect(slide, m, {**el, "id": name, "x": rx, "y": ry, "w": rw, "h": rh,
                                             "fill": fill, "stroke": stroke, "stroke_width": sw}, th)
                    if r_ is not None:
                        r_.name = name
                elif kind_ == "line":
                    lx1, ly1, lx2, ly2, color, lw, dash = item
                    name = f"{eid}_p{idx}"
                    l_ = add_line(slide, m, {**el, "id": name, "x1": lx1, "y1": ly1, "x2": lx2, "y2": ly2,
                                             "stroke": color, "stroke_width": lw, "stroke_dash": dash}, th)
                    if l_ is not None:
                        l_.name = name
                elif kind_ == "circle":
                    ccx, ccy, cr, fill, stroke, sw = item
                    name = f"{eid}_p{idx}"
                    c_ = add_circle(slide, m, {**el, "id": name, "cx": ccx, "cy": ccy, "r": cr,
                                               "fill": fill, "stroke": stroke, "stroke_width": sw}, th)
                    if c_ is not None:
                        c_.name = name
                elif kind_ == "text":
                    tx, ty, text, color, size, anchor, valign, bold = item
                    name = f"{eid}_p{idx}"
                    tw = 8.0 + 0.72 * len(str(text)) * float(size)
                    thh = float(size) * 1.5
                    t_ = add_text(slide, m, {**el, "id": name, "x": tx - tw / 2.0, "y": ty - thh / 2.0,
                                             "w": tw, "h": thh, "text": str(text), "font_size": size,
                                             "color": color, "align": {"start": "left", "middle": "center",
                                                                       "end": "right"}.get(anchor, "center"),
                                             "valign": str(valign), "bold": bool(bold)}, th)
                    if t_ is not None:
                        t_.name = name
                idx += 1
        else:
            # Unsupported elements should be present as cropped assets/fallbacks.
            continue
        if sh is not None and el.get("id"):
            sh.name = str(el["id"])      # readable names in the selection pane

    args.out.parent.mkdir(parents=True, exist_ok=True)

    prs.save(args.out)
    print(str(args.out))


if __name__ == "__main__":
    main()
