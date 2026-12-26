#!/usr/bin/env python3
"""Batch zoom tiles with coordinate rulers for text verification.

Splits the normalized image into horizontal bands (or explicit regions) and
saves enlarged crops with a pixel-coordinate grid overlay, so every piece of
text can be read with image evidence and every measurement is programmatic,
not eyeballed. Eliminates the back-and-forth of ad-hoc cropping.

Output: one PNG per band/region, named ``tile_<name>.png`` in --out-dir.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def draw_ruler(img: Image.Image, scale: float, step: int = 25) -> Image.Image:
    d = ImageDraw.Draw(img)
    w, h = img.size
    for gx in range(0, int(w / scale) + 1, step):
        major = gx % (step * 4) == 0
        d.line([(gx * scale, 0), (gx * scale, h)], fill=(0, 170, 0) if major else (120, 230, 120), width=2 if major else 1)
        if major:
            d.text((gx * scale + 2, 2), str(gx), fill=(0, 120, 0))
    for gy in range(0, int(h / scale) + 1, step):
        major = gy % (step * 4) == 0
        d.line([(0, gy * scale), (w, gy * scale)], fill=(0, 170, 0) if major else (120, 230, 120), width=2 if major else 1)
        if major:
            d.text((2, gy * scale + 2), str(gy), fill=(0, 120, 0))
    return img


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path, help="normalized source image")
    parser.add_argument("--out-dir", type=Path, default=Path("work/tiles"))
    parser.add_argument("--scale", type=float, default=3.0, help="enlargement factor")
    parser.add_argument("--bands", type=int, default=5, help="number of horizontal bands with overlap")
    parser.add_argument("--overlap", type=int, default=12, help="band overlap in source pixels")
    parser.add_argument("--regions", type=str, default=None,
                        help="explicit regions instead of bands: 'name:x0,y0,x1,y1;name2:...' (source px)")
    parser.add_argument("--ruler", action="store_true", default=True)
    parser.add_argument("--no-ruler", dest="ruler", action="store_false")
    parser.add_argument("--manifest", action="store_true", help="write tiles_manifest.json")
    args = parser.parse_args()

    im = Image.open(args.image).convert("RGB")
    W, H = im.size
    args.out_dir.mkdir(parents=True, exist_ok=True)

    regions: list[tuple[str, int, int]] = []
    if args.regions:
        for part in args.regions.split(";"):
            name, coords = part.split(":")
            x0, y0, x1, y1 = (int(v) for v in coords.split(","))
            crop = im.crop((x0, y0, x1, y1))
            big = crop.resize((int(crop.width * args.scale), int(crop.height * args.scale)), Image.LANCZOS)
            if args.ruler:
                big = draw_ruler(big, args.scale)
            big.save(args.out_dir / f"tile_{name}.png")
            regions.append((name, y0, y1))
    else:
        band_h = H // args.bands
        for i in range(args.bands):
            y0 = max(0, i * band_h - args.overlap)
            y1 = min(H, (i + 1) * band_h + args.overlap)
            crop = im.crop((0, y0, W, y1))
            big = crop.resize((int(crop.width * args.scale), int(crop.height * args.scale)), Image.LANCZOS)
            if args.ruler:
                big = draw_ruler(big, args.scale)
            name = f"band{i + 1}_y{y0}-{y1}"
            big.save(args.out_dir / f"tile_{name}.png")
            regions.append((name, y0, y1))

    if args.manifest:
        (args.out_dir / "tiles_manifest.json").write_text(json.dumps({
            "source": str(args.image), "scale": args.scale,
            "tiles": [{"file": f"tile_{n}.png", "y0": a, "y1": b} for n, a, b in regions],
        }, ensure_ascii=False, indent=1), encoding="utf-8")

    for n, a, b in regions:
        print(f"tile_{n}.png  (source y {a}-{b})")


if __name__ == "__main__":
    main()
