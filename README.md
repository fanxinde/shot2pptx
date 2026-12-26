# Shot2PPT

[English](README.md) · [简体中文](README.zh-CN.md)

**Screenshot in, editable PowerPoint out — measured, not eyeballed.**

Shot2PPT is an agent skill plus a CLI that turns a slide screenshot, a chart image, a UI mockup or a
report page into a PowerPoint deck built from native objects: real text frames, real preset shapes, real
charts with real data sheets, real composite diagrams. Only what genuinely cannot be vectorised —
photographs, logos, dense artwork — stays a cropped image.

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

## The difference that matters: real charts, real shapes

A chart is one `"type": "chart"` element with its data — never a cropped picture, never a traced outline.
The pie in the screenshot above comes out as a genuine PowerPoint chart part:

```
ppt/charts/chart1.xml                       <c:pieChart> with the eleven categories and values
ppt/charts/_rels/chart1.xml.rels            points at the workbook below
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx  the sheet PowerPoint opens on "Edit Data"
ppt/media/image1.png, image2.png            the two product photos — the only raster content
```

Change a number in that sheet and the pie re-draws. Change a legend entry and the label changes. That is
what "editable" has to mean, and it is why every case below ships its `.pptx` for inspection.

The same rule applies to shapes: a regular shape becomes a preset with its yellow handles (38 presets,
including arrows, rings and stars), a ring goes through arc fitting to get true flat cuts, and a
funnel / timeline / cycle / org chart becomes one composite element that expands into individual editable
shapes. Tracing is the last resort, kept for free curves and merged artwork.

## Cases

Each case ships the input, the plan, the `.pptx`, the `.svg`, a preview and notes on every decision:

| Case | What it proves | Files |
|---|---|---|
| **01 — Pie chart and product photos** | a pie becomes a native chart with a data sheet; photos stay cropped | [notes](cases/01-pie-cost-structure/notes.md) · [compare](cases/01-pie-cost-structure/compare.png) |
| **02 — Three column charts** | clustered, stacked and 100 % stacked columns, three native chart parts | [notes](cases/02-chart-gallery/notes.md) · [compare](cases/02-chart-gallery/compare.png) |
| **03 — Radial matrix** | 68 elements, zero traces: ellipses, rounded rectangles, separate text frames | [notes](cases/03-radial-matrix/notes.md) · [compare](cases/03-radial-matrix/compare.png) |
| **04 — Dense overview page** | 157 editable elements, dashed cards, connectors, 84 Chinese text frames | [notes](cases/04-agent-overview/notes.md) · [compare](cases/04-agent-overview/compare.png) |

<table>
<tr>
<td width="50%"><img src="cases/02-chart-gallery/outputs/preview.png" width="100%"><br>
<sub><b>02</b> — three native charts on one page (no raster content at all)</sub></td>
<td width="50%"><img src="cases/04-agent-overview/outputs/preview.png" width="100%"><br>
<sub><b>04</b> — 157 elements, every box and line editable</sub></td>
</tr>
<tr>
<td><img src="cases/03-radial-matrix/outputs/preview.png" width="100%"><br>
<sub><b>03</b> — radial matrix built from presets, not traced paths</sub></td>
<td><img src="cases/01-pie-cost-structure/outputs/preview.png" width="100%"><br>
<sub><b>01</b> — the native pie, previewed without Office</sub></td>
</tr>
</table>

The `preview.png` files are rendered by the pipeline itself (Pillow, PPT semantics), because no Office
suite is needed anywhere in the workflow.

## Install

The skill lives in [`skill/`](skill) — that folder *is* the installable skill; everything else in this
repository is documentation and cases.

**Option 1 — one command (Windows / macOS / Linux)**

```powershell
git clone https://github.com/fanxinde/shot2pptx.git
cd shot2pptx
.\install.ps1            # Windows: copies skill/ to %USERPROFILE%\.trae-cn\skills\shot2pptx
```

```bash
git clone https://github.com/fanxinde/shot2pptx.git
cd shot2pptx
./install.sh             # macOS / Linux: copies skill/ to ~/.trae-cn/skills/shot2pptx
```

Both scripts accept a product and a destination:

```powershell
.\install.ps1 -Product trae        # ~/.trae/skills/shot2pptx        (Trae, international)
.\install.ps1 -Product claude      # ~/.claude/skills/shot2pptx      (Claude Code)
.\install.ps1 -Dest 'D:\skills\shot2pptx' -Force
```

```bash
./install.sh -p trae               # ~/.trae/skills/shot2pptx
./install.sh -p claude             # ~/.claude/skills/shot2pptx
./install.sh -d /opt/skills/shot2pptx -f
```

**Option 2 — copy the folder yourself**

```bash
cp -r shot2pptx/skill ~/.claude/skills/shot2pptx     # the target folder must be named shot2pptx
```

**Option 3 — release archive** — every tag publishes `shot2pptx-skill.zip`; unzip it so that `SKILL.md`
sits at the root of `~/.trae-cn/skills/shot2pptx/`.

Then install the Python dependencies once:

```bash
pip install -r ~/.trae-cn/skills/shot2pptx/requirements.txt     # Python 3.10+
```

No PowerPoint, LibreOffice or WPS is required — the pipeline never needs an office suite.

## Use

**In an agent.** Ask for it in plain language: *"rebuild this slide screenshot as an editable pptx"*. The
skill triggers on slide screenshots, academic figures, UI mockups and report pages, and follows the whole
workflow: measure, plan, SVG, PPTX, QA. See [`skill/SKILL.md`](skill/SKILL.md) for the rules it works
under.

**As a CLI.** Once you have a plan, generation is three commands:

```bash
python skill/scripts/plan_to_svg.py  work/layout_plan.json --assets work/assets --out work/reconstruction.svg
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out work/reconstructed.pptx
python skill/scripts/render_preview.py work/layout_plan.json --assets work/assets --out work/preview.png --scale 2
```

Try the bundled example plan — no source image needed:

```bash
python skill/scripts/plan_to_pptx.py skill/examples/layout_plan.example.json --out /tmp/example.pptx
python skill/scripts/render_preview.py skill/examples/layout_plan.example.json --out /tmp/example.png
```

A full job starts one step earlier, in the measurement tools:

```bash
python skill/scripts/preprocess_image.py slide.png --out work/normalized.png --meta work/source_meta.json --sharpen
python skill/scripts/zoom_tiles.py work/normalized.png --out-dir work/tiles --scale 3 --bands 5 --manifest
python skill/scripts/detect_regions.py work/normalized.png --out work/detect_regions.json --background FFFFFF
python skill/scripts/fit_shape.py work/normalized.png --color E2E3E5 --from 412,194     # name the preset
python skill/scripts/crop_assets.py work/normalized.png work/layout_plan.json --out work/assets
python skill/scripts/validate_plan.py work/layout_plan.json
```

QA is the same plan seen twice:

```bash
python skill/scripts/check_text_fit.py work/layout_plan.json
python skill/scripts/qa_pptx_readback.py work/layout_plan.json work/reconstructed.pptx
python skill/scripts/visual_qa.py --plan work/layout_plan.json --svg work/reconstruction.svg \
    --pptx work/reconstructed.pptx --source-preview work/normalized.png \
    --generated-preview work/preview.png --out work/qa_report.md
```

## Colour: faithful by default, themed on request

**No theme is applied unless you ask for one.** The plan's `fill`, `stroke` and `color` values are the
colours sampled from the source, and they are drawn exactly as written — that is what every case above
does.

Themes exist for the opposite request ("restyle this onto our corporate palette"):

```bash
python skill/scripts/apply_theme_injection.py work/layout_plan.json --assets work/assets   # map the whole palette
python skill/scripts/plan_to_pptx.py work/layout_plan.json --assets work/assets --out out.pptx --theme report
```

`skill/themes/report_theme.py` is a neutral professional report style and the single source of truth for a
theme's colours, fonts, sizes and the four injection ladders. Icons and logos keep their colours, every
mapped colour must come from the theme palette, and a box takes the pale ladder or the dark ladder
depending on what sits inside it. Add your own look as `skill/themes/<name>_theme.py`.

## Repository layout

```
skill/SKILL.md                       the agent-facing workflow — this folder is the installable skill
skill/scripts/                       analysis, generation and QA tools
skill/references/                    plan schema, palette, prompts, checklist, rules
skill/themes/                        opt-in themes (report_theme.py is the reference implementation)
skill/macros/, skill/examples/        VBA helper and a runnable example plan
cases/                               input + plan + outputs + notes per case
install.ps1, install.sh              one-command installers
```

## Honest limitations

- Preset geometry is verified across all three renderers (Pillow, SVG, XML read-back), but only
  `block_arc` and `left_right_arrow` were ever compared against a real Office render. Anything else is
  worth one look in PowerPoint before a high-stakes delivery.
- Chart data the picture does not print is measured or estimated; such charts are marked `"estimated": true`
  and listed in `qa_report.md`.
- Polar, radial and sunburst charts have no native PowerPoint equivalent. The pipeline reproduces what it
  can as native shapes and drops what would otherwise become a shape collage pretending to be a chart
  (see [case 02](cases/02-chart-gallery/notes.md)).
- SmartArt cannot be written by `python-pptx`; composite diagrams are rebuilt as editable shape groups,
  and mind maps ship as one image asset.
- No office suite is part of the workflow, so there is no PPTX rasterisation: the Pillow preview and the
  package read-back take its place.

## License

MIT — see [LICENSE](LICENSE).
