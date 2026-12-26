---
name: shot2pptx
version: 3.2.1
description: Convert PPT screenshots, academic images, UI mockups, and report pages into a high-fidelity SVG intermediate, then reconstruct a mixed editable PowerPoint file with SVG/PNG fallbacks, theme style injection, and programmatic analysis/QA helpers.
---

# Shot2PPT Skill（截图重绘 + 测量 + 主题注入）

Use this skill when the user wants to turn a raster image, PPT screenshot, academic figure, UI screen, poster, report page, or AI-generated PPT image into a PowerPoint file that is as editable as possible while preserving visual fidelity.

The core route is:

`source image → normalized image → measured analysis (detect + zoom) → semantic layout plan → high-fidelity SVG → editable PPTX reconstruction → raster preview QA → correction pass`

This skill is intentionally **not** a naive OCR-to-PPT workflow. It uses SVG as the stable intermediate representation because SVG can encode precise geometry, typography, image crops, vector primitives, and fallbacks before converting to Office shapes.

## Requirements & cost

**A vision-capable (multimodal) model is required** for the rebuild. Step 2 is looking at the picture — reading
stage labels and dense small text, deciding which regions are logos, measuring rules and arrows — and the QA
step is looking at `preview.png` / `qa_compare.png` again to catch a box in the wrong place. A text-only model
can still run the deliverables of an **existing** `layout_plan.json`: `plan_to_pptx.py`, `plan_to_svg.py`,
`render_preview.py` and `qa_pptx_readback.py` are plain Python, make no model calls, and reproduce the deck
from the plan.

Rough budget (measured on the repo's cases; plan chars ÷ 2.5 ≈ tokens for mixed Chinese/JSON, an image ≈
w × h ÷ 750, plus 3–12 zoom crops while measuring — estimates, not billing records):

| Page | Elements | Plan | Build from a screenshot | Re-run an existing plan |
|---|---|---|---|---|
| simple | ≤ 30 | 1.5–4.5 k | 5–15 k | 3–4 k |
| medium | 60–80 | 6–11 k | 12–25 k | 4 k |
| dense | 130–190 | 19–26 k | 40–60 k | 5 k |

Cost scales with element count, not with image size (a 2-megapixel screenshot is only ~3 k tokens), and most
of it is the plan JSON the model writes. Keep it low: edit an existing plan instead of re-planning, crop logos
as assets instead of describing them, and let `align_plots.py` / `fit_shape.py` / `snap_to_grid.py` do the
geometry instead of hand-typing coordinates.

## Output targets

Always produce, when possible (single deliverable — see Colour policy below):

1. `reconstructed.pptx` — main deliverable; editable PowerPoint, source colours reproduced 1:1 (a theme is applied only when the user asks for one).
2. `reconstruction.svg` — **standard deliverable, not just an intermediate**: vector, text-searchable, embedded assets; deliver it alongside the PPTX in every task (copy both to the delivery/output folder). The SVG must reproduce the PPTX result — both render from the same plan (and the same theme, when one is applied), and `plan_to_svg.py` self-checks font-chain/fill parity on every run.
3. `layout_plan.json` — editable semantic layout plan.
4. `assets/` — cropped image/logo/icon/screenshot regions.
5. `preview.png` + `qa_compare.png` — raster preview and side-by-side comparison (no Office needed).
6. `qa_report.md` — visual and editability assessment.
7. Optional `macros/insert_svg_fallback.bas` — VBA helper for inserting SVG or fallback objects.

Do **not** produce a second variant of the deck (themed next to faithful): one PPTX + one SVG, no variants. Intermediate artifacts stay in the work directory; only the final pair goes to the delivery location.

## Operating principle

Prioritize final usefulness, not theoretical editability.

- Convert text, headings, cards, boxes, dividers, simple charts, arrows, bullets, tables, and simple icons into editable PowerPoint elements.
- **A regular shape is always a real shape, never a traced outline.** A traced freeform keeps ±1 px mask jitter as visible kinks and reads as stiff. Every solid-colour region goes through `fit_shape.py` and every ring through `fit_arc_shape.py` (see "Native preset shapes"); if either names a preset, the plan gets that preset with its measured box, turn and handles. Trace only what no preset reproduces — callouts with bent tails, free curves, merged or cropped art, gradients — and give traced curves a few smooth anchors, never a dot-per-pixel outline. This is a standing rule for every job, not a one-off: a region is never traced just because tracing is quicker.
- **A chart is a native chart, never a picture.** A column, bar, line, area, pie, doughnut or radar chart is one `"type": "chart"` element with its data (see "Native charts"); it is never cropped into an asset, never traced, never left as an image. The data comes from the picture — printed labels first, otherwise measured (`measure_chart.py`) or estimated, and an estimate is marked `"estimated": true`. This is a standing rule for every job.
- Preserve complex photos, dense screenshots, logos, decorative illustrations, complex icons, gradients, and complicated path art as cropped image assets or SVG fallback groups.
- Never redraw a complex logo/icon if it will visibly degrade. Crop it from the source image and position it precisely.
- Never stretch text horizontally to match a screenshot. Use font size, letter spacing, box width, and line breaks instead.
- For Chinese slides, prefer legibility and correct text over forced font matching.
- **Decoration filtering**: source-image page furniture (and any clutter that is not content — stray doodles, print artefacts, pasted-in screenshot edges) — bookmark ribbons and their folded corners, page curls, background textures, watermarks, scroll/UI chrome — is NOT content. Never carry it into the plan/deliverable, even though it appears in the source. When in doubt, leave it out and note the exclusion in `qa_report.md`.
- **No superscript glyph characters** (¹²³ U+00B9/U+00B2/U+00B3 etc.) in plan text: SimHei (黑体) lacks these glyphs and PowerPoint renders tofu boxes. Rewrite as "服务1" style or plain text.
- **Colour policy — faithful 1:1 by default, theme only on request.** The deliverable reproduces the source colours exactly: keep the sampled colours in the plan, do NOT run `apply_theme_injection.py`, and do NOT pass `--theme`. Map colours onto a theme palette **only** when the user explicitly asks for a themed / restyled deck (套用主题 / 统一配色 / 用某套主题风格) or names a theme. Never theme a deck on your own initiative. When a theme is requested:
  1. After building `layout_plan.json` (and after any re-crop), run the injection script. It is a **full colour replacement onto the theme palette, ranked by area share**, governed by four rules:
     - **Rule 1 — icons and logos keep their colours.** Everything in `assets/` is left untouched (the script prints `assets kept in source colours`); only shapes and text you drew get the theme palette. Logos (`a_logo_*`, reason `logo fidelity`, or `"keep_source_color": true`) are never recoloured.
     - **Rule 2 — every colour must be a palette colour**, from `PALETTE` in `themes/report_theme.py` (39 values; rendered table in `references/palette.md`). The script verifies: `non-palette colours left in plan: none`.
     - **Rule 3 — a box takes the dark or the light ladder depending on what is inside it.** Every non-white, non-near-black colour is an identity; identities are ranked by their share of filled area in the source, largest first. Then:
       - a box that contains a picture / icon → the **light ladder** `LIGHT_PRIORITY` (lightest first: `EEF3F8 → F5F5F5 → F1F5F9 → E7ECF2 → D9E2F0 → …`), plus a `BEC0C2` stroke, so the icon art keeps its own colours on a pale surface;
       - a box with text only, and accent elements (block arrows, bullets, coloured labels that are not a box; connector lines follow Rule 4) → the **dark ladder** `KEY_PRIORITY` (`1F3864 → C9A227 → D97706 → 1F4E79 → 8A90A5 → 3B3B3B → …`);
       - an empty box → light ladder if the source tone was light, otherwise dark.
       Each ladder is consumed in rank order: the largest text-only box is `1F3864`, the largest image box is the palest light, and so on. Ladders wrap when exhausted. All four order tables live in `themes/report_theme.py` (`KEY_PRIORITY`, `LIGHT_PRIORITY`, `LINE_IMPORTANT`, `LINE_SECONDARY`); override the dark one per run with `--priority`, or any of them with a theme JSON (`priority`, `light_priority`, `line_important`, `line_secondary`).
       - Fixed roles: white → `FFFFFF`, near-black text → `1A1A1A`, near-black shapes → `3B3B3B`, gray text → `3B3B3B` / `8A90A5`.
       - Contrast guard: text, icons and small shapes that end up on a dark panel of a near-identical tone turn the theme's white; the script lists them.
       - Area is the filled area, measured for presets (`block_arc` boxes are the whole ellipse, up to 4x the sector). In a symmetric figure the two halves tie on area; put `"important": true` on the box that carries the source's emphasis so it leads the dark ladder (the ranking then says `plan hint: important`).
       - Example (three-tier flow figure, all three big boxes contain icons): main panel + flow band (53%) → `EEF3F8`, gray cards → `F5F5F5`, side panels → `F1F5F9`; accents: fee labels / block arrows / bullets (largest dark identity) → `1F3864`; logo and pictograms unchanged.
     - **Rule 4 — lines: important ones in the primary colour, secondary ones gray.** An identity made of connector lines only (bullet dots of the same colour count as part of the line) skips the dark/light ladders. Importance comes from the same size ranking as everything else — the line identity with the greatest total length is the important one and takes `1F3864`; every other line identity is secondary and takes the gray ladder `LINE_SECONDARY` (`3B3B3B → 8A90A5 → BEC0C2`, also in `themes/report_theme.py`) in order of total length. Solid vs dashed plays no part. When the diagram's meaning differs from size, mark it in the plan: `"important": true` on a line forces the primary colour, `"secondary": true` forces gray. Block arrows (filled polygon / chevron shapes) are shapes, not lines, and follow Rule 3.
       - Example: the money-flow connectors are the only line identity → important → `1F3864`; their bullet dots share the colour.
     `python scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets`
     Copy the printed ranking into `qa_report.md`.
  2. Generate all outputs with `--theme report` (fonts + gap-fill).
  Note the theming decision in `qa_report.md`. A faithful deliverable needs neither step: the plan's colours are drawn as planned.

## Theme colour injection (optional)

Nothing is applied by default: without `--theme` the plan's colours are reproduced 1:1. Built-in themes live in `themes/` (`report` — a neutral professional report style). The palette and the four colour-order ladders are in `themes/report_theme.py` (rendered table: `references/palette.md`), and `scripts/apply_theme_injection.py` maps plan colours onto them. A theme is a dataclass: add `themes/<name>_theme.py` and pass `--theme <name>`. When a theme is requested, apply it with:

```bash
python scripts/plan_to_pptx.py plan.json --theme report --out out.pptx
python scripts/plan_to_svg.py plan.json --theme report --out out.svg
python scripts/render_preview.py plan.json --theme report --out preview.png
# JSON overrides (per-project palette tweaks):
python scripts/plan_to_pptx.py plan.json --theme report --theme-file overrides.json --out out.pptx
```

Contract — **gap-fill only, never override**:

- Text without `color` → theme `ink`; without `font_family` → theme `font_cn` (CJK `a:ea` + latin `a:font_en` split on runs).
- Element `role` hints (applied only when the corresponding attribute is absent):
  - text `role=title` → `primary` + bold; `role=section` → `primary_dark` + bold;
    `role=accent` → `accent_orange`; `role=note` → `gray_mid`.
  - rect `role=panel` → `gray_bg` fill + `gray_line` stroke.
  - line `role=divider` → `accent_gold`; `role=connector` → `primary_light`.
- An element with explicit `fill`/`stroke`/`color` is rendered exactly as planned — a faithful redraw is untouched by the theme.

## Extended plan vocabulary (beyond basic shapes)

- `rect` with `"shape": "<preset>"` (+ optional `"adj"` list of 0–1 guide values, optional `"rot"` in clockwise degrees) — any preset of `preset_shapes.py` (see "Native preset shapes").
- `line` with `"route": "elbow"` — a real `bentConnector3` (the 轴形箭头连接符), not two joined straight lines: one connector shape with native tailEnd/headEnd arrowheads; optional `"adj"` (0–1) places the elbow. The SVG draws the same Z polyline and the preview the same segments.
- `line` with `"arrow_end": true` / `"arrow_start": true` — triangle arrowheads (native `tailEnd`/`headEnd`).
- `"stroke_dash": "dash" | "dot" | "sysdash" | "longdash"` on lines and shapes.
- Text boxes are built with zero internal margins; optional `"line_spacing"`.
- Tables, circles, images (cropped assets) as before.
- Shapes without a `"shadow": true` are written with no theme effect (python-pptx's default shape style carries a drop shadow; see pitfalls).

## Native preset shapes

A `rect` may carry `"shape": "<preset>"`. A supported preset becomes a real `prstGeom` in the PPTX — the shape keeps its PowerPoint name and its yellow handles; SVG and the Pillow preview draw the same geometry from `scripts/preset_shapes.py`, so all three outputs agree. `plan_to_pptx.py` warns and draws a plain rectangle for a preset that has no geometry there.

**38 presets** are in `preset_shapes.py`, each with the box `x, y, w, h`, a `stroke` and a `fill` like any rect:

- rectangles and ellipses: `rect`, `roundRect` (`adj` = corner radius / short side), `ellipse`, `donut` (`adj` = ring thickness / short side), `frame` (`adj` = border / short side), `corner`
- **Hub-and-satellite ellipse clusters** (a centre ellipse orbited by satellite ellipses inside one or two thin orbit rings — 有机硅产品矩阵 style) are ALL native: centre and satellites as `ellipse` elements fitted from each colour mask (mask extremes + row/column profiles), orbit rings as stroke-only `ellipse` elements from a conic fit on the gray-line mask, pill callout headers as `roundRect` `adj=0.5`. Never trace the cluster as one polygon and never leave it an image; callout groups keep their bullets as measured `text` lines.
- regular polygons: `triangle`, `rtTriangle`, `diamond`, `parallelogram`, `trapezoid` (`adj` = inset / short side), `pentagon`, `hexagon`, `octagon` (`adj` = corner cut / short side), `heptagon`, `decagon`, `chevron`, `homePlate` (`adj` = point length / short side)
- stars `star4` … `star32` (`adj` = inner radius / outer radius; leave it at the default unless measured), `mathPlus`
- block arrows: `leftRightArrow`, `rightArrow`, `leftArrow`, `upArrow`, `downArrow`, `upDownArrow`. `adj` is written as PowerPoint numbers it: `[shaft, head]` for the horizontal arrows = shaft height / box height and head length / short side; `upArrow` and `downArrow` take `[head, shaft]` (PowerPoint's own order for the turned arrows)
- ring sectors: `block_arc`, `pie`, `chord` — see below
- `"rot": 30` turns any preset clockwise about its box centre (`x, y, w, h` stay the box of the un-rotated shape).
- Old plan files still work: `left_right_arrow` with `shaft` / `head` in px.

`block_arc` keeps its own attributes: `x, y, w, h` is the box of the FULL ellipse, `"thickness"` in px, `"angles": [start, end]` (DrawingML: 0 = 3 o'clock, 90 = 6 o'clock, clockwise from start to end, radial ends). When the source shows straight cuts, add the measured `"cut": {"x_max": 362.46, "y_max": 316.30}` (one x cut and one y cut, their corner inside the ring's hole): the end of a radial ring tilts by a few degrees where a flat baseline or a flat centre gap is needed, so with a cut the shape is written as a custom geometry of two true `arcTo` arcs and two lines (what PowerPoint itself writes after 合并形状). `fit_arc_shape.py` prints the `cut`; take it as printed.

**Recognising a regular shape** — run `scripts/fit_shape.py` on every solid-colour region before drawing anything by hand:

```bash
python scripts/fit_shape.py work/normalized.png --color F1F1F1 --from 330,50
# --box x0,y0,x1,y1     the piece is the largest one of that colour in this window
# --shapes rect,ellipse only try these presets      --angles 0,45  only try these turns
# --out fit.json        every candidate with its errors
```

`--color` is the fill colour of the piece (as measured, see step 2) and `--from` a point inside it. It tries the 30 recognisable presets at every plausible turn, adjusts box and handles, and prints the best fits and a ready `plan_element`:

- `use: leftRightArrow …` then `plan_element: {…}` — the shape is that preset; copy the element into the plan (give it its `id`, `z`, colours; `adj` is printed only when it differs from the preset's defaults, `rot` only when it is not 0).
- `no preset is close enough (best …: spill a / b px, gap c / d px)` — it is not a preset. Rings go to `fit_arc_shape.py`; otherwise trace.
- `outline: about 2 px wide; the box below runs through the middle of it` — the piece is drawn with an outline. The printed box is the outline's centre line (where the real shape's boundary is), so add `"stroke"` and `"stroke_width"` from the outline colour you measure. Without this note there is no outline and the fill colour is the piece.

What it can and cannot do:

- It fits the preset, the box, the turn and the handles; on clean shapes drawn with an ordinary drawing program it reads all four within 0.2 px / 0.2° across the catalogue (turned shapes and outlined shapes included).
- It needs a fill. A piece that is only an outline on white (`FFFFFF` inside and out) has no colour to pick: measure it by hand.
- A blurred or heavily compressed source makes it read a little small or large, pointed parts most of all (a few px on a 778 px wide JPEG-like figure). On such an image cross-check the printed box against the stroke with a gray-level profile along a row or a column and adjust by hand if it is visibly off; say so in `qa_report.md`.
- `pie`, `chord` and `star10`…`star32` are not tried automatically (too many free parameters or too similar to their neighbours); use them by hand when the picture clearly shows one.
- Callouts (`wedgeRectCallout` and friends), 3-D shapes and combined shapes are not in the library: trace them.

**Which shapes exist, and how to add one.** PowerPoint's ~190 presets need no catalogue: python-pptx enumerates every name (`MSO_SHAPE`) and the PPTX side accepts them. What is NOT available off the shelf is the drawing of those presets for SVG and the Pillow preview (neither has presets), so that geometry lives in `preset_shapes.py`: add a preset there the first time a job needs one that is missing — its guide formulas from the ECMA-376 preset definitions, in `_add(name, mso, defaults, fn)` — before using it. python-pptx names differ from the OOXML names (`ISOSCELES_TRIANGLE` is `triangle`, `PENTAGON` is `homePlate`); `preset_shapes.mso_shape()` knows both.

**What is verified about the geometry, honestly:** for every preset the three outputs agree — Pillow preview, SVG rendered in Edge and the PPTX XML read back by `qa_pptx_readback.py` (Pillow and the browser agree within 1 px across the catalogue and its handle variations). But only `block_arc` and `left_right_arrow` were ever compared with a real Office render; the other presets follow the written ECMA-376 formulas and were **not** checked against PowerPoint. No office suite is available in this workflow (see pitfalls), so when a job delivers one of them and the exact outline matters, write in `qa_report.md` that it was not render-checked in Office.

**Recognising a ring / arc sector** — `scripts/fit_arc_shape.py` fits one circle ring to a coloured region from sub-pixel edge samples (median residual ≤ 0.5 px → it is a ring, use `block_arc`; otherwise trace or fit something else):

```bash
python scripts/fit_arc_shape.py work/normalized.png --color E6A190 --from 352,300 --side left \
    --xrange 0,381 --thickness-range 60,400 --skip 205,158,330,196 --erase 250,320,340,407
```

`--from` is a point well inside the hole; `--xrange` excludes the mirrored twin; `--thickness-range` picks the ring (a thin inner arc and a thick fan share the same hole); `--skip` ignores inner-edge samples under a label; `--erase` removes anything drawn in the same colour (an icon in the middle). It prints the fitted ring and a ready `plan_element`: `angles` when both ends are radial (a direct preset), `cut` with the measured cut lines when the ends are straight (the usual case for a cropped gauge: flat baseline under the ring, flat edge at the centre gap). `ends_unresolved` means an oblique end that has to be measured by hand. Take the `cut` as printed — do not judge a thin ring's ends from angle spread alone: a chord through an 11 px wide arc spans only half a degree and reads as radial. Never approximate a flat cut with a radial end; a 3° tilt reads as a bottom that is not horizontal.


Run them after any change to `preset_shapes.py`, `fit_shape.py`, `charts.py`, `measure_chart.py`, `plan_to_svg.py`, `render_preview.py` or `plan_to_pptx.py`.

## Native charts

A column, bar, line, area, pie, doughnut, radar, combo or 3-D pie chart in the picture is **one `"type": "chart"` element**. PowerPoint draws it as a real chart part: an editable data sheet, native axes, gridlines, legend and labels. Never crop a chart into an asset and never trace its bars — a chart as a picture cannot have its data changed, which is the one thing a chart in an editable deck is for.

```json
{"id": "c1", "type": "chart", "chart": "column", "x": 120, "y": 260, "w": 520, "h": 300, "z": 2,
 "categories": ["2019", "2020", "2021", "2022"],
 "series": [{"name": "收入", "values": [12, 30, 45, 26], "color": "#E8875A"}],
 "value_axis": {"min": 0, "max": 50, "unit": 10}, "data_labels": true, "legend": "bottom",
 "estimated": false}
```

- `chart`: `column` (vertical bars), `bar` (horizontal bars), `line`, `pie`, `doughnut`, `radar`, `combo`, `pie3d`. `"stacked": true` stacks columns, bars or lines; `"area": true` fills a line chart or a radar; `"smooth": true` bends a line through its points (omit for straight segments); `"markers": false` drops the dots; `"line_width"` in px.
- The box `x, y, w, h` is the whole chart including its axes and legend, because PowerPoint lays those out itself. A heading that belongs to the chart goes into `"title"` (optional `title_size`, `title_color`) and is drawn by the chart itself — **never duplicate a chart's title, legend, data labels or axis ticks as separate text elements** (the validator rejects a text element that repeats a chart title). Only units/footnotes that sit clearly outside the chart box become `text` elements; category names and values go into the element.
- `data_labels`: `true` (the value), `"percent"`, `"category"`, `"category_percent"`. `"trendline": true` draws the chart's own linear regression line across the plot (`trendline_color` / `trendline_width` / `trendline_dash` to style it) — never trace a trendline with shapes; `data_label_format` / `value_axis.format` are number formats (`0%`, `#,##0`, `0.0`). `legend`: `bottom`, `right`, `left`, `top`, `top_right` or `none` (default: bottom with two or more column / bar / line series, right for pie and doughnut, otherwise none) — **the position follows the picture**: a pie whose legend sits under the slices gets `bottom`, not the default. `gap_width` (default 150) and `overlap` (default 0) control the bar spacing; `font_size` (px) the labels.
- Pie and doughnut take one series and `"colors": ["#…", …]` for the slices; `"hole"` (fraction) sets a doughnut's ring.
- **A line over columns is `"chart": "combo"`, one element** — every series carries `"kind": "bar"` or `"kind": "line"`, and the line that reads the right-hand axis also carries `"axis": "secondary"`:

  ```json
  {"chart": "combo", "categories": ["2016", "…", "2022"],
   "series": [{"name": "床位", "kind": "bar", "values": [29.5, 30.9, 29.1, 30.5, 33.0, 30.4, 37.7], "color": "#1C9FD3"},
              {"name": "增速", "kind": "line", "axis": "secondary", "values": [-0.084, 0.047, -0.058, 0.048, 0.082, -0.078, 0.2401],
               "color": "#EB8A21", "line_width": 3.5, "label_format": "0.00%"}],
   "value_axis": {"min": 0, "max": 40, "unit": 5},
   "secondary_axis": {"min": -0.15, "max": 0.3, "unit": 0.05, "format": "0%;-0%"}, "data_labels": true}
  ```

  `value_axis` is the left axis, `secondary_axis` the right one (both accept `min` / `max` / `unit` / `format` / `label_color`). A series may override the chart's label style — `label_format`, `label_color`, `label_size`, `label_pos` (`above` / `right` / `below` / `left` / `center`) — which is how one figure prints `29.50` on its bars and `-8.40%` on its line. In the deck the element becomes one chart part with a `<c:barChart>` and a `<c:lineChart>` sharing the category axis. **Never model this as two chart elements stacked on one box**: two parts would mean two data sheets and a legend that cannot be edited as one chart.
- **A 3-D pie is `"chart": "pie3d"`** (one series, `colors` for the slices) plus `"view3d": {"rotX": 30, "perspective": 30}`; the deck gets a real `<c:pie3DChart>` with that rotation, so the 3-D rotate controls and the per-slice fills work. The SVG and Pillow previews have no chart engine and extrude an approximation — `"pie3d": {"ry_ratio": 0.46, "depth_ratio": 0.24}` shapes it (top-ellipse squash, wall depth as a fraction of the radius); both hints affect the preview only, PowerPoint recomputes the projection from `view3d`.
- **Colours are source colours in the plan.** Give each series its measured `color` (slices: `colors`); `apply_theme_injection.py` ranks them like the fills of boxes, by the area the series paints, and maps them onto the dark ladder. Leave a colour out only when the picture gives none that can be sampled.
- `value_axis` `min` / `max` / `unit` are the picture's axis (so the draw matches what the picture shows); without them a zero-based range with a tidy unit is computed. **`unit` must reproduce the source's tick density** (a line chart whose source shows 6 ticks does not get 15), and `gridlines` follows the picture — **a source without gridlines gets `"gridlines": false` explicitly** (small-multiple panels almost never have them).
- **Font sizes are measured, not eyeballed** — read the pixel height of the source glyphs (cap height × ~1.35) and put that number in `font_size` / `data_label_size` / `axis` label sizes; when in doubt choose the LARGER value. A chart whose labels are visibly smaller than the source is a fidelity miss.
- `label_rot` (degrees, e.g. `-90`) sets the axis tick-label rotation when the source shows vertical/slanted ticks.
- **A scatter-looking figure is a line chart with markers only** (`"markers": true` + no area; connect only when the source connects) — true x/y scatter is not yet in the schema. A source chart that spans two panels with an empty middle is **ONE chart element** with the middle masked by a background rectangle, never two half charts.
- **The legend lives inside the chart** (`"legend"` position) — never re-draw that chart's series names as separate text elements (the validator fails the plan when such a text box sits on the chart). A *different* panel may carry its own legend as shapes and text, even when it repeats names from another panel's chart.
- `plot_inner` pins the inner plot rect (px inside the frame). `scripts/align_plots.py work/layout_plan.json` sets it for every chart right after the injection pass: charts sitting in one row of the page get the same plot width/height and a shared top edge (two stacked charts draw with equal bars — never let PowerPoint lay each plot out alone), and single charts get their natural rect pinned so the PPT layout matches the SVG exactly. An explicit `plot_inner` in the plan is never touched.

**Reading the data off the picture.** Printed data labels are the data. When the picture prints no numbers, measure, do not eyeball:

```bash
python -I scripts/measure_chart.py work/normalized.png --plot 210,120,520,300 --kind column --ticks 0,20,40,60,80
# --plot X,Y,W,H  the area inside the axes, the axis line included, legend and labels left out
# --kind column | bar | line | area | pie     --samples N  line: one sample per category
# --ticks  axis values of the gridlines it finds, bottom to top (left to right for bars), axis line included
# --map    two value=pixel pairs instead of ticks: --map 0=402.5,80=312.5
# --colors "#E8875A,#3B7DD8"  series colours when the automatic clusters mix two of them ; --centre X,Y for a pie
```

It prints JSON lines: the gridlines it found, then per colour `bars` (position, extent and value end of every bar; stacked segments come out per colour — the totals are yours to sum) or `samples` (a line, left to right) or `sectors` (pie shares). When it warns that the tick count does not match the gridlines, read the axis by hand (`--map`) and say so in the report.

Values that are read off a picture and not printed in it are an estimate: set `"estimated": true`, state it in `qa_report.md`, and round to what the picture can support (a bar reading 48.7 on a 0 / 20 / 40 / 60 axis is 50, not 48.7; a line that visibly tops out at the second gridline is that value). Reading the data from the picture yourself and making a sensible choice is right here; leaving a chart as an image is not.

What is not supported (model the closest type and write it in `qa_report.md`): scatter and bubble charts, stock and candlestick charts, error bars, a 3-D column/bar chart (drawn flat), a 3-D pie beyond `pie3d`'s single view. A picture with tiny "sparkline" bars that are decoration rather than a chart (a five-bar icon in a label) may stay an asset.

**What is verified, honestly:** `qa_pptx_readback.py` reads the chart part back and checks type, categories, values, series and slice colours, axis minimum / maximum / unit, label switches and legend against the plan (exit code 1 otherwise), and the SVG and the Pillow preview draw the same data from `scripts/charts.py`. PowerPoint places tick labels, legend text and bars itself, so the three outputs agree on the data, not on the pixel of a label; no chart was compared with a real Office render (none is available), so label collisions PowerPoint might make inside a small chart box are not seen by the pipeline — give the chart box the room the picture gives it and look at the preview.

## Composite diagrams (funnel, pyramid, timeline, flywheel, org)

A funnel, pyramid, timeline, flywheel or org/architecture diagram is NOT a PowerPoint chart part (a funnel exists only as a chartex part python-pptx cannot write, a pyramid and a timeline are SmartArt, a flywheel and an org tree are not charts at all) — but none of them is ever hand-traced tier by tier. Each is **one plan element** and `scripts/diagrams.py` computes every tier polygon, arc segment, axis, marker and connector from the data; all three outputs write real, individually editable shapes. Element types: `funnel`, `pyramid` (keys `values`, `labels`, `colors`, `gap`, `labels_outside`), `timeline` (`events: [{"label", "t", "side"}]`, `marker_size`, `stem`), `flywheel` (`segments`, `colors`, `hole`, `direction`, `labels`, `hub_label`, `arrow_gap`), `org` (`nodes: [{"id", "label", "parent", "color"}]`, `box_w/h`, `gap_x/y`) — see the module docstring for the exact keys. `apply_theme_injection.py` ranks funnel/pyramid tiers by area and flywheel/org colours like fills; `qa_pptx_readback.py` verifies every part shape and label by name (`{id}_t{i}` / `{id}_p{i}`). Measure the tiers or stages off the picture (count, order, values if printed), put the sampled source colours in the plan, and let the helpers lay them out — never draw 6 trapezoids by hand for a funnel again.

## Supported chart and diagram types (summary)

- Native chart parts (`type: "chart"`, editable data sheet): `column`, `bar`, `line` (+`area`/`stacked`/`smooth`), `pie`, `doughnut`, `radar`, `combo` (columns + line, second axis included, one part), `pie3d` (a real 3-D pie part).
- Composite diagrams (`diagrams.py`, real editable shapes, no data sheet): `funnel`, `pyramid`, `timeline`, `flywheel`, `org`.
- Everything else (scatter, bubble, stock, heatmap, waterfall, map, table): model with the closest supported type or plain shapes and say so in `qa_report.md`.

## Text fitting

Before generating, run the plan-side check (it wraps every text with real font metrics, the way PowerPoint will):

```bash
python -I scripts/check_text_fit.py work/layout_plan.json        # exit 1 on overflow / off-centre
```

Fix every finding in the plan — shrink `font_size`, grow the box, put explicit `\n` breaks where the picture has them, re-centre a box on its shape — and re-run until clean. Overflowing or off-centre text is one of the most common defects; a red text-fit report must not be delivered. The check estimates; after the preview is rendered, still LOOK at the text blocks against the source.

## SmartArt-style figures: use the composite, never trace

PowerPoint's SmartArt gallery (插入 → SmartArt) is exactly the family these figures come from — 圆箭头流程, 组织结构图, 棱锥图, 流程, 漏斗. python-pptx **cannot write real SmartArt parts** (the `dgm` diagram part has no API), so reproducing SmartArt literally is impossible; instead the skill provides **composite diagram elements** (`funnel`, `pyramid`, `timeline`, `flywheel`, `org` in `scripts/diagrams.py`) that generate the same layouts as fully editable native shapes — one element per figure, every tier/sector/node/connector editable. When a source figure looks SmartArt-drawn, match it to the composite first and trace only what the composite cannot express (report the mapping):

| SmartArt layout | composite element |
|---|---|
| 圆箭头流程 / 基本循环 Circular Process | `flywheel` |
| 层次结构 / 组织结构图 Hierarchy | `org` |
| 棱锥图 Pyramid | `pyramid` |
| 漏斗图 Funnel | `funnel` |
| 流程 / 步骤下移过程 Process | `timeline` or chevron/homePlate presets |
| 弯曲流程 Bending Process | `route: "elbow"` connectors |

Curved-arrow presets (`circularArrow`, `curvedRightArrow`) have no geometry in `preset_shapes.py` yet — model them as a `flywheel`/`block_arc` band plus a triangle arrowhead, and say so in `qa_report.md`.

Other recognition rules that keep figures native:

- **Big arrows are ONE preset.** A shaft with a triangular head is `rightArrow` / `upArrow` / `downArrow` / `notchedRightArrow` / `homePlate` (or a single traced polygon when the silhouette really differs) — never a bar plus a separate triangle, and never a "strange shape".
- **Bent arrows are ONE connector.** `route: "elbow"` gives a `bentConnector3` whose bend sits at the midpoint of the endpoint span — set `elbow_adj` (0.05–0.95) to put it where the source shows it; bends that bentConnector3 cannot express (verticals outside the endpoint span, extra bends) are ONE open multi-point polyline (`"points": [[x, y], …]`) — a single continuous shape with native arrowheads, never spliced straight lines.
- **Braces are presets.** `{` / `}` are `leftBrace` / `rightBrace` with an `adj`; fit_shape and the eye should prefer the preset over tracing. Braces, block arrows and bent arrows carry the source colour on `color` (or `fill` / `stroke`) — a figure that comes out colourless is a recognition miss, not a style choice. **Braces are stroked, never filled**: their colour renders as the line (fill stays empty); block arrows are filled shapes.
- **Radar charts:** use the chart's own legend (`"legend": "right"`) so it stays associated with the data; when the source shows circular rings, **use the radar's own concentric gridlines** (`value_axis.max` controls how far they reach) — they belong to the chart, rotate with it and can never misalign; do **not** draw separate circle/ring shapes behind it — the native web itself is always polygonal, and PowerPoint radars always start at 12 o'clock (rotate the category order if needed). When the source tilts the whole chart, set `rot` on the chart element: PPT, SVG and preview all rotate the frame about its centre.
- **Never duplicate a chart's own labels.** Category/tick labels are drawn by the chart; do not also place detached text copies of them.
- **Mind maps (思维导图/脑图) are not rebuilt.** PowerPoint has no native mind-map object (a SmartArt `dgm` part is unwritable, and no composite imitates one), so a mind-map figure is delivered as ONE cropped image asset — do not redraw it as shapes or curved connectors; note the choice in `qa_report.md`.
- **Maps:** a filled-map chart is a chartex part python-pptx cannot write. A map figure is delivered as ONE basemap asset (arrows/labels inpainted out) plus native overlays (traced region shapes, pins, labels) — classified with the chart-type composites in 【图表类型】 as 地图.
## Workflow

### 1. Normalize the source

```bash
python scripts/preprocess_image.py input.png --out work/normalized.png --meta work/source_meta.json --sharpen
```

If the input is a phone photo of a screen, deskew/crop it first. Keep the original file unchanged.

### 2. Measured analysis (never eyeball coordinates)

Batch-produce zoom tiles with pixel rulers for text verification, and detect solid-color box candidates programmatically:

```bash
python scripts/zoom_tiles.py work/normalized.png --out-dir work/tiles --scale 3 --bands 5 --manifest
python scripts/detect_regions.py work/normalized.png --out work/detect_regions.json --background FFFFFF
# explicit colors: --color E2E3E5 --color C82028 ; regions: --regions "b2:0,130,758,258"
python scripts/fit_shape.py work/normalized.png --color E2E3E5 --from 412,194      # every solid region
```

Read the tiles for text transcription; use detected boxes as measured coordinates in the plan. Do not guess coordinates by eye — box widths are often under 100 px and eyeball error exceeds them. Run `fit_shape.py` on each solid region found here (its fill colour, a point inside) and `fit_arc_shape.py` on each ring, and keep the printed `plan_element` for step 3.

Measure, don't eyeball, for everything that matters:

- **Colors**: sample dominant colors with a pixel histogram (`collections.Counter` over the region), not by looking at the image. Text color = dominant dark pixel color.
- **Thin lines / underlines / arrow y-positions**: use numpy per-column or per-row run-length scans on a color mask (e.g. red mask = `R>140 & G<90 & B<90`). Eyeballed line positions are routinely 5–10 px off.
- **Ambiguous glyphs** (e.g. 倉/仓, 裝/装): re-read at 3×+ zoom before committing; never guess between look-alikes.
- **Charts**: the data with `scripts/measure_chart.py` (see "Native charts"); printed data labels first, the axis tick values second.
- **Suspected content at canvas edges**: verify at high zoom before cropping assets — low-zoom reading invents phantom objects (a "truck" that is actually an in-box icon).

### 3. Build `layout_plan.json`

After writing the plan, run the text-fit check and fix what it finds (see "Text fitting"); charts and composite diagrams go in as single elements (see the sections above), never hand-traced.

Use visual reasoning plus the measured candidates. Follow `references/layout_plan_schema.md`. The plan must include canvas size, background, text elements (exact text, x/y/w/h, font size, weight, color, alignment, line breaks), vector elements, asset crop regions, z-order, and editability intent (`editable`, `asset`, `fallback`). Do not invent unreadable text — mark uncertain text `needs_review: true`.

### 4. Crop assets

```bash
python scripts/crop_assets.py work/normalized.png work/layout_plan.json --out work/assets
```

Then **inspect every crop via a contact sheet** before generating outputs — crop boxes that overlap label bottoms, arrow lines, or neighboring boxes by 1–3 px are a systematic defect that is invisible in the full-page preview but obvious side by side:

```bash
python - <<'EOF'
from PIL import Image, ImageDraw
from pathlib import Path
files = sorted(Path('work/assets').glob('i_*.png'))
cols, cell = 6, 150
rows = (len(files)+cols-1)//cols
sheet = Image.new('RGB', (cols*cell, rows*(cell+18)), 'white')
d = ImageDraw.Draw(sheet)
for i, f in enumerate(files):
    im = Image.open(f).convert('RGB'); im.thumbnail((cell-8, cell-8))
    x, y = (i%cols)*cell, (i//cols)*(cell+18)
    sheet.paste(im, (x+4, y+16)); d.text((x+4, y+2), f.name, fill='black')
sheet.save('work/zoom/contact_sheet.png')
EOF
```

Rule of thumb: box-internal icon crops start ≥2 px below the label text bottom; vehicle/connector crops must not touch arrow lines; if a crop shows letter descenders or a stray colored line, shrink the box and re-crop.

### 5. Colour handling (faithful by default; inject only when a theme was requested)

```bash
# faithful deliverable — nothing to run, the plan's colours are drawn as planned
# themed deliverable (user asked for it) — map every colour, then pin chart plots:
python scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets
python scripts/align_plots.py work/layout_plan.json               # pin plot_inner: same-row charts share plot size; PPT layout matches SVG
```

`align_plots.py` runs on every job. Run the injection only for a themed deck, before every generation and again after any plan/crop rebuild (both are idempotent). Read what it prints and check it against the four rules:

- `N assets kept in source colours` (Rule 1).
- ranking lines: identities that paint a chart say `dark ladder …` and take the dark ladder in the order of the area they paint.
- boxes with images say `light ladder …, light, box with image` and take `LIGHT_PRIORITY` from the palest; text-only boxes, accents and empty dark boxes say `dark ladder …` and take `KEY_PRIORITY` from `1F3864`; connector lines say `LINE important` (the largest line group → `1F3864`) or `LINE secondary` (→ gray) (Rules 3–4).
- `non-palette colours left in plan: none` (Rule 2) and, when present, the `contrast guard:` list.

Copy these lines into `qa_report.md`. Then in the preview confirm: no source colour left in shapes or text, light boxes have their `BEC0C2` stroke, icons and logos still show their original colours.

### 6. Generate SVG + PPTX (or run everything at once)

```bash
python scripts/plan_to_svg.py work/layout_plan.json --assets work/assets --out work/reconstruction.svg
python scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out work/reconstructed.pptx
```

Add `--theme report` to both only when the user asked for a themed deck.

Or the one-shot wrapper (it also runs the QA steps below):

```bash
python scripts/run_pipeline.py input.png --work work --plan work/layout_plan.json
```

### 7. Raster QA loop (no PowerPoint/LibreOffice required)

```bash
python scripts/render_preview.py work/layout_plan.json --assets work/assets --out work/preview.png --scale 2 --compare work/normalized.png --compare-out work/qa_compare.png
python scripts/visual_qa.py --plan work/layout_plan.json --svg work/reconstruction.svg --pptx work/reconstructed.pptx --source-preview work/normalized.png --generated-preview work/preview.png --out work/qa_report.md
python scripts/check_text_fit.py work/layout_plan.json        # text overflow / off-centre / box collisions — must be clean
python scripts/qa_pptx_readback.py work/layout_plan.json work/reconstructed.pptx
```

`qa_pptx_readback.py` is the PPTX-side check (exit code 1 on any finding): it reads the package without an office suite and confirms one shape per plan element, text / font size / colours, fills and strokes, preset guides and boxes, every freeform vertex, line boxes and arrowheads, image and table boxes, no theme shadow, no empty fill element, and every chart part. Run it after the last write to the PPTX, whichever script made that write.

`render_preview.py` renders the same plan vocabulary (chevron/pentagon, `block_arc` and arrow presets, dashes, arrowheads, theme roles) through Pillow, so the preview matches the generated PPTX. Check title hierarchy, Chinese text correctness, margins/alignment, colors, line thickness, rounded corners, logo fidelity, and editability. If the visual mismatch is obvious, update the plan and regenerate. Do not present the first broken result as final.

Compare two rasterised views when available: the Pillow preview (PPT semantics) and the SVG opened in a browser or any renderer that is on the machine. Do not build the workflow on an office suite: the online environment has neither PowerPoint nor WPS, so anything that needs them cannot be reproduced there.

## Recommended user-facing command

When the user gives an image and asks for conversion, proceed without asking follow-up unless required files are missing. **Standard delivery is always the pair: PPTX + SVG with the source colours reproduced 1:1** (copy both from the work dir to the delivery location with matching names) — do this by default, no need to ask. Apply a theme only when the user asked for one; do not produce a themed and a faithful copy side by side unless asked. Say briefly what files were produced and link them.

## Known pitfalls (do not relearn these)

- `line` direction: `arrow_start`/`arrow_end` are relative to the coordinate order, not reading order. A line drawn right-to-left needs `arrow_end` to put the head on the left.
- SVG default fill is black; PPT treats unspecified as white. `plan_to_svg.py` now emits explicit fills always and self-checks — if you touch that script, keep both behaviors.
- PPT text uses latin=`Arial` + ea=`黑体` per run; SVG must use the `Arial, 黑体, sans-serif` chain so browsers per-glyph-fallback identically.
- Engine differences that cannot be fully eliminated (acceptable, few px): PPT auto-wraps text boxes, SVG never wraps; PPT line spacing = font line box × multiplier, SVG = font size × multiplier.
- **A chart pasted as a picture.** Cropping a chart into an asset or leaving it in a fallback image produces a deck whose data cannot be edited; the read-back does not see it (an image is legal), so check the plan: every chart in the picture is a `chart` element. The PPTX side of a chart is python-pptx `add_chart` (`plan_to_pptx.py: add_chart`); its chart font must name the typeface (latin and `a:ea`), or chart text falls back to the Office theme instead of the deck's.
- **Chart element ids must be unique like every other id.** The read-back pairs shapes by name; two elements with one id make the chart check run against a text box and report `chart is a sp, not a graphic frame`.
- **A traced outline looks rough.** Contour-tracing a JPEG arc produces a dot-per-pixel polyline with ±1 px jitter; it reads as wobbly in PowerPoint. Recognise the shape first (`fit_shape.py`, `fit_arc_shape.py`) and trace only true free-form art.
- **An outlined shape is fitted at the middle of its outline.** A shape drawn with an outline shows only the fill between the strokes, and that inner region is not similar to the shape (a thin shaft loses far more of its height than a wide head). `fit_shape.py` finds an outline that goes all the way round the piece and fits the stroke's centre line; the plan box is that centre line, never the inner edge of the fill. On a blurred source check it with a gray-level profile across the stroke: the mid-line is the darkness-weighted centre of the stroke's pixels.
- **Freeform vertices are whole local units.** `shapes.build_freeform(..., scale=...)` rounds every vertex to an integer in local units; with source px as the unit each vertex snaps to the pixel grid (a 7 px triangle came out 6 px wide). `plan_to_pptx.py` builds freeforms in EMU (`scale=1.0`, points multiplied by EMU per px). Keep that if you touch `add_polygon`.
- Shapes are named after their plan ids by the generator, so post-processing a deck is rarely needed. If it is, run `qa_pptx_readback.py` afterwards.
- **Look at every renderer's output, not only at the preview.** The Pillow preview flattens presets into polygons and cannot show a wrong arc flag or a branch that never ran, and in this job each of those passed the preview and broke another view. Open the SVG render and the preview both before delivering.
- **SVG arc flags.** A DrawingML arc that runs backwards (the inner circle of a ring, drawn from the vertical cut back to the baseline) is the long way round in SVG when the forward way is short: large-arc and sweep flags depend on both the swept size and the direction. `preset_shapes._svg_flags` derives them; a wrong flag drew the fans as big crescents in the browser.
- **python-pptx gives every autoshape a drop shadow.** `add_shape` / `add_connector` emit `<a:effectRef idx="2">`, i.e. the theme's outer shadow. The Pillow preview has no effects, so the preview looks clean while the real deck shows dark edges. `plan_to_pptx.py` sets `effectRef idx="0"` unless the element says `"shadow": true`.
- **Never read `shape.line.color` on a generated shape and save.** The getter inserts an empty `<a:solidFill/>` into `<a:ln>`; an invalid empty fill makes PowerPoint fall back to a thin black outline on every shape. When post-processing a deck (e.g. naming shapes), read the stroke from the XML (`spPr/a:ln/a:srgbClr`) and never call `line.color`, `line.width` or `fill.fore_color` on shapes you did not mean to change.
- No office suite is part of the workflow — the online environment has neither PowerPoint/LibreOffice nor WPS, so the PPTX cannot be rasterised there. The Pillow preview (`render_preview.py`) is PPT-semantics-aligned and is the authoritative check; never compare the raw SVG against the source image for QA. The preview cannot show effects, which is why `plan_to_pptx.py` writes shapes with no theme effect at all rather than relying on a render to reveal one. Of the preset geometries in `preset_shapes.py` only `block_arc` and `left_right_arrow` were ever compared with a real Office render; the rest follow the written ECMA-376 formulas and are verified only against each other (Pillow, Edge, XML read-back). If a formula changes, or a job needs one of them exactly right, that comparison has to be made outside the pipeline, by the user, before the change is trusted — say so.

## Failure handling

If exact text is unreadable, do not hallucinate it — use a cropped image fallback for the region and flag it in `qa_report.md`.

If SVG-to-PPTX direct conversion loses filters, masks, gradients, or paths, keep those regions as cropped assets and overlay editable text/shapes (`scripts/svg_to_pptx_editable.py` is the fallback converter).

If the user needs a fully editable corporate deck, tell them which elements remain image-based and why.
