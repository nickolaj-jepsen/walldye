"""A marine sextant in patent-figure line work."""

import math
from dataclasses import dataclass

from shapely import LineString, Point, Polygon, get_coordinates, unary_union
from shapely.geometry.base import BaseGeometry

from walldye import (
    ACCENT,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    Params,
    Path,
    Vec,
    design,
    knob,
    polar,
)
from walldye.geom import Affine

O = Vec(0.0, 0.0)  # the pivot: the index mirror turns on it, and the sight line with it
R_OUT, R_IN = 430.0, 372.0  # the limb's outer and inner radius
R_DIM = R_OUT + 58.0  # the arc dimension, under the limb
ARM_HW = (36.0, 30.0)  # the frame arms' half width at the pivot and at the limb
LIMB = (60.0, 120.0)  # the arc the scale is cut on, in screen degrees
ZERO = LIMB[1]  # where the index arm reads zero, so the scale counts up towards LIMB[0]
R_HORIZON, HORIZON = 195.0, 92.0  # the horizon mirror, fixed to the frame
BEND = 24.0  # degrees the horizon mirror turns the sight line; the index mirror turns the rest
PLATE = (58.0, 13.0)  # each mirror is this plate, its face through the bend
GAP, TUBE, TUBE_R = 44.0, 69.0, 21.0  # the telescope: its objective sits GAP off the plate
OBJ_C, OBJ_R = 14.0, 25.0  # the objective's collar
EYE_C, EYE_R = 17.0, 26.0  # the eyepiece's collar
BRACKET_HW = 11.0  # the bracket that carries the horizon mirror off the frame's arm
DRUM_R = 10.0  # the clamp's knurled knob, seated on the clamp's inner edge
STAR = 265.0  # how far the sight line runs out past the pivot, at the star's end
TICKS = 61  # graduations over the limb, one per arc degree, so one per two degrees read
TILT = -13.0  # the whole figure is turned so the frame does not sit square to the screen
SCALE = 1.2  # the figure's size on the canvas


def unit(deg: float) -> Vec:
    """The unit vector at screen angle `deg`."""
    return Vec(math.cos(math.radians(deg)), math.sin(math.radians(deg)))


def rim(r: float, a0: float, a1: float, n: int = 90) -> list[Vec]:
    """`n` + 1 points on the circle of radius `r`, from `a0` to `a1` degrees."""
    return [polar(O, r, deg=a0 + (a1 - a0) * i / n) for i in range(n + 1)]


def plate(c: Vec, deg: float, length: float, thick: float) -> Polygon:
    """A rectangle of `length` and `thick` centred on `c`, its long side at `deg`."""
    along, across = unit(deg) * (length / 2), unit(deg).perp() * (thick / 2)
    return Polygon([c - along - across, c + along - across, c + along + across, c - along + across])


def bar(a: Vec, b: Vec, half: float) -> Polygon:
    """A rectangle of half width `half` from `a` to `b`."""
    n = (b - a).unit().perp() * half
    return Polygon([a - n, b - n, b + n, a + n])


def arm(deg: float, behind: float = 0.0) -> Polygon:
    """The frame's arm at `deg`: a bar from `behind` units past the pivot out to the limb's
    outer edge, wider at the pivot."""
    d, p = unit(deg), unit(deg).perp()
    out, tail = polar(O, R_OUT, deg=deg), O - d * behind
    return Polygon(
        [tail + p * ARM_HW[0], out + p * ARM_HW[1], out - p * ARM_HW[1], tail - p * ARM_HW[0]]
    )


def ruled(into: Path, region: BaseGeometry, deg: float, offsets: tuple[float, ...]) -> None:
    """Add lines parallel to `deg` at each `offset` from the pivot, clipped to `region`."""
    d, reach = unit(deg), R_OUT + 60.0
    for off in offsets:
        root = d.perp() * off
        into.shape(LineString([root - d * reach, root + d * reach]).intersection(region))


@dataclass(frozen=True)
class Figure:
    """One sextant with its index arm set at an angle: the parts in local units, the pivot at
    the origin, the limb below it and the sight line running in from above."""

    frame: BaseGeometry
    hatch: Path
    ticks: Path
    majors: Path
    dimension: Path
    heads: Path
    index_arm: Path
    clamp: Path
    drum: Polygon
    index_mirror: Polygon
    horizon_mirror: Polygon
    tube: BaseGeometry
    sight: Path
    centre: Vec  # the middle of the drawing, which is what gets placed on the canvas
    reach: float  # the farthest ink from `centre`, which sets the motif's extent


def build(arm_deg: float, dimension: bool = True) -> Figure:
    """The sextant with its index arm at `arm_deg`, `dimension` adding the arc's dimension: the
    limb reads twice the angle the arm has turned from `ZERO`, the sight line bending once on
    the index mirror at the pivot and once on the horizon mirror, which is fixed to the frame."""
    read = 2.0 * (ZERO - arm_deg)
    eye_deg = HORIZON + BEND  # the telescope's axis, and the direct view past the mirror
    eye = unit(eye_deg)
    inray = unit(eye_deg - read)  # the sight line before the index mirror
    h = polar(O, R_HORIZON, deg=HORIZON)
    # each plate bisects the two rays that meet on it, so both reflexions are true
    psi_h, psi_i = (HORIZON + eye_deg) / 2.0, (HORIZON + eye_deg - read) / 2.0
    horizon_mirror = plate(h, psi_h, *PLATE)
    index_mirror = plate(O, psi_i, *PLATE)
    back = h + unit(psi_h - 90.0) * (PLATE[1] / 2)  # the side the bracket bolts to

    # the bracket runs from the mirror's back to the right arm's inner edge, and is welded
    # into the frame there, so the two are one part with one outline
    p60 = unit(LIMB[0]).perp()
    side = (O + p60 * ARM_HW[0], polar(O, R_OUT, deg=LIMB[0]) + p60 * ARM_HW[1])
    along = (side[1] - side[0]).unit()
    foot = side[0] + along * ((back - side[0]).dot(along) + 4.0)
    bracket = bar(back + unit(psi_h + 90.0) * 5.0, foot, BRACKET_HW)

    band = Polygon(rim(R_OUT, LIMB[1], LIMB[0]) + rim(R_IN, LIMB[0], LIMB[1]))
    frame = unary_union([band, arm(LIMB[0]), arm(LIMB[1]), bracket]).buffer(2.5).buffer(-2.5)

    # the metal: lines down each arm, cut to the frame itself so every line ends on an edge
    inside = frame.buffer(-2.0)
    hatch = P()
    for a in LIMB:
        region = arm(a, behind=140.0).difference(band).intersection(inside)
        ruled(hatch, region, a, (-22.0, -11.0, 0.0, 11.0, 22.0))

    ticks, majors = P(), P()
    for k in range(TICKS):
        a = LIMB[0] + (LIMB[1] - LIMB[0]) * k / (TICKS - 1)
        long = k % 5 == 0
        into = majors if long else ticks
        into.M(polar(O, R_OUT - 8, deg=a)).L(polar(O, R_OUT - 8 - (22 if long else 18), deg=a))

    dim, heads = P(), P()
    if dimension:
        dim.arc(O, R_DIM, deg=LIMB)
        for a, turn in ((LIMB[0], -90.0), (LIMB[1], 90.0)):
            dim.M(polar(O, R_OUT + 8, deg=a)).L(polar(O, R_DIM + 14, deg=a))
            heads.arrowhead(polar(O, R_DIM, deg=a), 18, deg=a + turn, width=5.0)

    near = h + eye * GAP
    end = near + eye * TUBE
    eyep = end + eye * EYE_C
    tube = unary_union(
        [
            bar(near, end, TUBE_R),
            bar(near, near + eye * OBJ_C, OBJ_R),
            bar(end, eyep, EYE_R),
        ]
    )

    clamp = P().arc_band(O, R_IN - 16, R_OUT + 16, deg=(arm_deg - 4.5, arm_deg + 4.5))
    drum = Point(polar(O, R_IN - 22, deg=arm_deg)).buffer(DRUM_R, quad_segs=64)

    star_end = O - inray * STAR
    sight = P().M(star_end).L(O).L(h).L(eyep)

    ink = unary_union(
        [
            frame,
            horizon_mirror,
            index_mirror,
            tube,
            drum,
            LineString([star_end, O, h, eyep]),
            *(LineString([polar(O, R_OUT + 8, deg=a), polar(O, R_DIM + 14, deg=a)]) for a in LIMB),
            LineString(rim(R_DIM, *LIMB)),
        ]
    )
    x0, y0, x1, y1 = ink.bounds
    centre = Vec((x0 + x1) / 2, (y0 + y1) / 2)
    reach = max(abs(Vec(x, y) - centre) for x, y in get_coordinates(ink))
    return Figure(
        frame=frame,
        hatch=hatch,
        ticks=ticks,
        majors=majors,
        dimension=dim,
        heads=heads,
        index_arm=P().M(O).L(polar(O, R_IN - 16, deg=arm_deg)),
        clamp=clamp,
        drum=drum,
        index_mirror=index_mirror,
        horizon_mirror=horizon_mirror,
        tube=tube,
        sight=sight,
        centre=centre,
        reach=reach,
    )


class Drawing(Params):
    arm: float = knob(
        default=80, lo=74, hi=82, unit="deg", doc="where the index arm is set on the scale"
    )
    dimension: bool = knob(default=True, doc="the dimension under the limb")


@design(aspects="any", variants={"undimensioned": Drawing(dimension=False)})
def draw(s: Canvas[Drawing]) -> None:
    f = build(s.params.arm, s.params.dimension)
    at = s.pick(
        landscape=(0.62, 0.50 if s.params.dimension else 0.52),
        portrait=(0.5, 0.46 if s.params.dimension else 0.48),
    )
    with (
        s.motif(at, f.reach * SCALE + 4),
        s.group(
            transform=Affine.rotate(deg=TILT)
            @ Affine.scale(SCALE)
            @ Affine.translate(-f.centre.x, -f.centre.y)
        ),
    ):
        s.path(
            P().shape(f.frame),
            fill=BG_ALT,
            stroke=UI_HI,
            stroke_width=1.6,
            stroke_linejoin="round",
        )
        s.stroke(f.hatch, UI, 1.2)
        s.stroke(f.ticks, UI_ALT, 1.2)
        s.stroke(f.majors, UI_HI, 1.8)
        s.stroke(f.dimension, UI, 1.5)
        s.fill(f.heads, UI)
        s.path(P().shape(f.horizon_mirror), fill=BG, stroke=UI_HI, stroke_width=1.5)
        s.path(P().shape(f.tube), fill=BG, stroke=UI_HI, stroke_width=1.4, stroke_linejoin="round")
        s.stroke(f.index_arm, UI_HI, 4.8, cap="butt")
        s.path(P().shape(f.index_mirror), fill=BG, stroke=UI_HI, stroke_width=1.5)
        s.path(f.clamp, fill=BG_ALT, stroke=UI_HI, stroke_width=1.6)
        s.path(P().shape(f.drum), fill=BG_ALT, stroke=UI_HI, stroke_width=1.4)
        s.stroke(f.sight, ACCENT, 3.4, cap="butt", join="round")
