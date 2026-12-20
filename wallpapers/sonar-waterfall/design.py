"""A passive sonar bearing-time waterfall in void-and-cluster dither."""

import numpy as np
from numpy.typing import NDArray

from walldye import (
    ACCENT,
    ACCENT_1,
    ACCENT_3,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    NpRng,
    P,
    cached,
    design,
)
from walldye.pixel import blue_noise, grid_runs

type Field = NDArray[np.float64]

CELL = 4
PALETTE = (None, BG_ALT, UI, UI_ALT, ACCENT_3, ACCENT_1, ACCENT)
# (u_cpa, v_cpa, span, tau, peak, sigma, fade_phase): distant shipping tracks
LANES_LANDSCAPE = (
    (0.14, 0.34, 0.08, 0.72, 0.27, 1.65, 0.7),
    (0.30, 0.64, -0.09, 0.50, 0.36, 1.70, 2.1),
    (0.45, 0.26, 0.07, 0.90, 0.24, 1.58, 4.0),
    (0.90, 0.44, 0.06, 0.68, 0.28, 1.62, 1.4),
)
LANES_PORTRAIT = (
    (0.18, 0.36, 0.08, 0.62, 0.32, 1.62, 0.9),
    (0.84, 0.66, 0.08, 0.56, 0.30, 1.62, 2.8),
)


@cached
def blue_noise_mask(size: int, rng: NpRng) -> Field:
    """Return a void-and-cluster threshold mask of shape `(size, size)`."""
    return blue_noise(size, rng)


def cpa_curve(v: Field, u_cpa: float, v_cpa: float, span: float, tau: float) -> Field:
    """Normalized bearing along a constant-velocity track crossing CPA at `(u_cpa, v_cpa)`."""
    return u_cpa + span * np.arctan((v - v_cpa) / tau)


@design(aspects="any")
def draw(s: Canvas) -> None:
    if s.landscape:
        mx, top, bot = 108, 128, 104
    else:
        mx, top, bot = 104, 160, 144

    cols = (s.w - 2 * mx) // CELL
    rows = (s.h - top - bot) // CELL
    w, h = cols * CELL, rows * CELL
    x0 = round((s.w - w) / 2 / CELL) * CELL
    y0 = round((top + (s.h - top - bot - h) / 2) / CELL) * CELL
    x1, y1 = x0 + w, y0 + h

    # Normalized axes: u across bearing [0, 1], v downward in time [0, 1] (newest at row 0).
    col_i = np.arange(cols, dtype=np.float64)
    row_j = np.arange(rows, dtype=np.float64)
    u = (col_i + 0.5) / cols
    v = (row_j + 0.5) / rows
    uu = u[None, :]
    vv = v[:, None]

    noise_a = s.noise(11)
    noise_b = s.noise(23)
    noise_c = s.noise(37)

    # Ambient ocean floor: quiet low-frequency sea-state bands and 2D drifting patchiness.
    swell = noise_a.fbm(np.zeros((rows, 1)) + 3.1, vv * 9.5 + 1.4, octaves=3)
    bursts = (
        0.095 * np.exp(-(((vv - 0.24) / 0.038) ** 2))
        + 0.085 * np.exp(-(((vv - 0.64) / 0.052) ** 2))
        + 0.070 * np.exp(-(((vv - 0.84) / 0.032) ** 2))
    )
    patch = noise_b.fbm(uu * (w / 220) + 5.7, vv * (h / 200) + 2.3, octaves=3)
    fine_drift = noise_c(uu * (w / 68) + 1.9, vv * (h / 48) + 8.2)
    baffle = np.clip(np.minimum(uu, 1 - uu) / 0.055, 0.35, 1.0)
    # Soft per-row integration jitter adds scrolling acoustic variation between rows.
    row_jit = 0.024 * noise_a(np.full(rows, 14.3), row_j * 0.55)
    ambient = (
        0.056 + 0.076 * swell + bursts + 0.034 * patch + 0.015 * fine_drift + row_jit[:, None]
    ) * baffle
    ambient = np.clip(ambient, 0.01, 0.18)

    # Distant shipping lanes rising subtly above the ocean floor in BG_ALT and UI.
    lanes = LANES_LANDSCAPE if s.landscape else LANES_PORTRAIT
    bg_field = ambient.copy()
    for k, (u_cpa, v_cpa, span, tau, peak, sigma, phase) in enumerate(lanes):
        wobble = 0.0035 * noise_b(np.full(rows, k * 4.3 + 1.2), v * 6.5 + phase)
        center = cpa_curve(v, u_cpa, v_cpa, span, tau) + wobble
        dist = col_i[None, :] + 0.5 - center[:, None] * cols
        cpa_env = 1.0 / (1.0 + ((v - v_cpa) / (tau * 1.25)) ** 2)
        fade = 0.64 + 0.36 * np.sin(v * 9.0 + phase) * np.cos(v * 3.8 - phase * 0.6)
        fade = np.clip(fade, 0.40, 1.0)
        sig_w = sigma * (0.85 + 0.4 * cpa_env[:, None])
        profile = np.exp(-0.5 * (dist / sig_w) ** 2)
        bg_field += peak * profile * (0.45 + 0.55 * cpa_env[:, None]) * fade[:, None]

    # Single dominant contact track following a constant-velocity CPA curve off-center.
    if s.landscape:
        u_cpa, v_cpa, span, tau = 0.67, 0.40, 0.135, 0.36
        wide_extra = max(0.0, s.w / s.h - 16 / 9) / (16 / 9)
        base_sig = 1.65 + 0.55 * wide_extra
    else:
        u_cpa, v_cpa, span, tau = 0.54, 0.42, 0.205, 0.32
        base_sig = 1.70

    track_wob = 0.0028 * noise_a(np.full(rows, 9.7), v * 10.0 + 0.5)
    track_u = cpa_curve(v, u_cpa, v_cpa, span, tau) + track_wob
    track_x = track_u * cols
    dx = col_i[None, :] + 0.5 - track_x[:, None]

    cpa_gain = 1.0 / (1.0 + ((v - v_cpa) / (tau * 1.35)) ** 2)
    age_fade = 0.58 + 0.42 * np.exp(-((v - 0.16) ** 2) / 0.38)
    # Slow refraction plus row-by-row integration ripple break up a uniform stripe into sonar grain.
    scint = (
        0.80
        + 0.14 * noise_c(np.full(rows, 2.4), v * 22.0 + 3.1)
        + 0.08 * noise_b(np.full(rows, 6.8), row_j * 0.65)
    )
    strength = np.clip((0.46 + 0.50 * cpa_gain) * age_fade * scint, 0.0, 0.94)

    sig = base_sig * (0.76 + 0.56 * cpa_gain[:, None])
    track_env = strength[:, None] * np.exp(-0.5 * (dx / sig) ** 2)
    # Sparse sidelobe shimmer right around CPA dissolves the ridge into ocean speckle.
    halo = 0.24 * (cpa_gain[:, None] ** 2.2) * np.exp(-0.5 * (dx / (sig * 3.4)) ** 2)
    track_field = np.clip(np.maximum(track_env, halo), 0.0, 0.94)

    # Void-and-cluster threshold mask tiled across the grid; shifted phase decorrelates layers.
    mask_base = blue_noise_mask(64, s.np_rng(7))
    ry = np.arange(rows)[:, None]
    rx = np.arange(cols)[None, :]
    thr_bg = mask_base[ry % 64, rx % 64]
    thr_acc = mask_base[(ry + 29) % 64, (rx + 41) % 64]

    # Quantize ambient ocean and shipping lanes into None, BG_ALT, UI, UI_ALT.
    bg_q = np.zeros((rows, cols), dtype=np.int64)
    bg_q[bg_field > thr_bg] = 1
    bg_q[np.clip((bg_field - 0.18) / 0.23, 0, 1) > thr_bg] = 2
    bg_q[np.clip((bg_field - 0.41) / 0.28, 0, 1) > thr_bg] = 3

    # Quantize main contact into ACCENT_3, ACCENT_1, ACCENT and composite over the field.
    acc_q = np.zeros((rows, cols), dtype=np.int64)
    acc_q[np.clip((track_field - 0.09) / 0.26, 0, 1) > thr_acc] = 4
    acc_q[np.clip((track_field - 0.35) / 0.28, 0, 1) > thr_acc] = 5
    acc_q[np.clip((track_field - 0.62) / 0.26, 0, 1) > thr_acc] = 6

    grid = np.where(acc_q > 0, acc_q, bg_q)
    grid_runs(s, grid, PALETTE, CELL, (x0, y0))

    # Calibrated top bearing ruler and minimal frame hairlines on integer grid lines.
    ry_top = y0 - 8
    ry_bot = y1 + 8
    s.stroke(P().M(x0, ry_top).H(x1), UI, 1.2)
    s.stroke(P().M(x0, ry_bot).H(x1), UI, 1)

    minor, mid, major = P(), P(), P()
    step = 5 if s.landscape else 10
    for deg in range(0, 361, step):
        tx = round(x0 + (deg / 360.0) * w)
        if deg % 45 == 0:
            major.M(tx, ry_top).V(ry_top - 18)
            mid.M(tx, ry_bot).V(ry_bot + 6)
        elif deg % 15 == 0:
            mid.M(tx, ry_top).V(ry_top - 11)
        else:
            minor.M(tx, ry_top).V(ry_top - 6)

    # Time-interval ticks flanking the chart roll.
    for j in range(0, rows + 1, 12):
        ty = y0 + j * CELL
        tick = 12 if j % 48 == 0 else 6
        target = mid if j % 48 == 0 else minor
        target.M(x0 - 8, ty).H(x0 - 8 - tick)
        target.M(x1 + 8, ty).H(x1 + 8 + tick)

    s.stroke(minor, UI, 1)
    s.stroke(mid, UI, 1.2)
    s.stroke(major, UI_ALT, 1.4)

    # Stepped bearing-cursor tick aligned directly over row 0 of the contact track.
    cx_col = round(float(track_x[0]) - 0.5)
    cx_top = x0 + cx_col * CELL
    cursor = P().rect(cx_top, ry_top - 12, CELL, 12)
    s.pixel_path(cursor, ACCENT, cell=CELL, origins=[(x0, ry_top - 12)])
