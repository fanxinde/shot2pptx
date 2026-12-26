# Case 03 — A radial product matrix, nothing traced

An organic-silicone thermal-filler product matrix: one hub, five category ovals, seven pills with their
note lines, four form labels and two thin concentric rings.

| File | What it is |
|---|---|
| `source.png` | the input image, 753 × 684 px |
| `layout_plan.json` | the semantic plan: 68 elements — 25 ellipses, 7 rounded rectangles, 36 text frames |
| `outputs/reconstructed.pptx` | the deliverable — every element editable |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## Why this case exists

It has no charts and no pictures, so it isolates the shape work:

- 25 `ellipse` presets: the hub, the five category ovals, the 17 bullet dots and the two thin rings.
- 7 `roundRect` presets for the pills, each with its measured box, so the shape keeps its handles and its
  corner radius instead of being flattened into a path.
- 36 text frames: a pill caption is a text frame separate from its pill, and every note line is its own
  frame — so re-typing a note never re-shapes a pill.
- The two rings are `ellipse` shapes with a 1 px pale stroke, not traced outlines, which is why they stay
  round when the deck is resized.
- Every colour is the sampled source colour; nothing here went through `apply_theme_injection.py`.

Nothing in this plan is a freeform. A freeform keeps the ±1 px jitter of the mask it was traced from and
reads as a wobbly, over-complex shape; a preset keeps its handles and snaps cleanly to a new size.

## Known limitations

- The bullet dots are separate 10 px ellipses rather than a list style, because the source lines wrap
  differently from any built-in bullet indentation.
- The two rings are drawn as full ellipses under the oval cluster; the source rings are equally pale, so
  no clipping artefacts show, but they cannot be trimmed to an arc.
