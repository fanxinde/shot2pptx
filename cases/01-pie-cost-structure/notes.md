# Case 01 — Pie chart and product photos

A cost-structure strip: three labelled sections, a pie chart with eleven shares, and two product photographs.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 929 × 318 px |
| `layout_plan.json` | the semantic plan: 9 elements |
| `outputs/reconstructed.pptx` | the deliverable — 3 preset shapes, 3 text frames, 2 picture crops, 1 native pie chart |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## The pie is a chart, not a picture

This is the part that separates the pipeline from an image traced into shapes. The slicer is one
`"type": "chart"` element — a single `pie` plot with eleven categories, the measured shares as values,
per-point fills sampled from the source, white 1.2 pt separators, percentage labels and a right-hand legend:

```json
{
  "id": "chart_cost",
  "type": "chart",
  "chart": "pie",
  "categories": ["系统组装和检测", "多层绝缘系统", "…", "加氢及控制系统"],
  "series": [{ "name": "成本占比", "values": [4, 10, 14, 3, 8, 17, 3, 22, 10, 5, 4] }],
  "colors": ["#640000", "#B9B8A6", "#3D889A", "…"],
  "data_labels": "percent",
  "plot_inner": [47.72, 41.72, 194, 194]
}
```

Open the result and check the package — the chart is a chart part with its own data sheet:

```
ppt/charts/chart1.xml                     <c:pieChart> + <c:cat>/<c:val> caches
ppt/charts/_rels/chart1.xml.rels          points at the workbook below
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx the sheet PowerPoint opens on "Edit Data"
ppt/media/image1.png                      cryogenic valve photo  (the only raster content)
ppt/media/image2.png                      vacuum pump photo
```

In PowerPoint the slice colours, the percentages and the legend are all editable, and changing a number
in the data sheet re-draws the pie. Nothing in `ppt/media/` is a picture of the chart.

## Opened in a real office suite

The same `reconstructed.pptx`, opened in WPS Office — one click selects the whole slide, and the pie,
the burgundy bars, the text and the two photos are separate objects:

![the deck opened in WPS Office](proof-wps-office.png)

Then the chart was re-styled from inside the application (chart style, not the picture). The slicer
follows the new palette, the legend re-flows and the title appears — a bitmap could not do any of that:

![the pie re-styled by the office suite](proof-chart-restyled.png)

## The rest of the decisions

- The three burgundy bars are `rect` presets with the sampled `#9B3519` fill and `#730000` stroke — not traces.
- Their titles are separate text frames in SimHei 14 pt bold, centred and vertically middle-aligned, so the text is still text.
- The two product photographs are cropped from the source (`assets/asset_valve.png`, `assets/asset_pump.png`) and placed at their measured boxes: photographs are the one thing that should stay raster.
- No theme is applied, so every colour is the value sampled from the screenshot.

## Known limitations

- Values are the printed percentages (they sum to 100), so `"estimated"` is `false` — nothing was measured off the slice angles.
- The pie is pinned with `plot_inner` because PowerPoint's automatic plot layout is not the source layout.
