"""Kármán vortex street behind a cylinder as streamfunction contours."""

import math

import numpy as np
from numpy.typing import NDArray

from walldye import (
    ACCENT,
    ACCENT_3,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    P,
    design,
)
from walldye.field import iso_lines

CYL_R = 25.0
SPACING = 264.0  # longitudinal spacing between same-sign eddies
ROW_H = SPACING * math.asinh(1.0) / math.pi  # von Kármán stability ratio (~0.281)
CELL = 4
BAND_HALF = 255.0
# Progressively wider outer contours dissolve the top and bottom ribbon edges
LEVEL_UNITS = (
    -15.6,
    -12.5,
    -10.1,
    -8.2,
    -6.8,
    -5.7,
    -4.7,
    -3.8,
    -2.9,
    -2.0,
    -1.0,
    0.0,
    1.0,
    2.0,
    2.9,
    3.8,
    4.7,
    5.7,
    6.8,
    8.2,
    10.1,
    12.5,
    15.6,
)
LEVEL_STEP = 27.0


def _smoothstep(edge0: float, edge1: float, x: NDArray[np.float64]) -> NDArray[np.float64]:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _eval_psi_scalar(x: float, y: float, cx: float, cy: float) -> float:
    """Evaluate the blended streamfunction at one point for shear-layer tracing."""
    dx = x - cx
    dy = y - cy
    # Stretch the dipole gently downstream so the leeward wake stays open without pinching
    w_back = 1.0 / (1.0 + math.exp(-(dx - 14.0) / 12.0))
    r_eff2 = (dx / (1.0 + 1.8 * w_back)) ** 2 + dy * dy

    t_d = min(1.0, max(0.0, (dx + 0.5 * CYL_R) / (7.5 * CYL_R)))
    dipole_fade = 1.0 - t_d * t_d * (3.0 - 2.0 * t_d)
    psi = dy * (1.0 - dipole_fade * (CYL_R * CYL_R) / max(r_eff2, CYL_R * CYL_R))

    k = 2.0 * math.pi / SPACING
    dx_pos = 0.5 * (dx + math.hypot(dx, 24.0))
    spread = 0.94 + 0.44 * (1.0 - math.exp(-dx_pos / 680.0))
    h_eff = ROW_H * spread
    eps2 = (0.24 + 0.00024 * dx_pos) ** 2
    theta = k * (dx - 3.0 * CYL_R)

    dy_u = dy + 0.5 * h_eff
    dy_l = dy - 0.5 * h_eff
    num = math.cosh(k * dy_u) - math.cos(theta) + eps2
    den = math.cosh(k * dy_l) + math.cos(theta) + eps2

    amp = 64.0
    psi_street = amp * (math.log(num / den) - k * h_eff * math.tanh(0.42 * k * dy))

    t_w = min(1.0, max(0.0, (dx - 1.1 * CYL_R) / (0.95 * SPACING)))
    wake_env = t_w * t_w * (3.0 - 2.0 * t_w)
    t_f = min(1.0, max(0.0, (dx_pos - 1100.0) / 1850.0))
    far_fade = 1.0 - 0.22 * t_f * t_f * (3.0 - 2.0 * t_f)
    band_env = math.exp(-((dy / (BAND_HALF * 1.6)) ** 2) * 0.45)
    return psi + wake_env * far_fade * band_env * psi_street


def _trace_separation_arc(
    cx: float, cy: float, side: float, dx_start: float = -6.0, dx_end: float = 54.0, steps: int = 24
) -> list[tuple[float, float]]:
    """Trace a short non-crossing shear contour past the cylinder shoulder into the wake."""
    target = side * 0.5 * LEVEL_STEP
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        dx = dx_start + (dx_end - dx_start) * i / steps
        x = cx + dx
        lo, hi = (4.0, 90.0) if side > 0.0 else (-90.0, -4.0)
        for _ in range(28):
            mid = 0.5 * (lo + hi)
            if _eval_psi_scalar(x, cy + mid, cx, cy) < target:
                lo = mid
            else:
                hi = mid
        pts.append((x, cy + 0.5 * (lo + hi)))
    return pts


def _compute_streamfunction(
    w: int, h: int, cx: float, cy: float
) -> tuple[NDArray[np.float64], float, float]:
    """Evaluate a blended cylinder-potential and closed-form Kármán street streamfunction."""
    pad_y = int(max(0.0, cy - BAND_HALF - 260.0))
    y_end = int(min(float(h), cy + BAND_HALF + 260.0))
    x0 = 0.0
    y0 = float(pad_y)
    nx = math.ceil(w / CELL) + 2
    ny = math.ceil((y_end - pad_y) / CELL) + 2

    xs = x0 + np.arange(nx, dtype=np.float64)[None, :] * CELL
    ys = y0 + np.arange(ny, dtype=np.float64)[:, None] * CELL

    dx = xs - cx
    dy = ys - cy
    w_back = 1.0 / (1.0 + np.exp(-(dx - 14.0) / 12.0))
    r_eff2 = (dx / (1.0 + 1.8 * w_back)) ** 2 + dy * dy

    # Potential flow around the cylinder, handing off gradually into the wake
    dipole_fade = 1.0 - _smoothstep(-0.5 * CYL_R, 7.0 * CYL_R, dx)
    psi = dy * (1.0 - dipole_fade * (CYL_R * CYL_R) / np.maximum(r_eff2, CYL_R * CYL_R))

    # Closed-form staggered vortex street (upper clockwise, lower counterclockwise)
    k = 2.0 * math.pi / SPACING
    # Smooth positive ramp avoids a slope kink just downstream of the cylinder
    dx_pos = 0.5 * (dx + np.sqrt(dx * dx + 576.0))
    spread = 0.94 + 0.44 * (1.0 - np.exp(-dx_pos / 680.0))
    h_eff = ROW_H * spread
    eps2 = (0.24 + 0.00024 * dx_pos) ** 2
    theta = k * (dx - 3.0 * CYL_R)

    dy_u = dy + 0.5 * h_eff
    dy_l = dy - 0.5 * h_eff
    num = np.cosh(k * dy_u) - np.cos(theta) + eps2
    den = np.cosh(k * dy_l) + np.cos(theta) + eps2

    amp = 64.0
    # Subtract the far-field asymptote (+k*h at +inf, -k*h at -inf) so outer lines stay horizontal
    psi_street = amp * (np.log(num / den) - k * h_eff * np.tanh(0.42 * k * dy))

    # Turn on smoothly behind the cylinder so the wake shoulder stays open and first eddy rounds out
    wake_env = _smoothstep(1.1 * CYL_R, 0.95 * SPACING, dx)
    far_fade = 1.0 - 0.22 * _smoothstep(1100.0, 2950.0, dx_pos)
    band_env = np.exp(-((dy / (BAND_HALF * 1.6)) ** 2) * 0.45)
    psi += wake_env * far_fade * band_env * psi_street

    return psi, x0, y0


@design(aspects="any")
def draw(s: Canvas) -> None:
    cyl = s.pick(landscape=(0.28, 0.63), portrait=(0.26, 0.56))
    cx, cy = cyl.x, cyl.y

    psi, x0, y0 = _compute_streamfunction(s.w, s.h, cx, cy)

    outer = P()
    mid = P()
    inner = P()
    core = P()

    for unit in LEVEL_UNITS:
        level = unit * LEVEL_STEP
        au = abs(unit)
        lines = iso_lines(psi, level, cell=CELL, origin=(x0, y0), simplify=0.35)
        for line in lines:
            if len(line) < 4:
                continue
            closed = math.hypot(line[0][0] - line[-1][0], line[0][1] - line[-1][1]) < CELL * 1.6
            if closed:
                xs_l = [p[0] for p in line]
                ys_l = [p[1] for p in line]
                span = max(max(xs_l) - min(xs_l), max(ys_l) - min(ys_l))
                if span < 18.0:
                    continue
                target = core if span < 68.0 else inner
                target.spline(line[:-1], closed=True)
            elif au <= 3.0:
                mid.poly(line)
            else:
                outer.poly(line)

    s.stroke(outer, BG_ALT, 1.1)
    s.stroke(mid, UI, 1.45)
    s.stroke(inner, UI_ALT, 1.5, join="round")
    s.stroke(core, UI_ALT, 1.75, join="round")

    # Knockout behind the cylinder so streamlines part cleanly around the body
    s.fill(P().circle(cyl, CYL_R + 4.5), BG)

    # Separation ring and short shear arcs downstream of the cylinder
    shear = P()
    for side in (-1.0, 1.0):
        pts = _trace_separation_arc(cx, cy, side, dx_start=-4.0, dx_end=52.0)
        shear.spline(pts)
    s.stroke(shear, ACCENT_3, 1.55, cap="round")

    # Cylinder cross-section: outer rim, inner section ring, and hatch lines
    hatch_lines = P()
    for off in (-12, -6, 0, 6, 12):
        half = math.sqrt(max(0.0, (CYL_R - 4.0) ** 2 - off * off))
        hatch_lines.M(cx - half * 0.707 - off * 0.707, cy + half * 0.707 - off * 0.707).L(
            cx + half * 0.707 - off * 0.707, cy - half * 0.707 - off * 0.707
        )
    s.stroke(hatch_lines, ACCENT_3, 1.1, cap="butt")
    s.stroke(P().circle(cyl, CYL_R - 4.0), ACCENT_3, 1.0)
    s.stroke(P().circle(cyl, CYL_R), ACCENT, 2.8)
