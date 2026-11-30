# Sample library

Ten demo images designed for quick-cut and for metal yard or wall art. Each one is a **solid black
silhouette with white cutouts**:

- black = steel you keep
- white = cut away

This style gives the cleanest result, unlike outline drawings, which trace as thin rings.

Use the default **Silhouette** style. Every image except the states traces to a **single connected piece**,
ready to weld to a stake or a container wall.

| File | Size tested (Gweike preset, 300 mm wide) | Pieces | Notes |
|---|---|---|---|
| `slug.png` | 300 × 207 mm | 1 | Eye-stalks and back spots. Stalks are ~7 mm wide at this size; go larger for thick plate. |
| `capybaras.png` | 300 × 159 mm | 1 | Mama (with an orange on her head) and baby on a shared ground bar. The bar is a natural weld line for a stake. |
| `alaska.png` | 294 × 235 mm | 6 | Real outline (Census data). Includes Kodiak and the larger Panhandle / Aleutian islands as separate pieces. |
| `oregon.png` | 300 × 224 mm | 1 | Real outline. |
| `washington.png` | 300 × 197 mm | 3 | Real outline including Puget Sound. Two islands come out as separate pieces. |
| `deer.png` | 300 × 384 mm | 1 | Standing buck. Antler tines are the finest detail; cut at ≥ 300 mm wide. |
| `forest_spirit.png` | 300 × 364 mm | 1 | An original round forest creature, in place of the requested Totoro (see below). |
| `cello.png` | 300 × 406 mm | 1 | With bow, f-holes, scroll and endpin. Cuts nicely tall: try 300 mm *wide*, which makes it ~400 mm tall. |
| `pizza.png` | 300 × 341 mm | 1 | Pepperoni cutouts and a crust line. Good for a sign over a container kitchen. |
| `happy_bean.png` | 300 × 414 mm | 1 | The sad bean's happier sibling: same bean, but beaming and waving. |

## Demo tips

- Start with **`happy_bean.png`** or **`pizza.png`**. They trace instantly and look great in the preview.
- **`capybaras.png`** in *Sign plate* style shows off automatic bridges. Every steel island that would
  drop out of the stencil (eyes, nose, the orange's highlight and so on, 15 in all) gets tabbed to the plate.
- **States:** the warnings list the separate island pieces. Raise *Min loose piece* to 25 mm to drop
  them and keep a single mainland piece (checked for Alaska and Washington).
- **Size:** around 300–600 mm wide is the sweet spot for these at 1.5–3 mm sheet. Smaller sizes push the
  thinnest details (antler tines, eye-stalks, bean fingers) below the minimum feature size, and the app
  will remove them.

## Editing

The editable sources are in `svg/`. They are plain SVG, so edit in Inkscape or any text editor, then
re-export PNGs:

```bash
for f in svg/*.svg; do rsvg-convert -w 1200 "$f" -o "$(basename "${f%.svg}").png"; done
```

## About the Totoro request

Totoro is a Studio Ghibli character, so it isn't included here. `forest_spirit.png` is an original
character in a similar cozy spirit. If you have Totoro art you're licensed to use, drop it in this folder.
A high-contrast silhouette works best.

## Data credit

State outlines are projected (Albers equal-area conic) from US Census Bureau boundary data, which is
public domain, via the per-state GeoJSON files at
<https://github.com/glynnbird/usstatesgeojson>.
