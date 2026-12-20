"""A magnetic core memory plane: beveled ferrite toroids threaded by drive and sense wires."""

import math

from walldye import (
    ACCENT,
    ACCENT_3,
    ACCENT_4,
    ACCENT_HI,
    BG,
    BG_ALT,
    BG_DEEP,
    UI,
    UI_ALT,
    Canvas,
    P,
    Path,
    Vec,
    by_regime,
    design,
    mix,
    polar,
)
from walldye.field import Noise

PITCH = 60  # center-to-center lattice pitch
RX, RY = 19.0, 9.2  # outer toroid semi-axes
IRX, IRY = 8.8, 3.6  # inner aperture semi-axes
DEPTH = 3.4  # vertical thickness of the ferrite cylinder skirt

# Wire tones stepping smoothly outward from the selected intersection.
WIRE_FAR = by_regime(mix(BG, BG_ALT, 0.72), mix(BG_ALT, UI, 0.22))
WIRE_MID = by_regime(BG_ALT, mix(BG_ALT, UI, 0.56))
WIRE_NEAR = by_regime(UI, UI)
SENSE_FAR = by_regime(mix(BG, BG_ALT, 0.60), mix(BG_ALT, UI, 0.16))
SENSE_MID = by_regime(BG_ALT, mix(BG_ALT, UI, 0.46))
SENSE_NEAR = by_regime(UI, UI)

# Solid toroid faces, cylinder skirts, and upper rim highlights across 4 radial tiers.
SKIRT_T0 = by_regime(BG_DEEP, UI_ALT)
SKIRT_T1 = by_regime(BG_DEEP, mix(UI, UI_ALT, 0.35))
SKIRT_T2 = by_regime(mix(BG, BG_DEEP, 0.70), mix(BG_ALT, UI, 0.58))
RIM_GLINT_0 = by_regime(UI_ALT, BG_ALT)
RIM_GLINT_1 = by_regime(UI, mix(BG_ALT, UI, 0.28))
RIM_GLINT_2 = by_regime(mix(BG_ALT, UI, 0.45), BG_ALT)
BODY_TIERS = (
    by_regime(mix(UI, UI_ALT, 0.35), UI),
    by_regime(mix(BG_ALT, UI, 0.68), mix(BG_ALT, UI, 0.74)),
    by_regime(mix(BG_ALT, UI, 0.32), mix(BG_ALT, UI, 0.42)),
    by_regime(mix(BG, BG_ALT, 0.74), BG_ALT),
)


def _ellipse_subpath(d: Path, c: Vec, rx: float, ry: float, rot: float, cw: bool) -> None:
    """Append a closed ellipse built from two exact SVG arcs."""
    a = polar(c, rx, deg=rot + 180.0)
    b = polar(c, rx, deg=rot)
    sweep = 1 if cw else 0
    d.M(a).A(rx, ry, rot, 0, sweep, b).A(rx, ry, rot, 0, sweep, a).Z()


def _toroid(d: Path, c: Vec, rot: float, dy: float = 0.0) -> None:
    """Append a tilted ferrite toroid annulus with opposite arc windings for the aperture."""
    center = Vec(c.x, c.y + dy)
    _ellipse_subpath(d, center, RX, RY, rot, cw=True)
    _ellipse_subpath(d, center, IRX, IRY, rot, cw=False)


def _aperture(d: Path, c: Vec, rot: float) -> None:
    """Append the inner aperture ellipse of a tilted toroid."""
    _ellipse_subpath(d, c, IRX, IRY, rot, cw=True)


def _rim_glint(d: Path, c: Vec, rot: float, inset: float = 1.6) -> None:
    """Append a short specular bevel arc along the upper outer edge of a toroid."""
    rx = RX - inset
    ry = RY - inset * 0.65
    rad = math.radians(rot)
    ca, sa = math.cos(rad), math.sin(rad)

    def pt(deg: float) -> Vec:
        t = math.radians(deg)
        lx, ly = math.cos(t) * rx, math.sin(t) * ry
        return Vec(c.x + lx * ca - ly * sa, c.y + lx * sa + ly * ca)

    a, b = pt(-155.0), pt(-25.0)
    d.M(a).A(rx, ry, rot, 0, 1, b)


def _ellipse_span(rx: float, ry: float, rot: float, angle_deg: float) -> float:
    """Polar radius of a rotated ellipse along canvas direction `angle_deg`."""
    theta = math.radians(angle_deg - rot)
    return 1.0 / math.sqrt((math.cos(theta) / rx) ** 2 + (math.sin(theta) / ry) ** 2)


def _tier(p: Vec, focus: Vec, n: Noise, reach: float) -> int:
    """Return tone tier 0..3 from noise-softened distance to `focus`."""
    r = abs(p - focus) / reach + 80.0 * n.fbm(p.x / 460.0, p.y / 460.0, 2)
    if r < 240.0:
        return 0
    if r < 450.0:
        return 1
    if r < 700.0:
        return 2
    return 3


@design(aspects="any")
def draw(s: Canvas) -> None:
    # Center the lattice with bleed past every canvas edge.
    half_c = math.ceil(s.w / PITCH / 2) + 2
    half_r = math.ceil(s.h / PITCH / 2) + 2
    origin = Vec(s.w / 2.0, s.h / 2.0)

    def at(i: int, j: int) -> Vec:
        return origin + Vec(i * PITCH, j * PITCH)

    # Place the flipped core off-center right on landscape, lower-left on portrait.
    target = s.pick(landscape=(0.64, 0.48), portrait=(0.38, 0.58))
    sel_j = round((target.y - origin.y) / PITCH)
    sel_i = round((target.x - origin.x) / PITCH)
    # Odd (sel_i + sel_j) puts a rising diagonal sense wire through the selected core.
    if (sel_i + sel_j) % 2 == 0:
        sel_i += 1
    sel_c = at(sel_i, sel_j)
    sel_diag = sel_i + sel_j

    reach = max(1.0, max(s.w, s.h) / 1920.0)
    noise = s.noise(11)

    grid: list[tuple[int, int, Vec, float, int]] = []
    tiers: dict[tuple[int, int], int] = {}
    for j in range(-half_r, half_r + 1):
        for i in range(-half_c, half_c + 1):
            c = at(i, j)
            if c.x < -PITCH or c.x > s.w + PITCH or c.y < -PITCH or c.y > s.h + PITCH:
                continue
            rot = 45.0 if (i + j) % 2 else -45.0
            t = 0 if (i == sel_i and j == sel_j) else _tier(c, sel_c, noise, reach)
            grid.append((i, j, c, rot, t))
            tiers[(i, j)] = t

    # Layer 1: Continuous background X, Y, and diagonal sense wires behind the cores.
    w_far, w_mid, w_near = P(), P(), P()
    s_far, s_mid, s_near = P(), P(), P()

    for j in range(-half_r, half_r + 1):
        y = at(0, j).y
        if y < -PITCH or y > s.h + PITCH or j == sel_j:
            continue
        for i in range(-half_c, half_c):
            t = min(tiers.get((i, j), 3), tiers.get((i + 1, j), 3))
            dst = w_near if t == 0 else (w_mid if t == 1 else w_far)
            dst.M(at(i, j).x, y).H(at(i + 1, j).x)

    for i in range(-half_c, half_c + 1):
        x = at(i, 0).x
        if x < -PITCH or x > s.w + PITCH or i == sel_i:
            continue
        for j in range(-half_r, half_r):
            t = min(tiers.get((i, j), 3), tiers.get((i, j + 1), 3))
            dst = w_near if t == 0 else (w_mid if t == 1 else w_far)
            dst.M(x, at(i, j).y).V(at(i, j + 1).y)

    for k in range(-(half_c + half_r), half_c + half_r + 1):
        if k % 2 == 0:
            continue
        for i in range(-half_c, half_c):
            j = k - i
            if abs(j) > half_r or abs(j - 1) > half_r:
                continue
            p0, p1 = at(i, j), at(i + 1, j - 1)
            if max(p0.x, p1.x) < -PITCH or min(p0.x, p1.x) > s.w + PITCH:
                continue
            if max(p0.y, p1.y) < -PITCH or min(p0.y, p1.y) > s.h + PITCH:
                continue
            if k == sel_diag and i >= sel_i:
                continue  # departing pulse drawn below
            t = min(tiers.get((i, j), 3), tiers.get((i + 1, j - 1), 3))
            dst = s_near if t == 0 else (s_mid if t == 1 else s_far)
            dst.M(p0).L(p1)

    s.stroke(s_far, SENSE_FAR, 1.3, cap="butt")
    s.stroke(s_mid, SENSE_MID, 1.4, cap="butt")
    s.stroke(s_near, SENSE_NEAR, 1.5, cap="butt")
    s.stroke(w_far, WIRE_FAR, 1.3, cap="butt")
    s.stroke(w_mid, WIRE_MID, 1.6, cap="butt")
    s.stroke(w_near, WIRE_NEAR, 1.8, cap="butt")

    # Selected half-select X and Y drive wires underneath core bodies.
    x_outer, x_inner = P(), P()
    y_outer, y_inner = P(), P()
    for i in range(-half_c, half_c):
        p0, p1 = at(i, sel_j), at(i + 1, sel_j)
        (x_inner if abs(i + 0.5 - sel_i) <= 5.0 else x_outer).M(p0).L(p1)
    for j in range(-half_r, half_r):
        p0, p1 = at(sel_i, j), at(sel_i, j + 1)
        (y_inner if abs(j + 0.5 - sel_j) <= 5.0 else y_outer).M(p0).L(p1)

    s.stroke(x_outer, ACCENT_4, 2.0, cap="butt")
    s.stroke(y_outer, ACCENT_4, 2.0, cap="butt")
    s.stroke(x_inner, ACCENT_3, 2.5, cap="butt")
    s.stroke(y_inner, ACCENT_3, 2.5, cap="butt")

    # Departing sense-wire pulse propagating up-right from the flipped core.
    pulse_4, pulse_3, pulse_a, pulse_hi = P(), P(), P(), P()
    for step in range(9):
        p0 = at(sel_i + step, sel_j - step)
        p1 = at(sel_i + step + 1, sel_j - step - 1)
        if step == 0:
            pulse_hi.M(p0).L(p1)
        elif step <= 2:
            pulse_a.M(p0).L(p1)
        elif step <= 5:
            pulse_3.M(p0).L(p1)
        else:
            pulse_4.M(p0).L(p1)
    s.stroke(pulse_4, ACCENT_4, 2.0, cap="butt")
    s.stroke(pulse_3, ACCENT_3, 2.4, cap="butt")
    s.stroke(pulse_a, ACCENT, 2.6, cap="butt")
    s.stroke(pulse_hi, ACCENT_HI, 3.0, cap="butt")

    # Layer 2: Solid beveled ferrite toroids as exact arc compounds (wires pass behind and
    # continue visibly through each open aperture with no mid-air gap).
    skirts_0, skirts_1, skirts_2 = P(), P(), P()
    bodies = (P(), P(), P(), P())
    glints_0, glints_1, glints_2 = P(), P(), P()
    sel_skirt, sel_body, sel_glint = P(), P(), P()

    for i, j, c, rot, t in grid:
        if i == sel_i and j == sel_j:
            _toroid(sel_skirt, c, rot, dy=DEPTH)
            _toroid(sel_body, c, rot)
            _rim_glint(sel_glint, c, rot)
            continue
        if t == 0:
            _toroid(skirts_0, c, rot, dy=DEPTH)
            _rim_glint(glints_0, c, rot)
        elif t == 1:
            _toroid(skirts_1, c, rot, dy=DEPTH * 0.78)
            _rim_glint(glints_1, c, rot)
        elif t == 2:
            _toroid(skirts_2, c, rot, dy=DEPTH * 0.48)
            _rim_glint(glints_2, c, rot)
        _toroid(bodies[t], c, rot)

    s.fill(skirts_2, SKIRT_T2)
    s.fill(skirts_1, SKIRT_T1)
    s.fill(skirts_0, SKIRT_T0)
    for t in (3, 2, 1, 0):
        s.fill(bodies[t], BODY_TIERS[t])
    s.stroke(glints_2, RIM_GLINT_2, 1.0, cap="round")
    s.stroke(glints_1, RIM_GLINT_1, 1.2, cap="round")
    s.stroke(glints_0, RIM_GLINT_0, 1.5, cap="round")

    # Selected flipped core in ACCENT with recessed ACCENT_4 skirt and ACCENT_HI rim glint.
    s.fill(sel_skirt, ACCENT_4)
    s.fill(sel_body, ACCENT)
    s.stroke(sel_glint, ACCENT_HI, 2.0, cap="round")

    # Layer 3: Entering wire segments drawn over each toroid's entering rim right to center,
    # meeting the continuous wire passing through the open aperture cleanly.
    over_far, over_mid, over_near = P(), P(), P()
    over_s_far, over_s_mid, over_s_near = P(), P(), P()
    over_x3, over_x4, over_y3, over_y4 = P(), P(), P(), P()
    over_sel_xy = P()
    over_pulse_hi, over_pulse_a, over_pulse_3, over_pulse_4 = P(), P(), P(), P()

    inv = 1.0 / math.sqrt(2.0)
    for i, j, c, rot, t in grid:
        rx_h = _ellipse_span(RX, RY, rot, 0.0) + 1.5
        ry_v = _ellipse_span(RX, RY, rot, 90.0) + 1.5
        rd_d = _ellipse_span(RX, RY, rot, -45.0) + 1.5
        in_x = Vec(c.x - rx_h, c.y)
        in_y = Vec(c.x, c.y - ry_v)

        if i == sel_i and j == sel_j:
            # Stop thinner over-rim segments at the inner hole edge so the silhouette stays crisp.
            in_ix = _ellipse_span(IRX, IRY, rot, 0.0) - 0.5
            in_iy = _ellipse_span(IRX, IRY, rot, 90.0) - 0.5
            over_sel_xy.M(in_x).L(c.x - in_ix, c.y).M(in_y).L(c.x, c.y - in_iy)
        else:
            if j == sel_j:
                (over_x3 if abs(i - sel_i) <= 5 else over_x4).M(in_x).L(c)
            else:
                (over_near if t == 0 else (over_mid if t == 1 else over_far)).M(in_x).L(c)

            if i == sel_i:
                (over_y3 if abs(j - sel_j) <= 5 else over_y4).M(in_y).L(c)
            else:
                (over_near if t == 0 else (over_mid if t == 1 else over_far)).M(in_y).L(c)

        if (i + j) % 2:
            in_s = Vec(c.x - rd_d * inv, c.y + rd_d * inv)
            if i + j == sel_diag and i > sel_i:
                step = i - sel_i
                if step == 1:
                    over_pulse_hi.M(in_s).L(c)
                elif step <= 3:
                    over_pulse_a.M(in_s).L(c)
                elif step <= 6:
                    over_pulse_3.M(in_s).L(c)
                else:
                    over_pulse_4.M(in_s).L(c)
            elif i == sel_i and j == sel_j:
                over_pulse_hi.M(in_s).L(c)
            else:
                (over_s_near if t == 0 else (over_s_mid if t == 1 else over_s_far)).M(in_s).L(c)

    s.stroke(over_s_far, SENSE_FAR, 1.3, cap="butt")
    s.stroke(over_s_mid, SENSE_MID, 1.4, cap="butt")
    s.stroke(over_s_near, SENSE_NEAR, 1.5, cap="butt")
    s.stroke(over_far, WIRE_FAR, 1.3, cap="butt")
    s.stroke(over_mid, WIRE_MID, 1.6, cap="butt")
    s.stroke(over_near, WIRE_NEAR, 1.8, cap="butt")
    s.stroke(over_x4, ACCENT_4, 2.0, cap="butt")
    s.stroke(over_y4, ACCENT_4, 2.0, cap="butt")
    s.stroke(over_x3, ACCENT_3, 2.5, cap="butt")
    s.stroke(over_y3, ACCENT_3, 2.5, cap="butt")
    s.stroke(over_sel_xy, ACCENT_3, 1.7, cap="butt")
    s.stroke(over_pulse_4, ACCENT_4, 2.0, cap="butt")
    s.stroke(over_pulse_3, ACCENT_3, 2.4, cap="butt")
    s.stroke(over_pulse_a, ACCENT, 2.6, cap="butt")
    s.stroke(over_pulse_hi, ACCENT_HI, 3.0, cap="butt")
