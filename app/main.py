from __future__ import annotations

import base64
import json
from dataclasses import fields
from pathlib import Path as FsPath

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import exporters, pipeline

MAX_UPLOAD = 25 * 1024 * 1024
STATIC = FsPath(__file__).parent / "static"

app = FastAPI(title="quick-cut")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _build(cls, raw: dict):
    obj = cls()
    for f in fields(cls):
        if f.name not in raw or raw[f.name] is None or raw[f.name] == "":
            continue
        cur = getattr(obj, f.name)
        v = raw[f.name]
        try:
            if isinstance(cur, bool):
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes")
            elif isinstance(cur, int):
                v = int(float(v))
            elif isinstance(cur, float):
                v = float(v)
            else:
                v = str(v)
        except (TypeError, ValueError):
            raise HTTPException(400, f"Invalid value for {f.name}: {v!r}")
        setattr(obj, f.name, v)
    return obj


async def _process(image: UploadFile, params: str):
    data = await image.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Image too large (25 MB max).")
    try:
        raw = json.loads(params or "{}")
    except json.JSONDecodeError:
        raise HTTPException(400, "params must be JSON")
    p = _build(pipeline.Params, raw)
    c = _build(exporters.CutParams, raw)
    c.units = p.units
    try:
        res = pipeline.run(data, p)
    except ValueError as e:
        raise HTTPException(422, str(e))
    paths = exporters.build_paths(res, c)
    return res, c, paths


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.post("/api/preview")
async def preview(image: UploadFile = File(...), params: str = Form("{}")):
    res, c, paths = await _process(image, params)
    warnings = list(res.warnings)
    w, h = c.out(res.width_mm), c.out(res.height_mm)
    if w + c.origin_x > c.sheet_w or h + c.origin_y > c.sheet_h:
        warnings.append(
            f"Art ({w:.2f} x {h:.2f} {c.units}) plus origin offset does not fit the "
            f"{c.sheet_w:g} x {c.sheet_h:g} {c.units} sheet."
        )
    ok, png = cv2.imencode(".png", 255 - res.mask)
    return JSONResponse(
        {
            "svg": exporters.svg(res, c, paths),
            "mask": "data:image/png;base64," + base64.b64encode(png.tobytes()).decode() if ok else None,
            "width": round(w, 3),
            "height": round(h, 3),
            "units": c.units,
            "parts": len(res.parts),
            "holes": sum(len(p.interiors) for p in res.parts),
            "warnings": warnings,
            **exporters.stats(paths, c),
        }
    )


@app.post("/api/export/{fmt}")
async def export(fmt: str, image: UploadFile = File(...), params: str = Form("{}")):
    fmt = fmt.lower()
    if fmt not in ("dxf", "nc", "cnc", "svg"):
        raise HTTPException(404, "Format must be dxf, nc, cnc or svg")
    res, c, paths = await _process(image, params)
    stem = FsPath(image.filename or "art").stem or "art"
    if fmt == "dxf":
        body, mime = exporters.dxf(res, c), "application/dxf"
    elif fmt == "svg":
        body, mime = exporters.svg(res, c, paths, show_paths=False).encode(), "image/svg+xml"
    else:
        body, mime = exporters.gcode(res, c, paths).encode(), "text/plain"
    return Response(
        body,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{stem}.{fmt}"'},
    )


@app.get("/healthz")
def healthz():
    return {"ok": True}
