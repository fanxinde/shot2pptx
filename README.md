# Shot2PPT

[English](README.md) · [简体中文](README.zh-CN.md)

**Screenshot in, editable PowerPoint out — measured, not eyeballed.**

[**⬇ Download the skill** (`shot2pptx-skill.zip`, 150 KB)](https://github.com/fanxinde/shot2pptx/raw/main/shot2pptx-skill.zip)
· 34 files · no Office suite required · MIT

Shot2PPT turns a slide screenshot, a chart image, a UI mockup or a report page into a PowerPoint deck
built from native objects: real text frames, real preset shapes, real charts with real data sheets,
real composite diagrams. Only what genuinely cannot be vectorised — photographs, logos, dense artwork —
stays a cropped image.

![A cost-structure screenshot above, the reconstruction below](cases/01-pie-cost-structure/compare.png)

Most "image to PPT" tools OCR the picture into floating text boxes and park the screenshot behind them.
This one measures first:

```
source image
  → normalized image
  → measured analysis (box detection, shape and ring fitting, zoom tiles)
  → layout_plan.json          semantic plan: coordinates, text, styles, z-order
  → reconstruction.svg        high-fidelity vector intermediate
  → reconstructed.pptx        native PowerPoint objects
  → preview.png, qa_report.md QA without Office
```

The same plan drives all three renderers (SVG, PPTX, Pillow preview), so the preview you check is the deck
you ship.

## It opens as objects, not as a picture

The deck below is `cases/01-pie-cost-structure/outputs/reconstructed.pptx`, opened in WPS Office. One
click selects the slide; the pie, the title bars, every label and both photographs are separate objects:

![the generated deck opened in WPS Office](cases/01-pie-cost-structure/proof-wps-office.png)

Then the chart style was changed from inside the application. The slicer follows the new palette, the
legend re-flows, the title appears — a bitmap cannot do that, because it is not a picture of a pie:

![the same pie after the office suite re-styled it](cases/01-pie-cost-structure/proof-chart-restyled.png)

The package itself says the same thing:

```
ppt/charts/chart1.xml                        <c:pieChart> with eleven categories and values
ppt/charts/_rels/chart1.xml.rels             points at the workbook below
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx   the sheet PowerPoint opens on "Edit Data"
ppt/media/image1.png, image2.png             the two product photos — the only raster content
```

Change a number in that sheet and the pie re-draws. That is what "editable" has to mean, and it is why
every case ships its `.pptx` for inspection.

The same rule applies to shapes: a regular shape becomes a preset with its yellow handles (38 presets,
including arrows, rings and stars), a ring goes through arc fitting to get true flat cuts, and a
funnel / timeline / cycle / org chart becomes one composite element that expands into individual editable
shapes. Tracing is the last resort, kept for free curves and merged artwork.

## Cases

Eight decks, each with its input, its plan, the `.pptx`, the `.svg`, a preview and notes on every decision.

| Case | What it proves | Files |
|---|---|---|
| **01 — Pie chart and product photos** | a pie becomes a native chart with a data sheet; photos stay cropped | [notes](cases/01-pie-cost-structure/notes.md) · [compare](cases/01-pie-cost-structure/compare.png) |
| **02 — Six-panel chart page** | 3 native chart parts, plus 84 native arc shapes for the polar panels | [notes](cases/02-chart-gallery/notes.md) · [compare](cases/02-chart-gallery/compare.png) |
| **03 — Radial matrix** | 61 elements, zero traces: ellipses, rounded rectangles, separate text frames | [notes](cases/03-radial-matrix/notes.md) · [compare](cases/03-radial-matrix/compare.png) |
| **04 — Dashboard with two value axes** | a bar+line figure rebuilt as two overlaid native charts, 12 months | [notes](cases/04-profit-dashboard/notes.md) · [compare](cases/04-profit-dashboard/compare.png) |
| **05 — Dense overview page** | 157 editable elements, dashed cards, connectors, 84 Chinese text frames | [notes](cases/05-agent-overview/notes.md) · [compare](cases/05-agent-overview/compare.png) |
| **06 — Two dual-axis combo charts** | one `combo` element = one chart part with a bar plot, a line plot and a right-hand axis | [notes](cases/06-combo-dual-axis/notes.md) · [compare](cases/06-combo-dual-axis/compare.png) |
| **07 — 3-D pie on a portrait page** | a real `<c:pie3DChart>` with `view3D` rotation, per-slice fills, 70 elements | [notes](cases/07-pie3d-dashboard/notes.md) · [compare](cases/07-pie3d-dashboard/compare.png) |
| **08 — Glass-substrate value chain** | 133 elements: 15 stage bars, 66 supplier lines, 12 connectors as shapes; only 68 logos are cropped | [notes](cases/08-glass-substrate-chain/notes.md) · [compare](cases/08-glass-substrate-chain/compare.png) |

<table>
<tr>
<td width="50%"><img src="cases/04-profit-dashboard/outputs/preview.png" width="100%"><br>
<sub><b>04</b> — three bar series and two lines, left and right value axes</sub></td>
<td width="50%"><img src="cases/03-radial-matrix/outputs/preview.png" width="100%"><br>
<sub><b>03</b> — radial matrix built from presets, not traced paths</sub></td>
</tr>
<tr>
<td><img src="cases/05-agent-overview/outputs/preview.png" width="100%"><br>
<sub><b>05</b> — 157 elements, every box and line editable</sub></td>
<td><img src="cases/02-chart-gallery/outputs/preview.png" width="100%"><br>
<sub><b>02</b> — six panels: three chart parts, 84 arc shapes, no raster</sub></td>
</tr>
<tr>
<td><img src="cases/06-combo-dual-axis/outputs/preview.png" width="100%"><br>
<sub><b>06</b> — combo charts: bars + growth line on a second axis, one part each</sub></td>
<td><img src="cases/07-pie3d-dashboard/outputs/preview.png" width="100%"><br>
<sub><b>07</b> — portrait report page with a native 3-D pie chart</sub></td>
</tr>
<tr>
<td colspan="2"><img src="cases/08-glass-substrate-chain/outputs/preview.png" width="100%"><br>
<sub><b>08</b> — glass-substrate value chain: 133 elements, 68 logo crops, everything else native shapes</sub></td>
</tr>
</table>

The `preview.png` files are rendered by the pipeline itself (Pillow, PPT semantics), because no Office
suite is needed anywhere in the workflow.

## Model, modality and token cost

**The rebuild needs a vision-capable (multimodal) model.** The first step is *looking* at the screenshot —
reading stage labels and supplier names down to 6 px, deciding which regions are logos, where the rules and
arrows are — and the last step is *looking* at `preview.png` / `compare.png` to catch a misplaced box. All the
cases here were built that way in Trae by an agent on a vision model (DeepSeek-V4.1-Flash in this workspace);
nothing in the skill is bound to a specific vendor.

A text-only model can still use the skill *if a plan already exists*: `plan_to_pptx.py`, `plan_to_svg.py`,
`render_preview.py` and `qa_pptx_readback.py` are plain Python, make no model calls, and reproduce the deck
byte-for-byte from `layout_plan.json`.

Cost, measured from this repository (plan size ÷ 2.5 ≈ tokens for mixed Chinese/JSON; an image ≈ w × h ÷ 750,
plus 3–12 zoom crops while measuring). The build figures are estimates, not billing records:

| Case | Elements | `layout_plan.json` | Plan ≈ tokens | Build from screenshot ≈ | Re-run an existing plan ≈ |
|---|---|---|---|---|---|
| 01 pie + photos | 9 | 4 KB | 1.6 k | 5 k | 3 k |
| 02 six-panel charts | 191 | 67 KB | 26 k | 55 k | 5 k |
| 03 radial matrix | 61 | 16 KB | 5.8 k | 14 k | 4 k |
| 04 dual-axis dashboard | 29 | 11 KB | 4.3 k | 15 k | 4 k |
| 05 dense overview | 157 | 51 KB | 19 k | 42 k | 5 k |
| 06 combo charts | 10 | 9 KB | 3.1 k | 12 k | 3 k |
| 07 3-D pie page | 70 | 28 KB | 11 k | 25 k | 4 k |
| 08 value chain | 133 | 54 KB | 21 k | 50 k | 5 k |

Short answer: **medium-to-high, and it scales with element count, not with image size.** Eight pages ≈ 220 k
tokens to build from scratch; the expensive part is the plan JSON the model has to write, not the picture it
reads (a 2-megapixel screenshot is only ~3 k tokens). Re-rendering a stored plan is 3–5 k tokens and needs no
vision at all, so a deck that already has a plan is nearly free to restyle, re-theme or export to SVG.

Keep the cost down by: editing an existing `layout_plan.json` instead of re-planning, cropping logos as assets
instead of describing them, and letting the scripts do the geometry (`align_plots.py`, `fit_shape.py`,
`snap_to_grid.py`) rather than hand-typing coordinates.

## Install — one download, then let your agent do it

1. **Download** [`shot2pptx-skill.zip`](https://github.com/fanxinde/shot2pptx/raw/main/shot2pptx-skill.zip)
   — it contains the skill only (34 files, 157 KB), not this repository, its cases or its images.
2. **Unzip it into your agent's skills folder**, so that `SKILL.md` sits at
   `…/skills/shot2pptx/SKILL.md`:

   | Agent | Folder |
   |---|---|
   | Trae (CN) | `~/.trae-cn/skills/shot2pptx/` |
   | Trae (international) | `~/.trae/skills/shot2pptx/` |
   | Claude Code | `~/.claude/skills/shot2pptx/` |
   | WorkBuddy | `~/.workbuddy/skills/shot2pptx/` |

   In a hurry? Hand the zip to the agent and say *"unzip this skill into your skills folder and install
   it"* — it knows where that is.
3. **Install the Python dependencies once**: `pip install -r …/skills/shot2pptx/requirements.txt`
   (or just ask the agent to do it).

No PowerPoint, LibreOffice or WPS is required — the pipeline never needs an office suite.

## Use

Ask for it in plain language: *"rebuild this slide screenshot as an editable pptx"*. The skill triggers on
slide screenshots, academic figures, UI mockups and report pages, and walks the whole workflow: measure,
plan, SVG, PPTX, QA. It follows the rules in [`skill/SKILL.md`](skill/SKILL.md).

Working on the skill itself? The generators run standalone on any plan:

```bash
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out work/reconstructed.pptx
python skill/scripts/plan_to_svg.py  work/layout_plan.json --assets work/assets --out work/reconstruction.svg
python skill/scripts/render_preview.py work/layout_plan.json --assets work/assets --out work/preview.png --scale 2
python skill/scripts/validate_plan.py work/layout_plan.json
```

## Colour: faithful by default, themed on request

**No theme is applied unless you ask for one.** The plan's `fill`, `stroke` and `color` values are the
colours sampled from the source and are drawn exactly as written — that is what every case above does.

Themes exist for the opposite request ("restyle this onto our corporate palette"):

```bash
python skill/scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out out.pptx --theme report
```

`skill/themes/report_theme.py` is a neutral professional report style and the single source of truth for a
theme's colours, fonts, sizes and the four injection ladders. Icons and logos keep their colours, every
mapped colour must come from the theme palette, and a box takes the pale ladder or the dark ladder
depending on what sits inside it.

## Repository layout

```
shot2pptx-skill.zip                  the installable skill (built from skill/ by tools/build_skill_zip.py)
skill/SKILL.md                       the agent-facing workflow
skill/scripts/                       analysis, generation and QA tools
skill/references/                    plan schema, palette, prompts, checklist, rules
skill/themes/, skill/macros/, skill/examples/
cases/                               input + plan + outputs + notes (EN / 中文) per case
```

## Honest limitations

- Preset geometry is verified across all three renderers (Pillow, SVG, XML read-back), but only
  `block_arc` and `left_right_arrow` were ever compared against a real Office render. Anything else is
  worth one look in PowerPoint before a high-stakes delivery.
- Chart data the picture does not print is measured or estimated; such charts are marked `"estimated": true`
  and listed in `qa_report.md`.
- Polar, radial and sunburst charts have no native PowerPoint equivalent. They are rebuilt from native arc
  shapes — editable, but without a data sheet (see [case 02](cases/02-chart-gallery/notes.md)).
- A two-axis combination figure is one `combo` element (case 06): one chart part, one data sheet, two plots.
  Case 04 predates that element and still ships the older two-overlaid-charts build.
- A 3-D pie is a real `pie3DChart`; the SVG and preview extrude an approximation of the same solid, so they
  agree on the figure, not on the pixel (see [case 07](cases/07-pie3d-dashboard/notes.md)).
- SmartArt cannot be written by `python-pptx`; composite diagrams are rebuilt as editable shape groups.
- No office suite is part of the workflow, so there is no PPTX rasterisation: the Pillow preview and the
  package read-back take its place.

## License

MIT — see [LICENSE](LICENSE).
