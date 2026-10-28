"""Tissot's indicatrices on a world map, one projection per version."""

import math
from collections.abc import Callable
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from shapely import box
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from walldye import (
    ACCENT,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    P,
    Params,
    design,
    knob,
)
from walldye.geom import parts

type Arr = NDArray[np.float64]
type Proj = Callable[[Arr, Arr], Arr]


class Chart(Params):
    projection: Literal["mercator", "plate-carree"] = knob(
        default="mercator", doc="map projection the graticule and the indicatrices follow"
    )


VARIANTS = {"plate-carree": Chart(projection="plate-carree")}

LON_STEP, LAT_STEP = 30.0, 15.0  # graticule spacing, degrees
SPAN = 4  # graticule steps either side of the equator the chart reaches
SPHERE = math.radians(5.0)  # angular radius of the circle each indicatrix starts as
SEGS = 48  # points per indicatrix outline
FOCUS = 60.0  # meridian of the ring the accent marks, on the equator where the scale is 1
MARGIN = 0.083  # of the canvas' short side: the plate's margin, the same on every side
COAST_LAT = 62.0  # the coast stops here, short of the Antarctic peninsula at 63
PAD = (70.0, 40.0)  # screen units from the outer rings to the plate, across and down
CLEAR = 40.0  # screen units a ring keeps from the plate's edge when the edge does not cut it
GAP = (4.0, 0.2)  # daylight around a ring: a floor, then a share of the ring's radius
FRAGMENT = 10.0  # screen units: a coast piece shorter than this is a scrap, not a coastline
ISLAND = 6.0  # screen units: the smallest extent an island needs to read
CROP_LON = 45.0  # portrait: the meridian the crop centres on
GRID = BG_ALT  # the graticule is the faintest line, under the coast and the rings


def mercator(lon: Arr, lat: Arr) -> Arr:
    """Mercator's projection, lon/lat in radians to (N, 2) plane points in radians."""
    return np.column_stack([lon, np.arcsinh(np.tan(lat))])


def plate_carree(lon: Arr, lat: Arr) -> Arr:
    """The plate carrée, meridians and parallels evenly spaced."""
    return np.column_stack([lon, lat])


PROJECTIONS: dict[str, Proj] = {"mercator": mercator, "plate-carree": plate_carree}


def basis(proj: Proj, lon: Arr, lat: Arr) -> tuple[Arr, Arr]:
    """The plane step per radian of ground distance east and north at each (lon, lat), so a
    circle on the globe maps to the ellipse these two vectors span. Array-free inputs are
    passed as one-element arrays; shapes are preserved."""
    h = 1e-5
    east = (proj(lon + h, lat) - proj(lon - h, lat)) / (2 * h)
    north = (proj(lon, lat + h) - proj(lon, lat - h)) / (2 * h)
    return east / np.cos(lat)[..., None], north


def lattice(proj: Proj, lon_deg: Arr, lat_deg: Arr) -> tuple[Arr, Arr, Arr]:
    """The (N, 2) plane centres of every crossing of `lon_deg` and `lat_deg`, with the plane
    step per radian of ground distance east and north at each."""
    lo, la = (np.radians(g).ravel() for g in np.meshgrid(lon_deg, lat_deg))
    east, north = basis(proj, lo, la)
    return proj(lo, la), east, north


def reach(centre: Arr, span: Arr) -> tuple[float, float]:
    """Half the width and half the height of the ring lattice around the plane origin."""
    return (
        float((np.abs(centre[:, 0]) + span[:, 0]).max()),
        float((np.abs(centre[:, 1]) + span[:, 1]).max()),
    )


def outline(centre: Arr, east: Arr, north: Arr, radius: float) -> Arr:
    """The (N, SEGS, 2) polygon of the ellipse `radius` times the span of `east` and `north`
    around `centre`."""
    t = np.linspace(0, 2 * math.pi, SEGS + 1)[:-1]
    return centre[:, None, :] + radius * (
        np.cos(t)[None, :, None] * east[:, None, :] + np.sin(t)[None, :, None] * north[:, None, :]
    )


@design(aspects="any", variants=VARIANTS)
def draw(s: Canvas[Chart]) -> None:
    proj = PROJECTIONS[s.params.projection]

    steps = np.arange(-SPAN, SPAN + 1, dtype=np.float64)
    lon_deg, lat_deg = steps * LON_STEP, steps * LAT_STEP
    centre, east, north = lattice(proj, lon_deg, lat_deg)
    span = SPHERE * np.hypot(east, north)
    wide, tall = reach(centre, span)
    rows = proj(np.zeros(lat_deg.size), np.radians(lat_deg))[:, 1]

    # the plate is the canvas inside one margin on every side, the equator through its middle;
    # the chart fills it, its rings either cropped by an edge or a pad clear of it
    m = MARGIN * min(s.w, s.h)
    half_w, half_h = s.w / 2 - m, s.h / 2 - m
    oy = s.center.y

    def fits(k: float) -> bool:
        """Whether at scale `k` every ring is clear of the plate's edges: cut by a quarter of
        its width or more, or a pad inside."""
        ox = s.center.x - (0.0 if s.landscape else math.radians(CROP_LON) * k)
        x0, x1 = ox + (centre[:, 0] - span[:, 0]) * k, ox + (centre[:, 0] + span[:, 0]) * k
        y0 = oy - (centre[:, 1] + span[:, 1]) * k
        y1 = oy - (centre[:, 1] - span[:, 1]) * k
        wid, high = 2 * span[:, 0] * k, 2 * span[:, 1] * k
        return bool(
            np.all((np.clip(m - x0, 0, wid) >= 0.25 * wid) | (x0 - m >= CLEAR))
            and np.all((np.clip(x1 - (s.w - m), 0, wid) >= 0.25 * wid) | (s.w - m - x1 >= CLEAR))
            and np.all((np.clip(m - y0, 0, high) >= 0.25 * high) | (y0 - m >= CLEAR))
            and np.all((np.clip(y1 - (s.h - m), 0, high) >= 0.25 * high) | (s.h - m - y1 >= CLEAR))
        )

    k0 = max((half_w - PAD[0]) / wide, (half_h - PAD[1]) / tall)
    k = k0
    while not fits(k) and k < 2 * k0:
        k *= 1.01
    ox = s.center.x - (0.0 if s.landscape else math.radians(CROP_LON) * k)

    def screen(pts: Arr) -> Arr:
        return np.stack([ox + pts[..., 0] * k, oy - pts[..., 1] * k], axis=-1)

    # the coast runs no further from the equator than the Antarctic circle, and never past the
    # plate, so the only land the plate cuts is a coastline that continues over its edge
    band = min(half_h, math.radians(COAST_LAT) * k)
    coast_box = box(m, oy - band, s.w - m, oy + band)

    plate = box(m, m, s.w - m, s.h - m)

    land = P()
    lines: list[list[list[float]]] = s.data("coastline.json")
    for line in lines:
        coast = screen(proj(*np.radians(np.array(line)).T))
        for part in parts(LineString(coast).intersection(coast_box)):
            if isinstance(part, LineString) and part.length > FRAGMENT:
                x0, y0, x1, y1 = part.bounds
                if max(x1 - x0, y1 - y0) >= ISLAND:
                    land.poly(np.asarray(part.coords))
    s.stroke(land, UI, 1.2)

    rings = screen(outline(centre, east, north, SPHERE))
    # the graticule stops short of every ring, so a ring reads as the ellipse a crossing maps to
    gap = np.maximum(GAP[0], GAP[1] * span.max(axis=1) * k)
    holes = unary_union([Polygon(ring).buffer(g, 8) for ring, g in zip(rings, gap)])
    grid = [LineString([(m, oy - y * k), (s.w - m, oy - y * k)]) for y in rows] + [
        LineString([(ox + x * k, m), (ox + x * k, s.h - m)])
        for x in proj(np.radians(lon_deg), np.zeros(lon_deg.size))[:, 0]
    ]
    rules = P()
    for part in parts(unary_union(grid).difference(holes).intersection(plate)):
        if isinstance(part, LineString):
            rules.poly(np.asarray(part.coords))
    s.stroke(rules, GRID, 1.0)
    s.stroke(P().rect(m, m, s.w - 2 * m, s.h - 2 * m), UI, 1.0)

    # the rings the plate cuts are cropped at its neat line, like any chart's edge
    with s.clip() as clip:
        clip.add(P().rect(m, m, s.w - 2 * m, s.h - 2 * m))
    with s.group(clip_path=clip.ref):
        ellipses = P()
        for ring in rings:
            ellipses.poly(ring, closed=True)
        s.stroke(ellipses, UI_ALT, 2.0)

        # the accent: the ring where the projection's scale is exactly 1
        accent = int(np.argmin(np.hypot(centre[:, 0] - math.radians(FOCUS), centre[:, 1])))
        s.stroke(P().poly(rings[accent], closed=True), ACCENT, 3.0)
