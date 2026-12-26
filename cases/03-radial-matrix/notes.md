# Case 03 — A radial product matrix, nothing traced

An organic-silicone thermal-filler product matrix: one hub, five category ovals, seven pills with their
note lines, four axis labels, three concentric orbit rings and a two-line footer note.

| File | What it is |
|---|---|
| `source.png` | the input image, 750 × 735 px |
| `layout_plan.json` | the semantic plan: 61 elements — 26 ellipses, 7 rounded rectangles, 27 text frames, 1 canvas |
| `outputs/reconstructed.pptx` | the deliverable — every element editable |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## Why this case exists

It has no charts and no pictures, so it isolates the shape work:

- 26 `ellipse` presets: the hub, the five category ovals, the 17 bullet dots and the three orbit rings.
- 7 `roundRect` presets for the pills, each with its measured box, so a pill keeps its handles and its
  corner radius instead of being flattened into a path.
- 27 text frames: a pill caption is a text frame separate from its pill, every note line is its own
  frame, so re-typing a note never re-shapes a pill.
- The three rings were fitted on a cleaned grey-line mask (colour blocks dilated, text masked out) and
  verified by overlaying the fit on the source; the earlier two-ring fit was biased by anti-aliased
  glyph pixels.
- Every colour is the sampled source colour; nothing here went through `apply_theme_injection.py`.

Nothing in this plan is a freeform. A freeform keeps the ±1 px jitter of the mask it was traced from and
reads as a wobbly, over-complex shape; a preset keeps its handles and snaps cleanly to a new size.

## Known limitations

- The bullet dots are separate 10 px ellipses rather than a list style, because the source lines wrap
  differently from any built-in bullet indentation.
- Soft drop shadows on the source colour blocks are not reproduced: the Pillow preview and the SVG cannot
  render theme effects, so a `shadow` flag would make the PPTX disagree with its own preview. The
  difference is confined to 1–2 px edges.
- The source footer is clipped at the right edge; it was rebuilt from the visible text only and the last
  line is flagged `needs_review` in the plan.
