# Case 04 — A dashboard with two value axes

A monthly profit dashboard: twelve months, three bar series, two line series, a left axis in absolute
values, a right axis in percent, six dashed gridlines and a hand-built legend.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 2228 × 1030 px |
| `layout_plan.json` | the semantic plan: 29 elements — 2 charts, 13 text frames, 8 lines, 3 dots, 3 swatches |
| `outputs/reconstructed.pptx` | the deliverable — 2 native chart parts + 27 shapes and text frames |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## How a two-axis figure becomes native

The source is one combination chart: bars on the left axis, lines on a right axis. `python-pptx` has no API
for a mixed chart, so this case was built before the `combo` element existed and stacks **two native charts
on the same plot rect** (the newer `combo` element, which keeps one part and one data sheet, is shown in
[case 06](../06-combo-dual-axis/notes.md)):

- `c_bars` — a `column` chart, 3 series, 12 categories, `value_axis` 0–100 step 20, data labels on,
  `gap_width` 35;
- `c_lines` — a `line` chart, 2 series, every axis and gridline hidden, markers on, `0%` labels;
- both share `plot_inner = [75, 8, 2032.32, 779]`, written as `<c:manualLayout>`, so the two plots line up
  to the pixel and the line points land in the middle of each bar group;
- the right-hand percent scale (100 % … 0 %) is six `text` elements — this case models two plain charts, so
  the second scale travels as text and stays editable (the `combo` element carries its own `secondary_axis`,
  see case 06);
- the six dashed gridlines, the three colour swatches, the two line samples and the legend text are
  separate `line` / `rect` / `text` elements, because the source legend is a custom row rather than a
  chart legend.

Both chart parts ship with their own embedded workbook, so editing a month's value moves the bar, and
editing a rate moves the line and its label.

```bash
python skill/scripts/qa_pptx_readback.py cases/04-profit-dashboard/layout_plan.json \
    cases/04-profit-dashboard/outputs/reconstructed.pptx
# read-back: 29 elements, 0 finding(s)
```

## Known limitations

- Two overlapping chart frames mean the upper chart's transparent plot sits over the lower one's; when
  editing in PowerPoint, click a bar first and use Tab to reach the line chart.
- The percentages are read from the printed labels; nothing here is estimated, so the deck edits cleanly.
- The right-hand axis is text, not an axis: it will not rescale itself when the data changes.
