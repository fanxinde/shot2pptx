# Quality Checklist

Before final delivery, check the following.

## Theme & deliverable policy

- [ ] Default is a faithful deliverable: the plan's sampled source colours are drawn 1:1, no `apply_theme_injection.py` run, no `--theme` passed.
- [ ] A theme is applied (`--theme report` + injection) only when the user asked for a themed/restyled deck; the choice is stated in `qa_report.md`.
- [ ] When themed, the full palette replacement is ranked by area share, by the four rules: (1) icons and logos keep their source colours, injector printed `assets kept in source colours`; (2) injector printed `non-palette colours left in plan: none`; (3) boxes with images sit on the light ladder `LIGHT_PRIORITY` (largest = palest), text-only boxes and accents on the dark ladder `KEY_PRIORITY` (largest dark identity = `1F3864`). (4) connector lines (line style irrelevant): the largest line identity takes `LINE_IMPORTANT`, the others gray (`LINE_SECONDARY`); plan `"important"` / `"secondary"` hints honoured; the ranking lines show `LINE important` / `LINE secondary`. Contrast-guard list copied into `qa_report.md` together with the ranking lines.
- [ ] Only the final PPTX + SVG pair is in the delivery location.
- [ ] No source-decoration artifacts in the output: bookmark ribbons, folded corners, page curls, background textures, watermarks, UI chrome.
- [ ] No superscript glyph characters (¹²³) in any text (SimHei renders tofu).

## Visual fidelity

- [ ] Canvas ratio matches source.
- [ ] Main margins match source.
- [ ] Title position and hierarchy match source.
- [ ] Background color/gradient is close.
- [ ] Card positions and sizes are aligned.
- [ ] Image crops are not stretched.
- [ ] Logos and screenshots are faithful.
- [ ] No visible random artifacts.

## Text correctness

- [ ] Chinese characters are correct.
- [ ] Numbers, units, dates, and names are correct.
- [ ] No OCR garbage.
- [ ] Line breaks are intentional.
- [ ] Font size is readable.

## Editability

- [ ] Main headings editable.
- [ ] Body text editable when legible.
- [ ] Cards/lines editable.
- [ ] Simple charts/tables editable when feasible.
- [ ] Complex assets are documented as image-based.

## Image crops

- [ ] Contact sheet of all crops reviewed one by one (not just the full-page preview).
- [ ] No letter descenders / label-bottom fragments in icon crops.
- [ ] No stray arrow lines or neighboring-box edges in crops.
- [ ] No phantom crops from misread canvas edges (verify edge content at high zoom).

## SVG ↔ PPTX parity

- [ ] `plan_to_svg.py` self-check ran with zero warnings (explicit fills, font chain).
- [ ] SVG text uses `Arial, 黑体, sans-serif` chain when a theme is active.
- [ ] Both files render from the same plan + same theme (no hand-edited divergence).

## Output files

- [ ] `reconstructed.pptx` opens.
- [ ] `reconstruction.svg` opens.
- [ ] `layout_plan.json` validates.
- [ ] `assets/` contains required crops.
- [ ] `qa_report.md` states limitations.
- [ ] `qa_pptx_readback.py plan.json out.pptx` reports 0 findings (no office suite needed).

## Text fitting

- [ ] `check_text_fit.py` ran on the final plan and reports nothing (no overflow, no off-centre label boxes); the preview's text blocks were still looked at against the source.

## Composite diagrams

- [ ] A funnel, pyramid, timeline, flywheel or org diagram in the picture is ONE element of its type — never hand-traced tiers or spliced arrows.
- [ ] The stages/events/nodes carry the picture's data (count, order, printed values) and sampled source colours; the injector's ranking output was read.
- [ ] `qa_pptx_readback.py` verified every part shape and label of the diagram.

## Native charts

- [ ] Every column, bar, line, area, pie, doughnut, radar, combo or 3-D pie chart in the picture is a `chart` element with its data — none is an asset crop, a traced polygon or a leftover in a fallback image. A line over columns is one `combo` element (never two stacked charts); a 3-D pie is `pie3d`.
- [ ] Values come from printed data labels, otherwise from `measure_chart.py` (gridlines matched to the axis ticks, or `--map`), otherwise from a stated estimate; `"estimated": true` is set and `qa_report.md` says which chart's data was estimated.
- [ ] `value_axis` equals the picture's axis; categories and series names are the picture's text.
- [ ] Series and slice colours in the plan are the sampled source colours; after injection they are on the dark ladder in the order of the area they paint.
- [ ] `qa_pptx_readback.py` reports the chart with no finding (type, categories, values, colours, axis, labels, legend).
- [ ] An unsupported chart (scatter, bubble, stock, 3-D columns, error bars) is modelled with the closest type and the report says so.

## Native preset shapes

- [ ] `fit_shape.py` was run on every solid-colour region (`use: <preset>` → the plan has that preset with the printed box / `adj` / `rot`; `no preset is close enough` → `fit_arc_shape.py` for a ring, otherwise traced and the reason written in `qa_report.md`). No regular shape was traced because tracing was quicker.
- [ ] Ring-shaped regions were measured first (`fit_arc_shape.py`: median residual <= 0.5 px -> `block_arc`), not traced.
- [ ] A flat cut (baseline, centre gap) uses `cut` on the block arc; no radial end stands in for a straight cut.
- [ ] Every end of every ring was classified (`fit_arc_shape.py` prints radial / cut), thin arcs included: on a thin ring a straight cut looks radial by angle (under one degree). A tilted or ragged end in the source's line sample means the end was read wrongly.
- [ ] A shape with an outline (`fit_shape.py` prints `outline: …`) has the outline's centre line as its box and a measured `stroke` / `stroke_width`.
- [ ] A preset other than `block_arc` / `left_right_arrow` whose exact outline matters is noted in `qa_report.md` as not render-checked in Office.
- [ ] Every preset used in the plan has geometry in `scripts/preset_shapes.py` (otherwise the generator warns and draws a rectangle).
- [ ] The SVG was rendered and looked at (arc flags), not only the Pillow preview.
