#!/usr/bin/env python3
"""Connected-component region detection for layout analysis.

Replaces manual ruler-based coordinate reading: scans the normalized source
image for solid-color boxes (cards, label chips, panels) and dashed
group frames, and writes candidates to JSON so the agent can turn them into
plan elements with measured (not eyeballed) coordinates.

Generalized from validated production use. Works on any normalized PNG:
- auto mode samples the most frequent non-background colors and detects
  connected components for each;
- --color accepts explicit hex colors to detect (repeatable).

Output JSON: {"image": {...}, "colors": [{"hex":..., "boxes":[{x,y,w,h,area,fill}]}]}
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image


def components(mask: np.ndarray, min_area: int):
    """BFS connected components; returns bounding boxes + pixel count."""
    h, w = mask.shape
    lab = np.zeros((h, w), dtype=np.int32)
    cur = 0
    out = []
    ys = np.arange(h)
    for y in range(h):
        row = mask[y] & (lab[y] == 0)
        for x in np.where(row)[0]:
            if lab[y, x]:
                continue
            cur += 1
            q = deque([(y, x)])
            lab[y, x] = cur
            x0 = x1 = x
            y0 = y1 = y
            n = 0
            while q:
                cy, cx = q.popleft()
                n += 1
                x0 = min(x0, cx); x1 = max(x1, cx)
                y0 = min(y0, cy); y1 = max(y1, cy)
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and lab[ny, nx] == 0:
                        lab[ny, nx] = cur
                        q.append((ny, nx))
            if n >= min_area:
                out.append({
                    "x": int(x0), "y": int(y0),
                    "w": int(x1 - x0 + 1), "h": int(y1 - y0 + 1),
                    "area": int(n),
                    "fill": round(n / ((x1 - x0 + 1) * (y1 - y0 + 1)), 3),
                })
    return out


def auto_colors(arr: np.ndarray, bg_hex: str | None, top: int) -> list[str]:
    """Most frequent non-background, non-grayscale-edge colors."""
    h, w, _ = arr.shape
    small = arr[:: max(1, h // 400), :: max(1, w // 400)].reshape(-1, 3)
    quant = (small // 8 * 8)
    counts = Counter(map(tuple, quant))
    bg = None
    if bg_hex:
        bg = tuple(int(bg_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    picked = []
    for (r, g, b), _ in counts.most_common(60):
        if bg and abs(r - bg[0]) < 12 and abs(g - bg[1]) < 12 and abs(b - bg[2]) < 12:
            continue
        if max(r, g, b) - min(r, g, b) < 10 and (r > 235 or r < 40):
            continue  # near-white / near-black page extremes
        hexv = f"{r:02X}{g:02X}{b:02X}"
        if any(abs(int(hexv[i:i+2], 16) - int(p[i:i+2], 16)) < 24 for p in picked for i in (0, 2, 4)):
            continue
        picked.append(hexv)
        if len(picked) >= top:
            break
    return picked


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path, help="normalized source image")
    parser.add_argument("--out", type=Path, default=Path("work/detect_regions.json"))
    parser.add_argument("--color", action="append", default=[], help="hex color to detect (repeatable)")
    parser.add_argument("--background", type=str, default=None, help="page background hex to exclude in auto mode")
    parser.add_argument("--min-area", type=int, default=150)
    parser.add_argument("--tolerance", type=int, default=10, help="per-channel color tolerance")
    parser.add_argument("--min-fill", type=float, default=0.45, help="min solid ratio for box candidates")
    parser.add_argument("--top-colors", type=int, default=5, help="auto mode: how many colors to probe")
    args = parser.parse_args()

    im = Image.open(args.image).convert("RGB")
    arr = np.asarray(im).astype(int)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]

    colors = args.color or auto_colors(arr, args.background, args.top_colors)
    results = []
    for hexv in colors:
        tr, tg, tb = (int(hexv.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        tol = args.tolerance
        mask = (abs(r - tr) < tol) & (abs(g - tg) < tol) & (abs(b - tb) < tol)
        boxes = [c for c in components(mask, args.min_area) if c["fill"] >= args.min_fill]
        if boxes:
            results.append({"hex": hexv.upper().lstrip("#"), "boxes": boxes})

    payload = {
        "image": {"path": str(args.image), "width": im.width, "height": im.height},
        "colors": results,
        "note": "Boxes are measured candidates; verify semantics (is it a card, a chip, a dashed group?) before adding to the plan.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(rr["boxes"]) for rr in results)
    print(f"{args.out}  ({total} candidate boxes across {len(results)} colors)")


if __name__ == "__main__":
    main()
