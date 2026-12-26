#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Office-free read-back check of a generated PPTX against its layout plan.

The online environment has no PowerPoint, LibreOffice or WPS, so the PPTX cannot be
rasterised there. This script does the next best thing without any office suite: it
opens the package with python-pptx / lxml, changes nothing, and verifies that the file
carries exactly what the plan says and none of the corruption a post-processing step
can introduce.

    python scripts/qa_pptx_readback.py work/layout_plan.json work/reconstructed.pptx

Checks
  1. zip integrity and well-formed XML of every part
  2. one shape per element, in the generator's z order
  3. text: content, font size, colour
  4. fills and strokes: plan colour or no stroke; no empty fill element
     (an empty <a:solidFill/> makes PowerPoint draw a thin black outline on the shape)
  5. presets: prstGeom name, adjustment guides and box match the plan
  6. freeforms: every vertex of the plan is in the path
  7. no theme effect on a shape unless the element asks for ``"shadow": true``
  8. charts: a real chart part with the planned type, categories, values, colours, axes and box
  9. lines: box and arrowheads; images and tables: box
Exit status is 1 when something does not match; every finding is printed.
It only reads: it never touches ``line.color`` / ``fill.fore_color`` getters, which
create elements as a side effect.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn

import charts
import diagrams
import preset_shapes

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main"}
FILL_TAGS = ("solidFill", "gradFill", "pattFill", "blipFill")
TOL_PX = 0.6          # the generator rounds positions and sizes to whole EMU


def hex6(v) -> str | None:
    s = str(v).strip().lstrip("#").upper() if v is not None else ""
    return s if len(s) == 6 and all(c in "0123456789ABCDEF" for c in s) else None


def srgb(el):
    """'RRGGBB' of the first srgbClr under ``el`` (None if there is none)."""
    if el is None:
        return None
    c = el.find(".//a:srgbClr", NS)
    return c.get("val").upper() if c is not None else None


def effect_idx(sp) -> str | None:
    ref = sp.find(".//p:style/a:effectRef", NS)
    return ref.get("idx") if ref is not None else None


def _frame_text(tf) -> str:
    """A text frame's content with soft breaks (<a:br/>, '\\v') read as line breaks, like the plan's '\\n'."""
    return "\n".join(p.text.replace("\v", "\n") for p in tf.paragraphs)


C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CNS = dict(NS, c=C_NS, r=R_NS)
CHART_TAGS = {"column": "barChart", "bar": "barChart", "line": "lineChart", "area": "areaChart", "pie": "pieChart",
              "doughnut": "doughnutChart", "radar": "radarChart", "combo": "barChart", "pie3d": "pie3DChart"}


def check_chart(el, sh, emu_per_px):
    """A plan chart must be a real chart part with the planned type, data, colours, axes and box."""
    out = []
    eid = el.get("id", "?")
    frame = sh._element
    if frame.tag != qn("p:graphicFrame"):
        return [f"chart is a {etree.QName(frame).localname}, not a graphic frame"]
    xfrm = frame.find(qn("p:xfrm"))
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    got = (int(off.get("x")) / emu_per_px, int(off.get("y")) / emu_per_px,
           int(ext.get("cx")) / emu_per_px, int(ext.get("cy")) / emu_per_px)
    for g, k, label in zip(got, ("x", "y", "w", "h"), ("x", "y", "w", "h")):
        if abs(g - float(el.get(k, 0))) > TOL_PX:
            out.append(f"chart {label}={g:.1f} != plan {el.get(k)}")
    rot_xfrm = frame.find(qn("p:xfrm"))
    got_rot = (int(rot_xfrm.get("rot") or 0) / 60000.0) if rot_xfrm is not None else 0.0
    if abs(got_rot - float(el.get("rot") or 0)) > 0.5:
        out.append(f"chart rotation {got_rot:.1f} != plan {el.get('rot') or 0}")
    ref = frame.find(".//c:chart", CNS)
    if ref is None:
        return out + ["chart without a chart part"]
    part = sh.part.rels[ref.get(qn("r:id"))].target_part
    root = etree.fromstring(part.blob)
    want_title = str(el.get("title") or "").strip()    # the title must live in the chart part, verbatim
    title_el = root.find(".//c:title", CNS)
    got_title = "".join(t.text or "" for t in title_el.findall(".//a:t", NS)) if title_el is not None else ""
    if got_title != want_title:
        out.append(f"chart title {got_title!r} != plan {want_title!r}")
    kind = charts.chart_kind(el)
    area = bool(el.get("area")) and kind == "line"
    tag = CHART_TAGS["area" if area else kind]
    plot = root.find(f".//c:{tag}", CNS)
    if plot is None:
        found = [etree.QName(c).localname for c in root.iter() if etree.QName(c).localname.endswith("Chart")]
        return out + [f"no <{tag}> in the chart part (found {found[:3]})"]
    if kind == "combo" and root.find(".//c:lineChart", CNS) is None:
        out.append("combo chart has no <c:lineChart> (the line series stayed columns)")
    if kind == "pie3d" and root.find(".//c:view3D", CNS) is None:
        out.append("pie3d chart has no <c:view3D> (drawn as a flat pie)")
    if tag == "barChart":
        want_dir = "bar" if kind == "bar" else "col"
        if plot.find("c:barDir", CNS).get("val") != want_dir:
            out.append(f"barDir {plot.find('c:barDir', CNS).get('val')} != {want_dir}")
    nser = len(el.get("series") or [])
    want_leg = str(el.get("legend") or ("bottom" if kind in ("column", "bar", "line", "combo") and nser > 1 else
                                         "right" if kind in ("pie", "doughnut", "pie3d") else "none"))
    leg_pos = root.find(".//c:legend/c:legendPos", CNS)
    got_leg = (leg_pos.get("val") or "r") if leg_pos is not None else "none"   # missing val = OOXML default = right
    if {"bottom": "b", "right": "r", "left": "l", "top": "t", "top_right": "tr", "none": "none"}.get(want_leg) != got_leg:
        out.append(f"legend position {got_leg!r} != plan {want_leg!r}")
    want_tl = bool(el.get("trendline")) and kind in ("column", "bar", "line")
    tl_flags = [s.find("c:trendline", CNS) is not None for s in plot.findall("c:ser", CNS)]
    if want_tl and not all(tl_flags):
        out.append("trendline missing on some series")
    if not want_tl and any(tl_flags):
        out.append("unexpected trendline in the chart part")
    stacked = bool(el.get("stacked"))
    grouping = plot.find("c:grouping", CNS)
    if grouping is not None:
        want = "stacked" if stacked else ("clustered" if tag == "barChart" else "standard")
        if grouping.get("val") != want:
            out.append(f"grouping {grouping.get('val')} != {want}")
    ser_parts = plot.findall("c:ser", CNS)
    if kind == "combo":                    # columns and the line live in two plots, order is c:order
        ser_parts += root.findall(".//c:lineChart/c:ser", CNS)
        ser_parts.sort(key=lambda s: int(s.find("c:order", CNS).get("val")))
    want_series = charts.series(el)
    if len(ser_parts) != len(want_series):
        out.append(f"{len(ser_parts)} series in the deck, {len(want_series)} in the plan")
    for sp, s in zip(ser_parts, want_series):
        cats = [v.text or "" for v in sp.findall("c:cat//c:pt/c:v", CNS)]
        if cats and cats != charts.categories(el):
            out.append(f"series {s['name']!r}: categories differ from the plan")
        vals = {int(p.get("idx")): float(p.find("c:v", CNS).text) for p in sp.findall("c:val//c:pt", CNS)}
        for i, v in enumerate(s["values"]):
            if v is None:
                if i in vals:
                    out.append(f"series {s['name']!r}: value {i} is in the deck but empty in the plan")
            elif i not in vals or abs(vals[i] - v) > 1e-6 * max(1.0, abs(v)):
                out.append(f"series {s['name']!r}: value {i} {vals.get(i)} != plan {v}")
        if kind not in ("pie", "doughnut") and area is False:
            col = srgb(sp.find("c:spPr", CNS))
            if col is not None and col != hex6(s["color"]):
                out.append(f"series {s['name']!r}: colour #{col} != plan #{hex6(s['color'])}")
    if kind in ("pie", "doughnut", "pie3d"):
        cols = [srgb(dp.find("c:spPr", CNS)) for dp in ser_parts[0].findall("c:dPt", CNS)] if ser_parts else []
        want_cols = [hex6(c) for c in charts.slice_colours(el, len(charts.categories(el)))]
        if cols != want_cols:
            out.append(f"slice colours {cols} != plan {want_cols}")
        label_nodes = plot.findall("c:dLbls/*", CNS) + [n for sp in ser_parts for n in sp.findall("c:dLbls/*", CNS)]
        labels_on = any(n.get("val") == "1" and n.tag.split("}")[1].startswith("show") and
                        n.tag.split("}")[1] not in ("showLegendKey", "showSerName", "showBubbleSize") for n in label_nodes)
        if labels_on != bool(el.get("data_labels")):
            out.append(f"slice labels: deck {'on' if labels_on else 'off'}, plan {el.get('data_labels')!r}")
    if kind not in ("pie", "doughnut", "pie3d"):
        vax = [ax for ax in root.findall(".//c:valAx", CNS)]
        vmin, vmax, unit = charts.value_range(el, kind)
        if vax:
            sc = vax[0].find("c:scaling", CNS)
            nodes = {"min": sc.find("c:min", CNS), "max": sc.find("c:max", CNS), "majorUnit": vax[0].find("c:majorUnit", CNS)}
            for name, want in (("min", vmin), ("max", vmax), ("majorUnit", unit)):
                node = nodes[name]
                if node is None or abs(float(node.get("val")) - want) > 1e-6 * max(1.0, abs(want)):
                    out.append(f"value axis {name} {None if node is None else node.get('val')} != {want}")
        if kind == "combo" and any(s["axis"] == "secondary" for s in want_series):
            right = [ax for ax in vax if ax.find("c:axPos", CNS) is not None and ax.find("c:axPos", CNS).get("val") == "r"]
            if not right:
                out.append("combo has a secondary series but no right-hand value axis")
            else:
                smin, smax, sunit = charts.secondary_range(el)
                sc = right[0].find("c:scaling", CNS)
                nodes = {"min": sc.find("c:min", CNS), "max": sc.find("c:max", CNS),
                         "majorUnit": right[0].find("c:majorUnit", CNS)}
                for name, want in (("min", smin), ("max", smax), ("majorUnit", sunit)):
                    node = nodes[name]
                    if node is None or abs(float(node.get("val")) - want) > 1e-6 * max(1.0, abs(want)):
                        out.append(f"secondary axis {name} {None if node is None else node.get('val')} != {want}")
        if kind == "combo" and el.get("data_labels"):
            labelled = [sp for sp in ser_parts
                        if sp.find("c:dLbls/c:showVal", CNS) is not None
                        and sp.find("c:dLbls/c:showVal", CNS).get("val") == "1"]
            if len(labelled) != len(want_series):
                out.append(f"combo data labels on {len(labelled)} of {len(want_series)} series")
    has_legend = root.find(".//c:legend", CNS) is not None
    legend = el.get("legend") or ("bottom" if kind in ("column", "bar", "line", "combo") and len(want_series) > 1 else
                                  "right" if kind in ("pie", "doughnut", "pie3d") else "none")
    pos = root.find(".//c:legend/c:legendPos", CNS)
    out_tag = "none" if not has_legend else ("bottom" if pos is not None and pos.get("val") == "b" else "right")
    if (legend == "none") != (not has_legend):
        out.append(f"legend: deck {out_tag}, plan {legend}")
    for tags in FILL_TAGS:
        for e in root.iter(f"{{{NS['a']}}}{tags}"):
            if len(e) == 0:
                out.append(f"empty <a:{tags}/> in the chart")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Read back a generated PPTX and compare it with its plan")
    ap.add_argument("plan", type=Path)
    ap.add_argument("pptx", type=Path)
    ap.add_argument("--slide-width", type=float, default=13.333333, help="inches; must equal the generator's value")
    a = ap.parse_args()

    plan = json.loads(a.plan.read_text(encoding="utf-8"))
    find: list[str] = []

    zf = zipfile.ZipFile(a.pptx)
    bad = zf.testzip()
    if bad is not None:
        find.append(f"corrupt zip member: {bad}")
    for n in zf.namelist():
        if n.endswith((".xml", ".rels")):
            try:
                etree.fromstring(zf.read(n))
            except etree.XMLSyntaxError as exc:
                find.append(f"malformed XML part {n}: {exc}")

    prs = Presentation(a.pptx)
    slide = prs.slides[0]
    emu_per_px = prs.slide_width / float(plan["canvas"]["width"])
    want_slide_h = round(float(plan["canvas"]["height"]) * emu_per_px)
    if abs(prs.slide_height - want_slide_h) > emu_per_px:
        find.append(f"slide height {prs.slide_height} != expected {want_slide_h} (canvas aspect)")
    els = sorted(plan.get("elements", []), key=lambda e: e.get("z", 0))
    def _flat(shs):
        out = []
        for s in shs:
            try:
                if int(s.shape_type) == 6 and getattr(s, "shapes", None) is not None:
                    out.extend(_flat(s.shapes))      # a group contributes its children only
                else:
                    out.append(s)
            except Exception:
                out.append(s)
        return out
    shapes = _flat(list(slide.shapes))
    def n_shapes(e):
        if e.get("type") in ("funnel", "pyramid"):
            return len(e.get("values", [])) + sum(1 for v in (e.get("labels") or []) if str(v))
        if e.get("type") in ("timeline", "flywheel", "org"):
            n = 0
            for kind_, item in diagrams.flat(e):
                n += len(item[0]) if kind_ == "poly" else 1
            return n
        return 1

    expanded = sum(n_shapes(e) for e in els)
    body = shapes[1:]                        # shapes[0] is the background rectangle
    if len(body) != expanded:
        find.append(f"shape count {len(shapes)} != {expanded} shapes + 1 background "
                    f"(funnel/pyramid tiers and labels count as their values)")
    # The generator names every shape after its element id; fall back to z order for older decks.
    by_name = {s.name: s for s in body}
    pair = []
    for i, el in enumerate(els):
        sh = by_name.get(str(el.get("id"))) if el.get("id") else None
        if sh is None and i < len(body) and not (el.get("id") and any(s.name in {str(e.get("id")) for e in els} for s in body)):
            sh = body[i]
        pair.append((el, sh))
    if shapes and effect_idx(shapes[0]._element) != "0":
        find.append(f"background: theme effect idx={effect_idx(shapes[0]._element)} (drop shadow)")

    for el, sh in pair:
        eid = el.get("id", "?")
        if el.get("id") and str(el["id"]) in by_name and by_name[str(el["id"])] is sh:
            pass
        elif el.get("type") == "image" and sh is None:
            find.append(f"{eid}: image asset missing — the generator skipped it, the deck is missing this content")
        if sh is None:
            if el.get("type") not in diagrams.DIAGRAM_TYPES:
                find.append(f"{eid}: no shape in the deck")
                continue             # a diagram's parts are named f"{id}_p.." and checked below
        if el.get("type") == "chart":
            find.extend(f"{eid}: {m}" for m in check_chart(el, sh, emu_per_px))
            continue
        if el.get("type") in ("timeline", "flywheel", "org"):
            names, texts = [], {}
            idx = 0
            for kind_, item in diagrams.flat(el):
                if kind_ == "poly":
                    for r_i in range(len(item[0])):
                        names.append(f"{eid}_p{idx}_{r_i}")
                    idx += 1
                    continue
                names.append(f"{eid}_p{idx}")
                if kind_ == "text":
                    texts[f"{eid}_p{idx}"] = str(item[2])
                idx += 1
            for nm in names:
                if nm not in by_name:
                    find.append(f"{eid}: part {nm} missing from the deck")
            for nm, txt in texts.items():
                sh2 = by_name.get(nm)
                if sh2 is not None and _frame_text(sh2.text_frame) != txt:
                    find.append(f"{eid}: {nm} text {sh2.text_frame.text!r} != plan {txt!r}")
            continue
        if el.get("type") in ("funnel", "pyramid"):
            for i, tier in enumerate(diagrams.tiers(el)):
                tsh = by_name.get(f"{eid}_t{i}")
                label = by_name.get(f"{eid}_label{i}")
                if tsh is None or (tier["label"] and label is None):
                    find.append(f"{eid}: tier {i} or its label is missing from the deck")
                    continue
                if tsh is None:
                    continue
                path = tsh._element.find(".//a:pathLst/a:path", NS)
                if path is None:
                    find.append(f"{eid}: tier {i} without a freeform path")
                else:
                    pw, ph = float(path.get("w")), float(path.get("h"))
                    bx, by, bw, bh = tier["box"]
                    got = [(int(p.get("x")) / pw, int(p.get("y")) / ph) for p in path.iter(qn("a:pt"))]
                    want = [((x - bx) / bw, (y - by) / bh) for x, y in tier["points"]]
                    if len(got) != len(want) or any(abs(gx - wx) > 0.02 or abs(gy - wy) > 0.02
                                                   for (gx, gy), (wx, wy) in zip(got, want)):
                        find.append(f"{eid}: tier {i} vertices off the plan")
                if label is not None and label.text_frame.text != tier["label"]:
                    find.append(f"{eid}: tier {i} label {label.text_frame.text!r} != plan")
            continue
        if el.get("type") == "table":
            # a table is a graphic frame; its rows grow to fit their text, so only x, y and w are compared
            if sh._element.tag != qn("p:graphicFrame") or sh._element.find(".//a:tbl", NS) is None:
                find.append(f"{eid}: not a table frame")
                continue
            off = sh._element.find("p:xfrm/a:off", NS)
            ext = sh._element.find("p:xfrm/a:ext", NS)
            got = (int(off.get("x")) / emu_per_px, int(off.get("y")) / emu_per_px, int(ext.get("cx")) / emu_per_px)
            for g, k, label in zip(got, ("x", "y", "w"), ("x", "y", "w")):
                if abs(g - float(el.get(k, 0))) > TOL_PX:
                    find.append(f"{eid}: table {label}={g:.1f} != plan {el.get(k)}")
            want = [[str(c) for c in row] for row in el.get("cell_text", [])]
            table = sh.table
            was = [[table.cell(r, c).text for c in range(len(table.columns))] for r in range(len(table.rows))]
            if was != want:
                find.append(f"{eid}: table text differs from the plan")
            continue
        sp = sh._element
        spPr = sp.find(qn("p:spPr"))
        if spPr is None:
            find.append(f"{eid}: not a shape")
            continue
        idx = effect_idx(sp)
        if not el.get("shadow") and idx not in (None, "0"):
            find.append(f"{eid}: theme effect idx={idx} gives a drop shadow the plan did not ask for")

        if el.get("type") == "text":
            paras = sh.text_frame.paragraphs
            text = _frame_text(sh.text_frame)
            if text != str(el.get("text", "")):
                find.append(f"{eid}: text {text!r} != plan")
            want_pt = max(1.0, float(el.get("font_size", 24)) * emu_per_px / 12700.0)
            allowed = {hex6(el.get("color"))}      # a rich (paras) box may colour single runs
            for para in el.get("paras") or []:
                for line in para.get("lines", []):
                    for rd in line:
                        allowed.add(hex6(rd.get("color")) if rd.get("color") else hex6(el.get("color")))
            for p in paras:
                for r in p.runs:
                    rPr = r._r.find(qn("a:rPr"))
                    sz = int(rPr.get("sz")) / 100.0 if rPr is not None and rPr.get("sz") else None
                    if sz is None or abs(sz - want_pt) > 0.02:
                        find.append(f"{eid}: run size {sz}pt != plan {want_pt:.2f}pt")
                    col = srgb(rPr)
                    if col is not None and col not in allowed:
                        find.append(f"{eid}: run colour #{col} != plan {sorted(c for c in allowed if c)}")
            continue

        want_fill = hex6(el.get("fill"))
        fill = srgb(spPr.find("a:solidFill", NS))
        if want_fill is not None and fill != want_fill:
            find.append(f"{eid}: fill #{fill} != plan #{want_fill}")
        if spPr.find("a:noFill", NS) is not None and want_fill is not None:
            find.append(f"{eid}: no fill but the plan fills #{want_fill}")
        stroke = srgb(spPr.find("a:ln", NS))
        is_brace = el.get("shape") in ("leftBrace", "rightBrace")
        want_stroke = hex6(el.get("stroke")) or (hex6(el.get("color")) if is_brace else None)
        if want_stroke is None and stroke is not None:
            find.append(f"{eid}: stroke #{stroke} but the plan has no stroke")
        if want_stroke is not None and stroke != want_stroke:
            find.append(f"{eid}: stroke #{stroke} != plan #{want_stroke}")
        for tag in FILL_TAGS:
            for e in sp.iter(qn(f"a:{tag}")):
                if len(e) == 0:
                    find.append(f"{eid}: empty <a:{tag}/> (PowerPoint falls back to a default fill/outline)")

        # expected box in plan px for every shape kind
        kind = el.get("type")
        cut = preset_shapes.block_arc_cut(el) if (kind == "rect" and el.get("shape") == "block_arc" and el.get("cut")) else None
        if cut is not None:
            l_, t_, r_, b_ = cut["bbox"]
            box = (l_, t_, r_ - l_, b_ - t_)
        elif kind == "circle":
            r, rx, ry = float(el.get("r", 0)), float(el.get("rx", el.get("r", 0))), float(el.get("ry", el.get("r", 0)))
            box = (float(el.get("cx", el.get("x", 0))) - rx, float(el.get("cy", el.get("y", 0))) - ry, 2 * rx, 2 * ry)
        elif kind == "rect" or kind == "image":
            box = tuple(float(el.get(k, 0)) for k in ("x", "y", "w", "h"))
        elif kind == "table":
            box = tuple(float(el.get(k, 0)) for k in ("x", "y", "w", "h"))[:3]     # rows grow to fit their text
        elif kind == "line":
            if len(el.get("points") or []) >= 3:
                pts = [(float(px), float(py)) for px, py in el["points"]]
                box = (min(p[0] for p in pts), min(p[1] for p in pts),
                       max(p[0] for p in pts) - min(p[0] for p in pts),
                       max(p[1] for p in pts) - min(p[1] for p in pts))
            else:
                x1, y1, x2, y2 = (float(el.get(k, 0)) for k in ("x1", "y1", "x2", "y2"))
                box = (min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
        else:
            pts = [(float(p[0]), float(p[1])) for p in el.get("points", [])]
            x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
            box = (x0, y0, max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0)
        off, ext = spPr.find("a:xfrm/a:off", NS), spPr.find("a:xfrm/a:ext", NS)
        got = (int(off.get("x")) / emu_per_px, int(off.get("y")) / emu_per_px,
               int(ext.get("cx")) / emu_per_px, int(ext.get("cy")) / emu_per_px)
        for g, wv, label in zip(got, box, ("x", "y", "w", "h")):
            if abs(g - wv) > TOL_PX:
                find.append(f"{eid}: {label}={g:.1f} != plan {wv}")
        if kind == "line" and len(el.get("points") or []) >= 3:
            path = spPr.find(".//a:pathLst/a:path", NS)
            if path is None:
                find.append(f"{eid}: polyline without a freeform path")
            else:
                pw, ph = float(path.get("w")), float(path.get("h"))
                off = spPr.find("a:xfrm/a:off", NS)
                ext = spPr.find("a:xfrm/a:ext", NS)
                bx, by = int(off.get("x")) / emu_per_px, int(off.get("y")) / emu_per_px
                bw2, bh2 = int(ext.get("cx")) / emu_per_px, int(ext.get("cy")) / emu_per_px
                got = [(int(p.get("x")) / pw * bw2 + bx, int(p.get("y")) / ph * bh2 + by)
                       for p in path.iter(qn("a:pt"))]
                if spPr.find("a:noFill", NS) is None:
                    find.append(f"{eid}: polyline has a fill (line figures stay unfilled)")
                want = [(float(px), float(py)) for px, py in el["points"]]
                if len(got) != len(want) or any(abs(gx - wx) > TOL_PX or abs(gy - wy) > TOL_PX
                                                for (gx, gy), (wx, wy) in zip(got, want)):
                    find.append(f"{eid}: polyline vertices off the plan")
            ln2 = spPr.find("a:ln", NS)
            for key, tag in (("arrow_start", "a:headEnd"), ("arrow_end", "a:tailEnd")):
                drawn = ln2 is not None and ln2.find(tag, NS) is not None
                if drawn != bool(el.get(key)):
                    find.append(f"{eid}: arrowhead {tag[2:]} drawn={drawn}, plan {key}={el.get(key)}")
            continue
        if kind == "line":
            if spPr.find("a:noFill", NS) is None:
                find.append(f"{eid}: connector has a fill (fill must stay empty, colour goes on the line)")
            if el.get("route") == "elbow":
                prst = spPr.find(qn("a:prstGeom"))
                if prst is None or prst.get("prst") != "bentConnector3":
                    find.append(f"{eid}: route elbow needs a bentConnector3 connector, found "
                                f"{prst.get('prst') if prst is not None else 'custGeom/none'}")
                adj = el.get("elbow_adj")
                gd = spPr.find(".//a:prstGeom/a:avLst/a:gd[@name='adj1']", NS)
                want_val = int(float(adj) * 100000) if adj is not None else 50000
                got_val = int(gd.get("fmla").split()[-1]) if gd is not None else 50000
                if abs(got_val - want_val) > 1000:
                    find.append(f"{eid}: elbow adj1 {got_val} != plan {want_val}")
            ln = spPr.find("a:ln", NS)
            for key, tag in (("arrow_start", "a:headEnd"), ("arrow_end", "a:tailEnd")):
                drawn = ln is not None and ln.find(tag, NS) is not None
                if drawn != bool(el.get(key)):
                    find.append(f"{eid}: arrowhead {tag[2:]} {'drawn but' if drawn else 'missing;'} plan {key}={el.get(key)}")

        prst = spPr.find(qn("a:prstGeom"))
        if cut is not None:
            # cropped block arc: custom geometry of two arcs and two lines
            cust = spPr.find(qn("a:custGeom"))
            arcs = cust.findall(".//a:arcTo", NS) if cust is not None else []
            E = emu_per_px
            want = []
            for key in ("outer", "inner"):
                th, sw = cut[key]
                ri = 0 if key == "outer" else 2
                radii = cut["radii"][ri:ri + 2]
                want += [int(round(radii[0] * E)), int(round(radii[1] * E)),
                         int(round(th % 360.0 * 60000)), int(round(sw * 60000))]
            got = [int(a.get(k)) for a in arcs for k in ("wR", "hR", "stAng", "swAng")]
            if len(arcs) != 2:
                find.append(f"{eid}: cropped block arc needs 2 arcTo arcs, found {len(arcs)}")
            elif len(got) != len(want) or any(abs(g - w) > 1 for g, w in zip(got, want)):
                find.append(f"{eid}: arcTo values {got} != {want} from the plan")
        elif kind == "rect" and el.get("shape") in ("chevron", "pentagon", "home_plate") \
                and not isinstance(el.get("adj"), list):
            # legacy step bar (scalar ``adj``); a list ``adj`` is the preset below
            if prst is None or prst.get("prst") not in ("chevron", "homePlate"):
                find.append(f"{eid}: step shape preset missing")
        elif kind == "rect" and preset_shapes.supports(el.get("shape")):
            want_shapes = [preset_shapes.mso_shape(el["shape"])]
            wrong = prst is None or prst.get("prst") not in {s.xml_value for s in want_shapes}
            if wrong:
                find.append(f"{eid}: preset {prst.get('prst') if prst is not None else 'custGeom'} != "
                            f"{want_shapes[0].xml_value}")
            else:
                av = {g.get("name"): int(g.get("fmla").split()[1]) for g in prst.iter(qn("a:gd")) if g.get("fmla")}
                for name, val in preset_shapes.adjustments(el):
                    if name not in av:
                        find.append(f"{eid}: preset guide {name} missing")
                    elif abs(av[name] - val) > 1:
                        find.append(f"{eid}: {name}={av[name]} != {val} from the plan")
            rot_want = int(round(float(el.get("rot", 0) or 0) % 360.0 * 60000)) % 21600000
            rot_got = int(spPr.find("a:xfrm", NS).get("rot") or 0) if spPr.find("a:xfrm", NS) is not None else 0
            if abs(rot_got - rot_want) > 60:
                find.append(f"{eid}: rot={rot_got / 60000:.1f} != plan {rot_want / 60000:.1f} deg")
        elif kind == "polygon":
            path = spPr.find(".//a:pathLst/a:path", NS)
            if path is None:
                find.append(f"{eid}: freeform without a path")
            else:
                pw, ph = float(path.get("w")), float(path.get("h"))
                pts = [(int(p.get("x")) / pw * got[2] + got[0], int(p.get("y")) / ph * got[3] + got[1])
                       for p in path.iter(qn("a:pt"))]
                want_pts = [(float(p[0]), float(p[1])) for p in el.get("points", [])]
                if len(pts) != len(want_pts):
                    find.append(f"{eid}: {len(pts)} path points != {len(want_pts)} plan points")
                miss = [f"({px:.1f},{py:.1f})" for (px, py), (qx, qy) in zip(pts, want_pts)
                        if abs(px - qx) > TOL_PX or abs(py - qy) > TOL_PX]
                if miss:
                    find.append(f"{eid}: {len(miss)} vertex/vertices off the plan, e.g. {miss[0]}")

    print(f"read-back: {len(els)} elements, {len(find)} finding(s)")
    for f in find:
        print("  -", f)
    return 1 if find else 0


if __name__ == "__main__":
    sys.exit(main())
