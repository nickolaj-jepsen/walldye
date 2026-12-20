"""Nested concentric half-rings with radial construction ticks and one marked angular sector."""

from walldye import (
    ACCENT,
    BG_ALT,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    Vec,
    design,
    polar,
)

# Radial bands (inner, outer) and the single focal sector on the active ring.
ACCENT_BAND = (452.0, 474.0)
ACCENT_DEG = (218.0, 286.0)
OUTER_RAY_R = 636.0
INNER_RAY_R = 120.0
DEG_SCALE_R = 588.0


@design(aspects="any")
def draw(s: Canvas) -> None:
    if s.landscape:
        c = Vec(0.56 * s.w, s.h + 40.0)
        k = 1.08
        sector = ACCENT_DEG
    else:
        # Anchor below the bottom-right corner so the quarter-arch bleeds cleanly off both edges.
        c = Vec(s.w + 48.0, s.h + 48.0)
        k = 1.42
        sector = (204.0, 248.0)

    # Quiet flat vault bands carrying the concentric rhythm.
    bands = P()
    for r0, r1 in ((160.0, 210.0), (382.0, 424.0), (502.0, 558.0), (636.0, 648.0)):
        bands.arc_band(c, r0 * k, r1 * k, deg=(180.0, 360.0))
    s.fill(bands, BG_ALT)

    # Radial construction rays stopped flush at the outer band edge.
    rays = P()
    for a in range(210, 360, 30):
        rays.M(polar(c, INNER_RAY_R * k, deg=a)).L(polar(c, OUTER_RAY_R * k, deg=a))
    s.stroke(rays, BG_ALT, 1.0, cap="butt")

    # Fine concentric hairlines and the radial-ruled band.
    hairlines = P()
    for r in (120.0, 236.0, 403.0):
        hairlines.arc(c, r * k, deg=(180.0, 360.0))
    # Continuation of the accent ring's pitch line, leaving crisp gaps at the sector ends.
    r_mid = 0.5 * (ACCENT_BAND[0] + ACCENT_BAND[1]) * k
    hairlines.arc(c, r_mid, deg=(180.0, sector[0] - 2.0))
    hairlines.arc(c, r_mid, deg=(sector[1] + 2.0, 360.0))
    s.stroke(hairlines, UI, 1.2, cap="butt")

    ruled = P()
    for a in range(180, 361, 3):
        ruled.M(polar(c, 266.0 * k, deg=a)).L(polar(c, 312.0 * k, deg=a))
    ruled.arc(c, 266.0 * k, deg=(180.0, 360.0))
    ruled.arc(c, 312.0 * k, deg=(180.0, 360.0))
    s.stroke(ruled, UI, 1.0, cap="butt")

    # Minor graduation ticks on the inner and outer protractor rings.
    minor_ticks = P()
    for a in range(180, 361, 5):
        if a % 15 != 0:
            minor_ticks.M(polar(c, 236.0 * k, deg=a)).L(polar(c, 242.0 * k, deg=a))
    for a in range(180, 361, 2):
        if a % 10 != 0:
            minor_ticks.M(polar(c, DEG_SCALE_R * k, deg=a)).L(
                polar(c, (DEG_SCALE_R + 6.0) * k, deg=a)
            )
    s.stroke(minor_ticks, UI, 1.0, cap="butt")

    # Slim emphasized structural band, outer scale circle, and major ticks.
    s.fill(P().arc_band(c, 345.0 * k, 351.0 * k, deg=(180.0, 360.0)), UI_ALT)

    major = P().arc(c, DEG_SCALE_R * k, deg=(180.0, 360.0))
    for a in range(180, 361, 15):
        major.M(polar(c, 236.0 * k, deg=a)).L(polar(c, 249.0 * k, deg=a))
    for a in range(180, 361, 10):
        tick_len = 19.0 if a % 30 == 0 else 11.0
        major.M(polar(c, DEG_SCALE_R * k, deg=a)).L(polar(c, (DEG_SCALE_R + tick_len) * k, deg=a))
    # Sector projection lines tie the marked band directly to the outer scale.
    for edge in sector:
        major.M(polar(c, (ACCENT_BAND[0] - 12.0) * k, deg=edge)).L(
            polar(c, (DEG_SCALE_R + 24.0) * k, deg=edge)
        )
    s.stroke(major, UI_ALT, 1.4, cap="butt")

    # Small index dots outside the major thirty-degree marks.
    index_pts = [polar(c, (DEG_SCALE_R + 29.0) * k, deg=a) for a in range(210, 360, 30)]
    s.fill(P().dots(index_pts, 2.2), UI_HI)

    # Single connected focal sector on the active ring.
    s.fill(
        P().arc_band(c, ACCENT_BAND[0] * k, ACCENT_BAND[1] * k, deg=sector),
        ACCENT,
    )
