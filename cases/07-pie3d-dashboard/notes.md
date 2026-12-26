# Case 07 — A 3-D pie on a portrait report page

A page from a 2024 threat-report infographic (1080 × 1527 px, portrait): a column chart with a line laid
over it, and a 3-D pie underneath. 70 elements, three of them native charts.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 1080 × 1527 px |
| `layout_plan.json` | the semantic plan: 70 elements, 3 of them charts (column, line, pie3d) |
| `outputs/reconstructed.pptx` | the deliverable — 3 native chart parts, 60+ shapes and text frames, 1 logo crop |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## The pie is a real 3-D pie chart

```json
{
  "id": "chart_pie", "type": "chart", "chart": "pie3d",
  "x": 138, "y": 950, "w": 655, "h": 393,
  "plot_inner": [107, 46, 441, 258],
  "categories": ["超危", "高危", "中危", "低危"],
  "series": [{ "name": "占比", "values": [12.8, 34.9, 49.3, 2.9] }],
  "colors": ["#4E80BA", "#BD4D4C", "#99B958", "#786098"],
  "view3d": { "rotX": 30, "rotY": 0, "perspective": 30 },
  "pie3d": { "ry_ratio": 0.4626, "depth_ratio": 0.2392 }
}
```

`plan_to_pptx.py` creates the part as a pie, then renames the plot to `<c:pie3DChart>`, drops
`<c:firstSliceAng>` (a 3-D pie has none) and inserts `<c:view3D><c:rotX val="30"/>…<c:perspective val="30"/>`.
The four slice fills are still per-point `<c:dPt>` elements, so each slice stays individually colourable:

```
ppt/charts/chart1.xml   <c:barChart>   8 years × 4 risk levels
ppt/charts/chart2.xml   <c:pie3DChart> + <c:view3D> + one <c:dPt> per slice
ppt/charts/chart3.xml   <c:lineChart>  the total, same categories, same plot_inner
ppt/embeddings/…xlsx    three data sheets — the pie's shares are editable numbers
```

In PowerPoint the pie is therefore a 3-D pie object: rotating the view (Chart Design ▸ 3-D rotation),
changing a share in the data sheet or re-colouring one slice all work on the chart, not on a picture.

## Two renderers, one projection

The SVG and the Pillow preview have no chart engine, so `charts.py` extrudes the solid itself: the top face
is an ellipse squashed by `ry_ratio`, the visible side wall is the lower-half arc band pushed down by
`depth_ratio × r`, and each wall segment is the slice colour darkened to 80 %. Those two hints only shape the
preview — the deck lets PowerPoint compute the real projection from `view3D`, which is why the preview and the
delivered slide read as the same figure without being pixel-identical.

## The rest of the page

- **The stacked look is two elements.** The columns (`column`, four risk levels) and the total line
  (`line`, markers on) are two chart parts sharing the same `plot_inner` — the line sits on top of the bars
  exactly where the source draws it. A combo element would also work; here the two series never share a
  scale and the source draws them as two figures.
- **The category and value axes are switched off** (`value_axis_hidden`, `category_axis_hidden`,
  `category_ticks: false`) because the source prints its own year labels and legend as separate shapes.
- **60+ shapes and text frames** carry the header band, the section titles, the legend swatches and the body
  copy — all editable, none of them a screenshot.

## Known limitations

- 70 elements on a portrait page: the source's own legend and slice labels are separate text/shape elements,
  so they keep their measured boxes instead of becoming chart labels.
- The 3-D pie's wall is an approximation in the two non-Office renderers (see above); only PowerPoint draws
  the true projected solid.
- Values are the printed percentages (they sum to 100), so `"estimated"` is `false`.
