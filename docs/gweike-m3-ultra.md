# Cutting on the Gweike M3 Ultra (mLaser)

The Gweike M3 Ultra is a **fiber laser** for metal (1200 W) combined with a **CO₂ laser** for wood,
acrylic and similar materials. The usable bed is about **1380 × 920 mm**. It is driven by **mLaser**,
Gweike's CAM/control software, which works much like CypCut.

quick-cut has a **Gweike M3 Ultra** machine preset, selected by default. It sets mm units, the bed size,
and size limits suited to a fiber laser.

> Specs come from Gweike resellers and reviews. Check them against your own machine's manual. Menu names in
> mLaser may differ slightly by version.

## Which file to use: DXF

Use the **DXF** download. mLaser is the software that knows your machine. It holds the cut charts for each
material and thickness (power, speed, gas, focus) and it applies:

- lead-ins / lead-outs
- kerf compensation
- cut order (holes before outlines)
- pierce settings

quick-cut's DXF is the plain part shape with none of these added, which is what mLaser expects. The
`.nc` / `.cnc` G-code downloads are for generic plasma tables. They contain no laser power, gas or focus
commands, so don't feed them to the M3 Ultra.

## Workflow

1. **In quick-cut** (Machine: *Gweike M3 Ultra*):
   1. Upload the image and check the *Traced image* tab. Adjust the threshold or *Invert* until everything
      you want in steel is black.
   2. Set **Art width** (mm), and pick *Silhouette* or *Sign plate*.
   3. Set **Min hole** and **Min feature** to suit your sheet (see the table below).
   4. Fix anything in red, or anything flagged in the warnings.
   5. Download the **DXF**. Keep *DXF units* on **mm**, because the Gweike software reads DXF as mm by
      default. An inch DXF would import 25.4× too small.
2. **Move the file to the machine PC** over USB stick or the network.
3. **In mLaser:**
   1. Import the DXF. If an import dialog asks for units, choose **mm**.
   2. Check the reported size matches what quick-cut showed. If it's 25.4× off, the units were wrong.
   3. Assign the **fiber** process and your material/thickness profile from the cut chart.
   4. Turn on lead-ins and kerf compensation, and let mLaser auto-sort the cut order (inner contours first).
      The layers `CUT_INNER` and `CUT_OUTER` help if you want to assign them separately.
   5. Place the part on the sheet, then run the simulation / frame trace before cutting.
4. **Cut.**

## Size limits for a fiber laser

A fiber laser cuts far finer than plasma, but small features in thick plate still fail: holes come out
tapered or don't open, and thin webs overheat and warp. Rough rules of thumb for mild steel are below.
Stainless and aluminum behave similarly; go a little larger on aluminum.

| Sheet thickness | Min hole (diameter) | Min feature (thinnest web/slot) | Bridge width |
|---|---|---|---|
| 1 mm | 1 mm | 1 mm | 2 mm |
| 2 mm | 2 mm | 1.5–2 mm | 3 mm |
| 3 mm | 3 mm | 2.5–3 mm | 4–5 mm |
| 5 mm | 5 mm | 4–5 mm | 6–8 mm |
| 6 mm+ | ≥ thickness | ≥ thickness | ≥ 1.5 × thickness |

The preset starts at min hole 2 mm, min feature 1.5 mm and bridge 3 mm (about right for 2 mm sheet).
Increase these for thicker plate. For wall art, bridges thinner than about 1.5× thickness are fragile.

## Bridges vs. mLaser micro-joints

These are different and shouldn't be confused:

- **quick-cut bridges** (orange in the preview) are **permanent** parts of the design. They hold
  islands, such as the middle of an "O", attached to the finished piece.
- **mLaser micro-joints / tabs** are tiny **temporary** uncut gaps that keep the finished part in the
  skeleton until you snap it out. Use them in mLaser if parts tip into the slats. The bridges in the DXF
  remain either way.

## Tips

- **Jerky motion or visible facets on curves:** traced curves become many short straight segments.
  Raise *Path simplify* to 0.05–0.1 mm, or use mLaser's curve smoothing / arc fitting if your version
  has one.
- **CO₂ side:** the same DXF works on the CO₂ head for wood or acrylic templates. That's a cheap way to
  test a design before cutting steel.
- **Sign plate mode:** set *Corner radius* to 3–10 mm for a finished look and safer handling.
- **Many tiny holes means many pierces.** Each pierce costs time and heat. If the cut-time estimate
  looks high, increase *Min hole* or *Despeckle*.
