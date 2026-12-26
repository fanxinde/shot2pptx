#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recognise ring / arc shapes: fit a circle ring to a coloured region before tracing it.

Run this BEFORE tracing a curved region. A traced freeform keeps +-1 px mask jitter as
visible kinks; a fitted ring becomes one native ``block_arc`` preset that PowerPoint
draws perfectly smooth (see ``preset_shapes.py``). Use the preset when the residual is
small (median <= 0.5 px, p90 <= 1.5 px is typical for a clean source); trace only when
no ring fits.

    python scripts/fit_arc_shape.py work/normalized.png \
        --color E6A190 --from 352,300 --side left --xrange 0,381 \
        --thickness-range 60,400 --skip 205,158,330,196

How it measures
----------------
Coverage (0..1) of ``--color`` against the background is computed per pixel, then rays
are cast from ``--from`` (a point inside the ring's hole) and each alpha = 0.5 crossing is
located to a sub-pixel position. The first solid stretch whose radial thickness lies in
``--thickness-range`` is the ring: its inner and outer edges are fitted with one shared
centre (robust least squares). ``--skip`` ignores inner-edge samples inside a box (a
label drawn over the ring); ``--erase`` removes rectangles that project onto the same
colour (an icon in the middle). The straight ends of the sector are reported as cap
angles: equal min / max = a radial end, i.e. a true ``block_arc``.

Angles are piece-local degrees: 0 = outward horizontal (towards the piece's own side),
90 = straight up. ``dml`` is the DrawingML angle to put in the plan's ``angles``.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from typing import List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

try:
    import cv2
except Exception:  # pragma: no cover - caps need contours; the ring fit itself does not
    cv2 = None


def coverage(im: np.ndarray, color: Sequence[int]) -> np.ndarray:
    """0..1 coverage of ``color`` against a white background, projected per pixel."""
    fill = np.array(color, dtype=float)
    v = 255.0 - im
    d = 255.0 - fill
    return np.clip((v * d).sum(2) / (d * d).sum(), 0.0, 1.0)


def _bilinear(A: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    h, w = A.shape
    x0 = np.floor(xs).astype(int)
    y0 = np.floor(ys).astype(int)
    fx, fy = xs - x0, ys - y0
    out = np.zeros(len(xs))
    for dx, dy, wgt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        xx, yy = np.clip(x0 + dx, 0, w - 1), np.clip(y0 + dy, 0, h - 1)
        out += wgt * A[yy, xx]
    ok = (xs >= 0) & (xs < w - 1) & (ys >= 0) & (ys < h - 1)
    return out * ok


def crossings(A: np.ndarray, cx: float, cy: float, sx: int, ang_deg: float,
              r0: float = 12.0, r1: float = 400.0, step: float = 0.2) -> List[Tuple[float, int]]:
    """alpha = 0.5 crossings along one ray: [(radius, +1 rise | -1 fall), ...]."""
    t = math.radians(ang_deg)
    rs = np.arange(r0, r1, step)
    a = _bilinear(A, cx + sx * rs * math.cos(t), cy - rs * math.sin(t))
    out = []
    for i in range(1, len(a)):
        if (a[i - 1] - 0.5) * (a[i] - 0.5) <= 0 and a[i] != a[i - 1]:
            out.append((float(rs[i - 1] + (0.5 - a[i - 1]) / (a[i] - a[i - 1]) * step), 1 if a[i] > a[i - 1] else -1))
    return out


def ring_samples(A: np.ndarray, cx: float, cy: float, sx: int, thick_range: Tuple[float, float],
                 skip: Optional[Tuple[float, float, float, float]] = None,
                 angs: np.ndarray = np.arange(0.25, 90, 0.25)) -> List[Tuple[float, Optional[float], float]]:
    """[(angle, inner radius or None, outer radius)] per ray."""
    S = []
    for ang in angs:
        cr = crossings(A, cx, cy, sx, float(ang))
        pair = None
        for k, (r, d) in enumerate(cr):
            if d < 0:
                continue
            nxt = next((rf for rf, df in cr[k + 1:] if df < 0), None)
            if nxt is not None and thick_range[0] <= nxt - r <= thick_range[1]:
                pair = (r, nxt)
                break
        if not pair:
            continue
        t = math.radians(float(ang))
        xi = cx + sx * pair[0] * math.cos(t)
        yi = cy - pair[0] * math.sin(t)
        hidden = bool(skip and skip[0] - 4 <= xi <= skip[2] + 4 and skip[1] - 4 <= yi <= skip[3] + 4)
        S.append((float(ang), None if hidden else pair[0], pair[1]))
    return S


def fit_ring(S: Sequence[Tuple[float, Optional[float], float]], c0: Tuple[float, float], sx: int,
             huber: float = 0.5, iters: int = 30) -> Tuple[Tuple[float, float, float, float], np.ndarray]:
    """Robust fit of one centre shared by the outer and the inner circle: (cx, cy, r_out, r_in), residuals (px)."""
    th = np.radians([s[0] for s in S])
    ux, uy = sx * np.cos(th), -np.sin(th)
    ro = np.array([s[2] for s in S])
    has = np.array([s[1] is not None for s in S])
    ri = np.array([s[1] for s in S if s[1] is not None], dtype=float)
    px_o, py_o = c0[0] + ro * ux, c0[1] + ro * uy                      # outer-edge sample points
    px_i, py_i = c0[0] + ri * ux[has], c0[1] + ri * uy[has]           # inner-edge sample points
    cx, cy = c0
    Ro = float(np.median(np.hypot(px_o - cx, py_o - cy)))
    Ri = float(np.median(np.hypot(px_i - cx, py_i - cy))) if has.any() else Ro / 2.0
    for _ in range(iters):
        def rows(px, py, R, k):
            d = np.maximum(np.hypot(px - cx, py - cy), 1e-6)
            J = np.zeros((len(d), 4))
            J[:, 0], J[:, 1], J[:, k] = -(px - cx) / d, -(py - cy) / d, -1.0
            return J, d - R
        Jo, eo = rows(px_o, py_o, Ro, 2)
        Ji, ei = rows(px_i, py_i, Ri, 3)
        e = np.concatenate([eo, ei])
        w = 1.0 / np.maximum(1.0, np.abs(e) / huber)
        delta = np.linalg.lstsq(np.vstack([Jo, Ji]) * w[:, None], -e * w, rcond=None)[0]
        step = 1.0
        while step > 1e-3 and not (Ro + step * delta[2] > 1.0 and 0.0 <= Ri + step * delta[3] < Ro + step * delta[2]):
            step /= 2.0
        if step <= 1e-3 or not np.all(np.isfinite(delta)):
            break
        cx, cy = cx + step * delta[0], cy + step * delta[1]
        Ro, Ri = Ro + step * delta[2], Ri + step * delta[3]
        if np.abs(delta).max() < 1e-7:
            break
    _, eo = rows(px_o, py_o, Ro, 2)
    _, ei = rows(px_i, py_i, Ri, 3)
    return (float(cx), float(cy), float(Ro), float(Ri)), np.concatenate([eo, ei])


def _edge_value(A: np.ndarray, px: np.ndarray, py: np.ndarray, axis: int) -> float:
    """Sub-pixel position of a straight edge: median of the alpha = 0.5 crossings measured
    along the cut's normal at each mask-edge point (``axis`` 0: a horizontal edge, vary y)."""
    vals = []
    for x, y in zip(px, py):
        c, k = (int(x), int(np.clip(round(y - 1.5), 1, A.shape[0] - 4))) if axis == 0 else (int(y), int(np.clip(round(x - 1.5), 1, A.shape[1] - 4)))
        v = A[k:k + 4, c] if axis == 0 else A[c, k:k + 4]
        i = int(np.argmax(np.abs(np.diff(v))))
        den = float(v[i + 1] - v[i])
        if 0.15 < abs(den) <= 1.5:                       # a real edge step, not flat fill or background
            vals.append(k + i + (0.5 - v[i]) / den)
        elif abs(den) > 1.5:                             # clipped by the 0..1 coverage: steepest one-step pair
            vals.append(k + i + 0.5)
    return float(np.median(vals)) if vals else float(np.median(py if axis == 0 else px)) - 0.5


def caps(A: np.ndarray, cx: float, cy: float, sx: int, r_out: float, r_in: float,
         bbox: Tuple[int, int, int, int]) -> List[dict]:
    """Angular ends of the sector: mask edge points inside the ring band but off both arcs.

    Each end is classified, because the two need different plans:
      ``radial``          the points share one angle -> a preset end (``angles`` of ``block_arc``)
      ``cut_horizontal``  the points sit on one row -> the ring is cropped by a line y = value
      ``cut_vertical``    the points sit on one column -> cropped by a line x = value
      ``oblique``         neither (measure this end by hand)
    A thin ring cropped by a 5-degree-tiled chord looks almost radial by angle: the row / column
    spread tells them apart, so it is tested first.
    """
    if cv2 is None or r_out - r_in < 3:
        return []
    l, t, r, b = bbox
    sub = A[t:b, l:r] > 0.5
    cnts, _ = cv2.findContours(sub.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    pts = np.concatenate([c.reshape(-1, 2) for c in cnts]).astype(float) + 0.5
    px, py = pts[:, 0] + l, pts[:, 1] + t
    dx, dy = sx * (px - cx), (cy - py)
    rad = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dy, np.where(np.abs(dx) < 1e-9, 1e-9, dx)))
    band = (rad > r_in + min(2.5, (r_out - r_in) / 4)) & (rad < r_out - min(2.5, (r_out - r_in) / 4))
    idx = np.where(band)[0]
    if len(idx) < 3:
        return []
    order = idx[np.argsort(ang[idx])]
    groups, cur = [], [order[0]]
    for i in order[1:]:
        if ang[i] - ang[cur[-1]] > 3.0:
            groups.append(cur)
            cur = [i]
        cur.append(i)
    groups.append(cur)
    out = []
    for g in groups:
        if len(g) < 3:
            continue
        a = ang[g]
        spread_x, spread_y = float(px[g].max() - px[g].min()), float(py[g].max() - py[g].min())
        end = {"angle_min": round(float(a.min()), 2), "angle_max": round(float(a.max()), 2),
               "angle_median": round(float(np.median(a)), 2), "n": len(g)}
        if spread_y <= 2.5 and (a.max() - a.min() > 0.6 or spread_y < spread_x):
            end.update(kind="cut_horizontal", value=round(_edge_value(A, px[g], py[g], 0), 2), spread=round(spread_y, 2))
        elif spread_x <= 2.5 and (a.max() - a.min() > 0.6 or spread_x < spread_y):
            end.update(kind="cut_vertical", value=round(_edge_value(A, px[g], py[g], 1), 2), spread=round(spread_x, 2))
        elif a.max() - a.min() <= 0.6:
            end.update(kind="radial")
        else:
            end.update(kind="oblique", spread_x=round(spread_x, 2), spread_y=round(spread_y, 2))
        out.append(end)
    for c in out:
        if c["kind"] == "radial":
            c["dml"] = dml_angle("left" if sx < 0 else "right", c["angle_median"])
    return out


def dml_angle(side: str, a: float) -> float:
    """Piece-local angle -> DrawingML angle (0 = 3 o'clock, clockwise)."""
    return (360.0 - a) % 360.0 if side == "right" else (180.0 + a) % 360.0


def _plan_element(side: str, cx: float, cy: float, r_out: float, r_in: float, ends: List[dict], fill: str) -> dict:
    """A ready ``block_arc`` element: ``cut`` for straight ends, ``angles`` only when both ends are radial."""
    el = {"type": "rect", "shape": "block_arc", "x": round(cx - r_out, 2), "y": round(cy - r_out, 2),
          "w": round(2 * r_out, 2), "h": round(2 * r_out, 2), "thickness": round(r_out - r_in, 2), "fill": fill}
    cut = {}
    for c in ends:
        # the ring lies on the far side of the cut from its centre: a centre below the cut -> y_max
        if c.get("kind") == "cut_horizontal":
            cut["y_max" if cy > c["value"] else "y_min"] = c["value"]
        elif c.get("kind") == "cut_vertical":
            cut["x_max" if cx > c["value"] else "x_min"] = c["value"]
    if len(ends) == 2 and all(c.get("kind") == "radial" for c in ends):
        lo, hi = sorted(ends, key=lambda c: c["angle_median"])
        d = lambda v: round(dml_angle(side, v) % 360.0, 2)
        # DrawingML sweeps clockwise: the right half starts at the top, the left half at the bottom
        el["angles"] = [d(lo["angle_median"]), d(hi["angle_median"])] if side == "left" else [d(hi["angle_median"]), d(lo["angle_median"])]
    elif len(cut) == 2 and sum(k.startswith("x") for k in cut) == 1:
        el["cut"] = {k: cut[k] for k in ("x_max", "x_min", "y_max", "y_min") if k in cut}
    else:
        el["ends_unresolved"] = [c.get("kind") for c in ends]
    return el


def main() -> None:
    ap = argparse.ArgumentParser(description="Fit a circle ring to a coloured arc region (see module docstring)")
    ap.add_argument("image")
    ap.add_argument("--color", required=True, help="fill colour of the piece, RRGGBB")
    ap.add_argument("--from", dest="frm", required=True, help="x,y of a point inside the ring's hole")
    ap.add_argument("--side", choices=("left", "right"), required=True, help="which way the rays go")
    ap.add_argument("--xrange", default=None, help="x0,x1 - ignore everything outside (the mirrored twin)")
    ap.add_argument("--yrange", default=None, help="y0,y1 - ignore everything outside")
    ap.add_argument("--thickness-range", dest="thick", default="2,400", help="lo,hi radial thickness in px of the ring to pick")
    ap.add_argument("--skip", default=None, action="append", help="x0,y0,x1,y1 box whose inner-edge samples are ignored (label)")
    ap.add_argument("--erase", default=None, action="append", help="x0,y0,x1,y1 rectangle set to background before fitting")
    ap.add_argument("--out", default=None, help="also write the fit as JSON")
    a = ap.parse_args()

    im = np.array(Image.open(a.image).convert("RGB")).astype(float)
    color = tuple(int(a.color[i:i + 2], 16) for i in (0, 2, 4))
    A = coverage(im, color)
    if a.xrange:
        x0, x1 = (int(v) for v in a.xrange.split(","))
        A[:, :max(0, x0)] = 0
        A[:, x1:] = 0
    if a.yrange:
        y0, y1 = (int(v) for v in a.yrange.split(","))
        A[:max(0, y0)] = 0
        A[y1:] = 0
    for box in a.erase or []:
        ex0, ey0, ex1, ey1 = (int(v) for v in box.split(","))
        A[ey0:ey1, ex0:ex1] = 0
    cx, cy = (float(v) for v in a.frm.split(","))
    sx = -1 if a.side == "left" else 1
    thick = tuple(float(v) for v in a.thick.split(","))
    skip = tuple(float(v) for v in a.skip[0].split(",")) if a.skip else None
    S = ring_samples(A, cx, cy, sx, thick, skip)
    if len(S) < 12:
        sys.exit(f"only {len(S)} rays hit a ring of that thickness - check --from / --thickness-range")
    (fx, fy, r_out, r_in), res = fit_ring(S, (cx, cy), sx)
    bbox = (max(0, int(fx - r_out - 3)), max(0, int(fy - r_out - 3)),
            min(A.shape[1], int(fx + r_out + 3)), min(A.shape[0], int(fy + r_out + 3)))
    cp = caps(A, fx, fy, sx, r_out, r_in, bbox)
    med = float(np.median(np.abs(res)))
    result = {
        "centre": [round(fx, 2), round(fy, 2)], "r_out": round(r_out, 2), "r_in": round(r_in, 2),
        "thickness": round(r_out - r_in, 2),
        "box": {"x": round(fx - r_out, 2), "y": round(fy - r_out, 2), "w": round(2 * r_out, 2), "h": round(2 * r_out, 2)},
        "residual_median_px": round(med, 3), "residual_p90_px": round(float(np.percentile(np.abs(res), 90)), 3),
        "samples": len(S), "inner_samples": int(sum(1 for s in S if s[1] is not None)),
        "caps": cp,
        "verdict": "ring - use a block_arc preset" if med <= 0.5 else "not a circle ring - trace or fit another shape",
        "plan_element": _plan_element(a.side, fx, fy, r_out, r_in, cp, "#" + a.color.upper()),
    }
    text = json.dumps(result, ensure_ascii=False, indent=1)
    print(text)
    if a.out:
        from pathlib import Path
        Path(a.out).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
