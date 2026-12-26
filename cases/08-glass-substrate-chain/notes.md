# Case 08 — Glass-substrate value chain: every stage, every supplier

A one-page industry map from a CICC research note (952 × 694 px): five process stages across the top, five
material categories along the bottom, each column carrying its own supplier names with tickers, and the
middle band showing how a hole becomes a plated, patterned, finished substrate.

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 952 × 694 px |
| `layout_plan.json` | the semantic plan: 101 elements, 30 logo strips, 28 text frames |
| `outputs/reconstructed.pptx` | the deliverable — 15 stage/material bars, 10 supplier panels, 16 connectors, 30 logo strips |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## What is editable, what is a picture

- **All 15 bars** (`TGV` … `监测与检测（AOI/AXI）`, `玻璃芯板` … `干膜光刻胶`) are native rectangles with a real
  text frame: re-type a stage name and the bar keeps its shape.
- **All 10 supplier panels** are one rectangle plus one text frame each, one company per line — 66 lines in
  total, including the tickers (`(5201.T)`, `(MYCR.ST)`, `(3037.TW)`, `(000150.KS)` …). They are the part of
  this slide that gets edited most, so they stay text.
- **The legend, the three-bar flow band and the 16 connectors** are native shapes and lines; the dashed
  frame around `填孔布线` / `外层制造` is a rounded rectangle with a dashed stroke, and the arrows carry real
  arrowheads.
- **30 logo strips** are the only raster content: each row of supplier artwork is cropped once from the
  source (`ppt/media/image1…30.png`). Redrawing AGC, CORNING, USHIO, Rogers or TECHNiC by hand would be
  both slower and worse; a logo is the one thing in a deck that is *supposed* to be a picture.

## The bottom-left source line is gone

The original slide ends with two footer lines. The plan keeps the first and drops the second:

```
注：主要统计海外供应商                     <- kept, as a text frame
资料来源：Yole，各公司官网，中金公司研究部   <- removed: not in the plan, so not in the SVG or the deck
```

Nothing had to be painted over: the footer was the last thing on the page, so the dropped line simply is
not an element. `qa_pptx_readback.py` reads the deck back and finds no `资料来源` / `Yole` anywhere in the
slide XML (101 elements, 0 findings), while the `注：` line is present and editable.

## How the plan was measured

1. Colour clustering on `source.png` gave the exact bar rectangles (`#BF6C1A` for the process row,
   `#721C00` for the material row, `#61667C` for the flow row and the `流程` chip) and the ten
   `#D8D9DA` supplier panels.
2. A maroon mask (`#7A1F00`) gave the connector rails: one rail at y = 294 under the stage bars with five
   up-arrows, three chained arrows through the flow band at y = 322, and drops into the material row.
3. Rows of logos were found by projecting each column's ink onto y and cutting at the white gaps — 30
   strips, each cropped at its column width so a strip can never clip a wordmark.
4. The 66 supplier lines were read off 4× crops of the panels and typed in; characters smaller than 6 px
   are the limit of that method, so a ticker or two may need a second look in the deck.

## Known limitations

- The 30 logo strips are images: they cannot be recoloured or re-typed. A new supplier means a new crop.
- The preview's dashed frame renders as a solid hairline (the dashed stroke is a deck/vector property);
  PowerPoint and the SVG show the dashes.
- One supplier line in the source (`麦德美爱法 (ESLN)`) is 7 px tall and was transcribed from a 10× zoom —
  worth a glance against the original note.
