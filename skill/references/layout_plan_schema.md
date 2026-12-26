# layout_plan.json schema

This is a practical schema for image-to-SVG-to-PPT reconstruction.

## Top-level fields

```json
{
  "version": "1.0",
  "canvas": {
    "width": 1920,
    "height": 1080,
    "aspect": "16:9",
    "background": "#FFFFFF"
  },
  "quality_mode": "balanced",
  "assets": [],
  "elements": []
}
```

## Coordinate system

All coordinates are in source-image pixels after preprocessing. Origin is top-left.

## Asset object

```json
{
  "id": "asset_logo_01",
  "type": "crop",
  "source": "normalized.png",
  "crop": {"x": 120, "y": 60, "w": 180, "h": 80},
  "file": "asset_logo_01.png",
  "reason": "logo fidelity"
}
```

## Element types

### rect

```json
{
  "id": "card_01",
  "type": "rect",
  "x": 100,
  "y": 120,
  "w": 520,
  "h": 260,
  "rx": 24,
  "fill": "#FFFFFF",
  "stroke": "#E5E7EB",
  "stroke_width": 2,
  "opacity": 1,
  "z": 10,
  "editability": "editable"
}
```

### Native preset shapes (`rect` + `"shape"`)

Any preset of `scripts/preset_shapes.py` (38: rectangles, ellipse, donut, frame, corner, the regular polygons, stars, block arrows, `block_arc` / `pie` / `chord`); all three outputs draw the same geometry. `fit_shape.py` prints a ready element for a solid-colour region, `fit_arc_shape.py` for a ring.

```json
{
  "id": "fan_long",
  "type": "rect",
  "shape": "block_arc",
  "x": 131.33, "y": 86.28, "w": 482.64, "h": 482.64,
  "thickness": 108.12,
  "cut": {"x_max": 362.46, "y_max": 316.30},
  "fill": "#E6A190",
  "important": true,
  "z": 1,
  "editability": "editable"
}
```

```json
{
  "id": "arrow_interact",
  "type": "rect",
  "shape": "leftRightArrow",
  "x": 294.85, "y": 28.35, "w": 155.0, "h": 37.7,
  "adj": [0.52, 0.49],
  "fill": "#FFFFFF", "stroke": "#D97706", "stroke_width": 2,
  "z": 5,
  "editability": "editable"
}
```

- `x, y, w, h`, `fill`, `stroke`, `stroke_width` work as for any rect; for `block_arc` the box is the one of the full ellipse even with a cut (the deck shape itself gets the tight box of the visible part).
- `"adj"`: list of guide values 0–1, in PowerPoint's own order, in source proportions (shaft height / box height, head length / short side, corner radius / short side …). Omit it for the preset's defaults. For a shape with an outline the box is the outline's centre line.
- `"rot"`: clockwise degrees about the box centre; the box stays the one of the un-rotated shape. `0`–`90` is enough (the same shape turned by 90° is the box with `w` and `h` swapped); omit it for an un-rotated shape.
- `block_arc`: `angles` = `[start, end]` in degrees, DrawingML convention (0 = 3 o'clock, 90 = 6 o'clock, clockwise from start to end); `thickness` = ring wall in px. Radial ends.
  - `cut` = straight cuts through the ring, one x line (`x_max` or `x_min`) and one y line (`y_max` or `y_min`), their corner inside the hole (`angles` is not needed with a cut). The element is then written as a custom geometry of two true arcs and two lines (flat baseline, flat gap edge).
- Legacy, still accepted: `"shape": "left_right_arrow"` with `"shaft"` (height / h) and `"head"` in px.
- `"important": true` on a box puts its colour first in the theme's dark ladder (symmetric figures whose halves tie on area).
- `"shadow": true` keeps PowerPoint's theme shadow; shapes have no effect otherwise.

### line routing

`"route": "elbow"` on a `line` element writes a real `bentConnector3` connector (one shape, native arrowheads); `"adj"` (0–1, default 0.5) places the elbow. The SVG and preview draw the same Z shape.

### funnel / pyramid / timeline / flywheel / org

Composite diagrams — one element, many editable shapes, laid out by `scripts/diagrams.py` from the data (see the module docstring for the exact keys and SKILL.md, "Composite diagrams"). `colors` are source colours and are mapped by the injector like fills (funnel/pyramid tiers ranked by area). The read-back verifies every part shape and label.

### chart

A real PowerPoint chart (editable data sheet). Keys: `chart` (`column` | `bar` | `line` | `pie` | `doughnut` | `radar` | `combo` | `pie3d`), `x, y, w, h` (the whole chart incl. axes and legend), `categories` (list of names; slices for pie / doughnut / pie3d), `series` (`[{"name", "values", "color"}]`, one value per category, `null` = no value; exactly one series for pie / doughnut / pie3d), optional `stacked`, `area`, `smooth`, `markers`, `marker_size`, `line_width`, `value_axis` (`{"min", "max", "unit", "format"}`), `legend` (`bottom` | `right` | `left` | `top` | `top_right` | `none` — set it where the source picture shows its legend, not to the default), `title` / `title_size` / `title_color` (the chart's own heading, drawn inside the frame — never as a separate text element), `trendline` (`true` | `"linear"` — the chart's own regression line across the plot, optional `trendline_color` / `trendline_width` / `trendline_dash`), `data_labels` (`true` | `"percent"` | `"category"` | `"category_percent"`), `data_label_format`, `data_label_size`, `colors` (slice colours), `hole`, `font_size`, `font_family`, `gap_width`, `overlap`, `gridlines` (false to hide), `label_color`, `estimated` (true when the values were read off the picture rather than printed in it — the report must say so), `z`. Colours are source colours: the injector maps series and slice colours onto the dark ladder. See SKILL.md, "Native charts".

`combo` adds one key per series and one chart-level axis: a series carries `kind` (`bar` | `line`) and, for the line that reads the right-hand axis, `axis: "secondary"`; a series may also override the labels with `label_format` / `label_color` / `label_size` / `label_pos` (`above` | `right` | `below` | `left` | `center`) and the line width with `line_width`. `value_axis` is the left axis and `secondary_axis` (`{"min", "max", "unit", "format", "label_color"}`) the right one. One element → one chart part holding a `<c:barChart>` and a `<c:lineChart>`.

`pie3d` takes `view3d` (`{"rotX", "rotY", "perspective"}` — written as `<c:view3D>`, what PowerPoint rotates) and, for the SVG/preview approximation only, `pie3d` (`{"ry_ratio", "depth_ratio"}`: top-ellipse squash and wall depth as a fraction of the radius).

### text

```json
{
  "id": "title_01",
  "type": "text",
  "text": "项目简介",
  "x": 120,
  "y": 80,
  "w": 800,
  "h": 70,
  "font_family": "Microsoft YaHei",
  "font_size": 42,
  "font_weight": 700,
  "color": "#111827",
  "align": "left",
  "valign": "top",
  "line_spacing": 1.1,
  "z": 20,
  "editability": "editable"
}
```

### line

```json
{
  "id": "divider_01",
  "type": "line",
  "x1": 100,
  "y1": 200,
  "x2": 1820,
  "y2": 200,
  "stroke": "#111827",
  "stroke_width": 2,
  "z": 15,
  "editability": "editable"
}
```

### image

```json
{
  "id": "screenshot_01",
  "type": "image",
  "asset_id": "asset_screenshot_01",
  "x": 980,
  "y": 200,
  "w": 780,
  "h": 520,
  "z": 12,
  "editability": "asset"
}
```

### table

```json
{
  "id": "table_01",
  "type": "table",
  "x": 120,
  "y": 240,
  "w": 900,
  "h": 420,
  "rows": 4,
  "cols": 3,
  "cell_text": [["指标", "现状", "优化方向"]],
  "font_size": 20,
  "border_color": "#D1D5DB",
  "z": 20,
  "editability": "editable"
}
```

## Required reconstruction notes

- Put `needs_review: true` on uncertain text.
- Use `editability: asset` for complex images and logos.
- Use `editability: fallback` for complicated vector effects.
- Sort elements by `z` before drawing.
