# Case 02 — Three native column charts on one page

A chart row from a market-analysis deck: clustered columns, stacked columns and 100 % stacked columns,
each with its own legend, axis labels and category labels.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 1450 × 284 px |
| `layout_plan.json` | the semantic plan: 3 panel frames + 3 chart elements |
| `outputs/reconstructed.pptx` | the deliverable — 4 preset shapes and 3 native chart parts |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## Everything here is a chart part

```
ppt/charts/chart1.xml   barChart, 7 series  +  ppt/embeddings/Microsoft_Excel_Sheet1.xlsx
ppt/charts/chart2.xml   barChart, 6 series (stacked)  +  …Sheet2.xlsx
ppt/charts/chart3.xml   barChart, 6 series (100 % stacked)  +  …Sheet3.xlsx
ppt/media/              empty — nothing on this page is a raster
```

- `chart1` is a clustered column chart. Its per-region colours are carried as one series per region (a
  diagonal matrix): six of the seven bars in each category are zero-height, which is invisible in every
  renderer, and the legend then names and colours the regions exactly like the source.
- `chart2` is `"stacked": true`; `chart3` adds `"stacked": true` with a `0%–100%` value axis, which is how
  PowerPoint expresses a 100 % stacked column.
- Panel frames are `rect` presets with a `#D9D9D9` hairline stroke; every title, category label and value
  label is drawn by the chart itself, so the chart stays a chart when the text changes.

## Known limitations

- The source page had six panels; this case keeps the column row. The other three panels are polar and
  radial chart types that PowerPoint has no native equivalent for, and reproducing them as stacked
  wedges would have produced shapes that look like a chart without being one. They were dropped rather
  than faked.
- In `chart1` the visible bar of each category sits at its series slot rather than the category centre
  (about three bar widths off at the ends). That is the price of encoding per-category colours as series,
  and the preview shows exactly the same offset PowerPoint will show.
