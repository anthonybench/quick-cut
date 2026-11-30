"""Image -> cut geometry pipeline. Purely deterministic: OpenCV + Shapely, no ML.

Steps:
  1. Load image, flatten alpha onto white, grayscale, optional blur.
  2. Threshold (Otsu auto or manual) -> binary mask. "Metal" = dark pixels (or light if inverted).
  3. Despeckle with morphological open/close.
  4. Trace contours (with hierarchy) -> Shapely polygons in pixel space.
  5. Scale to real units (mm), flip Y so the CNC origin is bottom-left.
  6. Optionally build a framed plate (stencil/sign mode).
  7. Clean for plasma: remove features thinner than the torch can hold, drop tiny holes,
     drop tiny loose pieces, simplify.
  8. Optionally bridge loose pieces to the main body so nothing falls out.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

MAX_PIXELS = 1600  # longest side after downscale; plenty for plasma resolution
MM_PER_IN = 25.4


@dataclass
class Params:
    units: str = "in"  # "in" or "mm" - applies to every length below
    width: float = 12.0  # finished art width
    mode: str = "silhouette"  # "silhouette" | "stencil"
    threshold: int = -1  # -1 = auto (Otsu), else 0..255
    invert: bool = False
    blur: int = 1  # 0..10 smoothing of the raster before tracing
    despeckle: int = 2  # morphological kernel radius in px
    min_feature: float = 0.1  # thinnest web of steel / slot the torch can make
    min_hole: float = 0.15  # holes smaller than this diameter are filled
    min_piece: float = 0.25  # loose pieces smaller than this (equiv. diameter) are dropped
    simplify: float = 0.01  # path simplification tolerance
    bridges: bool = True  # tie loose pieces to the main body
    bridge_width: float = 0.15
    frame_margin: float = 0.75  # stencil mode: plate border around the art
    corner_radius: float = 0.0  # stencil mode: rounded plate corners
    keep_loose: bool = True  # if not bridging: keep loose pieces as separate parts

    def mm(self, v: float) -> float:
        return v * MM_PER_IN if self.units == "in" else v


@dataclass
class Result:
    parts: list[Polygon]  # final steel parts, in mm, origin at (0,0)
    bridges: list[Polygon] = field(default_factory=list)
    dropped: list[Polygon] = field(default_factory=list)  # pieces that would fall out
    mask: np.ndarray | None = None
    warnings: list[str] = field(default_factory=list)
    width_mm: float = 0.0
    height_mm: float = 0.0


def load_gray(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("Could not decode image. Use PNG, JPG, BMP, WEBP or TIFF.")
    if img.dtype != np.uint8:
        img = cv2.convertScaleAbs(img, alpha=255.0 / max(1, int(img.max())))
    if img.ndim == 2:
        gray = img
    elif img.shape[2] == 4:
        # Composite onto white so transparent backgrounds become "not metal".
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        rgb = img[:, :, :3].astype(np.float32) * alpha + 255.0 * (1 - alpha)
        gray = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_BGR2GRAY)
    else:
        gray = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)

    h, w = gray.shape
    scale = MAX_PIXELS / max(h, w)
    if scale < 1:
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    # Pad with white so shapes touching the edge still trace as closed contours.
    return cv2.copyMakeBorder(gray, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)


def make_mask(gray: np.ndarray, p: Params) -> np.ndarray:
    g = gray
    if p.blur > 0:
        k = p.blur * 2 + 1
        g = cv2.GaussianBlur(g, (k, k), 0)
    mode = cv2.THRESH_BINARY_INV  # dark -> 255 (metal)
    if p.threshold < 0:
        _, mask = cv2.threshold(g, 0, 255, mode | cv2.THRESH_OTSU)
    else:
        _, mask = cv2.threshold(g, int(p.threshold), 255, mode)
    if p.invert:
        mask = cv2.bitwise_not(mask)
        mask[:4, :] = mask[-4:, :] = 0
        mask[:, :4] = mask[:, -4:] = 0
    if p.despeckle > 0:
        r = p.despeckle
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    return mask


def trace(mask: np.ndarray):
    """Contours -> one (multi)polygon in pixel coordinates, using nesting depth parity."""
    contours, hier = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    if hier is None:
        return Polygon()
    hier = hier[0]

    def depth(i: int) -> int:
        d = 0
        while hier[i][3] != -1:
            i = hier[i][3]
            d += 1
        return d

    polys = []
    for i, c in enumerate(contours):
        if depth(i) % 2 or len(c) < 3:
            continue
        shell = c[:, 0, :].astype(float)
        holes = []
        child = hier[i][2]
        while child != -1:
            hc = contours[child]
            if len(hc) >= 3:
                holes.append(hc[:, 0, :].astype(float))
            child = hier[child][0]
        poly = Polygon(shell, holes).buffer(0)
        if not poly.is_empty:
            polys.append(poly)
    return unary_union(polys) if polys else Polygon()


def as_polys(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon) and not g.is_empty]


def equiv_diameter(poly: Polygon) -> float:
    return 2.0 * np.sqrt(poly.area / np.pi)


def clean(geom, p: Params, warnings: list[str]):
    """Apply plasma manufacturability rules (in mm)."""
    mf = p.mm(p.min_feature)
    if mf > 0:
        r = mf / 2
        # Opening removes steel webs thinner than mf; closing removes slots narrower than mf.
        geom = geom.buffer(-r, join_style="round").buffer(r, join_style="round")
        geom = geom.buffer(r, join_style="round").buffer(-r, join_style="round")

    out = []
    mh = p.mm(p.min_hole)
    filled = 0
    for poly in as_polys(geom):
        keep = []
        for ring in poly.interiors:
            hp = Polygon(ring)
            if equiv_diameter(hp) >= mh:
                keep.append(ring)
            else:
                filled += 1
        out.append(Polygon(poly.exterior, keep))
    if filled:
        warnings.append(f"Filled {filled} hole(s) smaller than the minimum hole size.")
    geom = unary_union(out) if out else Polygon()

    if p.simplify > 0:
        geom = geom.simplify(p.mm(p.simplify), preserve_topology=True)
    return geom


def split_islands(pieces: list[Polygon]) -> tuple[list[Polygon], list[Polygon]]:
    """Islands = pieces sitting inside another piece's hole (they'd drop out when cut)."""
    shells = [Polygon(g.exterior) for g in pieces]
    roots, islands = [], []
    for i, g in enumerate(pieces):
        pt = g.representative_point()
        inside = any(j != i and shells[j].contains(pt) for j in range(len(pieces)))
        (islands if inside else roots).append(g)
    return roots, islands


def bridge(roots: list[Polygon], islands: list[Polygon], p: Params) -> tuple[list[Polygon], list[Polygon]]:
    """Greedily tie each island to its nearest anchored piece with a straight tab."""
    w = p.mm(p.bridge_width)
    roots = list(roots)
    rest = list(islands)
    tabs = []
    while rest:
        # Closest (island, root) pair first, so tabs stay short.
        best = min(
            ((i, j, rest[i].distance(roots[j])) for i in range(len(rest)) for j in range(len(roots))),
            key=lambda t: t[2],
        )
        i, j, _ = best
        piece, root = rest.pop(i), roots.pop(j)
        a, b = nearest_points(piece, root)
        line = LineString([a, b])
        if line.length > 1e-6:
            # Extend into both shapes so the union is solid.
            f = 1 + 2 * w / line.length
            tab = affinity.scale(line, xfact=f, yfact=f).buffer(w / 2, cap_style="flat")
            tabs.append(tab)
            merged = as_polys(unary_union([root, piece, tab]))
        else:
            merged = as_polys(unary_union([root, piece]))
        merged.sort(key=lambda g: g.area, reverse=True)
        roots.append(merged[0])
        # A tab crossing a thin feature could split it; re-queue fragments.
        rest.extend(merged[1:])
    return roots, tabs


def run(data: bytes, p: Params) -> Result:
    warnings: list[str] = []
    gray = load_gray(data)
    mask = make_mask(gray, p)
    geom = trace(mask)
    if geom.is_empty:
        raise ValueError("No shapes found. Try adjusting the threshold or toggling invert.")

    minx, miny, maxx, maxy = geom.bounds
    art_w_px = maxx - minx
    scale = p.mm(p.width) / art_w_px
    # Pixel space has Y down; flip so CNC Y is up, and move to origin.
    geom = affinity.translate(geom, -minx, -maxy)
    geom = affinity.scale(geom, xfact=scale, yfact=-scale, origin=(0, 0))

    if p.mode == "stencil":
        m = p.mm(p.frame_margin)
        bx0, by0, bx1, by1 = geom.bounds
        plate = box(bx0 - m, by0 - m, bx1 + m, by1 + m)
        cr = min(p.mm(p.corner_radius), m, (bx1 - bx0) / 2)
        if cr > 0:
            plate = plate.buffer(-cr).buffer(cr)
        geom = plate.difference(geom)

    geom = clean(geom, p, warnings)
    pieces = as_polys(geom)
    if not pieces:
        raise ValueError("Everything was removed by cleanup. Lower min feature / min piece or increase width.")

    # Drop dust-sized pieces regardless of bridging; they'd be lost under the slats anyway.
    mp = p.mm(p.min_piece)
    dropped = [g for g in pieces if equiv_diameter(g) < mp]
    pieces = [g for g in pieces if equiv_diameter(g) >= mp]
    if dropped:
        warnings.append(f"Dropped {len(dropped)} tiny piece(s) below the minimum piece size.")
    if not pieces:
        raise ValueError("All pieces were below the minimum piece size.")

    tabs: list[Polygon] = []
    roots, islands = split_islands(pieces)
    if islands:
        if p.bridges:
            pieces, tabs = bridge(roots, islands, p)
            warnings.append(f"Added {len(tabs)} bridge(s) so {len(islands)} island piece(s) stay attached.")
        elif p.keep_loose:
            warnings.append(
                f"{len(islands)} island piece(s) will be cut free and fall out (fine if you want to keep them)."
            )
        else:
            pieces = roots
            dropped += islands
            warnings.append(f"Discarded {len(islands)} island piece(s) that would fall out.")
    if len(roots) > 1:
        warnings.append(f"Design is {len(roots)} separate parts (not connected to each other).")

    # Re-origin to (0,0) after framing/bridging; orient for plasma (outer CW, holes CCW).
    final = unary_union(pieces)
    fx, fy, fx1, fy1 = final.bounds
    parts = [orient(affinity.translate(g, -fx, -fy), sign=-1.0) for g in as_polys(final)]
    tabs = [affinity.translate(t, -fx, -fy) for t in tabs]
    dropped = [affinity.translate(d, -fx, -fy) for d in dropped]

    return Result(
        parts=parts,
        bridges=tabs,
        dropped=dropped,
        mask=mask,
        warnings=warnings,
        width_mm=fx1 - fx,
        height_mm=fy1 - fy,
    )
