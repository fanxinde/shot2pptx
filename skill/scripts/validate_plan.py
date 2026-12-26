#!/usr/bin/env python3
"""Lightweight validator for layout_plan.json."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import charts

REQUIRED_TOP = ["canvas", "elements"]
REQUIRED_CANVAS = ["width", "height"]


def fail(msg: str) -> None:
    raise SystemExit(f"ERROR: {msg}")


def check_chart(el: dict, eid) -> None:
    kind = str(el.get("chart", "column")).strip().lower()
    if kind not in charts.ALIASES:
        fail(f"chart {eid}: unknown chart type {kind!r} (use {', '.join(charts.KINDS)})")
    for key in ("x", "y", "w", "h"):
        v = el.get(key)
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            fail(f"chart {eid}: {key} must be a number")
    if float(el["w"]) <= 0 or float(el["h"]) <= 0:
        fail(f"chart {eid}: w and h must be positive")
    cats = el.get("categories")
    ser = el.get("series")
    if not isinstance(cats, list) or not cats:
        fail(f"chart {eid}: categories must be a non-empty list")
    if not isinstance(ser, list) or not ser or not all(isinstance(s, dict) for s in ser):
        fail(f"chart {eid}: series must be a non-empty list of objects")
    else:
        for n, s in enumerate(ser):
            vals = s.get("values")
            if not isinstance(vals, list) or len(vals) != len(cats):
                fail(f"chart {eid}: series {n} needs one value per category ({len(cats)})")
            elif not any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
                fail(f"chart {eid}: series {n} has no numeric value")
    if kind in ("pie", "doughnut", "pie3d") and isinstance(ser, list) and len(ser) > 1:
        fail(f"chart {eid}: a {kind} has exactly one series")
    if kind == "combo" and isinstance(ser, list):
        # a combo is columns plus a line: every series says which plot it belongs to
        kinds = [str(s.get("kind") or "").strip().lower() for s in ser]
        for n, k in enumerate(kinds):
            if k not in ("bar", "line"):
                fail(f"chart {eid}: combo series {n} needs \"kind\": \"bar\" or \"line\"")
        if "bar" not in kinds or "line" not in kinds:
            fail(f"chart {eid}: a combo needs at least one bar series and one line series "
                 f"(a single plot is a column or a line chart)")
        for n, s in enumerate(ser):
            ax = str(s.get("axis") or "").strip().lower()
            if ax not in ("", "primary", "secondary"):
                fail(f"chart {eid}: combo series {n} axis must be primary or secondary")
    for label, c in [("series color", s.get("color")) for s in ser or [] if isinstance(s, dict)] + \
                    [("label_color", el.get("label_color"))] + [("slice colour", c) for c in (el.get("colors") or [])]:
        if c is not None and not re.fullmatch(r"#?[0-9A-Fa-f]{6}", str(c)):
            fail(f"chart {eid}: {label} {c!r} is not a #RRGGBB colour")
    if str(el.get("legend") or "") not in ("", "bottom", "right", "left", "top", "top_right", "none"):
        fail(f"chart {eid}: legend must be bottom, right, left, top, top_right or none")
    adj = el.get("elbow_adj")
    if adj is not None and (not isinstance(adj, (int, float)) or isinstance(adj, bool) or not 0.05 <= float(adj) <= 0.95):
        fail(f"chart {eid}: elbow_adj must be a number between 0.05 and 0.95")
    tl = el.get("trendline")
    if tl not in (None, True, False, "linear"):
        fail(f"chart {eid}: trendline must be true or 'linear'")
    if tl and kind in ("pie", "doughnut", "pie3d", "radar"):
        fail(f"chart {eid}: trendline applies to column, bar and line charts only")
    va = el.get("value_axis") or {}
    for key in ("min", "max", "unit"):
        if key in va and (not isinstance(va[key], (int, float)) or isinstance(va[key], bool)):
            fail(f"chart {eid}: value_axis.{key} must be a number")
    if va.get("min") is not None and va.get("max") is not None and float(va["max"]) <= float(va["min"]):
        fail(f"chart {eid}: value_axis.max must be greater than min")
    if va.get("unit") is not None and float(va["unit"]) <= 0:
        fail(f"chart {eid}: value_axis.unit must be positive")
    sa = el.get("secondary_axis") or {}
    for key in ("min", "max", "unit"):
        if key in sa and (not isinstance(sa[key], (int, float)) or isinstance(sa[key], bool)):
            fail(f"chart {eid}: secondary_axis.{key} must be a number")
    if sa.get("min") is not None and sa.get("max") is not None and float(sa["max"]) <= float(sa["min"]):
        fail(f"chart {eid}: secondary_axis.max must be greater than min")
    if sa.get("unit") is not None and float(sa["unit"]) <= 0:
        fail(f"chart {eid}: secondary_axis.unit must be positive")
    if sa and kind != "combo":
        fail(f"chart {eid}: secondary_axis applies to combo charts only")
    if el.get("pie3d") is not None and kind != "pie3d":
        fail(f"chart {eid}: pie3d projection hints apply to pie3d charts only")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    for key in REQUIRED_TOP:
        if key not in plan:
            fail(f"missing top-level key: {key}")
    for key in REQUIRED_CANVAS:
        if key not in plan["canvas"]:
            fail(f"missing canvas key: {key}")
    if not isinstance(plan["elements"], list):
        fail("elements must be a list")

    ids = set()
    titles = {}
    legends = {}
    warnings = []
    for i, el in enumerate(plan["elements"]):
        if "id" not in el:
            warnings.append(f"element {i} missing id")
        elif el["id"] in ids:
            warnings.append(f"duplicate id: {el['id']}")
        else:
            ids.add(el["id"])
        if "type" not in el:
            warnings.append(f"element {el.get('id', i)} missing type")
        elif el["type"] in ("funnel", "pyramid"):
            vals = el.get("values")
            if not isinstance(vals, list) or not vals or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
                fail(f"chart {el.get('id', i)}: {el['type']} values must be a non-empty list of numbers")
            cols = el.get("colors")
            if cols is not None and (not isinstance(cols, list) or len(cols) < len(vals)):
                fail(f"chart {el.get('id', i)}: {el['type']} needs one colour per tier")
        elif el["type"] == "chart":
            check_chart(el, el.get("id", i))
            t = str(el.get("title") or "").strip()
            if t:
                titles[t] = el
            if str(el.get("legend") or "none") != "none":
                for s in el.get("series") or []:
                    sname = str(s.get("name") or "").strip()
                    if sname:
                        legends.setdefault("__legend__" + sname, el)

    def _box(e):
        try:
            return (float(e.get("x", 0)), float(e.get("y", 0)),
                    float(e.get("w", 0)), float(e.get("h", 0)))
        except (TypeError, ValueError):
            return None

    def _overlaps(el, host) -> bool:
        """True when ``el`` sits on the host's box — the only place a duplicate legend can show."""
        a, b = _box(el), _box(host)
        if not a or not b:
            return True
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
        return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah

    for el in plan["elements"]:                    # a chart's own title/legend is never rewritten as a text box
        txt = str(el.get("text") or "").strip()
        if el.get("type") == "text" and txt in titles:
            fail(f"text {el.get('id', '?')}: duplicates chart {titles[txt].get('id', '?')}'s title — set it on the chart, not outside")
        host = legends.get("__legend__" + txt)
        if el.get("type") == "text" and host is not None and _overlaps(el, host):
            fail(f"text {el.get('id', '?')}: duplicates chart {host.get('id', '?')}'s legend entry — the chart draws its own legend")
    result = {"ok": True, "warnings": warnings, "element_count": len(plan["elements"])}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
