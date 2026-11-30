"""Turn cut geometry into DXF, plasma G-code (.nc/.cnc) and an SVG preview."""

from __future__ import annotations

import io
import logging
import math
from dataclasses import dataclass

import ezdxf
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

from .pipeline import MM_PER_IN, Result, as_polys

logging.getLogger("ezdxf").setLevel(logging.ERROR)  # R12 has no $INSUNITS; that's expected


@dataclass
class CutParams:
    units: str = "in"
    feed: float = 100.0  # units/min
    kerf: float = 0.06  # torch kerf width, units
    pierce_delay: float = 0.5  # seconds
    lead_in: float = 0.1  # units; 0 disables
    origin_x: float = 0.5  # offset of the art from the machine origin
    origin_y: float = 0.5
    sheet_w: float = 24.0
    sheet_h: float = 24.0
    use_z: bool = False
    safe_z: float = 0.5
    pierce_z: float = 0.15
    cut_z: float = 0.06
    torch_on: str = "M3"
    torch_off: str = "M5"
    dxf_version: str = "R12"
    dxf_units: str = "mm"  # independent of UI units: mLaser/CypCut-style software reads DXF as mm by default

    def mm(self, v: float) -> float:
        return v * MM_PER_IN if self.units == "in" else v

    def out(self, v_mm: float) -> float:
        return v_mm / MM_PER_IN if self.units == "in" else v_mm


@dataclass
class Path:
    pts: list[tuple[float, float]]  # closed loop, first == last, mm
    lead: tuple[float, float] | None  # pierce point, mm
    kind: str  # "inner" | "outer"


# ---------------------------------------------------------------- toolpaths


def _start_at_longest_segment(coords: list[tuple[float, float]]):
    """Rotate a closed ring so it starts mid-way along its longest edge (never pierce on a corner)."""
    pts = coords[:-1]
    n = len(pts)
    best, bi = -1.0, 0
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        d = math.dist(a, b)
        if d > best:
            best, bi = d, i
    a, b = pts[bi], pts[(bi + 1) % n]
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    ring = [mid] + pts[bi + 1 :] + pts[: bi + 1] + [mid]
    return ring


def _lead_point(ring, part: Polygon, clearance: float, length: float):
    """Pierce point to the LEFT of travel (scrap side, given outer=CW / holes=CCW)."""
    if length <= 0:
        return None
    (x0, y0), (x1, y1) = ring[0], ring[1]
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / norm, dx / norm
    L = length
    for _ in range(4):
        lp = (x0 + nx * L, y0 + ny * L)
        seg = LineString([lp, (x0, y0)])
        if seg.distance(part) >= clearance * 0.9 and not part.contains(Point(lp)):
            return lp
        L /= 2
    return None


def _nearest(paths: list[Path], pos):
    i = min(range(len(paths)), key=lambda k: math.dist(pos, paths[k].lead or paths[k].pts[0]))
    return paths.pop(i)


def build_paths(res: Result, c: CutParams) -> list[Path]:
    k = c.mm(c.kerf) / 2
    lead = c.mm(c.lead_in)
    pos = (0.0, 0.0)
    ordered: list[Path] = []
    remaining_parts = list(res.parts)
    while remaining_parts:
        # Pick the next part closest to the torch.
        i = min(range(len(remaining_parts)), key=lambda j: remaining_parts[j].distance(Point(pos)))
        part = remaining_parts.pop(i)
        tool = part.buffer(k, join_style="round") if k > 0 else part
        holes: list[Path] = []
        outers: list[Path] = []
        for tp in as_polys(tool):
            tp = orient(tp, sign=-1.0)  # exterior CW, interiors CCW -> scrap always on the left
            for ring in tp.interiors:
                r = _start_at_longest_segment(list(ring.coords))
                holes.append(Path(r, _lead_point(r, part, k, lead), "inner"))
            r = _start_at_longest_segment(list(tp.exterior.coords))
            outers.append(Path(r, _lead_point(r, part, k, lead), "outer"))
        # Holes first (part stays rigid), then the outline.
        while holes:
            p = _nearest(holes, pos)
            ordered.append(p)
            pos = p.pts[-1]
        while outers:
            p = _nearest(outers, pos)
            ordered.append(p)
            pos = p.pts[-1]
    return ordered


def stats(paths: list[Path], c: CutParams) -> dict:
    cut_mm = 0.0
    for p in paths:
        cut_mm += LineString(p.pts).length
        if p.lead:
            cut_mm += math.dist(p.lead, p.pts[0])
    cut = c.out(cut_mm)
    minutes = cut / c.feed + len(paths) * c.pierce_delay / 60 if c.feed > 0 else 0
    return {
        "pierces": len(paths),
        "cut_length": round(cut, 2),
        "est_minutes": round(minutes, 1),
    }


# ---------------------------------------------------------------- G-code


def gcode(res: Result, c: CutParams, paths: list[Path] | None = None) -> str:
    paths = paths if paths is not None else build_paths(res, c)
    ox, oy = c.origin_x, c.origin_y
    prec = 4 if c.units == "in" else 3

    def xy(pt):
        return f"X{c.out(pt[0]) + ox:.{prec}f} Y{c.out(pt[1]) + oy:.{prec}f}"

    st = stats(paths, c)
    L = [
        "%",
        "(quick-cut plasma program)",
        f"(art size {c.out(res.width_mm):.3f} x {c.out(res.height_mm):.3f} {c.units})",
        f"(pierces {st['pierces']}, cut length {st['cut_length']} {c.units}, est {st['est_minutes']} min)",
        f"(kerf compensation applied in path: {c.kerf} {c.units})",
        "G20" if c.units == "in" else "G21",
        "G90 G17 G40 G49",
        "G94",
        f"F{c.feed:.1f}",
    ]
    if c.use_z:
        L.append(f"G0 Z{c.safe_z:.{prec}f}")

    for n, p in enumerate(paths, 1):
        start = p.lead or p.pts[0]
        L.append(f"(cut {n}: {p.kind})")
        L.append(f"G0 {xy(start)}")
        if c.use_z:
            L.append(f"G0 Z{c.pierce_z:.{prec}f}")
        L.append(c.torch_on)
        if c.pierce_delay > 0:
            L.append(f"G4 P{c.pierce_delay:.2f}")
        if c.use_z:
            L.append(f"G1 Z{c.cut_z:.{prec}f}")
        if p.lead:
            L.append(f"G1 {xy(p.pts[0])} F{c.feed:.1f}")
        for pt in p.pts[1:]:
            L.append(f"G1 {xy(pt)}")
        L.append(c.torch_off)
        if c.use_z:
            L.append(f"G0 Z{c.safe_z:.{prec}f}")

    L += [f"G0 X{ox:.{prec}f} Y{oy:.{prec}f}", "M30", "%", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- DXF


def dxf(res: Result, c: CutParams) -> bytes:
    """True part geometry (no kerf/lead-ins): the machine's CAM (mLaser, SheetCam...) applies its own."""
    version = "R12" if c.dxf_version == "R12" else "R2000"
    inch = c.dxf_units == "in"
    k = 1 / MM_PER_IN if inch else 1.0
    doc = ezdxf.new(version)
    if version != "R12":
        doc.header["$INSUNITS"] = 1 if inch else 4
    doc.header["$MEASUREMENT"] = 0 if inch else 1
    doc.layers.add("CUT_OUTER", color=1)
    doc.layers.add("CUT_INNER", color=5)
    msp = doc.modelspace()

    def add(ring, layer):
        pts = [(x * k, y * k) for x, y in list(ring.coords)[:-1]]
        if version == "R12":
            msp.add_polyline2d(pts, close=True, dxfattribs={"layer": layer})
        else:
            msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})

    for part in res.parts:
        add(part.exterior, "CUT_OUTER")
        for ring in part.interiors:
            add(ring, "CUT_INNER")

    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("ascii", errors="replace")


# ---------------------------------------------------------------- SVG preview


def _ring_d(ring) -> str:
    pts = list(ring.coords)
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def _poly_d(poly: Polygon) -> str:
    return " ".join([_ring_d(poly.exterior)] + [_ring_d(r) for r in poly.interiors])


def svg(res: Result, c: CutParams, paths: list[Path], show_paths: bool = True) -> str:
    w, h = res.width_mm, res.height_mm
    pad = max(w, h) * 0.04 + 2
    vb = f"{-pad:.2f} {-pad:.2f} {w + 2 * pad:.2f} {h + 2 * pad:.2f}"
    stroke = max(w, h) / 600
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" preserveAspectRatio="xMidYMid meet">',
        # Flip Y: geometry is in CNC coordinates (Y up).
        f'<g transform="translate(0,{h:.2f}) scale(1,-1)">',
    ]
    for part in res.parts:
        out.append(f'<path class="steel" fill-rule="evenodd" d="{_poly_d(part)}"/>')
    for t in res.bridges:
        for tp in as_polys(t):
            out.append(f'<path class="bridge" d="{_poly_d(tp)}"/>')
    for d in res.dropped:
        out.append(f'<path class="dropped" stroke-width="{stroke:.3f}" fill-rule="evenodd" d="{_poly_d(d)}"/>')
    if show_paths:
        for p in paths:
            cls = "cut-in" if p.kind == "inner" else "cut-out"
            pts = ([p.lead] if p.lead else []) + p.pts
            d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
            out.append(f'<path class="{cls}" stroke-width="{stroke:.3f}" d="{d}"/>')
            if p.lead:
                out.append(f'<circle class="pierce" cx="{p.lead[0]:.2f}" cy="{p.lead[1]:.2f}" r="{stroke * 2:.3f}"/>')
    out += ["</g>", "</svg>"]
    return "\n".join(out)
