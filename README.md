# Shot2PPT

Turn a slide screenshot, a chart image, a UI mockup or a report page into a **mixed-editable PowerPoint deck** plus a matching SVG — measured, not eyeballed.

A screenshot is not OCR'd into a pile of loose text boxes. The source is measured (colours, boxes, rings, chart values), written into a semantic `layout_plan.json`, drawn as a high-fidelity SVG, and then reconstructed as native PowerPoint objects: real text, real preset shapes, real charts, real composite diagrams. Only what genuinely cannot be vectorised (photos, dense screenshots, logos, complex art) stays a cropped image asset.

```
source image
  → normalized image
  → measured analysis (box detection, shape/ring fitting, zoom tiles)
  → layout_plan.json
  → reconstruction.svg
  → reconstructed.pptx  (+ preview.png, qa_compare.png, qa_report.md)
```

The same plan drives all three renderers (SVG, PPTX, Pillow preview), so the preview you QA is the deck you ship.

## Why an SVG intermediate

A direct image → PPT step forces visual reconstruction and Office implementation to happen at once. Splitting them means a wrong deck is debugged in the SVG, a wrong SVG in the plan, and the plan in the measurements — instead of guessing at the end.

## What it produces

| File | Purpose |
|---|---|
| `reconstructed.pptx` | main deliverable — editable text, native presets, native charts, editable composite diagrams |
| `reconstruction.svg` | standard deliverable — vector, searchable text, same theme as the PPTX |
| `layout_plan.json` | the editable semantic plan (coordinates, text, styles, z-order) |
| `assets/` | cropped photos / logos / icons / screenshots |
| `preview.png`, `qa_compare.png` | raster preview and side-by-side comparison (no Office needed) |
| `qa_report.md` | fidelity and editability assessment, incl. every stated limitation |

## Features

- **Measured analysis** — solid-colour region detection, preset-shape fitting (38 presets incl. arrows, rings, stars), arc-ring fitting with true flat cuts, chart value measurement off gridlines.
- **Native, not traced** — a regular shape is a real preset with its yellow handles; a chart is a real chart part with an editable data sheet; a funnel / pyramid / timeline / flywheel / org chart is one composite element that expands into individual editable shapes.
- **Theme colour injection (opt-in)** — when a themed deck is requested, every source colour is ranked by the area it covers and mapped onto a theme palette by four explicit rules (icons and logos keep their colours; boxes with pictures take the pale ladder, text boxes and accents the dark ladder; important connector lines take the primary colour, the rest gray). Without a theme the source colours are reproduced 1:1.
- **Text fitting check** — real font metrics before generation, so overflowing or off-centre labels are caught in the plan, not in PowerPoint.
- **QA without Office** — `qa_pptx_readback.py` opens the generated package and verifies every shape, box, guide value, chart part and label; `render_preview.py` renders the plan through Pillow with PPT semantics.

## Repository layout

```
SKILL.md                     agent-facing instructions (the whole workflow)
README.md                    this file
requirements.txt             Python dependencies
examples/
  layout_plan.example.json   a runnable plan to try the generators
macros/
  insert_svg_fallback.bas    optional VBA helper for inserting the SVG
references/
  layout_plan_schema.md      plan schema reference
  palette.md                 theme palette and the four injection ladders
  prompts.md                 prompts for producing / correcting a plan
  quality_checklist.md       pre-delivery checklist
  reconstruction_rules.md    editability and fidelity rules
  technical_route_optimized.md  architecture notes
  vba_rules.md               VBA notes
scripts/                     analysis, generation and QA tools
themes/report_theme.py       the opt-in `report` theme (palette, fonts, sizes, ladders)
```

## Requirements

Python 3.10+ and:

```bash
pip install -r requirements.txt
```

No PowerPoint, LibreOffice or WPS is required — the pipeline never needs an office suite.

## Quick start

```bash
# 1. normalize the source (deskew/crop phone photos first)
python scripts/preprocess_image.py slide.png --out work/normalized.png --meta work/source_meta.json --sharpen

# 2. measure: zoom tiles for text, box candidates, shape/ring fits
python scripts/zoom_tiles.py work/normalized.png --out-dir work/tiles --scale 3 --bands 5 --manifest
python scripts/detect_regions.py work/normalized.png --out work/detect_regions.json --background FFFFFF
python scripts/fit_shape.py work/normalized.png --color E2E3E5 --from 412,194

# 3. write work/layout_plan.json (see references/layout_plan_schema.md)

# 4. crop assets, pin chart plots
python scripts/crop_assets.py work/normalized.png work/layout_plan.json --out work/assets
python scripts/align_plots.py work/layout_plan.json

# 5. generate (source colours reproduced 1:1 — add --theme report for a themed deck)
python scripts/plan_to_svg.py work/layout_plan.json --assets work/assets --out work/reconstruction.svg
python scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out work/reconstructed.pptx

# 6. QA
python scripts/render_preview.py work/layout_plan.json --assets work/assets --out work/preview.png --scale 2 --compare work/normalized.png --compare-out work/qa_compare.png
python scripts/check_text_fit.py work/layout_plan.json
python scripts/qa_pptx_readback.py work/layout_plan.json work/reconstructed.pptx
python scripts/visual_qa.py --plan work/layout_plan.json --svg work/reconstruction.svg --pptx work/reconstructed.pptx --source-preview work/normalized.png --generated-preview work/preview.png --out work/qa_report.md
```

Try the generators with the bundled example plan (no source image needed):

```bash
python scripts/plan_to_svg.py examples/layout_plan.example.json --assets work/assets --out work/reconstruction.svg
python scripts/plan_to_pptx.py examples/layout_plan.example.json --assets work/assets --out work/reconstructed.pptx
python scripts/render_preview.py examples/layout_plan.example.json --assets work/assets --out work/preview.png
```

`scripts/run_pipeline.py` chains the deterministic steps once a plan exists.

## Themes (opt-in)

**By default no theme is applied.** The deck reproduces the colours sampled from the source image; the plan's `fill` / `stroke` / `color` values are drawn exactly as written.

Themes exist for the case where you *want* the deck restyled onto one palette:

```bash
python scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets   # optional full colour mapping
python scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out out.pptx --theme report
```

`themes/report_theme.py` is a neutral professional report style and the single source of truth for a theme's colours, fonts, type sizes, spacing and the four colour ladders (rendered tables: [`references/palette.md`](references/palette.md)).

- `--theme report` applies fonts and gap-fills elements that carry no explicit style; `apply_theme_injection.py` maps the whole palette onto it.
- Override fields per project with a JSON file: `--theme-file overrides.json` (`primary`, `font_cn`, `priority`, `light_priority`, `line_important`, `line_secondary`, …).
- Add a whole new look as `themes/<name>_theme.py` exposing a `Theme` dataclass with `DEFAULT` and `load(path)`.

A theme never overrides a deliberate colour: an element with an explicit `fill` / `stroke` / `color` is rendered exactly as planned.

## Honest limitations

- Preset geometry is verified across the three renderers (Pillow, SVG, XML read-back) but only `block_arc` and `left_right_arrow` were ever compared with a real Office render; anything else is worth an eyeball in PowerPoint before a high-stakes delivery.
- Chart data that the picture does not print is measured or estimated — such charts are marked `"estimated": true` and must be called out in `qa_report.md`.
- SmartArt cannot be written by `python-pptx`; the composite diagram elements reproduce those layouts as editable shapes instead, and mind maps are delivered as one image asset.
- No office suite is part of the workflow, so PPTX rasterisation is replaced by the Pillow preview and the package read-back.

See [`SKILL.md`](SKILL.md) for the full workflow, rules and pitfalls.

## License

MIT — see [LICENSE](LICENSE).
