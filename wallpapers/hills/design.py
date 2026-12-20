"""Layered landscape of six noise-shaped hill ridges, crest contours, mist stipple and a low sun."""

import numpy as np

from walldye import (
    ACCENT,
    BG,
    BG_ALT,
    BG_DEEP,
    BLACK,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    by_regime,
    design,
    mix,
)

# Six evenly spaced depth steps from farthest (0) to nearest (5), inverting between dark and light backgrounds.
RIDGE_FILLS = (
    by_regime(UI_ALT, mix(BG, BG_ALT, 0.52)),
    by_regime(UI, BG_ALT),
    by_regime(BG_ALT, mix(BG_ALT, UI, 0.52)),
    by_regime(mix(BG, BG_ALT, 0.45), UI),
    by_regime(mix(BG_DEEP, BG, 0.55), mix(UI, UI_ALT, 0.52)),
    by_regime(BLACK, UI_ALT),
)

CREST_STROKES = (
    by_regime(mix(UI_ALT, UI_HI, 0.45), BG_ALT),
    by_regime(mix(UI, UI_ALT, 0.5), mix(BG_ALT, UI, 0.7)),
    by_regime(UI, UI),
    by_regime(BG_ALT, mix(UI, UI_ALT, 0.65)),
    by_regime(mix(BG, BG_ALT, 0.35), UI_ALT),
    by_regime(mix(BG, BG_ALT, 0.45), mix(UI_ALT, UI_HI, 0.45)),
)

# Quiet contour echo lines receding down each ridge face.
ECHO_STROKES = (
    by_regime(mix(UI, UI_ALT, 0.55), mix(BG, BG_ALT, 0.8)),
    by_regime(mix(BG_ALT, UI, 0.55), mix(BG_ALT, UI, 0.25)),
    by_regime(mix(BG, BG_ALT, 0.65), mix(BG_ALT, UI, 0.75)),
    by_regime(mix(BG, BG_ALT, 0.15), mix(UI, UI_ALT, 0.25)),
    by_regime(mix(BG, BG_ALT, 0.12), mix(UI, UI_ALT, 0.78)),
    by_regime(mix(BG_DEEP, BG, 0.25), mix(UI, UI_ALT, 0.72)),
)

# Soft valley haze tones one step calmer than each ridge's crest.
MIST_COLORS = (
    by_regime(mix(UI_ALT, UI_HI, 0.25), UI),
    by_regime(UI_ALT, UI),
    by_regime(UI, mix(UI, UI_ALT, 0.45)),
)

SUN_R = 64.0  # full disc is 0.62% of a 1920x1080 canvas; about 0.4% shows above the saddle


@design(aspects="any")
def draw(s: Canvas) -> None:
    sun_x = s.w * (0.65 if s.landscape else 0.58)
    horizon = s.h * (0.47 if s.landscape else 0.57)
    step_y = 78.0 if s.landscape else 122.0
    n_samples = max(240, int(s.w // 6))
    xs = np.linspace(-24.0, s.w + 24.0, n_samples)
    dx = xs - sun_x
    noise = s.noise(17)

    # Layer specs: (vertical offset, amplitude, horizontal scale, z-slice, slope tilt, saddle, crest shift)
    specs = (
        (0.0, 146.0, 620.0, 0.4, 0.14, 1.0, -320.0),
        (step_y * 1.05, 134.0, 520.0, 2.1, -0.10, 0.0, 240.0),
        (step_y * 2.15, 120.0, 460.0, 3.8, 0.08, 0.0, -180.0),
        (step_y * 3.25, 102.0, 410.0, 5.4, -0.07, 0.0, 160.0),
        (step_y * 4.35, 84.0, 370.0, 7.1, 0.06, 0.0, -110.0),
        (step_y * 5.45, 68.0, 340.0, 8.9, -0.04, 0.0, 80.0),
    )

    ys_list = []
    for off, amp, scale, z, tilt, saddle_depth, peak_dx in specs:
        macro = noise.fbm(dx / scale, np.full_like(dx, z), octaves=3)
        micro = noise.fbm(dx / (scale * 0.34), np.full_like(dx, z + 5.0), octaves=2)
        broad = 0.30 * np.exp(-(((dx - peak_dx) / (scale * 1.05)) ** 2))
        shoulder = tilt * np.clip(dx / 920.0, -1.6, 1.6) * 115.0
        # Carve a calm saddle right behind the sun on the farthest ridge.
        carve = saddle_depth * 66.0 * np.exp(-((dx / 230.0) ** 2))
        y = horizon + off + amp * (0.72 * macro + 0.14 * micro - broad) + shoulder + carve
        ys_list.append(y)

    # Position the low sun nestled into the farthest saddle.
    sun_idx = int(np.argmin(np.abs(xs - sun_x)))
    saddle_y = float(ys_list[0][sun_idx])
    sun_cy = saddle_y - SUN_R * 0.28
    s.fill(P().circle((sun_x, sun_cy), SUN_R), ACCENT)

    for i, ys in enumerate(ys_list):
        pts = np.column_stack([xs, ys])
        poly = P().poly(pts).L(s.w + 24.0, s.h + 24.0).L(-24.0, s.h + 24.0).Z()
        s.fill(poly, RIDGE_FILLS[i])

        with s.clip() as ridge_clip:
            ridge_clip.add(poly)
        with s.group(clip_path=ridge_clip.ref):
            # Receding parallel contour echo lines hugging the upper slope below each crest.
            echo = P()
            for dy_base, phase in ((20.0, 0.0), (44.0, 1.4), (72.0, 2.7)):
                drift = 4.5 * np.sin(dx / 250.0 + i * 1.3 + phase)
                echo.poly(np.column_stack([xs, ys + dy_base + drift]))
            s.stroke(echo, ECHO_STROKES[i], 1.0, cap="round")

            # Staggered valley-mist dot rows drifting softly above the next ridge in front.
            if i in (0, 1, 2):
                mist_pts: list[tuple[float, float]] = []
                next_ys = ys_list[i + 1]
                col_step = 18.0 + i * 2.0
                for row in range(4):
                    offset_y = 8.0 + row * 12.0
                    stagger = 0.5 * col_step if row % 2 else 0.0
                    x_pos = -col_step + stagger
                    while x_pos < s.w + col_step:
                        idx = int(np.clip(np.searchsorted(xs, x_pos), 0, len(xs) - 1))
                        y_top = float(ys[idx])
                        y_bot = float(next_ys[idx])
                        my = y_bot - offset_y
                        if my > y_top + 10.0:
                            # Smooth noise drift breaks horizontal bands without random speckling.
                            density = float(
                                noise.fbm(x_pos / 380.0, row * 0.4 + i * 2.1, octaves=2)
                            )
                            if density > -0.18 + row * 0.12:
                                mist_pts.append((x_pos, my))
                        x_pos += col_step
                if mist_pts:
                    s.fill(P().dots(mist_pts, 1.2), MIST_COLORS[i])

        # Crisp hairline crest contour separating each ridge silhouette cleanly.
        s.stroke(P().poly(pts), CREST_STROKES[i], 1.2, cap="round")
