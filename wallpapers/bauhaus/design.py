"""Constructivist study of circle, double-square, bar and compass arcs with boolean regions."""

import math

from shapely import Point, box

from walldye import (
    ACCENT,
    BG_ALT,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    Rect,
    design,
)
from walldye.geom import Affine, hatch

R = 240.0  # radius of the main circle and width of the vertical block
SMALL_R = 54.0  # focal disc radius (0.44% of a 1920x1080 canvas)
SMALL_X = -324.0
SMALL_Y = R - SMALL_R  # tangent to the baseline at y = R
BAR_Y0 = -104.0
BAR_Y1 = -88.0
BAR_X0 = -288.0
DIAG_R = math.hypot(R, R)  # half-block diagonal used as a compass radius


@design(aspects="any")
def draw(s: Canvas) -> None:
    at = s.pick(landscape=(0.62, 0.50), portrait=(0.56, 0.48))
    k = 1.0 if s.landscape else 0.94

    circle = Point(0.0, 0.0).buffer(R, quad_segs=96)
    block = box(0.0, -R, R, R)
    bar = box(BAR_X0, BAR_Y0, R, BAR_Y1)

    # Mutually exclusive regions eliminate alpha-blended overlap mud.
    left_semi = circle.difference(block).difference(bar)
    overlap_core = circle.intersection(block).difference(bar)
    spandrels = block.difference(circle).difference(bar)
    bar_inside = bar.intersection(block)
    bar_mid = bar.intersection(circle).difference(block)
    bar_out = bar.difference(circle.union(block))

    # Fine ruled hatching clipped cleanly inside each region's inset.
    diag_hatch = P()
    for seg in hatch(overlap_core.buffer(-2.0), 11.0, deg=-45.0):
        diag_hatch.poly(seg)

    spandrel_hatch = P()
    for seg in hatch(spandrels.buffer(-5.0), 14.0, deg=0.0):
        spandrel_hatch.poly(seg)

    # Orthogonal construction grid tied strictly to the geometry.
    guides = P()
    guides.M(-280.0, -R).H(292.0)  # crown tangent
    guides.M(-340.0, 0.0).H(292.0)  # horizontal centerline
    guides.M(R, -296.0).V(284.0)  # block right edge
    guides.M(-R, -268.0).V(268.0)  # circle left tangent
    guides.M(SMALL_X, 64.0).V(270.0)  # small disc axis
    guides.M(0.0, 0.0).L(R, -R)  # upper-right square diagonal

    # Connecting line and compass construction arcs raised slightly for legibility.
    arcs = P()
    arcs.M(SMALL_X, SMALL_Y).L(0.0, 0.0)  # axis tying the small disc to the origin
    # Compass arc centered at (0, 0) with radius equal to the half-block diagonal to (R, -R).
    arcs.arc((0.0, 0.0), DIAG_R, deg=(128.0, 188.0))
    # Inner construction arc echoing the focal disc's clearance to the main circle.
    arcs.arc((SMALL_X, SMALL_Y), 108.0, deg=(206.0, 340.0))

    axes = P().M(0.0, -296.0).V(284.0)  # primary vertical seam axis

    outlines = P().shape(circle).shape(block)
    # Inset baseline marks tie the composition cleanly without edge-to-edge rules.
    baseline = P().M(-420.0, R).H(312.0)
    ticks = P()
    for x in (SMALL_X, -R, 0.0, R):
        ticks.M(x, R).V(R + 7.0)

    cross = P().M(-9.0, 0.0).H(9.0).M(0.0, -9.0).V(9.0)

    # Bounds cover every mark drawn inside the motif.
    ink = Rect(-436.0 * k, -304.0 * k, 756.0 * k, 600.0 * k)
    with s.motif(at, ink), s.group(transform=Affine.scale(k)):
        s.stroke(guides, BG_ALT, 1.0, cap="butt")
        s.stroke(arcs, UI, 1.0, cap="butt")

        s.fill(P().shape(left_semi), BG_ALT)
        s.fill(P().shape(overlap_core), UI)
        s.stroke(diag_hatch, UI_ALT, 1.0, cap="butt")
        s.stroke(spandrel_hatch, UI, 1.0, cap="butt")
        s.stroke(axes, UI, 1.2, cap="butt")

        # Stepped horizontal beam crossing from outside the left rim to the right edge.
        s.fill(P().shape(bar_out), BG_ALT)
        s.fill(P().shape(bar_mid), UI)
        s.fill(P().shape(bar_inside), UI_ALT)
        s.stroke(P().shape(bar), UI_ALT, 1.2, join="miter")

        s.stroke(outlines, UI_ALT, 1.4, join="miter")
        s.stroke(baseline, UI_ALT, 1.6, cap="butt")
        s.stroke(ticks, UI_HI, 1.4, cap="butt")
        s.stroke(cross, UI_HI, 1.4, cap="butt")
        s.fill(P().circle((0.0, 0.0), 2.5), UI_HI)

        # Single crisp focal disc resting tangent to the baseline.
        s.fill(P().circle((SMALL_X, SMALL_Y), SMALL_R), ACCENT)
