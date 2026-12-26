# Case 08 — Glass-substrate value chain: every stage, every supplier

A one-page industry map from a CICC research note (952 × 694 px): five process stages across the top, five
material categories along the bottom, each column carrying its own supplier names with tickers, and the
middle band showing how a hole becomes a plated, patterned, finished substrate. **134 elements, 68 of them
logo crops — 68 shapes and text frames stay editable.**

| File | What it is |
|---|---|
| `source.png` | the input screenshot, 952 × 694 px (footer notes removed) |
| `layout_plan.json` | the semantic plan: 134 elements (27 rects, 27 texts, 12 connectors, 68 logo crops) |
| `outputs/reconstructed.pptx` | the deliverable — 59 native shapes/text frames plus 68 logo pictures |
| `outputs/reconstruction.svg` | the vector twin, drawn from the same plan |
| `outputs/preview.png` | the plan rendered through Pillow, no Office involved |
| `compare.png` | source above, reconstruction below |

![source above, reconstruction below](compare.png)

## What is editable, what is a picture

- **15 stage and material bars** (`TGV` … `监测与检测（AOI/AXI）`, `玻璃芯板` … `干膜光刻胶`) are native
  rectangles with a real text frame: re-type a stage name and the bar keeps its shape.
- **10 supplier panels** are one rectangle plus one text frame each, one company per line — 66 lines with
  their tickers (`(5201.T)`, `(MYCR.ST)`, `(3037.TW)`, `(000150.KS)` …). This is the part of the page that
  gets edited most, so it stays text.
- **The three-bar flow band, the dashed frame, the legend chips and the 14 connectors** are native shapes
  and polylines; the arrows carry real arrowheads, and the two-stage frame around `填孔布线` / `外层制造`
  is a rounded rectangle with a dashed stroke.
- **68 logo crops** are the only raster content (`ppt/media/image1…68.png`), one per logo, so each wordmark
  keeps its own artwork. Redrawing AGC, CORNING, USHIO, Rogers or TECHNiC by hand would be slower and worse;
  a logo is the one thing in a deck that is *supposed* to be a picture.

## Both footer lines are gone

The original page ends with two blue footer lines and the rules under them; none of it is in the plan any more:

```
注：主要统计海外供应商                     <- removed (text + its underline)
资料来源：Yole，各公司官网，中金公司研究部   <- removed (text + its underline)
```

Nothing was painted over in the deck — the footer was the last thing on the page, so the dropped lines
simply are not elements. Rebuilding from the plan gives a deck whose only difference from the earlier build
is that footer: 59 shapes instead of 61, 12 connectors instead of 14, 68 pictures unchanged,
`qa_pptx_readback.py` reads back 134 elements with **0 findings**, and no `注：`, `资料来源`, `中金` or
`Yole` text appears anywhere in the slide XML or the SVG.

`source.png` in this case is the same screenshot with both footer lines whited out, so `compare.png` does not
carry them either.

## How the plan was measured

1. Colour clustering gave the exact bar rectangles (`#BF6C1A` process row, `#721C00` material row,
   `#61667C` flow row and the `流程` chip) and the ten `#D8D9DA` supplier panels.
2. A dark-maroon mask (`#200500`) gave the connector geometry: two short arrows between the stage bars, a
   three-step polyline from `孔金属化和电镀` back to `TGV`, the elbow from `成孔` up to `TGV`, the chain
   through the flow band, and the drops into the material row.
3. Every logo was cropped on its own bounding box (68 of them) rather than as a strip, so a wordmark can be
   moved, re-sized or replaced without dragging its neighbours along.
4. The 66 supplier lines were read off 4× crops of the panels and typed in; characters below 6 px are the
   limit of that method, so a ticker or two may deserve a second look in the deck.

## Known limitations

- The 68 logo crops are images: they cannot be recoloured or re-typed. A new supplier means a new crop.
- The preview draws the dashed frame as a solid hairline; PowerPoint and the SVG show the dashes.
- One supplier line in the source (`麦德美爱法 (ESLN)`) is 7 px tall and was transcribed from a 10× zoom —
  worth a glance against the original note.
