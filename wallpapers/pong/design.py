"""Pong paused mid-rally: an arcade court drafting plate with equal-angle bounce construction."""

import math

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
    Color,
    P,
    Path,
    Point,
    Vec,
    by_regime,
    design,
    polar,
)

# Court drafting tokens adjusted slightly so walls and grid read cleanly on paper and dark grounds.
GRID_TONE = by_regime(BG_ALT, BG_ALT)
WALL_TONE = by_regime(UI, UI_ALT)
WALL_EDGE = by_regime(UI_ALT, UI_HI)
NET_TONE = by_regime(UI, UI_ALT)
PADDLE_TONE = by_regime(UI_ALT, UI_ALT)
RAIL_TONE = by_regime(BG_ALT, UI)
TICK_TONE = by_regime(UI, UI_ALT)
TRAIL_TONE = by_regime(UI, UI_ALT)
PROJ_TONE = by_regime(UI, UI)
CONSTRUCT_TONE = by_regime(UI_ALT, UI_HI)

SEGMENTS = 8  # authentic Atari Pong paddle divisions


def _square(c: Point, side: float) -> Path:
    """Return an axis-aligned square path of width `side` centered on `c`."""
    return P().rect(c[0] - side / 2.0, c[1] - side / 2.0, side, side)


def _dashed_ray(d: Path, p0: Vec, p1: Vec, skip_start: float = 0.0, skip_end: float = 0.0) -> None:
    """Append a ray segment from `p0` toward `p1`, inset by `skip_start` and `skip_end`."""
    vec = p1 - p0
    length = abs(vec)
    if length <= skip_start + skip_end + 1.0:
        return
    u = vec / length
    d.M(p0 + u * skip_start).L(p1 - u * skip_end)


def _even_dashes(d: Path, p0: Vec, p1: Vec, dash: float = 10.0, gap: float = 8.0) -> None:
    """Append discrete dashes from `p0` to `p1` adjusted so neither end clips mid-dash."""
    vec = p1 - p0
    length = abs(vec)
    if length < dash:
        return
    u = vec / length
    n = max(1, round((length + gap) / (dash + gap)))
    actual_dash = dash if n == 1 else (length - (n - 1) * gap) / n
    if actual_dash < 2.0:
        return
    for k in range(n):
        a = k * (actual_dash + gap)
        d.M(p0 + u * a).L(p0 + u * (a + actual_dash))


def _draw_paddle(
    s: Canvas,
    cx: float,
    cy: float,
    pw: float,
    ph: float,
    y_min: float,
    y_max: float,
    facing: int,
) -> None:
    """Draw a chunky segmented paddle alongside its vertical travel rail and ticks."""
    rail = P()
    rail.M(cx, y_min).V(y_max)
    s.stroke(rail, RAIL_TONE, 1.4, cap="butt")

    ticks = P()
    # End-stop bars at the vertical limits of travel.
    for y_end in (y_min, y_max):
        ticks.M(cx - pw * 0.65, y_end).H(cx + pw * 0.65)
    # Evenly spaced position ticks along the outer edge of the rail.
    outer = -facing
    n_ticks = 12
    for k in range(1, n_ticks):
        ty = y_min + (y_max - y_min) * (k / n_ticks)
        span = pw * (0.68 if k == n_ticks // 2 else 0.44)
        ticks.M(cx + outer * (pw * 0.5 + 8.0), ty).H(cx + outer * (pw * 0.5 + 8.0 + span))
    s.stroke(ticks, TICK_TONE, 1.3, cap="butt")

    # Chunky paddle body.
    s.fill(P().rect(cx - pw / 2.0, cy - ph / 2.0, pw, ph), PADDLE_TONE)

    # Authentic 8-segment divider hairlines cut cleanly across the striking face.
    divs = P()
    edge_x = cx + facing * (pw / 2.0)
    for k in range(1, SEGMENTS):
        sy = (cy - ph / 2.0) + ph * (k / SEGMENTS)
        divs.M(edge_x - facing * (pw * 0.55), sy).H(edge_x + facing * 0.6)
    s.stroke(divs, BG, 1.4, cap="butt")


@design(aspects="any")
def draw(s: Canvas) -> None:
    if s.landscape:
        ch = min(s.h - 220.0, 820.0)
        cw = min(s.w - 240.0, ch * 1.98)
        ball_side = 26.0
        pw = 22.0
        wall_h = 9.0
        net_w = 9.0
        net_dash = 24.0
        net_gap = 20.0
    else:
        cw = math.floor((s.w - 96.0) / 16.0) * 16.0
        ch = min(s.h - 480.0, cw * 0.86)
        ball_side = 22.0
        pw = 18.0
        wall_h = 8.0
        net_w = 8.0
        net_dash = 20.0
        net_gap = 18.0

    # Round court origin and size to even units for crisp alignment on every grid line.
    cw = round(cw / 16.0) * 16.0
    ch = round(ch / 8.0) * 8.0
    x0 = round((s.w - cw) / 2.0)
    y0 = round((s.h - ch) * (0.5 if s.landscape else 0.45))
    x1 = x0 + cw
    y1 = y0 + ch
    mid_x = x0 + cw / 2.0
    top_inner = y0 + wall_h
    bot_inner = y1 - wall_h

    # Subtle 16x8 court construction grid aligned with the center net and horizontal midline.
    grid = P()
    for col in range(1, 16):
        if col == 8:
            continue
        gx = x0 + cw * (col / 16.0)
        grid.M(gx, top_inner).V(bot_inner)
    for row in range(1, 8):
        gy = y0 + ch * (row / 8.0)
        grid.M(x0, gy).H(x1)
    s.stroke(grid, GRID_TONE, 1.0, cap="butt")

    # Outer corner drafting ticks and subtle dashed end-lines framing the court.
    frame = P()
    corner = 26.0
    gap = 10.0
    for sx, sy, dx, dy in (
        (x0, y0, -1, -1),
        (x1, y0, 1, -1),
        (x0, y1, -1, 1),
        (x1, y1, 1, 1),
    ):
        frame.M(sx + dx * gap, sy).H(sx + dx * (gap + corner))
        frame.M(sx, sy + dy * gap).V(sy + dy * (gap + corner))
    s.stroke(frame, TICK_TONE, 1.5, cap="butt")

    endlines = P()
    endlines.M(x0, top_inner).V(bot_inner)
    endlines.M(x1, top_inner).V(bot_inner)
    s.stroke(endlines, RAIL_TONE, 1.2, dash=(8, 10), cap="butt")

    # Center net built from bold rectangular blocks symmetric about the horizontal midline.
    net = P()
    pitch = net_dash + net_gap
    usable = (bot_inner - top_inner) - 24.0
    count = max(3, int((usable + net_gap) // pitch))
    total_h = count * net_dash + (count - 1) * net_gap
    ny0 = (top_inner + bot_inner - total_h) / 2.0
    for k in range(count):
        net.rect(mid_x - net_w / 2.0, ny0 + k * pitch, net_w, net_dash)
    s.fill(net, NET_TONE)

    # Bold solid top and bottom court walls with crisp inner contact lines.
    walls = P()
    walls.rect(x0, y0, cw, wall_h)
    walls.rect(x0, bot_inner, cw, wall_h)
    s.fill(walls, WALL_TONE)
    edges = P()
    edges.M(x0, top_inner).H(x1).M(x0, bot_inner).H(x1)
    s.stroke(edges, WALL_EDGE, 1.5, cap="butt")

    # Center paddles directly on columns 1 and 15 so rails align with the court grid.
    paddle_inset = cw / 16.0
    ph = round((ch * 0.175) / SEGMENTS) * SEGMENTS
    lx = x0 + paddle_inset
    rx = x1 - paddle_inset
    ly = y0 + ch * 0.68
    ry = y0 + ch * 0.56
    rail_y0 = top_inner + 14.0
    rail_y1 = bot_inner - 14.0

    # Ball trajectory physics:
    # left paddle -> top wall impact -> ball -> projected right paddle intercept.
    hit_l = Vec(lx + pw / 2.0 + ball_side / 2.0, ly - ph * 0.16)
    wy_top = top_inner + ball_side / 2.0
    # Keep top-wall impact comfortably clear of the center net on both landscape and portrait.
    k_top_frac = 0.58 if s.landscape else 0.62
    k_top = Vec(x0 + cw * k_top_frac, wy_top)
    u = (k_top - hit_l).unit()
    # Reflect vertical velocity across the top wall horizontal normal.
    u_out = Vec(u.x, -u.y)

    # Position the ball cleanly mid-flight along the reflected leg (clear of net and right paddle).
    t_to_right = ((rx - pw / 2.0 - ball_side / 2.0) - k_top.x) / u_out.x
    t_ball = t_to_right * 0.44
    ball = k_top + u_out * t_ball
    hit_r = k_top + u_out * t_to_right
    # Keep the right paddle slightly trailing the ball intercept line for rally tension.
    ry = max(rail_y0 + ph / 2.0, min(rail_y1 - ph / 2.0, hit_r.y + ph * 0.22))

    # Stepped afterimage trail backing up along the exact outgoing ray.
    def _span(side: float) -> float:
        return side / 2.0 * (abs(u_out.x) + abs(u_out.y))

    ghost_specs: tuple[tuple[float, Color, bool], ...] = (
        (ball_side * 0.80, ACCENT_1, True),
        (ball_side * 0.62, ACCENT_3, True),
        (ball_side * 0.46, ACCENT_3, False),
    )
    ghosts: list[tuple[Vec, float, Color, bool]] = []
    dist_back = 0.0
    prev_side = ball_side
    for side, tone, filled in ghost_specs:
        dist_back += _span(prev_side) + _span(side) + 5.0
        ghosts.append((ball - u_out * dist_back, side, tone, filled))
        prev_side = side
    trail_stop = dist_back + _span(prev_side) + 12.0

    # Forward predictive continuation past the ball toward the right paddle.
    leg_scale = 1.0 if s.landscape else 0.72
    leg = 92.0 * leg_scale
    arc_r = 66.0 * leg_scale
    norm_len = 132.0 * leg_scale

    proj = P()
    _dashed_ray(proj, ball + u_out * (_span(ball_side) + 10.0), hit_r)
    s.stroke(proj, PROJ_TONE, 1.3, dash=(4, 7), cap="butt")

    # Main active rally path: left paddle -> k_top (stopping cleanly outside construction legs) -> trail.
    main_path = P()
    arc_gap = 9.0
    _even_dashes(main_path, hit_l + u * (ball_side * 0.45), k_top - u * (leg + arc_gap))
    u_to_ball = (ball - k_top).unit()
    start_after_leg = k_top + u_to_ball * (leg + arc_gap)
    end_before_ghost = ball - u_out * trail_stop
    if (end_before_ghost - start_after_leg).x > 10.0:
        _even_dashes(main_path, start_after_leg, end_before_ghost)
    s.stroke(main_path, TRAIL_TONE, 2.2, cap="round")

    # Left paddle contact outline mark flush with the striking face.
    s.stroke(_square(hit_l, ball_side), TICK_TONE, 1.4)

    # Geometric normal + equal-angle reflection construction at the top-wall impact.
    s.stroke(_square(k_top, ball_side), CONSTRUCT_TONE, 1.8)
    normal = P()
    _even_dashes(
        normal, Vec(k_top.x, top_inner), Vec(k_top.x, k_top.y + norm_len), dash=7.0, gap=6.0
    )
    s.stroke(normal, CONSTRUCT_TONE, 1.5, cap="round")
    # Right-angle square marker where the normal meets the inner top wall.
    sq_sz = 12.0 * leg_scale
    s.stroke(
        P().M(k_top.x + sq_sz, top_inner).V(top_inner + sq_sz).H(k_top.x),
        CONSTRUCT_TONE,
        1.4,
    )

    th = math.degrees(math.atan2(u_out.y, u_out.x))  # outgoing angle below +x axis
    geom = P()
    for leg_deg in (180.0 - th, th):
        mid_deg = (90.0 + leg_deg) / 2.0
        geom.M(k_top).L(polar(k_top, leg, deg=leg_deg))
        geom.arc(k_top, arc_r, deg=(90.0, leg_deg))
        # Equal-angle congruence tick mark bisecting each angle arc.
        geom.M(polar(k_top, arc_r - 7.0 * leg_scale, deg=mid_deg)).L(
            polar(k_top, arc_r + 7.0 * leg_scale, deg=mid_deg)
        )
    s.stroke(geom, CONSTRUCT_TONE, 1.8, cap="round", join="round")
    s.fill(P().circle(k_top, 3.6 * leg_scale), WALL_EDGE)

    # Target intercept mark on the right paddle axis (tiny crosshair).
    xh = P()
    csz = 6.0 * leg_scale
    xh.M(hit_r.x - csz, hit_r.y).H(hit_r.x + csz).M(hit_r.x, hit_r.y - csz).V(hit_r.y + csz)
    s.stroke(xh, TICK_TONE, 1.4, cap="butt")

    # Paddles drawn cleanly over the rails and trajectory endpoints.
    _draw_paddle(s, lx, ly, pw, ph, rail_y0, rail_y1, facing=1)
    _draw_paddle(s, rx, ry, pw, ph, rail_y0, rail_y1, facing=-1)

    # Stepped motion afterimages and filled square ball.
    for gc, side, tone, filled in reversed(ghosts):
        if filled:
            s.fill(_square(gc, side), tone)
        else:
            s.stroke(_square(gc, side), tone, 1.8)
    s.fill(_square(ball, ball_side), ACCENT)
