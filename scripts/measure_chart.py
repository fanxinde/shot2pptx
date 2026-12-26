#!/usr/bin/env python3
"""Read the data of a chart off the picture, so a native chart gets measured values.

    python -I measure_chart.py work/normalized.png --plot X,Y,W,H --kind column|bar|line|area|pie
        [--ticks 0,20,40,60,80] [--map 0=402.5,80=312.5] [--colors "#E8734A,#3B7DD8"] [--tol 48]
        [--samples 12] [--centre X,Y]

--plot is the plot area in the image's pixel coordinates (inside the axes; legend and
labels left out). --ticks are the axis values of the gridlines the script finds, read
bottom to top (left to right for horizontal bars), axis line included; --map gives two
value=pixel pairs instead when there are no gridlines. --colors lists the series colours
when the automatic clusters mix two of them. Without --ticks / --map only pixels are
reported. Pie / doughnut: sectors by colour, clockwise from 12 o'clock.

Output is JSON lines. Coordinates are image pixels:
{"plot": [x, y, w, h]}, {"gridlines": [{"pos", "thickness"}, ..]},
{"colour": "#RRGGBB", "pixels": n, "bars": [{"x0", "x1", "top", "base", "value", "height_px"}]}
(column; a horizontal bar swaps the roles: y0, y1, left, right, value, length_px),
{"colour": .., "samples": [{"x", "y", "value"}]} (line / area, one sample per category,
from left to right), {"sectors": [{"colour", "start_deg", "end_deg", "percent"}]} (pie).
A line read this way is an estimate, not the source data: say so in the plan
("estimated": true) and in the report."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

MAX_CLUSTERS = 6


def runs(flags) -> list:
    """[(start, end)] of True stretches, end exclusive."""
    out, start = [], None
    for i, v in enumerate(flags):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(flags)))
    return out


def source_colours(sub: np.ndarray, tol: float) -> np.ndarray:
    """Cluster centres of the coloured and dark pixels of a plot box, largest first."""
    flat = sub.reshape(-1, 3)
    mx, mn = flat.max(1), flat.min(1)
    flat = flat[((mx - mn) > 20) | (mn < 150)]
    if not len(flat):
        return np.zeros((0, 3), np.float32)
    key = (flat.astype(np.int32) >> 4) @ np.array([256, 16, 1])
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    sums = np.zeros((len(uniq), 3))
    np.add.at(sums, inv, flat)
    centres: list = []
    weights: list = []
    for i in np.argsort(-cnt):
        if cnt[i] < max(12, 0.002 * sub.shape[0] * sub.shape[1]):      # a thin line covers little
            break
        c = sums[i] / cnt[i]
        near = next((k for k, o in enumerate(centres) if np.linalg.norm(o - c) <= tol), None)
        if near is not None:
            n = weights[near] + int(cnt[i])
            centres[near] = (centres[near] * weights[near] + c * cnt[i]) / n
            weights[near] = n
        elif len(centres) < MAX_CLUSTERS:
            centres.append(c)
            weights.append(int(cnt[i]))
    return np.array(centres, np.float32)


def nearest(sub: np.ndarray, centres: np.ndarray, tol: float):
    """Index of the nearest cluster per pixel, -1 when farther than tol."""
    flat = sub.reshape(-1, 3)
    best, bestd = np.full(len(flat), -1, np.int32), np.full(len(flat), np.inf, np.float32)
    for i, c in enumerate(centres):
        d = np.linalg.norm(flat - c, axis=1)
        hit = (d <= tol) & (d < bestd)
        best[hit], bestd[hit] = i, d[hit]
    return best.reshape(sub.shape[:2])


def gridlines(sub: np.ndarray, along: int, ignore: np.ndarray) -> list:
    """Grey rows (along = 1) or columns (along = 0) a grid line runs along: (centre, thickness).
    Pixels of the series (``ignore``) hide the line, so they are left out of the count."""
    lum = sub.mean(2)
    chroma = sub.max(2) - sub.min(2)
    bg = float(np.median(lum))
    ink = (chroma <= 20) & (lum < bg - 14) & (lum > 60)
    free = ~ignore
    flags = (ink & free).sum(axis=along) / np.maximum(free.sum(axis=along), 1) >= 0.5
    return [(float(a + b - 1) / 2.0, int(b - a)) for a, b in runs(flags)]


def pixel_map(points) -> tuple:
    """value = a * pixel + b through (pixel, value) pairs (exact for two)."""
    px = np.array([p[0] for p in points], float)
    v = np.array([p[1] for p in points], float)
    if len(points) == 2:
        a = (v[1] - v[0]) / (px[1] - px[0])
        return float(a), float(v[0] - a * px[0])
    a, b = np.polyfit(px, v, 1)
    return float(a), float(b)


def bar_runs(mask: np.ndarray, ox: float, oy: float, horizontal: bool, fit) -> list:
    """Stretches of a colour along x (y for horizontal bars) with their value end."""
    out = []
    present = mask.any(axis=0 if not horizontal else 1)
    span = mask.shape[1] if not horizontal else mask.shape[0]
    for a, b in [r for r in runs(present) if r[1] - r[0] >= 3]:
        lo, hi = a + int(0.15 * (b - a)), max(a + int(0.15 * (b - a)) + 1, b - int(0.15 * (b - a)))
        if not horizontal:
            ends = [np.flatnonzero(mask[:, c]) for c in range(lo, hi)]
            top = float(np.median([e[0] for e in ends])) + oy
            base = float(np.median([e[-1] for e in ends])) + oy
            bar = {"x0": a + ox, "x1": b - 1 + ox, "top": round(top, 1), "base": round(base, 1),
                   "height_px": round(base - top, 1)}
            if fit:
                bar["value"] = round(fit[0] * top + fit[1], 3)
        else:
            ends = [np.flatnonzero(mask[r, :]) for r in range(lo, hi)]
            left = float(np.median([e[0] for e in ends])) + ox
            right = float(np.median([e[-1] for e in ends])) + ox
            bar = {"y0": a + oy, "y1": b - 1 + oy, "left": round(left, 1), "right": round(right, 1),
                   "length_px": round(right - left, 1)}
            if fit:
                bar["value"] = round(fit[0] * left + fit[1], 3)
        out.append(bar)
    return out


def line_samples(mask: np.ndarray, ox: float, oy: float, n: int, area: bool, fit) -> list:
    """n points from the left to the right end of a line: the line's middle (its top edge for an area)."""
    cols = np.flatnonzero(mask.any(axis=0))
    if not len(cols):
        return []
    out = []
    for i in range(n):
        c = int(round(cols[0] + (cols[-1] - cols[0]) * i / max(n - 1, 1)))
        ys = np.flatnonzero(mask[:, c])
        if not len(ys):                                   # a gap in the line: the nearest drawn column
            near = cols[np.argsort(np.abs(cols - c))[:8]]
            ys = np.concatenate([np.flatnonzero(mask[:, k]) for k in near])
        y = float(ys.min() if area else np.median(ys)) + oy
        pt = {"x": c + ox, "y": round(y, 1)}
        if fit:
            pt["value"] = round(fit[0] * y + fit[1], 3)
        out.append(pt)
    return out


def _mode_wrap(labels: np.ndarray, i: int, half: int, steps: int) -> int:
    """Most frequent label around index i of a ring (the window wraps around)."""
    idx = (np.arange(i - half, i + half + 1)) % steps
    return int(np.bincount(labels[idx] + 1).argmax()) - 1


def pie_sectors(owner: np.ndarray, sub: np.ndarray, ox: float, oy: float, centre, steps: int = 720) -> list:
    """Sectors by the colour met along 720 rays, clockwise; the colour is the cluster index.
    A sector crossing 12 o'clock is one entry that starts below 0."""
    cx, cy = centre[0] - ox, centre[1] - oy
    r = 0.48 * min(sub.shape[1], sub.shape[0])
    ring = np.linspace(0.12 * r, r, 48)
    labels = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        xs = np.clip(np.round(cx + ring * np.sin(t)).astype(int), 0, sub.shape[1] - 1)
        ys = np.clip(np.round(cy - ring * np.cos(t)).astype(int), 0, sub.shape[0] - 1)
        vote = owner[ys, xs]
        vote = vote[vote >= 0]
        labels.append(int(np.bincount(vote).argmax()) if len(vote) > 0.4 * len(ring) else -1)
    arr = np.array(labels)
    # a stray vote at a boundary must not split a sector: majority over a 1.75 degree window
    labels = [_mode_wrap(arr, i, 3, steps) for i in range(steps)]
    deg = 360.0 / steps
    out = []
    edges = [0] + [i for i in range(1, steps) if labels[i] != labels[i - 1]] + [steps]
    for s, e in zip(edges, edges[1:]):
        if labels[s] >= 0:
            out.append({"colour": labels[s], "start_deg": round(s * deg, 1), "end_deg": round(e * deg, 1)})
    if len(out) > 1 and out[0]["colour"] == out[-1]["colour"] and out[0]["start_deg"] == 0.0:
        out[0]["start_deg"] = out[-1]["start_deg"] - 360.0
        out.pop()
    for s in out:
        s["percent"] = round((s["end_deg"] - s["start_deg"]) / 3.6, 1)
    return out


def hex_of(sub: np.ndarray, mask: np.ndarray) -> str:
    mean = sub[mask].mean(0)
    return "#" + "".join(f"{int(round(v)):02X}" for v in mean)


def main() -> int:
    ap = argparse.ArgumentParser(description="Measure the bars, lines or sectors of a chart picture")
    ap.add_argument("image", type=Path)
    ap.add_argument("--plot", required=True, help="plot area X,Y,W,H in image pixels")
    ap.add_argument("--kind", default="column", choices=("column", "bar", "line", "area", "pie"))
    ap.add_argument("--ticks", default=None, help='axis values of the gridlines, bottom to top: "0,20,40"')
    ap.add_argument("--map", default=None, help='two value=pixel pairs: "0=402.5,80=312.5"')
    ap.add_argument("--colors", default=None, help='series colours as "#RRGGBB,#RRGGBB" (default: found automatically)')
    ap.add_argument("--tol", type=float, default=48.0, help="colour distance counted as the same colour")
    ap.add_argument("--samples", type=int, default=12, help="line: number of categories along x")
    ap.add_argument("--centre", default=None, help="pie: X,Y of the pie centre (default: middle of --plot)")
    a = ap.parse_args()
    x, y, w, h = (float(v) for v in a.plot.split(","))
    rgb = np.asarray(Image.open(a.image).convert("RGB")).astype(np.float32)
    sub = rgb[int(y):int(y + h), int(x):int(x + w)]
    emit = lambda obj: print(json.dumps(obj, ensure_ascii=False))      # noqa: E731
    emit({"plot": [x, y, w, h]})

    centres = (np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in a.colors.split(",")], np.float32)
               if a.colors else source_colours(sub, a.tol))
    owner = nearest(sub, centres, a.tol)
    if a.kind == "pie":
        cx, cy = (float(v) for v in a.centre.split(",")) if a.centre else (x + w / 2, y + h / 2)
        sectors = pie_sectors(owner, sub, x, y, (cx, cy))
        for s in sectors:
            s["colour"] = hex_of(sub, owner == s["colour"])
        emit({"sectors": sectors})
        return 0
    hide = owner >= 0                                   # series pixels; grey clusters may be the axis
    if len(centres):
        hide &= (centres.max(1) - centres.min(1) > 20)[np.clip(owner, 0, None)]
    lines = gridlines(sub, 1 if a.kind in ("column", "line", "area") else 0, hide)
    vertical = a.kind in ("column", "line", "area")
    emit({"gridlines": [{"pos": round(p + (y if vertical else x), 1), "thickness": t} for p, t in lines]})
    fit = None
    if a.map:
        pairs = [tuple(float(t) for t in p.split("=")) for p in a.map.split(",")]
        fit = pixel_map([(px, v) for v, px in pairs])
    elif a.ticks:
        ticks = [float(t) for t in a.ticks.split(",")]
        found = sorted(p + (y if vertical else x) for p, _t in lines)
        if len(found) == len(ticks):
            fit = pixel_map(list(zip(found if a.kind == "bar" else found[::-1], ticks)))
        elif lines:
            print(f"warning: {len(ticks)} ticks for {len(lines)} gridlines, values left out", file=sys.stderr)
    horizontal = a.kind == "bar"
    for i, c in enumerate(centres):
        mask = owner == i
        n = int(mask.sum())
        if n < 9:
            continue
        rec = {"colour": hex_of(sub, mask), "pixels": n}
        if a.kind in ("column", "bar"):
            rec["bars"] = bar_runs(mask, x, y, horizontal, fit)
        else:
            rec["samples"] = line_samples(mask, x, y, a.samples, a.kind == "area", fit)
        emit(rec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
