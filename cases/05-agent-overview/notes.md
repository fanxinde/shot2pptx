# Case 05 — A dense overview page, all editable

An agent-technology overview: a burgundy title bar, four section bands, and a grid of dashed and solid
cards holding 84 separate lines of Chinese text.

| File | What it is |
|---|---|
| `source.png` | the input image, 981 × 826 px |
| `layout_plan.json` | the semantic plan: 157 elements — 68 rectangles, 5 lines, 84 text frames |
| `outputs/reconstructed.pptx` | the deliverable |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## Why this case exists

It is the density test. A 157-element page is where an OCR-to-PPT converter collapses into overlapping
free-floating text boxes; here every box is a shape the reader can drag, and every line is a text frame
that belongs to a box.

- 68 `rect` presets: section bands, card borders, badges and the title bar.
- 20 of them carry `"stroke_dash": "dash"`, so dashed cards stay dashed cards (and stay editable) rather
  than being rasterised or traced as eight separate segments.
- 5 `line` elements with `"arrow_end": true` for the symbol-system diagram, so the connectors stay attached
  to the layout when the boxes move.
- 84 text frames, sized with real font metrics before generation — `check_text_fit.py` reports
  `0 finding(s) in 84 text elements`, which is why nothing spills out of its card in the preview.
- No images and no charts: `ppt/media/` is empty in this deck.

## Known limitations

- Text metrics are measured on the machine that builds the plan; a deck that requests an installed font is
  laid out for that font, and PowerPoint may re-flow a line if the font is missing on the viewer's machine.
- Bands that share one continuous border in the source are separate rectangles here, because they hold
  separate content groups; the shared edge is drawn twice at 1 pt and is invisible in practice.
