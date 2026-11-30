# quick-cut

Upload an image and get a cut-ready **DXF** (for laser or plasma CAM) or generic plasma G-code (**.nc** /
**.cnc**). No AI: it uses classic image processing (OpenCV) and computational geometry (Shapely).

**Gweike M3 Ultra / mLaser users:** use the DXF. See [docs/gweike-m3-ultra.md](docs/gweike-m3-ultra.md).

```bash
docker compose up --build
# open http://localhost:8000
```

To shut it down:

- If it's running in the foreground (started without `-d`), press `Ctrl+C`.
- Then, or if it was started with `-d`, run this from the project folder:

  ```bash
  docker compose down
  ```

`down` stops and removes the container but keeps the built image, so the next `up` starts in seconds.
`docker compose stop` only pauses it; `docker compose start` resumes it. The app stores nothing, so
neither loses any data. To also delete the image, use `docker compose down --rmi local`.

For macOS (Intel and Apple Silicon), Windows (x64 and ARM), Linux, offline shop PCs and running without
Docker, see [docs/running.md](docs/running.md).

## How it works

1. **Trace:** grayscale → blur → threshold (Otsu auto, or manual) → despeckle → contour tracing with
   nesting, so letters keep their holes.
2. **Scale:** pixels → real size from the art width you enter. Y is flipped so the origin is bottom-left.
3. **Style:**
   - *Silhouette:* dark pixels become steel.
   - *Sign plate:* a rectangular plate with the dark areas cut out (stencil).
4. **Cutting limits** (set per machine by the *Machine* preset):
   - *Min feature:* removes steel webs and slots thinner than the machine can hold or cut.
   - *Min hole:* fills holes smaller than about the material thickness, since they won't pierce cleanly.
   - *Min loose piece:* drops specks.
5. **Bridges:** finds "islands", meaning pieces sitting inside a hole such as the middle of an `O`, and ties
   each one to its nearest neighbor with a straight tab so nothing falls through the slats.
6. **Toolpaths (G-code only):**
   - Kerf compensation (the path is offset by kerf/2).
   - Holes are cut before the outline so the part stays rigid.
   - Outlines run clockwise and holes counter-clockwise, which puts the good edge on the part.
   - Lead-ins pierce on the scrap side, mid-way along the longest edge (never on a corner).
   - Nearest-neighbor ordering keeps rapid moves short.

## Which file to use

- **DXF:** the true part geometry, with no kerf or lead-ins, on layers `CUT_OUTER` and `CUT_INNER`.
  Import it into your machine's CAM (mLaser, CypCut, FireControl, SheetCam, Fusion, etc.), which applies its
  own cut-chart settings. **This is the safest choice.** R12 is the default for the widest compatibility.
  *DXF units* is set separately from the UI units and defaults to mm, which is what mLaser expects.
- **.nc / .cnc** (plasma only): the same generic G-code under two extensions. It uses `G20`/`G21`, `G90`, `G4 P<seconds>`
  pierce dwell, and torch on/off commands you can set (default `M3`/`M5`). It emits no Z moves by default
  (it assumes THC or auto height). Check the header against what your controller expects before the first cut.

## Tips

- Logos, silhouettes, and high-contrast line art work best. For photos, use the *Traced image* tab and the
  threshold slider until the mask looks like what you want in steel.
- Rule of thumb: min hole ≥ material thickness, and min feature ≥ about 1.5× kerf.
- Dry-run the G-code with the torch off the first time.

## API

`POST /api/preview` and `POST /api/export/{dxf|nc|cnc|svg}` take multipart `image` + `params` (JSON).
The keys are the fields of `Params` in `app/pipeline.py` and `CutParams` in `app/exporters.py`. All lengths are in `units`.
