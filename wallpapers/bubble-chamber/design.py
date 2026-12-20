"""Bubble-chamber particle tracks and an inward electron spiral drawn as dotted arcs."""

import math

from walldye import (
    ACCENT,
    ACCENT_1,
    ACCENT_3,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    P,
    Path,
    Rng,
    Vec,
    design,
)

FIDUCIAL_STEP = 280
FIDUCIAL_ARM = 12.0
FIDUCIAL_GAP = 3.5


def _trace_arc(
    start: Vec,
    angle: float,
    curvature: float,
    max_len: float,
    step: float,
    w: int,
    h: int,
    rng: Rng,
    gap_prob: float,
) -> list[Vec]:
    """Trace a circular particle track as slightly irregular bubble centers."""
    pts: list[Vec] = []
    x, y = start.x, start.y
    theta = angle
    dist = 0.0
    while dist < max_len:
        if rng.random() > gap_prob:
            jitter = rng.uniform(-0.35, 0.35)
            nx, ny = -math.sin(theta), math.cos(theta)
            pts.append(Vec(x + nx * jitter, y + ny * jitter))
        ds = step * rng.uniform(0.85, 1.18)
        theta += curvature * ds
        x += math.cos(theta) * ds
        y += math.sin(theta) * ds
        dist += ds
        if x < -40 or x > w + 40 or y < -40 or y > h + 40:
            break
    return pts


def _add_dots(path: Path, pts: list[Vec]) -> None:
    for pt in pts:
        path.M(pt.x, pt.y).H(pt.x)


def _trace_log_spiral(
    center: Vec,
    r0: float,
    k: float,
    theta0: float,
    turns: float,
    ds_outer: float,
    ds_inner: float,
    rng: Rng,
) -> tuple[list[Vec], list[Vec], list[Vec], Vec]:
    """Trace an inward logarithmic electron spiral split across three ionization tones."""
    total_angle = turns * math.tau
    # Start one step forward so the first dot clears the parent track dot cleanly
    theta = ds_outer / (r0 * math.hypot(1.0, k))
    outer: list[Vec] = []
    mid: list[Vec] = []
    inner: list[Vec] = []
    end = center
    while theta < total_angle:
        frac = theta / total_angle
        r = r0 * math.exp(-k * theta)
        if r < 3.5:
            break
        ang = theta0 - theta
        x = center.x + r * math.cos(ang)
        y = center.y + r * math.sin(ang)
        end = Vec(x, y)

        # Ionization packs denser and becomes continuous along the tight inner turns
        step = ds_outer * (1.0 - frac) + ds_inner * frac
        skip_p = 0.06 * max(0.0, 1.0 - frac / 0.5)
        if rng.random() > skip_p:
            pt = Vec(x, y)
            if frac < 0.28:
                outer.append(pt)
            elif frac < 0.62:
                mid.append(pt)
            else:
                inner.append(pt)

        ds_dtheta = r * math.hypot(1.0, k)
        dtheta = max(0.015, step * rng.uniform(0.88, 1.12) / ds_dtheta)
        theta += dtheta
    return outer, mid, inner, end


@design(aspects="any")
def draw(s: Canvas) -> None:
    rng = s.rng(42)

    # Sparse glass-window fiducial crosshairs offset slightly from the canvas center
    fids = P()
    cx0 = (s.w % FIDUCIAL_STEP) / 2.0 + 36.0
    cy0 = (s.h % FIDUCIAL_STEP) / 2.0 + 24.0
    y = cy0
    while y <= s.h + 1:
        x = cx0
        while x <= s.w + 1:
            if FIDUCIAL_ARM < x < s.w - FIDUCIAL_ARM and FIDUCIAL_ARM < y < s.h - FIDUCIAL_ARM:
                fids.M(x - FIDUCIAL_ARM, y).H(x - FIDUCIAL_GAP)
                fids.M(x + FIDUCIAL_GAP, y).H(x + FIDUCIAL_ARM)
                fids.M(x, y - FIDUCIAL_ARM).V(y - FIDUCIAL_GAP)
                fids.M(x, y + FIDUCIAL_GAP).V(y + FIDUCIAL_ARM)
            x += FIDUCIAL_STEP
        y += FIDUCIAL_STEP
    s.stroke(fids, BG_ALT, 1.6, cap="butt")

    # Anchor the interaction vertex so the spiral sits cleanly off-center to the right
    vertex = s.pick(landscape=(0.56, 0.57), portrait=(0.40, 0.58))
    max_trace = float(s.w + s.h)

    bg_fine = P()
    bg_mid = P()

    # Background relativistic beam tracks entering from the left edge
    beam_specs = (
        (-360.0, -0.055, -0.00018, 0.11),
        (-215.0, -0.025, -0.00024, 0.10),
        (-85.0, -0.010, -0.00016, 0.12),
        (135.0, 0.018, -0.00021, 0.11),
        (275.0, 0.040, -0.00029, 0.13),
    )
    for y_off, ang, curv, gap in beam_specs:
        sy = vertex.y + y_off
        if -20 <= sy <= s.h + 20:
            pts = _trace_arc(
                Vec(-20.0, sy),
                ang,
                curv,
                max_trace,
                6.6,
                s.w,
                s.h,
                rng,
                gap,
            )
            _add_dots(bg_fine, pts)

    # Steep stray curving particle crossing from lower left toward upper right
    stray = _trace_arc(
        Vec(vertex.x - 520.0, s.h + 20.0),
        -1.08,
        0.00052,
        max_trace,
        7.0,
        s.w,
        s.h,
        rng,
        0.12,
    )
    _add_dots(bg_fine, stray)

    # Secondary faint pair-production V kept clearly inside margins
    v2_pos = (
        Vec(vertex.x - 310.0, vertex.y - 255.0)
        if s.landscape
        else Vec(vertex.x - 190.0, vertex.y - 310.0)
    )
    if v2_pos.x > 100 and v2_pos.y > 100:
        _add_dots(bg_fine, _trace_arc(v2_pos, -0.22, -0.00085, max_trace, 5.7, s.w, s.h, rng, 0.06))
        _add_dots(bg_fine, _trace_arc(v2_pos, 0.04, 0.00095, max_trace, 5.7, s.w, s.h, rng, 0.06))

    # Main incoming track ending at the vertex (trace backwards from the vertex for exact arrival)
    inc_pts = _trace_arc(
        vertex,
        math.pi + 0.03,
        0.00018,
        vertex.x + 120.0,
        5.5,
        s.w,
        s.h,
        rng,
        0.06,
    )
    _add_dots(bg_mid, inc_pts)

    # Main vertex splits into a gentle positive prong and a tighter negative prong
    prong_a = _trace_arc(vertex, 0.16, 0.00042, max_trace, 5.4, s.w, s.h, rng, 0.06)
    prong_b = _trace_arc(vertex, -0.29, -0.00062, max_trace, 5.3, s.w, s.h, rng, 0.07)
    _add_dots(bg_mid, prong_a)
    _add_dots(bg_mid, prong_b)

    # Emit one inward logarithmic delta-ray electron forward-tangentially off the upper prong
    launch_idx = min(len(prong_b) - 1, 34)
    launch = prong_b[launch_idx]
    prev_p = prong_b[launch_idx - 2]
    tangent = math.atan2(launch.y - prev_p.y, launch.x - prev_p.x)

    k = 0.086
    r0 = 158.0
    # Center placed so the CCW inward spiral launches forward along `tangent` with C1 continuity
    alpha = math.atan(k)
    theta0 = tangent + math.pi / 2.0 + alpha
    center = Vec(launch.x - r0 * math.cos(theta0), launch.y - r0 * math.sin(theta0))

    sp_outer, sp_mid, sp_inner, sp_end = _trace_log_spiral(
        center=center,
        r0=r0,
        k=k,
        theta0=theta0,
        turns=4.4,
        ds_outer=6.0,
        ds_inner=3.6,
        rng=rng,
    )

    p_outer, p_mid, p_inner = P(), P(), P()
    _add_dots(p_outer, sp_outer)
    _add_dots(p_mid, sp_mid)
    _add_dots(p_inner, sp_inner)

    s.stroke(bg_fine, UI, 2.5, cap="round")
    s.stroke(bg_mid, UI_ALT, 2.8, cap="round")
    s.fill(P().circle(vertex, 3.6), UI_ALT)

    s.stroke(p_outer, ACCENT_3, 2.6, cap="round")
    s.stroke(p_mid, ACCENT_1, 3.0, cap="round")
    s.stroke(p_inner, ACCENT, 3.3, cap="round")
    s.fill(P().circle(sp_end, 3.4), ACCENT)
