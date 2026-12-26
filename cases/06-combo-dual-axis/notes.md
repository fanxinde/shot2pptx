# Case 06 — Two dual-axis combo charts

A research-report page: a headline, a paragraph of body copy, and two charts that each put a line on a
right-hand axis over a column series — the classic "volume + growth rate" figure.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 1920 × 1080 px |
| `layout_plan.json` | the semantic plan: 10 elements, 2 of them combo charts |
| `outputs/reconstructed.pptx` | the deliverable — 2 native combo charts, 6 text frames, 1 diamond preset, 1 logo crop |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## One element, two plots, two axes

A combo is **one** `"type": "chart"` element. Each series says which plot it belongs to and which axis it
reads; `value_axis` is the left axis, `secondary_axis` the right one:

```json
{
  "id": "c_beds",
  "type": "chart",
  "chart": "combo",
  "x": 60, "y": 378, "w": 900, "h": 612,
  "plot_inner": [53.9, 18, 743.4, 500],
  "categories": ["2016", "2017", "2018", "2019", "2020", "2021", "2022"],
  "series": [
    { "name": "床位", "kind": "bar", "values": [29.5, 30.9, 29.1, 30.5, 33.0, 30.4, 37.7],
      "color": "#1C9FD3", "label_format": "0.00", "label_color": "#21718B" },
    { "name": "增速", "kind": "line", "axis": "secondary",
      "values": [-0.084, 0.047, -0.058, 0.048, 0.082, -0.078, 0.2401],
      "color": "#EB8A21", "line_width": 3.5, "label_format": "0.00%", "label_color": "#8A5A1E" }
  ],
  "value_axis": { "min": 0, "max": 40, "unit": 5 },
  "secondary_axis": { "min": -0.15, "max": 0.3, "unit": 0.05, "format": "0%;-0%" },
  "data_labels": true, "gap_width": 232, "legend": "bottom"
}
```

The plan is one element; the deck is one chart part holding **two** plots. `plan_to_pptx.py` builds the
chart with every series as a column first — so the embedded workbook really contains both data columns —
then moves the line series into a `<c:lineChart>` of its own and appends the right-hand axis:

```
ppt/charts/chart1.xml   <c:barChart>…<c:lineChart>… <c:catAx> ×2 <c:valAx> ×2
ppt/charts/chart2.xml   the same, nine categories
ppt/embeddings/Microsoft_Excel_Sheet1.xlsx   both series per chart; "Edit Data" shows the real numbers
ppt/media/image1.png    the 亿欧 / 昂东数智 logo (the only raster content)
```

So in PowerPoint the bars, the line, the primary axis, the secondary axis, the legend and the two
different label formats (`0.00` on the bars, `0.00%` on the line) are all native chart objects: change a
growth number in the data sheet and the line, its label and the right-hand axis re-draw.

`qa_pptx_readback.py` reads the part back and checks the two plots, every value, both axis ranges and
units, the per-series label switches and the legend position (`0 findings`).

## What the pipeline had to reproduce

- **Two different data labels on one chart.** Bars print `29.50`, the line prints `-8.40%`, in two different
  colours and sizes. Each series carries its own `label_format` / `label_color` / `label_size`; the writer
  injects a per-series `<c:dLbls>` instead of one plot-wide label block.
- **A right-hand axis with its own scale.** `secondary_axis` is `-15 % … 30 %` on step 5 for the first chart
  and `0 … 70 %` on step 10 for the second — both are written as a real `<c:valAx axPos="r">` crossing at the
  secondary category axis.
- **The same plot geometry across both panels.** `plot_inner` pins the shared top edge (y = 396) and the
  plot width/height, so the two charts on one row draw with equal bar widths and equal plot heights.
- **Chinese typography inside the chart.** The chart element's `font_family` reaches the axis ticks, the
  legend and the injected data labels (latin + `a:ea`), so no chart text falls back to the Office theme.

## Known limitations

- The source deck hand-placed a few individual growth labels to dodge a bar label. The plan does not model
  per-point label offsets: PowerPoint (and the preview) lay every label out from its series' position, so a
  couple of percentages sit closer to a neighbouring label than in the original picture.
- The growth rates are computed from the printed bar values, not read off the line — the two panels are
  therefore consistent even where the source rounded differently.
- Both plots are pinned with an explicit `plot_inner`, so `align_plots.py` has nothing to change here; the
  measured rects are already in the plan.
