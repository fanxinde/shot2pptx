#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recognise a regular shape: say which PowerPoint preset a solid-colour region is, with its
box, rotation and handle values, before anything is traced.

Run this on EVERY solid region that looks regular (cards, pills, circles, triangles,
chevrons, arrows, stars, rings). It tries each preset of ``preset_shapes.py`` on the region,
adjusts box, rotation and handles, and prints the best matches with a ready ``plan_element``.
Trace only what it cannot match.

    python scripts/fit_shape.py work/normalized.png --color 4A71B8 --from 300,200
    python scripts/fit_shape.py work/normalized.png --color E6A190 --box 0,80,520,330 \\
        --angles 30 --out work/fits/badge.json

``--from`` is a point inside the piece (else the largest piece of that colour inside
``--box``). ``--color`` is the piece's fill colour and ``--tol`` the RGB distance up to which a
pixel still counts as that colour (JPEG noise; default 40). Coverage is measured against the
background colour around the piece, so no tolerance has to be tuned for the edges.
``--angles`` lists clockwise rotations to try (default: every 5 degrees, then refined).

How it decides
--------------
Two errors are kept apart, in px of the piece:
  spill  model pixels that stick out of the piece      -> the preset (or its size) is wrong
  gap    piece pixels the model does not cover         -> the preset is too small / wrong
``use`` is printed when spill and gap are both within tolerance; with several such presets
the simplest one is taken. Pixels the model covers that are knocked out of the piece by its
own label text are reported as ``covered`` and do not count.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preset_shapes as ps  # noqa: E402

import cv2  # noqa: E402
from PIL import Image  # noqa: E402


BACKGROUND = (255.0, 255.0, 255.0)


def pick_piece(rgb: np.ndarray, color: Sequence[float], tol: float,
               from_pt: Optional[Tuple[int, int]], box: Optional[Tuple[int, int, int, int]]):
    """Boolean mask of one connected piece of ``color`` (the one at ``from_pt``, else the largest
    inside ``box``); pixels within the RGB distance ``tol`` of the colour count as the piece."""
    d = np.sqrt(((rgb.astype(np.float32) - np.array(color, np.float32)) ** 2).sum(2))
    lab_n, lab = cv2.connectedComponents((d <= tol).astype(np.uint8), connectivity=8)
    n = int(lab_n)
    if n <= 1:
        return None
    if from_pt is not None:
        x, y = from_pt
        k = int(lab[min(y, lab.shape[0] - 1), min(x, lab.shape[1] - 1)])
        if not k:                               # the point is on knocked-out label text: the nearest piece
            best = None
            for v in range(1, n):
                ys, xs = np.nonzero(lab == v)
                dist = float(np.hypot(xs - x, ys - y).min())
                if best is None or dist < best[0]:
                    best = (dist, v)
            k = best[1]
    else:
        m = lab > 0
        if box is not None:
            x0, y0, x1, y1 = box
            inside = np.zeros_like(m)
            inside[max(y0, 0):y1, max(x0, 0):x1] = True
            m &= inside
        k = max(range(1, n), key=lambda v: int(((lab == v) & m).sum()))
    return lab == k


def soft_mask(rgb: np.ndarray, choice: np.ndarray, color: Sequence[float], pad: int = 4):
    """(coverage, x0, y0, background, other-coloured) around the piece: how much of each pixel is ``color``.

    A pixel on the edge of the piece is a mix of the fill colour and the background colour;
    its coverage is where it lies on the line between the two (0..1, clipped). Pixels that are
    not on that line at all (label text, an outline of another colour) get 0. ``background``
    is the median colour of a ring around the piece, so the measure also works on tinted paper.
    This is what makes the fit unbiased: a colour *distance* stretched to 0..1 is not a
    coverage (it reads the piece about 0.3 px larger than it is).
    """
    ys, xs = np.nonzero(choice)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    H, W = choice.shape
    x0, y0, x1, y1 = max(bx0 - pad, 0), max(by0 - pad, 0), min(bx1 + pad, W), min(by1 + pad, H)
    ex0, ey0, ex1, ey1 = max(bx0 - 8, 0), max(by0 - 8, 0), min(bx1 + 8, W), min(by1 + 8, H)
    ring = np.ones((ey1 - ey0, ex1 - ex0), bool)
    ring[by0 - ey0:by1 - ey0, bx0 - ex0:bx1 - ex0] = False
    bg = np.median(rgb[ey0:ey1, ex0:ex1][ring].astype(float), axis=0) if ring.any() else np.array(BACKGROUND)
    col = np.array(color, float)
    u = col - bg
    if float(np.linalg.norm(u)) < 24.0:              # no measurable contrast to the ring: assume white paper
        bg = np.array(BACKGROUND)
        u = col - bg
    p = rgb[y0:y1, x0:x1].astype(float) - bg
    raw = (p * u).sum(2) / float((u * u).sum())
    darker = raw > 1.0 + max(6.0, 0.2 * float(np.linalg.norm(u))) / float(np.linalg.norm(u))   # an outline of a darker shade
    c = np.clip(raw, 0.0, 1.0)
    off = p - c[..., None] * u                 # the part the mix of the two colours cannot explain
    other = darker | (np.sqrt((off * off).sum(2)) > max(30.0, 0.45 * float(np.linalg.norm(u))))
    c[other] = 0.0
    # a blend of the paper and a darker outline can lie on the same line as the fill and look exactly
    # like it: such a pixel sits outside the outline, cut off from the solid fill, so it is not the
    # piece but part of the outline
    core = cv2.erode((c >= 0.9).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    if core.any():                              # a fringe one or two pixels wide has no such pixel
        labels = cv2.connectedComponents(((c >= 0.05) & ~other).astype(np.uint8), connectivity=8)[1]
        c[(labels > 0) & ~np.isin(labels, np.unique(labels[core]))] = 0.0
    keep = cv2.dilate(choice.astype(np.uint8), np.ones((2 * pad + 1, 2 * pad + 1), np.uint8))[y0:y1, x0:x1]
    return c * keep, int(x0), int(y0), bg, (other & keep.astype(bool)).astype(np.uint8)


def _sharpen(poly: np.ndarray, most: float = 2.5) -> np.ndarray:
    """Pointed corners of a polygon traced along pixel centres, pushed out to where they really are.

    Of a wedge narrower than about 80 degrees the last pixel centre that is still inside lies up to a
    pixel or more away from the point (and the polygon was simplified by half a pixel more), so the
    point is rebuilt from the two edges that meet there."""
    pts = poly.astype(float)
    n = len(pts)
    out = pts.copy()
    if n < 3:
        return out
    area = 0.5 * float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    sense = 1.0 if area >= 0.0 else -1.0
    for i in range(n):
        a, b = pts[i] - pts[i - 1], pts[(i + 1) % n] - pts[i]
        la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        if la < 3.0 or lb < 3.0:
            continue
        ua, ub = a / la, b / lb
        if (ua[0] * ub[1] - ua[1] * ub[0]) * sense <= 0.0:
            continue                               # not a point that sticks out
        half = 0.5 * math.pi - 0.5 * math.acos(float(np.clip(float(ua @ ub), -1.0, 1.0)))     # half the angle inside
        bis = ua + ub
        if half > math.radians(40.0) or float(np.linalg.norm(bis)) < 1e-6:
            continue
        out[i] = pts[i] + bis / float(np.linalg.norm(bis)) * min(most, 0.8 / math.sin(half))
    return out


def _offset(poly: np.ndarray, r: float, limit: float = 3.0) -> np.ndarray:
    """The polygon moved outwards by ``r`` px with mitred corners (clamped at ``limit`` * r).

    ``poly`` runs through the centres of the boundary pixels. ``r`` therefore has to include the
    half pixel from a centre to the edge of the region."""
    pts = poly + 0.5
    n = len(pts)
    area = 0.5 * float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    sense = 1.0 if area >= 0.0 else -1.0
    seg = np.roll(pts, -1, axis=0) - pts
    seg /= np.maximum(np.linalg.norm(seg, axis=1, keepdims=True), 1e-9)
    normals = sense * np.stack([seg[:, 1], -seg[:, 0]], axis=1)          # outward
    out = []
    for i in range(n):
        n1, n2 = normals[i - 1], normals[i]
        det = n1[0] * n2[1] - n1[1] * n2[0]
        if abs(det) < 1e-6:
            out.append(pts[i] + r * n1)
            continue
        rhs = np.array([float(pts[i] @ n1), float(pts[i] @ n2)]) + r
        q = np.linalg.solve(np.array([[n1[0], n1[1]], [n2[0], n2[1]]]), rhs)
        far = q - pts[i]
        reach = float(np.linalg.norm(far))
        if reach > limit * r:
            q = pts[i] + far * (limit * r / reach)
        out.append(q)
    return np.array(out)


def with_outline(soft: np.ndarray, foreign: np.ndarray):
    """(coverage, other-coloured, half the outline width): the piece with its outline, or unchanged.

    A shape drawn with an outline shows only the fill between the strokes, and that inner region is not
    similar to the shape (a thin shaft loses far more of its height than a wide head). The shape's own
    boundary runs through the middle of the stroke, so an outline that goes all the way round the piece
    is added back at half its width. Text touching the piece from outside covers only a small part of
    its boundary and is left alone."""
    fill = soft >= 0.5
    if not foreign.any():
        return soft, foreign, 0.0
    kernel = np.ones((3, 3), np.uint8)
    band0 = fill.copy()
    for _ in range(6):                       # outline pixels within 6 px of the fill, joined to it
        band0 = cv2.dilate(band0.astype(np.uint8), kernel) > 0
        band0 &= ~_enclosed(fill)
    band = band0 & (foreign > 0) & ~fill
    if not band.any():
        return soft, foreign, 0.0
    # a JPEG often whitens the fill right next to a dark stroke; whatever the fill and its outline
    # enclose is the inside of the piece, whether or not it still has the fill colour
    hidden = _enclosed(band | fill) & ~band & (soft < 0.05)        # only pixels that look like paper
    soft = np.where(hidden, 1.0, soft)
    fill = soft >= 0.5
    fine = np.kron(fill.astype(np.uint8), np.ones((8, 8), np.uint8))
    contours = cv2.findContours(fine, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)[0]
    edge = np.zeros(fill.shape, bool)
    for c in contours:
        edge[c[:, 0, 1] // 8, c[:, 0, 0] // 8] = True
    joined = cv2.dilate(band.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0     # a blended pixel may lie between
    # straight edges come out straight: a polygon that still followed the pixel stairs would get a
    # little spike at every step, and its length is not the outline's
    edges = [cv2.approxPolyDP(c, 0.45, True)[:, 0, :].astype(float)
             for c in cv2.findContours(fill.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]]
    length = float(sum(np.linalg.norm(np.roll(e, -1, axis=0) - e, axis=1).sum() for e in edges if len(e) >= 2))
    if length <= 0.0 or (joined & edge).sum() < 0.6 * edge.sum():
        return soft, foreign, 0.0
    half = float(band.sum()) / (2.0 * length)        # the band lies on both sides of the boundary
    # the fill grown by ``half``: a pointed tip stays pointed, as a drawn outline does (growing by a
    # disc would round the tips off and make the fit shrink the shape to match)
    polys = [np.round(_offset(_sharpen(e), half + 0.5) * 8.0 - 0.5).astype(np.int32) for e in edges if len(e) >= 3]
    grown = np.zeros((fill.shape[0] * 8, fill.shape[1] * 8), np.uint8)
    if polys:
        cv2.fillPoly(grown, polys, 1, lineType=cv2.LINE_8, shift=0)
    h, w = fill.shape
    cover = grown.reshape(h, 8, w, 8).astype(float).mean(axis=(1, 3))
    cover = np.maximum(cover, soft)
    foreign = foreign.copy()
    foreign[cover >= 0.5] = 0
    return cover, foreign, half


def _enclosed(mask: np.ndarray) -> np.ndarray:
    """Pixels outside ``mask`` that the mask surrounds (label text, an icon printed on the piece):
    a model covering them is right, so they must not count as sticking out."""
    padded = np.pad((~mask).astype(np.uint8), 1, constant_values=1)
    flood = padded.copy()
    cv2.floodFill(flood, np.zeros((flood.shape[0] + 2, flood.shape[1] + 2), np.uint8), (0, 0), 2)
    return (flood == 1)[1:-1, 1:-1]                # still 1 = outside the mask and not reached from the border


class Fitter:
    """Scores presets against one (turned upright) soft mask.

    Everything is evaluated on a window around the piece (its hard mask plus 8 px), so a
    turned copy on its large canvas costs no more than the piece itself.
    """

    FINE = 8       # raster scale of the coverage (precise mode)
    COARSE = 2     # raster scale of the boolean model (robust mode)

    def __init__(self, soft: np.ndarray, foreign: Optional[np.ndarray] = None, margin: int = 8):
        soft = soft.astype(float)
        mask = soft >= 0.5
        self.full_h, self.full_w = mask.shape
        ys, xs = np.nonzero(mask)
        x0, y0 = max(int(xs.min()) - margin, 0), max(int(ys.min()) - margin, 0)
        x1, y1 = min(int(xs.max()) + margin + 1, self.full_w), min(int(ys.max()) + margin + 1, self.full_h)
        self.ox, self.oy = x0, y0                       # window origin in the canvas
        # enclosed gaps count as covered, but only those printed in another colour (a label); an
        # enclosed gap that shows the background is a real hole (a ring) and stays empty
        other = np.ones_like(mask) if foreign is None else foreign
        self.holes = _enclosed(mask[y0:y1, x0:x1]) & other[y0:y1, x0:x1].astype(bool)
        self.soft = np.where(self.holes, 1.0, soft[y0:y1, x0:x1])
        self.mask = self.soft >= 0.5
        self.h, self.w = self.mask.shape
        self.area = float(soft.sum())
        self.small = min(self.h, self.w) < 14
        self.kernel = np.ones((3, 3), np.uint8)
        self.mask_in = self.mask if self.small else cv2.erode(self.mask.astype(np.uint8), self.kernel).astype(bool)

    def _rings(self, el: Dict, scale: int) -> list:
        """Outline rings on the raster grid. Plan px are pixel *corners* (pixel i = [i, i+1),
        like SVG and PPT); the raster has ``scale`` cells to a pixel and cell j covers
        [j, j + 1) around its centre at integer coordinates, hence the half-cell shift; the
        window origin is subtracted. The shift is half a *cell*, not half a pixel: with half a
        pixel every fitted box comes out 0.44 px up and to the left of the piece."""
        rings = []
        for ring in ps.outline(el):
            pts = np.round((np.asarray(ring) - np.array((self.ox, self.oy))) * scale - 0.5).astype(np.int32)
            if len(pts) >= 3:
                rings.append(pts)
        return rings

    def _coverage(self, el: Dict, scale: int) -> Optional[np.ndarray]:
        rings = self._rings(el, scale)
        if not rings:
            return None
        canvas = np.zeros((self.h * scale, self.w * scale), np.uint8)
        cv2.fillPoly(canvas, rings, 255)                # even-odd: holes stay empty
        if scale == 1:
            return canvas.astype(float)
        return cv2.resize(canvas, (self.w, self.h), interpolation=cv2.INTER_AREA).astype(float) / 255.0

    def model(self, el: Dict) -> Optional[np.ndarray]:
        """0..1 area coverage of the preset per pixel. With the half-pixel shift no sample lies on
        an edge whose coordinate is a multiple of 1/8 px (the usual case in a screenshot), which
        ``fillPoly`` at pixel centres would count as a whole extra half pixel."""
        return self._coverage(el, self.FINE)

    def hard(self, el: Dict) -> Optional[np.ndarray]:
        """Fast boolean raster for the coarse steps (eroded masks, where pixel rules do not matter)."""
        cov = self._coverage(el, self.COARSE)
        return None if cov is None else cov >= 0.5

    def errors(self, el: Dict, precise: bool = False) -> Tuple[float, float, float]:
        """(spill px, gap px, knocked-out px).

        Robust mode (``precise`` False) compares hard masks eroded by 1 px, so edge rasterising and
        +-0.5 px offsets do not count while the search moves in coarse steps. Precise mode
        weighs the coverages at full resolution: its minimum is the exact box.
        """
        if not precise:
            m = self.hard(el)
            if m is None:
                return float("inf"), float("inf"), 0.0
            m_in = m if self.small else cv2.erode(m.astype(np.uint8), self.kernel).astype(bool)
            spill = float((m_in & ~self.mask).sum())
            gap = float((self.mask_in & ~m).sum())
            knock = float((m & self.holes).sum())
            return spill, gap, knock
        cov = self.model(el)
        if cov is None:
            return float("inf"), float("inf"), 0.0
        return float((cov * (1.0 - self.soft)).sum()), float((self.soft * (1.0 - cov)).sum()), 0.0

    def score(self, el: Dict, precise: bool = False) -> float:
        spill, gap, _ = self.errors(el, precise)
        return spill + gap


def _el(name: str, box4: Sequence[float], adj: Sequence[float]) -> Dict:
    l, t, r, b = box4
    return {"type": "rect", "shape": name, "x": l, "y": t, "w": r - l, "h": b - t, "adj": [float(a) for a in adj]}


def _descend(score, start: Sequence[float], steps: Sequence[float], clipped: bool = False):
    """Coordinate descent on a list of numbers (each one clamped to 0..1 when ``clipped``)."""
    cur, best = list(start), score(list(start))
    for step in steps:
        improved = True
        while improved:
            improved = False
            for i in range(len(cur)):
                for v in (cur[i] - step, cur[i] + step):
                    if clipped:
                        v = min(max(v, 0.0), 1.0)
                    trial = list(cur)
                    trial[i] = v
                    e = score(trial)
                    if e < best - 1e-9:
                        cur, best, improved = trial, e, True
    return cur, best


def _valid_box(b: Sequence[float]) -> bool:
    return b[2] - b[0] > 2 and b[3] - b[1] > 2


def fit_preset(f: Fitter, name: str, box4: Sequence[float], quick: bool = False):
    """Coarse fit of one preset on the turned copy: handles and box in robust steps.
    (robust error, box, handles); ``quick`` only scores the default handles on ``box4``."""
    defaults = list(ps.PRESETS[name]["adj"])
    if quick:
        adj = defaults
        return f.score(_el(name, box4, adj)), tuple(box4), list(adj)
    adj, _ = _descend(lambda a: f.score(_el(name, box4, a)), defaults, (0.1, 0.05), clipped=True)
    box = list(box4)
    box, _ = _descend(lambda b: f.score(_el(name, b, adj)) if _valid_box(b) else float("inf"), box, (1.0, 0.5, 0.25))
    adj, _ = _descend(lambda a: f.score(_el(name, box, a)), adj, (0.02, 0.01), clipped=True)
    return f.score(_el(name, box, adj)), tuple(box), adj


def _canonical(score, adj: Sequence[float], defaults: Sequence[float]) -> Tuple[float, List[float]]:
    """Handles as close to the preset's defaults as the fit allows -> (error, handles).

    Past a limit a handle stops changing the shape (PowerPoint pins it: a chevron whose notch
    reached half the width, an arrow whose shaft fills the box), and the descent then stops anywhere
    on that plateau. Walking towards the default while the error does not grow reports the natural
    value instead of an arbitrary one, and prints no ``adj`` at all when the defaults fit as well.
    """
    adj = list(adj)
    best = score(adj)
    for j, default in enumerate(defaults):
        step = 0.005 if default > adj[j] else -0.005
        while abs(default - adj[j]) > 1e-9:
            trial = list(adj)
            trial[j] = default if abs(default - adj[j]) <= 0.005 + 1e-9 else adj[j] + step
            e = score(trial)
            if e > best + 1e-9:
                break
            adj, best = trial, min(e, best)
    return best, adj


def _edge_angles(small: np.ndarray, limit: int = 4) -> List[float]:
    """Clockwise directions (deg) of the piece's longest straight edges (candidates for --angles)."""
    cnts, _ = cv2.findContours((small >= 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return []
    poly = cv2.approxPolyDP(max(cnts, key=cv2.contourArea), 1.0, True).reshape(-1, 2).astype(float)
    per = float(np.sum(np.hypot(*(np.roll(poly, -1, 0) - poly).T)))
    out = []
    for p, q in zip(poly, np.roll(poly, -1, 0)):
        if float(np.hypot(*(q - p))) < 0.14 * per:
            continue
        ang = float(np.degrees(np.arctan2(q[1] - p[1], q[0] - p[0]))) % 180.0
        if not any(abs(((ang - a + 90.0) % 180.0) - 90.0) < 2.5 for a in out):
            out.append(ang)
    return out[:limit]


def main() -> int:
    ap = argparse.ArgumentParser(description="Recognise a regular shape in a solid-colour region")
    ap.add_argument("image", type=Path)
    ap.add_argument("--color", required=True, help="fill colour of the piece, RRGGBB")
    ap.add_argument("--from", dest="from_pt", default=None, help="x,y inside the piece")
    ap.add_argument("--box", default=None, help="x0,y0,x1,y1: the piece is the largest one of that colour in here")
    ap.add_argument("--tol", type=float, default=40.0, help="max RGB distance from --color that still belongs to the piece (default 40)")
    ap.add_argument("--angles", default="", help="clockwise rotations to try, e.g. 0,30,45 (default: automatic)")
    ap.add_argument("--shapes", default=None, help="only try these presets (comma separated)")
    ap.add_argument("--out", type=Path, default=None, help="write the result JSON here")
    a = ap.parse_args()

    rgb = np.asarray(Image.open(a.image).convert("RGB"))
    color = tuple(int(a.color[i:i + 2], 16) for i in (0, 2, 4))
    tol = float(a.tol)
    pnl = lambda s: tuple(int(float(v)) for v in s.split(","))
    from_pt = pnl(a.from_pt) if a.from_pt else None
    box = pnl(a.box) if a.box else None
    # a near-white fill on white paper: the tolerance must not reach the paper itself
    d_white = float(np.sqrt(((255.0 - np.array(color, float)) ** 2).sum()))
    if d_white < 160.0:
        tol = min(tol, max(6.0, d_white - 10.0))
    choice = pick_piece(rgb, color, tol, from_pt, box)
    if choice is None or int(choice.sum()) < 12:
        print("no piece of that colour found (check --color and --tol)")
        return 2
    full, x0, y0, bg, foreign = soft_mask(rgb, choice, color)
    x1, y1 = x0 + full.shape[1], y0 + full.shape[0]
    solid = full >= 0.99
    med = np.median(rgb[y0:y1, x0:x1][solid], axis=0) if solid.any() else np.array(color, float)
    hexcol = "".join(f"{int(round(v)):02X}" for v in med)

    # the working copy stays small; ``k`` maps working px back to image px
    k = 1.0 if max(x1 - x0, y1 - y0) <= 220 else max(x1 - x0, y1 - y0) / 220.0
    small = cv2.resize(full, (max(2, int(round((x1 - x0) / k))), max(2, int(round((y1 - y0) / k)))),
                       interpolation=cv2.INTER_AREA)
    foreign = cv2.resize(foreign, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
    small, foreign, outline_half = with_outline(small, foreign)
    if a.angles.strip() and a.angles.strip() != "auto":
        angles = [float(v) % 360.0 for v in a.angles.split(",") if v.strip()]
    else:
        # the whole circle in 5-degree steps (refined later) plus the exact directions of the
        # piece's own straight edges and their quarter turns
        cands = {round(float(v), 3) for v in np.arange(0.0, 360.0, 5.0)}
        for e in _edge_angles(small):
            cands |= {round((e + q) % 360.0, 3) for q in (0.0, 90.0, 180.0, 270.0)}
        angles = sorted(cands)

    names = ps.fit_names()
    if a.shapes:
        want = [ps.canonical(v.strip()) for v in a.shapes.split(",") if v.strip()]
        names = [v for v in want if v in ps.PRESETS]
        if not names:
            print("none of --shapes is a preset")
            return 2

    turned: Dict[float, tuple] = {}
    # a turned copy goes onto a canvas as large as the crop's diagonal, so no corner is cut off
    side = int(math.ceil(math.hypot(small.shape[1], small.shape[0]))) + 8
    half = (small.shape[1] - 1) / 2.0, (small.shape[0] - 1) / 2.0
    shift = (side / 2.0 - half[0], side / 2.0 - half[1])
    orig = Fitter(small, foreign)                 # the piece as it is: every candidate is finally scored here

    def upright(deg: float):
        """(fitter, hard box, mapping back) of the piece turned upright by ``deg`` degrees clockwise."""
        key = round(deg % 360.0, 4)
        if key not in turned:
            M = cv2.getRotationMatrix2D(half, deg, 1.0)
            M[0, 2] += shift[0]           # whole pixels: an un-rotated copy stays bit-exact
            M[1, 2] += shift[1]
            rot = cv2.warpAffine(small, M, (side, side), flags=cv2.INTER_LINEAR, borderValue=0)
            ry, rx = np.nonzero(rot >= 0.5)
            if len(rx) < 12:
                turned[key] = None
            else:
                turned[key] = (Fitter(rot, cv2.warpAffine(foreign, M, (side, side), flags=cv2.INTER_NEAREST, borderValue=0)), (float(rx.min()), float(ry.min()), float(rx.max()) + 1.0, float(ry.max()) + 1.0),
                               cv2.invertAffineTransform(M))
        return turned[key]

    def finalise(name: str, plan4: Sequence[float], deg: float, adj: Sequence[float], thorough: bool = False) -> dict:
        """Score a candidate on the piece itself, not on its turned copy.

        The turned copy is interpolated (its edges are softened), so it is only used to estimate the
        box; the model is then turned back by ``deg`` and polished against the un-blurred piece,
        which is what makes an upright shape score better at 0 than at +-1 degree.
        ``plan4`` is (x, y, w, h) in image px of the un-rotated box.
        """
        p, a = list(plan4), list(adj)
        defaults = list(ps.PRESETS[name]["adj"])

        def el(pp, aa):                       # image px -> working px of the un-rotated crop
            return {"shape": name, "x": (pp[0] - x0) / k, "y": (pp[1] - y0) / k, "w": pp[2] / k, "h": pp[3] / k,
                    "rot": deg, "adj": aa}

        def box_ok(pp):
            return pp[2] > 2.0 * k and pp[3] > 2.0 * k

        def polish(p0, a0):
            """Coordinate descent of box edges and handles; a local optimum, so it is run from
            several starting points and the best one is kept."""
            p, a = list(p0), list(a0)
            for _ in range(2):
                p, _ = _descend(lambda q: orig.score(el(q, a), True) if box_ok(q) else float("inf"), p,
                                (1.0 * k, 0.5 * k, 0.25 * k, 0.125 * k))
                a, _ = _descend(lambda b: orig.score(el(p, b), True), a, (0.02, 0.01, 0.005), clipped=True)
            return (orig.score(el(p, a), True), p, a)

        e0, p, a = polish(p, a)
        if thorough:                             # the rivals: also from boxes shifted along each edge
            d = 0.75 * k
            for sx, sy in ((d, 0.0), (-d, 0.0), (0.0, d), (0.0, -d)):
                e1, p1, a1 = polish([p[0] + sx, p[1] + sy, p[2] - 2 * sx, p[3] - 2 * sy], a)
                if e1 < e0:
                    e0, p, a = e1, p1, a1
        err, a = _canonical(lambda b: orig.score(el(p, b), True), a, defaults)
        # the same shape, shown with the smallest turn: a quarter turn only swaps the sides of the box
        # (it is taken about the box centre, as every turn is), so 110 x 70 at 110 degrees is
        # 70 x 110 at 20 degrees and reads far better in a plan
        turned_by = deg % 360.0
        quarters = int(math.floor(turned_by / 90.0))
        box = tuple(p)
        if quarters % 2:
            cx, cy = p[0] + p[2] / 2.0, p[1] + p[3] / 2.0
            box = (cx - p[3] / 2.0, cy - p[2] / 2.0, p[3], p[2])
        return {"shape": name, "prst": ps.mso_shape(name).xml_value, "rot": turned_by - 90.0 * quarters, "adj": a,
                "box": box, "err": err * k * k, "found": deg % 360.0,
                "spill": orig.errors(el(p, a))[0] * k * k, "gap": orig.errors(el(p, a))[1] * k * k,
                "knock": orig.errors(el(p, a))[2] * k * k, "area": orig.area * k * k}

    def try_angle(deg: float, names: Sequence[str], quick: bool = False, thorough: bool = False) -> list:
        """Coarse fits at one angle (``quick``: default handles only) or the final candidates."""
        up = upright(deg)
        if up is None:
            return []
        f, b4, inv = up
        out = []
        for name in names:
            err, bb, adj = fit_preset(f, name, b4, quick)
            if quick:
                spill, gap, knock = f.errors(_el(name, bb, adj))
                out.append({"shape": name, "rot": deg % 360.0, "adj": adj, "err": err * k * k,
                            "spill": spill * k * k, "gap": gap * k * k, "knock": knock * k * k, "area": f.area * k * k})
                continue
            cx = inv[0, 0] * (bb[0] + bb[2]) / 2.0 + inv[0, 1] * (bb[1] + bb[3]) / 2.0 + inv[0, 2]
            cy = inv[1, 0] * (bb[0] + bb[2]) / 2.0 + inv[1, 1] * (bb[1] + bb[3]) / 2.0 + inv[1, 2]
            hw, hh = (bb[2] - bb[0]) / 2.0 * k, (bb[3] - bb[1]) / 2.0 * k
            out.append(finalise(name, (k * cx + x0 - hw, k * cy + y0 - hh, 2 * hw, 2 * hh), deg % 360.0, adj, thorough))
        return out

    order = {n: i for i, n in enumerate(names)}
    rank = lambda r: (round(r["err"], 1), order.get(r["shape"], 99))
    # stage 1: default handles on the hard box (one scoring per preset and angle), all presets,
    # the whole circle in 5-degree steps plus the exact directions of the piece's straight edges
    rough = sorted((r for deg in angles for r in try_angle(deg, names, quick=True)), key=rank)
    if not rough:
        print("no preset could be fitted")
        return 2
    area0 = rough[0]["area"]
    good = lambda r: r["spill"] <= max(3.0 * k * k, 0.004 * area0) and r["gap"] <= max(4.0 * k * k, 0.02 * area0)

    # stage 2: the real fit, best candidates first, until one is clearly good and its rivals are done
    results, seen = [], set()
    for r in rough:
        if (r["rot"], r["shape"]) in seen:
            continue
        seen.add((r["rot"], r["shape"]))
        results += try_angle(r["rot"], [r["shape"]])
        if (good(min(results, key=rank)) and len(seen) >= 10) or len(seen) >= 36:
            break
    # the rivals of the winner: the same angle for the simplest presets, so that a tie can go to
    # the simplest one; then the other angles of the winning preset (upright often fits best)
    win0 = min(results, key=rank)
    for name in names[:10]:
        if (win0["rot"], name) not in seen:
            seen.add((win0["rot"], name))
            results += try_angle(win0["rot"], [name])
    for deg in (0.0, 90.0, 180.0, 270.0):
        if (deg, win0["shape"]) not in seen and len(seen) < 40:
            seen.add((deg, win0["shape"]))
            results += try_angle(deg, [win0["shape"]])

    # stage 3: the rotation is only known to 5 degrees -> refine it for the best preset. Candidates
    # are scored on the un-blurred piece, so a margin of a few px2 keeps small flats from moving a
    # shape that is upright already.
    for step in (2.5, 1.5, 1.0, 0.5, 0.2, 0.1):
        base = min(results, key=rank)
        for d in (-step, step):
            key = (round(base["rot"] + d, 4) % 360.0, base["shape"])
            if key in seen:
                continue
            seen.add(key)
            for r in try_angle(base["rot"] + d, [base["shape"]]):
                if r["err"] < base["err"] - max(3.0 * k * k, 0.001 * base["area"]) or not good(base):
                    results.append(r)

    slack = max(8.0 * k * k, 0.002 * min(r["area"] for r in results))
    # stage 4: the serious rivals are polished again from several starting points. The descent
    # is local and that is what tells apart shapes whose outlines are almost the same.
    near0 = min(results, key=rank)["err"]
    near_slack = max(8.0 * k * k, 0.002 * min(r["area"] for r in results))
    rivals = sorted((r for r in results if r["err"] <= near0 + 6.0 * near_slack), key=rank)[:8]
    for r in rivals:
        again = finalise(r["shape"], r["box"], r["rot"], r["adj"], True)
        if again["err"] <= r["err"]:
            results[results.index(r)] = again

    per_shape: Dict[str, dict] = {}
    # a tie between equal fits goes to the quarter turn, then to the un-rotated shape (a pill is
    # not reported as turned by 270 degrees, a down arrow not as a right arrow turned by 90)
    def turn_pref(r):
        deg = round(r.get("found", r["rot"]), 1) % 360.0
        return (deg % 90.0 != 0.0, deg != 0.0)

    def beats(r, old) -> bool:
        """``r`` replaces ``old`` (same preset): clearly better, or as good and better turned."""
        if rank(r)[0] < rank(old)[0] - slack:
            return True
        return rank(r)[0] <= rank(old)[0] + slack and turn_pref(r) < turn_pref(old)

    for r in results:                         # the best rotation of each preset
        old = per_shape.get(r["shape"])
        if old is None or beats(r, old):
            per_shape[r["shape"]] = r
    ranked = sorted(per_shape.values(), key=lambda r: (rank(r), turn_pref(r)))
    close = [r for r in ranked if r["err"] <= ranked[0]["err"] + slack]
    win = min(close, key=lambda r: (turn_pref(r), order.get(r["shape"], 99)))   # a tie: un-rotated, then simplest
    tol_spill, tol_gap = max(3.0 * k * k, 0.004 * win["area"]), max(4.0 * k * k, 0.02 * win["area"])
    if outline_half > 0.0:      # the middle of a stroke can only be located to about an eighth of a pixel
        tol_spill = max(tol_spill, 0.12 * 2.0 * (win["box"][2] + win["box"][3]))
    usable = win["spill"] <= tol_spill and win["gap"] <= tol_gap

    print(f"piece: {win['area']:.0f} px, colour #{hexcol}; {len(names)} presets, {len(angles)} candidate rotations")
    if outline_half > 0.0:
        print(f"outline: about {2.0 * outline_half * k:.1f} px wide; the box below runs through the middle of it "
              f"(add stroke and stroke_width from the measured outline colour)")
    for r in ranked[:5]:
        note = f"   covered={100.0 - 100.0 * r['knock'] / r['area']:.1f}%" if r["knock"] > 4 * k * k else ""
        print(f"  {r['shape']:16s} ({r['prst']:12s}) rot={r['rot']:6.1f}  spill={r['spill']:7.1f} px  gap={r['gap']:7.1f} px{note}")
    plan_el = {
        "id": "shape_01", "type": "rect", "shape": win["shape"],
        "x": round(win["box"][0], 2), "y": round(win["box"][1], 2),
        "w": round(win["box"][2], 2), "h": round(win["box"][3], 2),
        "fill": "#" + hexcol, "z": 1, "editability": "editable",
    }
    if round(win["rot"], 2) % 360.0:
        plan_el["rot"] = round(win["rot"], 2)
    if win["adj"] != list(ps.PRESETS[win["shape"]]["adj"]):
        plan_el["adj"] = [round(v, 4) for v in win["adj"]]

    if usable:
        ties = [r["shape"] for r in close if r["shape"] != win["shape"]]
        note = f" (equally good: {', '.join(ties[:4])})" if ties else ""
        print(f"use: {win['shape']}  spill {win['spill']:.1f} / {tol_spill:.1f} px, gap {win['gap']:.1f} / {tol_gap:.1f} px{note}")
        print("plan_element: " + json.dumps(plan_el, ensure_ascii=False))
    else:
        print(f"no preset is close enough (best {win['shape']}: spill {win['spill']:.1f} / {tol_spill:.1f} px, "
              f"gap {win['gap']:.1f} / {tol_gap:.1f} px)")
        print("It may be a ring / arc sector (fit_arc_shape.py), a cropped or merged shape, art with free curves, "
              "or a non-uniform fill (gradient, texture); otherwise trace it with a few anchors.")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"image": str(a.image), "color": a.color, "hex": hexcol, "usable": usable,
                                     "plan_element": plan_el if usable else None, "candidates": ranked, "every_fit": sorted(results, key=rank)},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if usable else 1


if __name__ == "__main__":
    sys.exit(main())
