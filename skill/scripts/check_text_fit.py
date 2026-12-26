#!/usr/bin/env python3
"""Find plan text that will not fit its box or sits off-centre in its shape.

    python -I scripts/check_text_fit.py work/layout_plan.json [--font path] [--tol 5]

PowerPoint wraps CJK text at any character and Latin text at word boundaries, then lets
the frame grow downward past its box when the lines do not fit — the SVG and the Pillow
preview draw the same. This script wraps every text element with real font metrics and
reports, so the plan can be fixed BEFORE generating:

  - {"kind": "overflow",  ...}   the wrapped block is taller than the element (or one line
                                 cannot wrap narrow enough) — shrink `font_size`, grow the
                                 element, or put explicit line breaks where the picture has
                                 them;
  - {"kind": "off_centre", ...}  the text centre sits farther than --tol px from the centre
                                 of the smallest filled shape containing it — re-measure the
                                 box so the label sits where the picture puts it.

Line height is 1.2 x font_size x line_spacing (PowerPoint's single-spacing factor); text
that starts at the top-left inset of the box. Exit status is 1 when anything is reported.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import ImageFont

SCALE = 4          # measure at 4x for sub-pixel accuracy
LATIN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def wrap(text: str, font, width: float) -> list:
    """Greedy wrap: CJK breaks anywhere, a Latin/digit run stays one token."""
    out = []
    for para in text.split("\n"):
        line = ""
        i = 0
        while i < len(para):
            step = 1
            while i + step < len(para) and para[i] in LATIN and para[i + step] in LATIN:
                step += 1                       # keep a Latin/digit run together
            cand = (line + para[i:i + step]) if line else para[i:i + step]
            if font.getlength(cand) <= width or not line:
                line = cand
                i += step
            else:
                out.append(line)
                line = ""
        out.append(line)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Check plan text for overflow and off-centre boxes")
    ap.add_argument("plan", type=Path)
    ap.add_argument("--font", default="C:/Windows/Fonts/msyh.ttc")
    ap.add_argument("--tol", type=float, default=5.0, help="max centre offset in px")
    a = ap.parse_args()
    plan = json.loads(a.plan.read_text(encoding="utf-8"))
    font_cache: dict = {}

    def f(size: float):
        key = round(size * SCALE, 1)
        if key not in font_cache:
            font_cache[key] = ImageFont.truetype(a.font, int(round(size * SCALE)))
        return font_cache[key]

    shapes = [e for e in plan.get("elements", []) if e.get("type") in ("rect", "circle")
              and e.get("fill") not in (None, "none")]
    out = []
    for el in plan.get("elements", []):
        if el.get("type") != "text":
            continue
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        w, h = float(el.get("w", 0)), float(el.get("h", 0))
        fs = float(el.get("font_size", 24))
        ls = float(el.get("line_spacing", 1.15))
        font = f(fs)
        if el.get("paras"):
            lines = ["".join(rd.get("t", "") for rd in line)
                     for para in el["paras"] for line in para.get("lines", [])]
            need = sum(float(para.get("space_before", 0) or 0) for para in el["paras"])                 + len(lines) * fs * 1.2 * ls
        else:
            lines = wrap(str(el.get("text", "")), font, w * SCALE)
            need = len(lines) * fs * 1.2 * ls
        longest = max(font.getlength(l) for l in lines) / SCALE
        if need > h * 1.02 + 1 or longest > w + 1:
            out.append({"kind": "overflow", "id": el.get("id"), "text": str(el.get("text", ""))[:24],
                        "need_h": round(need, 1), "box_h": h, "longest_line": round(longest, 1),
                        "box_w": w, "lines": len(lines),
                        "fix": f"font_size <= {fs * h / need:.1f} or a taller/wider box"})
        cx, cy = x + w / 2, y + h / 2
        hosts = []
        for s in shapes:
            sx, sy = float(s.get("x", s.get("cx", 0))), float(s.get("y", s.get("cy", 0)))
            sw, sh = float(s.get("w", float(s.get("rx", 0)) * 2)), float(s.get("h", float(s.get("ry", 0)) * 2))
            if not (sx <= cx <= sx + sw and sy <= cy <= sy + sh):
                continue
            cover = max(0.0, min(x + w, sx + sw) - max(x, sx)) * max(0.0, min(y + h, sy + sh) - max(y, sy))
            if cover >= 0.6 * w * h and sw * sh < w * h:      # the shape hosts the text, not a passing neighbour
                hosts.append(s)
        if hosts:
            s = min(hosts, key=lambda s: float(s.get("w", 0)) * float(s.get("h", 0)))
            sx = float(s.get("x", s.get("cx", 0))) + float(s.get("w", s.get("rx", 0)) * 2) / 2
            sy = float(s.get("y", s.get("cy", 0))) + float(s.get("h", s.get("ry", 0)) * 2) / 2
            dx, dy = cx - sx, cy - sy
            if abs(dx) > a.tol or abs(dy) > a.tol:
                out.append({"kind": "off_centre", "id": el.get("id"), "host": s.get("id"),
                            "dx": round(dx, 1), "dy": round(dy, 1),
                            "fix": f"move the text box by ({-dx:.1f}, {-dy:.1f}) to sit centred in {s.get('id')}"})
    # text-vs-text collisions: two text boxes overlapping means their texts will overprint
    tboxes = []
    for el in plan.get("elements", []):
        if el.get("type") == "text" and el.get("text") and el.get("w") and el.get("h"):
            tboxes.append((el, float(el["x"]), float(el["y"]), float(el["w"]), float(el["h"])))
    for i in range(len(tboxes)):
        for j in range(i + 1, len(tboxes)):
            (ea, ax, ay, aw, ah), (eb, bx, by, bw, bh) = tboxes[i], tboxes[j]
            ox = min(ax + aw, bx + bw) - max(ax, bx)
            oy = min(ay + ah, by + bh) - max(ay, by)
            if ox > 2 and oy > 2:
                ratio = (ox * oy) / max(min(aw * ah, bw * bh), 1.0)
                if ratio > 0.3:
                    out.append({"kind": "text_collision", "id": ea.get("id"), "other": eb.get("id"),
                                "overlap": round(ratio * 100), "dx": round(bx - ax, 1), "dy": round(by - ay, 1),
                                "fix": f"move or shrink one of {ea.get('id')}/{eb.get('id')} — their boxes overlap "
                                        f"{round(ratio * 100)}% and the texts would overprint"})
    # an embedded label without valign renders top-anchored inside its shape
    shapes = [e for e in plan.get("elements", []) if e.get("type") in ("rect", "circle")]
    for el in plan.get("elements", []):
        if el.get("type") != "text" or el.get("valign"):
            continue
        tx = float(el.get("x", 0)) + float(el.get("w", 0)) / 2
        ty = float(el.get("y", 0)) + float(el.get("h", 0)) / 2
        ta = float(el.get("w", 0)) * float(el.get("h", 0)) or 1.0
        for sh in shapes:
            if sh.get("z", 0) >= el.get("z", 0):
                continue
            if sh.get("type") == "circle":
                r = float(sh.get("rx", sh.get("r", 0)))
                rr = float(sh.get("ry", r))
                sx, sy, sw, sh2 = float(sh.get("cx", 0)) - r, float(sh.get("cy", 0)) - rr, 2 * r, 2 * rr
            else:
                sx, sy, sw, sh2 = float(sh.get("x", 0)), float(sh.get("y", 0)), float(sh.get("w", 0)), float(sh.get("h", 0))
            if sw <= 0 or sh2 <= 0 or sw * sh2 <= 1.8 * ta:
                continue
            if sx <= tx <= sx + sw and sy <= ty <= sy + sh2:
                out.append({"kind": "no_valign", "id": el.get("id"), "host": sh.get("id"),
                            "fix": f"text sits inside {sh.get('id')} without valign — it will render top-anchored; "
                                   f"set valign per the source (usually middle)"})
                break
    for r in out:
        print(json.dumps(r, ensure_ascii=False))
    print(f"text-fit: {len(out)} finding(s) in {sum(1 for e in plan.get('elements', []) if e.get('type') == 'text')} text elements")
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())
