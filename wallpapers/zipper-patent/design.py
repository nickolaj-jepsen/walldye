"""Patent figure of a hookless fastener with ruled shading and rim stipple."""

import math

import numpy as np
from shapely import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from walldye import (
    ACCENT,
    ACCENT_1,
    ACCENT_3,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    Params,
    Path,
    Rect,
    Rng,
    cached,
    design,
    knob,
)
from walldye.geom import Affine, hatch, poisson_disk, spline_points

type Pt = tuple[float, float]
type Pts = list[Pt]

# Local coordinates place the convergence throat exit at (0, THROAT_Y) and the fastener
# axis on x = 0, centered vertically around y = 0.
THROAT_Y = 74.0
PITCH = 42.0
HALF = PITCH / 2
R_BEND = 205.0
OPEN_DEG = 26.0
OPEN_RAD = math.radians(OPEN_DEG)
BEND_LEN = R_BEND * OPEN_RAD

# Tooth counts: negative s ascends into the open V, positive s descends meshed.
OPEN_STEPS = 10  # teeth per side above s = 0
MESH_STEPS = 6  # teeth per side below s = 0

# Rail endpoints at top stop, bottom stop, and fabric tape ends.
S_TOP = -OPEN_STEPS * PITCH - 26.0
LAST_TOOTH_S = MESH_STEPS * PITCH + HALF  # lowest meshed scoop (right side)
B_STOP_TOP = THROAT_Y + LAST_TOOTH_S + 21.0
B_STOP_BOT = B_STOP_TOP + 36.0
S_BOT = LAST_TOOTH_S + 58.0
TAPE_TOP = S_TOP - 64.0
TAPE_BOT = S_BOT + 46.0

# Tape offsets along the outward normal from the tooth axis (x_local = 0).
BEAD_INNER = 34.0
BEAD_OUTER = 47.0
TAPE_OUTER = 112.0

# Slider outer shield body bounds (symmetric across x = 0).
SLIDER_TOP_Y = -134.0
SLIDER_BOT_Y = 86.0

# Engaging scoop pair highlighted at the slider throat (indices along left/right rails).
ACCENT_LEFT_S = -2 * PITCH  # -84: entering throat, tilted inward
ACCENT_RIGHT_S = -2 * PITCH + HALF  # -63: mating scoop across the throat

# Construction dashes, dimension arc radius, and callout ring radius.
DASH = (11, 7)
DASHDOT = (28, 7, 3, 7)
FINE_DASH = (5, 5)
DIM_R = 562.0
MARK_R = 7.0


def build_leaders() -> tuple[tuple[Pt, Pt], ...]:
    """Return `(start on part, callout ring center)` pairs routed clear of teeth and tape."""
    tape_pt = rail_offset_pt(-340.0, -1, TAPE_OUTER)
    return (
        (tape_pt, (-328, -206)),  # diverging stringer tape outer edge
        ((-126, -42), (-328, -62)),  # slider outer wing
        ((-44.6, 200), (-328, 200)),  # meshed scoop row
        ((24, -304), (328, -424)),  # pull tab, exiting above the right top stop and tape
        ((55, (B_STOP_TOP + B_STOP_BOT) / 2), (328, (B_STOP_TOP + B_STOP_BOT) / 2)),  # bottom stop
    )


def rail_frame(s: float, side: int) -> tuple[float, float, float]:
    """Return `(x, y, ang)` on a rail at arc coordinate `s` for `side` in `{-1, +1}`.

    `s = 0` sits at the vertical throat exit `(0, THROAT_Y)`. Positive `s` descends vertically
    along the axis; negative `s` bends along radius `R_BEND` out to `OPEN_DEG`, then continues
    straight. `ang` is the downward tangent tilt in radians (pointing outward at the top).
    """
    if s >= 0.0:
        return 0.0, THROAT_Y + s, 0.0
    u = -s
    if u <= BEND_LEN:
        a = u / R_BEND
        x = side * R_BEND * (1.0 - math.cos(a))
        y = THROAT_Y - R_BEND * math.sin(a)
        return x, y, -side * a
    rem = u - BEND_LEN
    x0 = side * R_BEND * (1.0 - math.cos(OPEN_RAD))
    y0 = THROAT_Y - R_BEND * math.sin(OPEN_RAD)
    x = x0 + side * rem * math.sin(OPEN_RAD)
    y = y0 - rem * math.cos(OPEN_RAD)
    return x, y, -side * OPEN_RAD


def rail_affine(s: float, side: int) -> Affine:
    """Local transform for a tooth on `side`: local +x points toward the opposing row."""
    x, y, ang = rail_frame(s, side)
    # Tangent downward is (sin(ang), cos(ang)); inward normal for left (-1) is (+cos, -sin).
    inward = -side
    rot = Affine.rotate(rad=-ang)
    if inward < 0:
        return Affine.translate(x, y) @ rot @ Affine.scale(-1.0, 1.0)
    return Affine.translate(x, y) @ rot


def rail_offset_pt(s: float, side: int, outward: float) -> Pt:
    """Point offset `outward` units perpendicular to the rail away from the centerline."""
    x, y, ang = rail_frame(s, side)
    nx = side * math.cos(ang)
    ny = -side * math.sin(ang)
    return x + outward * nx, y + outward * ny


def sample_rail_offset(s0: float, s1: float, side: int, outward: float, n: int = 80) -> Pts:
    return [rail_offset_pt(s0 + (s1 - s0) * i / n, side, outward) for i in range(n + 1)]


def tightening(lo: float, hi: float, count: int) -> list[float]:
    """`count` positions in `(lo, hi)` whose density grows toward `hi`."""
    return [(lo**3 + k / (count + 1) * (hi**3 - lo**3)) ** (1 / 3) for k in range(1, count + 1)]


def rule_vertical(d: Path, xs: list[float], y0: float, y1: float, region: BaseGeometry) -> None:
    """Vertical patent shading rules at `xs` clipped to `region`."""
    for x in xs:
        d.shape(LineString([(x, y0), (x, y1)]).intersection(region))


def scoop_outline_local() -> Polygon:
    """Single Sundback scoop tooth silhouette in local coordinates.

    Local `x` runs from the clamped heel (`-44`) across the tape bead to the rounded nose
    (`+16`). Centered vertically at `y = 0` with clearance for alternating pitch `HALF = 21`.
    """
    upper: Pts = [
        (-44, -10.5),
        (-39, -12.6),
        (-30, -12.4),
        (-22, -9.8),
        (-13, -9.0),
        (-2, -9.4),
        (7, -9.2),
        (13.5, -5.8),
        (16.0, 0.0),
    ]
    lower = [(x, -y) for x, y in reversed(upper[:-1])]
    pts = spline_points(upper + lower, 8, closed=True)
    return Polygon(pts)


def scoop_boss_local() -> Polygon:
    """Oval recessed scoop dimple / boss sitting near the tooth head."""
    pts = [(2.0 + 6.8 * math.cos(t), 4.4 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 25)]
    return Polygon(pts)


def build_tapes() -> BaseGeometry:
    """Union of the left and right fabric stringers joined below the bottom stop."""
    left_inner = sample_rail_offset(TAPE_TOP, TAPE_BOT, -1, BEAD_INNER, 96)
    left_outer = sample_rail_offset(TAPE_TOP, TAPE_BOT, -1, TAPE_OUTER, 96)
    right_inner = sample_rail_offset(TAPE_TOP, TAPE_BOT, 1, BEAD_INNER, 96)
    right_outer = sample_rail_offset(TAPE_TOP, TAPE_BOT, 1, TAPE_OUTER, 96)
    tape_l = Polygon(left_inner + left_outer[::-1])
    tape_r = Polygon(right_inner + right_outer[::-1])
    tape_bridge = Polygon(
        [
            (-BEAD_INNER - 2, B_STOP_TOP + 12),
            (BEAD_INNER + 2, B_STOP_TOP + 12),
            (BEAD_INNER + 2, THROAT_Y + TAPE_BOT),
            (-BEAD_INNER - 2, THROAT_Y + TAPE_BOT),
        ]
    )
    return unary_union([tape_l, tape_r, tape_bridge])


def slider_outer_poly() -> Polygon:
    """Shield silhouette of the 1917 slider body enclosing the Y-channel."""
    right: Pts = [
        (0, SLIDER_TOP_Y - 6),
        (56, SLIDER_TOP_Y + 2),
        (106, SLIDER_TOP_Y + 22),
        (126, -82),
        (126, -42),
        (114, -4),
        (96, 32),
        (78, 60),
        (64, SLIDER_BOT_Y - 10),
        (59, SLIDER_BOT_Y + 4),
        (0, SLIDER_BOT_Y + 4),
    ]
    pts = [(-x, y) for x, y in reversed(right[1:-1])] + right
    return Polygon(spline_points(pts, 10, closed=True))


def slider_channel_poly() -> Polygon:
    """Interior Y-shaped window cut out of the slider front plate to expose the engaging teeth."""
    right: Pts = [
        (0, SLIDER_TOP_Y + 12),
        (48, SLIDER_TOP_Y + 18),
        (92, SLIDER_TOP_Y + 38),
        (104, -70),
        (97, -30),
        (82, 4),
        (66, 34),
        (52, 62),
        (47, SLIDER_BOT_Y + 4),
        (0, SLIDER_BOT_Y + 4),
    ]
    pts = [(-x, y) for x, y in reversed(right[1:-1])] + right
    return Polygon(spline_points(pts, 10, closed=True))


def slider_cutaway_frame() -> BaseGeometry:
    """Front slider plate with open bottom exit and open upper entry channels."""
    s_outer = slider_outer_poly()
    s_inner = slider_channel_poly()
    base = s_outer.difference(s_inner)
    # Open the bottom exit mouth so meshed teeth pass through unobstructed.
    bottom_mouth = box(-47.0, 44.0, 47.0, SLIDER_BOT_Y + 16.0)
    # Open both diverging entry mouths so upper tooth heels are never cropped diagonally.
    cutouts: list[BaseGeometry] = [bottom_mouth]
    for side in (-1, 1):
        inner_rail = sample_rail_offset(-260.0, -110.0, side, -22.0, 24)
        outer_rail = sample_rail_offset(-260.0, -110.0, side, 48.0, 24)
        cutouts.append(Polygon(inner_rail + outer_rail[::-1]))
    # Keep a thin clean flat crop along the bottom lip edges to eliminate spline rounding.
    lip_trim = box(-80.0, SLIDER_BOT_Y - 1.5, 80.0, SLIDER_BOT_Y + 20.0)
    return base.difference(unary_union(cutouts)).difference(lip_trim)


def wedge_poly() -> Polygon:
    """Central separating tongue descending between the converging tooth rows."""
    right: Pts = [
        (0, SLIDER_TOP_Y + 8),
        (17, SLIDER_TOP_Y + 15),
        (21, -96),
        (17, -68),
        (10, -44),
        (3.5, -26),
        (0, -22.5),
    ]
    pts = [(-x, y) for x, y in reversed(right[1:-1])] + right
    return Polygon(spline_points(pts, 10, closed=True))


def pull_tab_polys() -> tuple[Polygon, Polygon, Polygon]:
    """Return `(paddle, slot_hole, bail)` for the hinged pull tab resting in the open V."""
    right: Pts = [
        (0, -310),
        (24, -308),
        (35, -294),
        (35, -242),
        (28, -190),
        (18, -158),
        (0, -152),
    ]
    paddle = Polygon(
        spline_points([(-x, y) for x, y in reversed(right[1:-1])] + right, 10, closed=True)
    )
    hole_r: Pts = [
        (0, -292),
        (15, -290),
        (19, -270),
        (16, -240),
        (10, -220),
        (0, -216),
    ]
    hole = Polygon(
        spline_points([(-x, y) for x, y in reversed(hole_r[1:-1])] + hole_r, 8, closed=True)
    )
    bail = Polygon(
        spline_points([(-11, -162), (11, -162), (13, -134), (-13, -134)], 8, closed=True)
    )
    return paddle, hole, bail


def build_bottom_stop() -> Polygon:
    """Crisp rounded-rectangle metal bottom stop clearing the lowest meshed scoop."""
    r = 6.0
    return box(-49.0, B_STOP_TOP + r, 49.0, B_STOP_BOT - r).buffer(
        r, quad_segs=16, join_style="round"
    )


def transform_poly(poly: Polygon, xf: Affine) -> Polygon:
    coords = np.asarray(poly.exterior.coords)
    pts = xf.apply(coords)
    return Polygon(pts)


@cached
def sample_stipple(rng: Rng) -> dict[str, list[Pt]]:
    """Sample deterministic poisson-disk stipple points for tape edges, slider, and pull tab."""
    tapes_union = build_tapes()
    s_outer = slider_outer_poly()
    s_frame = slider_cutaway_frame()

    tape_pts: list[Pt] = []
    x0, y0, x1, y1 = tapes_union.bounds
    tape_stip_region = tapes_union.difference(s_outer.buffer(2))
    bead_l = LineString(sample_rail_offset(TAPE_TOP, TAPE_BOT, -1, BEAD_OUTER, 64))
    bead_r = LineString(sample_rail_offset(TAPE_TOP, TAPE_BOT, 1, BEAD_OUTER, 64))
    for x, y in poisson_disk(Rect(x0, y0, x1 - x0, y1 - y0), 5.6, rng):
        pt = Point(x, y)
        if not tape_stip_region.contains(pt):
            continue
        d_edge = min(tapes_union.boundary.distance(pt), bead_l.distance(pt), bead_r.distance(pt))
        if d_edge > 28.0:
            continue
        prob = (1.0 - d_edge / 28.0) ** 1.35
        light_bias = 0.55 + 0.45 * (x - x0) / max(1.0, x1 - x0)
        if rng.random() < prob * light_bias * 0.9:
            tape_pts.append((float(x), float(y)))

    slider_pts: list[Pt] = []
    sx0, sy0, sx1, sy1 = s_outer.bounds
    for x, y in poisson_disk(Rect(sx0, sy0, sx1 - sx0, sy1 - sy0), 4.0, rng):
        pt = Point(x, y)
        if not s_frame.contains(pt):
            continue
        d_out = s_outer.exterior.distance(pt)
        if d_out > 24.0:
            continue
        side_bias = max(0.0, (-x + 34.0) / 140.0)
        if rng.random() < (1.0 - d_out / 24.0) ** 1.25 * side_bias:
            slider_pts.append((float(x), float(y)))

    tab_outer, tab_hole, _ = pull_tab_polys()
    tab_fill = tab_outer.difference(tab_hole)
    tab_pts: list[Pt] = []
    tx0, ty0, tx1, ty1 = tab_outer.bounds
    for x, y in poisson_disk(Rect(tx0, ty0, tx1 - tx0, ty1 - ty0), 4.0, rng):
        pt = Point(x, y)
        if not tab_fill.contains(pt) or x > -2:
            continue
        d_out = tab_outer.exterior.distance(pt)
        if d_out < 16.0 and rng.random() < (1.0 - d_out / 16.0) ** 1.25 * 0.8:
            tab_pts.append((float(x), float(y)))

    return {"tape": tape_pts, "slider": slider_pts, "tab": tab_pts}


class Drawing(Params):
    leaders: bool = knob(default=True, doc="the callout leaders and convergence angle arc")


@design(aspects="any", variants={"undimensioned": Drawing(leaders=False)})
def draw(s: Canvas[Drawing]) -> None:
    stip = sample_stipple(s.rng(1917))

    # --- Fabric stringer tapes (left & right, joined below the bottom stop) ---
    tapes_union = build_tapes()

    tape_outline = P()
    tape_outline.shape(tapes_union)
    # Joined stringer seam below the bottom stop.
    tape_outline.M(0, B_STOP_BOT).V(THROAT_Y + TAPE_BOT)

    tape_bead_lines = P()
    tape_weave = P()
    tape_hems = P()
    for side in (-1, 1):
        tape_bead_lines.poly(sample_rail_offset(TAPE_TOP, TAPE_BOT, side, BEAD_OUTER, 80))
        # Fine longitudinal selvedge and twill lines down each fabric tape.
        for off in (
            BEAD_OUTER + 11,
            BEAD_OUTER + 22,
            BEAD_OUTER + 33,
            BEAD_OUTER + 44,
            TAPE_OUTER - 12,
        ):
            tape_weave.poly(sample_rail_offset(TAPE_TOP + 2, TAPE_BOT - 2, side, off, 72))
        # Stitched cross-hems inset from the top and bottom fabric ends.
        for s_hem in (TAPE_TOP + 10.0, TAPE_TOP + 15.0, TAPE_BOT - 10.0, TAPE_BOT - 15.0):
            p_in = rail_offset_pt(s_hem, side, BEAD_OUTER + 2.0)
            p_out = rail_offset_pt(s_hem, side, TAPE_OUTER - 2.0)
            tape_hems.M(*p_in).L(*p_out)

    tape_stipple = P().dots(stip["tape"], 1.0)
    slider_stipple = P().dots(stip["slider"], 1.0)
    tab_stipple = P().dots(stip["tab"], 0.95)

    # --- Slider back silhouette (drawn behind teeth to unify the shield without clipping) ---
    s_outer = slider_outer_poly()
    s_frame = slider_cutaway_frame()
    slider_back_line = P().shape(s_outer)

    # --- Scoop teeth (neutral interlocking rows + single highlighted engaging pair) ---
    base_tooth = scoop_outline_local()
    base_boss = scoop_boss_local()
    teeth_fill = P()
    teeth_edge = P()
    teeth_detail = P()
    teeth_shade = P()
    accent_fill = P()
    accent_edge = P()
    accent_detail = P()
    accent_shade = P()

    tooth_specs: list[tuple[int, float]] = []
    for k_idx in range(-OPEN_STEPS, MESH_STEPS + 1):
        tooth_specs.append((-1, k_idx * PITCH))
        tooth_specs.append((1, k_idx * PITCH + HALF))

    for side, sr in sorted(tooth_specs, key=lambda pair: pair[1]):
        xf = rail_affine(sr, side)
        poly = transform_poly(base_tooth, xf)
        boss = transform_poly(base_boss, xf)
        c0 = xf((-26, -9.0))
        c1 = xf((-26, 9.0))
        ribs = [(xf((dx, -10.5)), xf((dx, 10.5))) for dx in (-36, -32)]
        sh_pts = [xf((lx, ly)) for lx, ly in ((-14, 6.2), (-2, 6.7), (8, 6.3))]
        is_accent = (side == -1 and abs(sr - ACCENT_LEFT_S) < 1e-6) or (
            side == 1 and abs(sr - ACCENT_RIGHT_S) < 1e-6
        )
        if is_accent:
            accent_fill.shape(poly)
            accent_edge.shape(poly)
            accent_detail.shape(boss)
            accent_detail.M(*c0).L(*c1)
            for r0, r1 in ribs:
                accent_detail.M(*r0).L(*r1)
            accent_shade.poly(sh_pts)
        else:
            teeth_fill.shape(poly)
            teeth_edge.shape(poly)
            teeth_detail.shape(boss)
            teeth_detail.M(*c0).L(*c1)
            for r0, r1 in ribs:
                teeth_detail.M(*r0).L(*r1)
            teeth_shade.poly(sh_pts)

    # --- Slider body cutaway frame (wings + crown bridge, open entry/exit mouths) ---
    slider_outer = P().shape(s_frame)
    slider_inner_bevel = P().shape(s_frame.buffer(-3.5))

    slider_ruled = P()
    rule_vertical(
        slider_ruled,
        tightening(48, 120, 14),
        SLIDER_TOP_Y - 6,
        SLIDER_BOT_Y + 2,
        s_frame.buffer(-1.2),
    )
    rule_vertical(
        slider_ruled,
        [-x for x in tightening(50, 118, 7)],
        SLIDER_TOP_Y - 6,
        SLIDER_BOT_Y + 2,
        s_frame.buffer(-1.2),
    )

    # --- Central separating wedge (tongue) inside slider throat ---
    wedge = wedge_poly()
    wedge_edge = P().shape(wedge)
    wedge_ruled = P()
    rule_vertical(wedge_ruled, tightening(2, 19, 6), SLIDER_TOP_Y + 4, -20, wedge.buffer(-1.8))

    # --- Hinged pull tab resting in the open V above the slider ---
    tab_outer, tab_hole, tab_bail = pull_tab_polys()
    tab_fill = tab_outer.difference(tab_hole)
    tab_edge = P().shape(tab_outer).shape(tab_hole)
    tab_edge.shape(tab_outer.buffer(-5.2).difference(tab_hole.buffer(4.0)))
    bail_edge = P().shape(tab_bail)
    # Hinge saddle cap seated on the slider crown arch with a pivot pin tick.
    saddle = Polygon(
        spline_points(
            [
                (-17, SLIDER_TOP_Y - 12),
                (17, SLIDER_TOP_Y - 12),
                (20, SLIDER_TOP_Y - 3),
                (19, SLIDER_TOP_Y + 4),
                (-19, SLIDER_TOP_Y + 4),
                (-20, SLIDER_TOP_Y - 3),
            ],
            6,
            closed=True,
        )
    )
    bail_edge.shape(saddle)
    hinge_pin = P().M(-12, SLIDER_TOP_Y - 4.5).H(12)

    tab_ruled = P()
    rule_vertical(tab_ruled, tightening(8, 33, 9), -312, -150, tab_fill.buffer(-2.2))

    # --- Metal bottom stop & two top stops ---
    b_stop = build_bottom_stop()
    b_inner = b_stop.buffer(-5.0)

    top_stops: list[Polygon] = []
    for side, s_stop in ((-1, S_TOP - 2.0), (1, S_TOP + HALF - 2.0)):
        xf = rail_affine(s_stop, side)
        t_poly = Polygon([(-46, -12), (-16, -10), (-14, 10), (-46, 12)])
        top_stops.append(transform_poly(t_poly, xf))

    stops_union = unary_union([b_stop, *top_stops])
    stops_edge = P().shape(stops_union)
    stops_bevel = P().shape(b_inner)
    for cx in (-31.0, 31.0):
        stops_bevel.shape(LineString([(cx, B_STOP_TOP), (cx, B_STOP_BOT)]).intersection(b_inner))

    stops_ruled = P()
    rule_vertical(
        stops_ruled, tightening(32.5, 49.0, 6), B_STOP_TOP - 2, B_STOP_BOT + 2, b_stop.buffer(-1.8)
    )
    for seg in hatch(unary_union(top_stops).buffer(-1.8), 4.5, deg=90):
        stops_ruled.poly(seg)

    # --- Subtle BG_ALT construction geometry & centerline (broken clear of teeth) ---
    centerline = (
        P()
        .M(0, THROAT_Y - DIM_R - 22)
        .V(-326)
        .M(0, THROAT_Y + TAPE_BOT + 12)
        .V(THROAT_Y + TAPE_BOT + 70)
    )

    const_arcs = P()
    for side in (-1, 1):
        cx = side * R_BEND
        cy = THROAT_Y
        a_pts: Pts = []
        for a in np.linspace(-0.06, OPEN_RAD + 0.14, 40):
            ax = cx - side * R_BEND * math.cos(a)
            ay = cy - R_BEND * math.sin(a)
            a_pts.append((ax, ay))
        const_arcs.poly(a_pts)

    const_rays = P()
    for side in (-1, 1):
        x0r, y0r, _ = rail_frame(S_TOP - 134.0, side)
        x1r, y1r, _ = rail_frame(-40.0, side)
        const_rays.M(x0r, y0r).L(x1r, y1r)

    # --- Callout leaders & convergence angle dimension arc (no text/numbers) ---
    leaders = P()
    markers = P()
    for (sx, sy), (ex, ey) in build_leaders():
        dx = ex - sx
        dy = ey - sy
        dist = math.hypot(dx, dy)
        tx = ex - dx / dist * MARK_R
        ty = ey - dy / dist * MARK_R
        leaders.M(sx, sy).L(tx, ty)
        markers.circle((ex, ey), MARK_R)

    dim_arc = P()
    dim_cy = THROAT_Y
    arc_pts = [
        (DIM_R * math.sin(a), dim_cy - DIM_R * math.cos(a))
        for a in np.linspace(-OPEN_RAD, OPEN_RAD, 48)
    ]
    dim_arc.poly(arc_pts)
    for side in (-1, 1):
        a = side * OPEN_RAD
        p_in = ((DIM_R - 8) * math.sin(a), dim_cy - (DIM_R - 8) * math.cos(a))
        p_out = ((DIM_R + 10) * math.sin(a), dim_cy - (DIM_R + 10) * math.cos(a))
        dim_arc.M(*p_in).L(*p_out)
        tip = (DIM_R * math.sin(a), dim_cy - DIM_R * math.cos(a))
        t_dir = (side * math.cos(a), side * math.sin(a))
        n_dir = (-math.sin(a), math.cos(a))
        b1 = (tip[0] - 8 * t_dir[0] + 4 * n_dir[0], tip[1] - 8 * t_dir[1] + 4 * n_dir[1])
        b2 = (tip[0] - 8 * t_dir[0] - 4 * n_dir[0], tip[1] - 8 * t_dir[1] - 4 * n_dir[1])
        dim_arc.M(*b1).L(*tip).L(*b2)

    at = s.pick(landscape=(0.615, 0.5), portrait=(0.5, 0.5))
    k = 0.88 if s.landscape else 1.15

    half = 342.0 if s.params.leaders else 312.0
    ink = Rect(-half * k, -516.0 * k, 2 * half * k, 1046.0 * k)

    with s.motif(at, ink), s.group(transform=Affine.scale(k)):
        s.stroke(centerline, BG_ALT, 1.25, dash=DASHDOT, cap="butt")
        s.stroke(const_arcs, BG_ALT, 1.05, dash=DASH, cap="butt")
        s.stroke(const_rays, BG_ALT, 1.05, dash=FINE_DASH, cap="butt")

        s.stroke(tape_weave, BG_ALT, 1.0)
        s.stroke(tape_hems, UI, 1.0, dash=FINE_DASH, cap="butt")
        s.fill(tape_stipple, UI)
        s.stroke(tape_bead_lines, UI, 1.1)
        s.stroke(tape_outline, UI, 1.4, cap="butt", join="round")

        # Continuous shield outline behind entering teeth so upper channels stay open.
        s.stroke(slider_back_line, UI, 1.0, dash=DASH, cap="butt")

        s.fill(teeth_fill, BG)
        s.stroke(teeth_shade, UI, 1.0, cap="round")
        s.stroke(teeth_detail, UI, 1.05, cap="round")
        s.stroke(teeth_edge, UI_ALT, 1.35, cap="round", join="round")

        s.fill(accent_fill, ACCENT_3)
        s.stroke(accent_shade, ACCENT_1, 1.2, cap="round")
        s.stroke(accent_detail, ACCENT, 1.25, cap="round")
        s.stroke(accent_edge, ACCENT, 2.0, cap="round", join="round")

        s.fill(P().shape(wedge), BG)
        s.stroke(wedge_ruled, UI, 1.1)
        s.stroke(wedge_edge, UI_ALT, 1.4, cap="round", join="round")

        s.fill(P().shape(s_frame), BG)
        s.stroke(slider_ruled, UI, 1.1)
        s.fill(slider_stipple, UI)
        s.stroke(slider_inner_bevel, UI, 1.0)
        s.stroke(slider_outer, UI_ALT, 1.5, cap="round", join="round")

        s.fill(P().shape(tab_bail), BG)
        s.fill(P().shape(saddle), BG)
        s.stroke(bail_edge, UI_ALT, 1.4, cap="round", join="round")
        s.stroke(hinge_pin, UI_HI, 1.4, cap="round")
        s.fill(P().shape(tab_fill), BG)
        s.stroke(tab_ruled, UI, 1.1)
        s.fill(tab_stipple, UI)
        s.stroke(tab_edge, UI_ALT, 1.45, cap="round", join="round")

        s.fill(P().shape(stops_union), BG)
        s.stroke(stops_ruled, UI, 1.1)
        s.stroke(stops_bevel, UI, 1.05, cap="butt", join="round")
        s.stroke(stops_edge, UI_ALT, 1.45, cap="round", join="round")

        if s.params.leaders:
            s.stroke(dim_arc, UI, 1.15, cap="round", join="round")
            s.stroke(leaders, UI, 1.15, cap="butt")
            s.stroke(markers, UI_HI, 1.35)
