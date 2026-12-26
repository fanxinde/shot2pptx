# Case 02 — A six-panel chart page

Six panels on one page: clustered columns, stacked columns, 100 % stacked columns, and three radial
chart types underneath.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 1450 × 644 px |
| `layout_plan.json` | the semantic plan: 191 elements |
| `outputs/reconstructed.pptx` | the deliverable — 3 native chart parts + 188 native shapes and text frames |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## Panel by panel

**Top row — native charts.** Three real chart parts, each with its own data sheet:

```
ppt/charts/chart1.xml   barChart, 7 series        +  ppt/embeddings/Microsoft_Excel_Sheet1.xlsx
ppt/charts/chart2.xml   barChart, 6 series, stacked            +  …Sheet2.xlsx
ppt/charts/chart3.xml   barChart, 6 series, 100 % stacked axis +  …Sheet3.xlsx
ppt/media/              empty — nothing on this page is a raster
```

- `chart1` carries the per-region colours as one series per region, so its legend names and colours the
  regions exactly like the source.
- `chart2` is `"stacked": true`; `chart3` adds a `0–100 %` value axis — how PowerPoint expresses a
  100 % stacked column.

**Bottom row — no native chart type exists.** Polar bars, radial stacked bars and radial stacked wedges
are chart types PowerPoint does not have. Rather than fake them with a picture, they are rebuilt from
native presets driven by the values measured off the picture:

- panel 4: 7 concentric `block_arc` rings, one per region, each sweep `value / 150000 × 360°`;
- panel 5: 7 angular sectors of 6 stacked `block_arc` bands each — 42 arcs, one per region-category;
- panel 6: 7 `pie` wedges plus 35 `block_arc` tiers.

That is 84 `block_arc` presets and 7 `pie` shapes in total. Every arc keeps its start/end angle and its
thickness as adjustable handles, and the three renderers agree because they all read the same
`angles` / `thickness` fields.

## Known limitations

- The polar panels are **shapes, not charts**: you can restyle and reshape an arc, but there is no data
  sheet to edit, because PowerPoint has no polar plot to attach one to. This is the one place where the
  "a chart is always a chart" rule cannot be met, and the plan says so per element.
- Their data is measured (`"estimated": true`): segment boundaries inside the radial stacks are read off
  pixel bands, accurate to about one band.
- In `chart1` the visible bar of each category sits at its series slot rather than the category centre
  (about three bar widths off at the ends) — the price of encoding per-category colours as series, and
  the preview shows exactly the offset PowerPoint will show.
