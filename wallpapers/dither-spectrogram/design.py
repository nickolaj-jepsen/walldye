"""An acoustic spectrogram instrument panel with formant harmonics and one active phrase in void-and-cluster dither."""

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import CubicSpline

from walldye import (
    ACCENT,
    ACCENT_3,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    design,
)
from walldye.pixel import blue_noise, grid_runs

type Field = NDArray[np.float64]

CELL = 3
ROWS = 128  # 384 canvas units tall spectrum interior
BASE_SPAN_COLS = 460.0  # column count mapping to unit normalized time on 16:9
T_RIGHT = 0.94  # playhead time at the trailing edge of the panel

PLAYHEAD_OFFSET_COLS = 14
T_PLAY = T_RIGHT - (PLAYHEAD_OFFSET_COLS - 1) / BASE_SPAN_COLS  # playhead time across all aspects

# Phrases of (knots of (t, base_pitch_row), vibrato_hz, gain, is_active_event).
# Negative times populate the extended history revealed on ultrawide viewports.
PHRASES: list[tuple[list[tuple[float, float]], float, float, bool]] = [
    ([(-1.26, 20), (-1.18, 26), (-1.08, 22), (-1.00, 17)], 32.0, 0.72, False),
    ([(-0.92, 14), (-0.86, 15), (-0.80, 19), (-0.75, 25)], 42.0, 0.76, False),
    ([(-0.69, 27), (-0.61, 21), (-0.52, 16), (-0.44, 18)], 28.0, 0.80, False),
    ([(-0.36, 15), (-0.31, 22), (-0.26, 28), (-0.20, 26), (-0.15, 29)], 38.0, 0.78, False),
    ([(-0.08, 22), (-0.02, 17), (0.04, 16)], 30.0, 0.74, False),
    # Core 16:9 varied phrases: rising sweep, brief paired chirp, descending trill, active melody
    ([(0.09, 13), (0.16, 19), (0.24, 27), (0.31, 24)], 34.0, 0.86, False),
    ([(0.36, 26), (0.40, 29), (0.45, 22)], 48.0, 0.78, False),
    ([(0.49, 25), (0.54, 23), (0.59, 18), (0.64, 15)], 36.0, 0.84, False),
    # Single focused event: ascending fundamental melody phrase terminating at the playhead
    ([(0.69, 17), (0.74, 23), (0.79, 29), (0.84, 26), (0.88, 32), (T_PLAY, 28)], 42.0, 1.00, True),
]

# Short broadband transient bursts (plosives, sibilants, breath onsets): (t, strength, width, hi_cut).
# Varied strengths and omitted gaps avoid mechanical spacing between phrases.
TRANSIENTS = (
    (-1.28, 0.52, 0.008, 0.88),
    (-0.94, 0.72, 0.011, 0.94),
    (-0.38, 0.64, 0.009, 0.88),
    (-0.10, 0.42, 0.007, 0.76),
    (0.07, 0.76, 0.010, 0.96),
    (0.34, 0.38, 0.007, 0.78),
    (0.47, 0.68, 0.012, 0.92),
    (0.67, 0.80, 0.009, 0.98),
)

# Palette levels: 0 transparent, 1..3 neutral spectrum tones, 4..5 active fundamental ramp.
PALETTE = (None, BG_ALT, UI, UI_ALT, ACCENT_3, ACCENT)


def _eval_phrase(
    t: Field, knots: list[tuple[float, float]], vib_freq: float, *, fade_out: bool = True
) -> tuple[Field, Field, NDArray[np.bool_]]:
    """Return fundamental pitch row, amplitude envelope, and active mask for one phrase."""
    kt, kp = zip(*knots, strict=True)
    on = (t >= kt[0]) & (t <= kt[-1]) if fade_out else (t >= kt[0]) & (t < kt[-1])
    t_clamped = np.clip(t, kt[0], kt[-1])
    f0 = CubicSpline(kt, kp, bc_type="clamped")(t_clamped)
    f0 = f0 + 0.38 * np.sin(t_clamped * vib_freq * 2.0 * np.pi)
    u = np.clip((t - kt[0]) / (kt[-1] - kt[0]), 0.0, 1.0)
    env = np.minimum(1.0, u / 0.09)
    if fade_out:
        env = env * np.minimum(1.0, (1.0 - u) / 0.18) ** 0.75
    return f0, np.where(on, env, 0.0), on


@design(aspects="any")
def draw(s: Canvas) -> None:
    w, h = s.w, s.h
    spec_h = ROWS * CELL

    # Panel geometry adapted cleanly across landscape, ultrawide, and portrait viewports.
    margin_x = max(120, int(w * 0.09)) if s.landscape else 54
    panel_w = w - 2 * margin_x
    cols = panel_w // CELL
    panel_w = cols * CELL
    left = ((w - panel_w) // 2 // CELL) * CELL
    top = (int(h * (0.34 if s.landscape else 0.30)) // CELL) * CELL

    # Map trailing panel edge to T_RIGHT so every aspect frames the highlighted phrase identically.
    col_idx = np.arange(cols, dtype=np.float64)
    t = T_RIGHT - (cols - 1 - col_idx) / BASE_SPAN_COLS
    f = (np.arange(ROWS)[::-1] + 0.5)[:, None]
    f_norm = f / ROWS

    # Smooth 2D drifting floor modulation drawn directly from s.noise.
    noise = s.noise(17)
    row_coords = np.arange(ROWS, dtype=np.float64)
    smooth_n = np.clip(
        0.52 + 0.42 * noise.fbm(t[None, :] * 9.0, row_coords[:, None] / 18.0, 2), 0.0, 1.0
    )

    # Grounded low-frequency broadband floor with gentle upward 1/f taper.
    neutral_energy = 0.18 * np.exp(-f_norm * 4.6) * (0.55 + 0.85 * smooth_n) + 0.04 * smooth_n * (
        1.0 - 0.50 * f_norm
    )

    # Crisp broadband vertical transient bursts between vocal phrases.
    for tt, strength, width, hi_cut in TRANSIENTS:
        if tt < t[0] - 0.05 or tt > t[-1] + 0.05:
            continue
        dt = (t - tt) / width
        burst_t = np.exp(-0.5 * dt * dt)[None, :]
        burst_f = np.exp(-(((f_norm - 0.44) / 0.36) ** 2)) * np.clip(
            1.2 - f_norm / hi_cut, 0.0, 1.0
        )
        neutral_energy += burst_t * burst_f * strength * (0.45 + 0.55 * smooth_n)

    # Three distinct formant resonances modulate harmonic brightness across frequency.
    formant_1 = np.exp(-(((f_norm - 0.22) / 0.11) ** 2))
    formant_2 = np.exp(-(((f_norm - 0.50) / 0.12) ** 2))
    formant_3 = np.exp(-(((f_norm - 0.78) / 0.11) ** 2))
    formant_gain = 0.24 + 0.96 * formant_1 + 0.98 * formant_2 + 0.80 * formant_3

    accent_energy = np.zeros((ROWS, cols), dtype=np.float64)

    for knots, vib_freq, gain, is_event in PHRASES:
        if knots[-1][0] < t[0] or knots[0][0] > t[-1]:
            continue
        f0, env, on = _eval_phrase(t, knots, vib_freq, fade_out=not is_event)
        env2 = env[None, :]
        on2 = on[None, :]

        # Subtle breathy cushion spanning the active phrase band.
        breath_band = np.exp(-(((f - 2.1 * f0[None, :]) / 24.0) ** 2))
        neutral_energy += np.where(on2, breath_band * env2 * 0.18 * smooth_n, 0.0)

        for h_num in range(1, 7):
            center = h_num * f0[None, :]
            sigma = (1.15 if (is_event and h_num == 1) else 1.40) + 0.50 * h_num
            ridge = np.exp(-0.5 * ((f - center) / sigma) ** 2)
            h_amp = (1.0 / (h_num**0.40)) * gain * formant_gain
            contrib = np.where(on2, ridge * env2 * h_amp, 0.0)

            if is_event and h_num == 1:
                accent_energy = np.maximum(accent_energy, contrib * 1.12)
                neutral_energy += contrib * 0.28
            else:
                neutral_energy += contrib * 1.04

    # Tile void-and-cluster threshold mask across the panel interior.
    tile = blue_noise(64, s.np_rng(5))
    thr = np.tile(tile, (ROWS // 64 + 1, cols // 64 + 1))[:ROWS, :cols]

    ne = np.clip(neutral_energy, 0.0, 1.0)
    grid = np.zeros((ROWS, cols), dtype=np.int64)
    grid[thr < ne * 1.02] = 1
    grid[thr < np.clip((ne - 0.19) * 1.60, 0.0, 1.0)] = 2
    grid[thr < np.clip((ne - 0.48) * 2.05, 0.0, 1.0)] = 3

    # Crisp narrow ACCENT crest with a soft dithered ACCENT_3 skirt along the active fundamental.
    ae = np.clip(accent_energy, 0.0, 1.0)
    grid[thr < np.clip((ae - 0.14) * 1.25, 0.0, 1.0)] = 4
    grid[ae > 0.68] = 5
    grid[(ae > 0.42) & (thr < (ae - 0.36) * 2.8)] = 5

    # Solid panel backing, dithered spectrum, and crisp outer frame.
    s.fill(P().rect(left, top, panel_w, spec_h), BG)
    grid_runs(s, grid, list(PALETTE), CELL, (left, top))
    s.stroke(P().rect(left - 0.5, top - 0.5, panel_w + 1.0, spec_h + 1.0), UI, 1.2)

    # Logarithmic-style frequency axis ticks along left edge with minor right-edge notches.
    f_ticks = P()
    f_major = P()
    freq_fracs = (0.08, 0.16, 0.25, 0.35, 0.46, 0.58, 0.71, 0.85)
    for idx, frac in enumerate(freq_fracs):
        ty = top + spec_h * (1.0 - frac)
        is_maj = idx in (1, 3, 5, 7)
        tick_len = 11.0 if is_maj else 6.0
        (f_major if is_maj else f_ticks).M(left - tick_len, ty).H(left - 1.0)
        f_ticks.M(left + panel_w + 1.0, ty).H(left + panel_w + 5.0)
    s.stroke(f_ticks, UI, 1.1)
    s.stroke(f_major, UI_ALT, 1.2)

    # Time axis ticks along bottom edge (every 4th tick longer) and matching top major marks.
    t_minor = P()
    t_major = P()
    step_cols = 22
    for k in range(cols // step_cols + 1):
        tx = left + k * step_cols * CELL
        if tx > left + panel_w - 2:
            break
        if k % 4 == 0:
            t_major.M(tx, top + spec_h + 1.0).V(top + spec_h + 12.0)
            t_minor.M(tx, top - 6.0).V(top - 1.0)
        else:
            t_minor.M(tx, top + spec_h + 1.0).V(top + spec_h + 6.0)
    s.stroke(t_minor, UI, 1.1)
    s.stroke(t_major, UI_ALT, 1.2)

    # Playhead cursor and marker triangle at trailing edge of the active phrase.
    play_col = cols - PLAYHEAD_OFFSET_COLS
    play_x = left + play_col * CELL + 0.5
    s.stroke(P().M(play_x, top + 0.5).V(top + spec_h - 0.5), UI_ALT, 1.1)
    cap = P().poly(
        [(play_x - 6.0, top - 11.0), (play_x + 6.0, top - 11.0), (play_x, top - 2.0)], closed=True
    )
    s.fill(cap, UI_HI)
