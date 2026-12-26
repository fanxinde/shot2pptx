#!/usr/bin/env python3
"""Pin each chart's inner plot area (plot_inner) so the PPT plot geometry matches the SVG layout
exactly, and charts that sit in one visual row draw with the same plot size (two stacked charts
used to come out with different bar widths/heights because PowerPoint laid each plot out alone).
Idempotent: an explicit plot_inner in the plan is never touched.
Usage: python scripts/align_plots.py work/layout_plan.json"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import charts


def main() -> None:
    path = Path(sys.argv[1])
    plan = json.loads(path.read_text(encoding="utf-8"))
    els = [e for e in plan.get("elements", []) if e.get("type") == "chart"]
    groups = []                                    # same visual row: y-overlap AND disjoint x ranges
    for el in els:
        for g in groups:
            r = g[0]
            ov = min(el["y"] + el["h"], r["y"] + r["h"]) - max(el["y"], r["y"])
            if ov > 0.5 * min(el["h"], r["h"]) and (el["x"] + el["w"] <= r["x"] or r["x"] + r["w"] <= el["x"]):
                g.append(el)
                break
        else:
            groups.append([el])
    pinned = 0
    for g in groups:
        rects = []
        for el in g:
            i = el.get("plot_inner")
            if i:
                rects.append((el["y"] + float(i[1]), float(i[3]), float(i[2])))
            else:
                L = charts.plot_rect(el)
                rects.append((L["py"], L["ph"], L["pw"]))
        top = max(r[0] for r in rects)
        bottom = min(r[0] + r[1] for r in rects)
        pw = min(r[2] for r in rects)
        if bottom - top < 4.0 or pw < 4.0:
            continue
        for el in g:
            if el.get("plot_inner"):
                continue
            L = charts.plot_rect(el)
            el["plot_inner"] = [round(L["px"] - float(el.get("x", 0)), 2), round(top - float(el.get("y", 0)), 2),
                                round(pw, 2), round(bottom - top, 2)]
            pinned += 1
    fixed = _centre_embedded_texts(plan)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"align_plots: {len(groups)} group(s), {pinned} chart(s) pinned, {fixed} embedded text(s) centred")


def _bbox(sh):
    if sh.get("type") == "circle":
        r = float(sh.get("rx", sh.get("r", 0)))
        rr = float(sh.get("ry", r))
        cx, cy = float(sh.get("cx", 0)), float(sh.get("cy", 0))
        return cx - r, cy - rr, 2 * r, 2 * rr
    return float(sh.get("x", 0)), float(sh.get("y", 0)), float(sh.get("w", 0)), float(sh.get("h", 0))


def _centre_embedded_texts(plan):
    """压在形状上的文字：盒子吸附到宿主形状同心（x+y 双向），valign/align 词汇归一；
    单行标签盒过高的收紧、能放下则不折行。显式 left/right/top/bottom 仍被尊重。"""
    els = plan.get("elements", [])
    shapes = [e for e in els if e.get("type") in ("rect", "circle")]
    fixed = 0
    for el in els:
        if el.get("type") != "text":
            continue
        if el.get("valign") == "center":
            el["valign"] = "middle"                 # 词汇归一：center == middle
        el.setdefault("valign", "middle")           # 源图文字绝大多数为形状内垂直居中
        w, h = float(el.get("w", 0)), float(el.get("h", 0))
        if w <= 0 or h <= 0:
            continue
        fs = float(el.get("font_size", 12) or 12)
        txt = str(el.get("text", ""))
        nl2 = chr(10)
        if nl2 not in txt and h > fs * 2.2:     # 单行标签盒过高：收紧到文字高度
            h = round(fs * 1.8, 2)
            el["h"] = h
        if nl2 not in txt and 0.72 * len(txt) * fs <= w * 1.15:
            el.setdefault("wrap", False)            # 放得下：不折行
        tx, ty = float(el.get("x", 0)) + w / 2, float(el.get("y", 0)) + h / 2
        host, host_area = None, None
        for sh in shapes:                           # 最小包含形状 = 标签真正的宿主
            sx, sy, sw, sh2 = _bbox(sh)
            if sw <= 0 or sh2 <= 0:
                continue
            area = sw * sh2
            if area < 0.7 * w * h or area > 40 * w * h:
                continue                            # 比文字还小 / 全图级大框都不是宿主
            if sx <= tx <= sx + sw and sy <= ty <= sy + sh2 and (host_area is None or area < host_area):
                host, host_area = (sx, sy, sw, sh2), area
        if host is None:
            continue
        sx, sy, sw, sh2 = host
        moved = False
        al = el.get("align", "center")
        if al == "center" and abs(tx - (sx + sw / 2)) > 1.0:
            el["x"] = round(sx + sw / 2 - w / 2, 2)
            moved = True
        el.setdefault("align", "center")
        va = el.get("valign", "middle")
        if va == "middle" and abs(ty - (sy + sh2 / 2)) > 1.0:
            el["y"] = round(sy + sh2 / 2 - h / 2, 2)
            moved = True
        fixed += 1 if moved else 0
    return fixed


    return float(sh.get("x", 0)), float(sh.get("y", 0)), float(sh.get("w", 0)), float(sh.get("h", 0))



if __name__ == "__main__":
    main()
