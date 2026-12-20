"""A compact solar disc with a corona, 22-degree halo ring, and sun pillar in ordered Bayer dither."""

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
    Rect,
    cached,
    design,
)
from walldye.field import cells, falloff
from walldye.pixel import dither, grid_runs

CELL = 4
R_SUN = 62
R_CORONA = 132
R_RING = 272  # 22-degree ice-crystal halo ring radius
R_HALO = 456  # multiple of CELL; clears top and bottom dock margins at 16:9

# Paint layers ordered outside-in: neutral surface tones for scattering, accent ramp for core/corona.
HAZE_LAYERS = (BG_ALT, UI, UI_ALT)
ACCENT_LAYERS = (ACCENT_3, ACCENT_1, ACCENT)


@cached
def _compute_grids() -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """Compute ordered Bayer dither index maps for the scattering field and solar core."""
    box = Rect(-R_HALO, -R_HALO, 2 * R_HALO, 2 * R_HALO)
    xs, ys = cells(box, CELL)
    r = np.hypot(xs, ys)

    # Wide forward-scattering haze, quieter near the halo ring so the Bayer grain stays lively.
    sky_haze = falloff(r - R_SUN, R_HALO - R_SUN, power=2.8) * 0.48

    # Asymmetric ice-crystal halo: brisk inner rise past 1/3 into crisp UI Bayer grain, soft outer fade.
    dr = r - R_RING
    inner_u = np.clip((dr + 10.0) / 10.0, 0.0, 1.0)
    inner_ramp = inner_u * inner_u * (3.0 - 2.0 * inner_u)
    halo_ring = np.where(dr >= -10.0, np.exp(-((dr / 21.0) ** 2)) * 0.56 * inner_ramp, 0.0)

    # Pair of parhelia (bright nodes where the horizontal plane meets the halo ring).
    parhelia = np.exp(-(((np.abs(xs) - R_RING) / 20.0) ** 2) - ((ys / 24.0) ** 2)) * 0.44

    # Slender vertical sun pillar rising through the disc and fading inside R_HALO.
    pillar_w = 16.0 + 0.04 * np.abs(ys)
    pillar = np.exp(-((xs / pillar_w) ** 2)) * falloff(np.abs(ys), R_HALO * 0.94, power=1.8) * 0.64

    haze_tone = np.clip(sky_haze + halo_ring + parhelia + pillar, 0.0, 0.80)
    haze_tone = np.where(
        r > R_HALO - 16.0, haze_tone * falloff(r - (R_HALO - 16.0), 16.0), haze_tone
    )
    haze_level = dither(haze_tone, len(HAZE_LAYERS), method="bayer", matrix=8)

    # Smooth radial inner corona matched to the solar limb value so r = R_SUN has no jump.
    corona_tone = falloff(r - R_SUN, R_CORONA - R_SUN, power=2.8) * 0.82
    corona_tone = np.where(r <= R_CORONA, corona_tone, 0.0)

    # Crisp solar disc with limb darkening tapering cleanly into corona_tone at R_SUN.
    core_tone = np.clip(1.02 - 0.20 * (np.clip(r / R_SUN, 0.0, 1.0) ** 3.6), 0.0, 1.0)
    accent_tone = np.where(r <= R_SUN, core_tone, corona_tone)
    accent_level = dither(accent_tone, len(ACCENT_LAYERS), method="bayer", matrix=8)
    accent_level[r > R_CORONA] = 0

    return haze_level.astype(np.int64), accent_level.astype(np.int64)


@design(aspects="any")
def draw(s: Canvas) -> None:
    c = s.pick(landscape=(0.68, 0.50), portrait=(0.56, 0.36), snap=CELL)
    haze_level, accent_level = _compute_grids()
    origin = (-R_HALO, -R_HALO)

    with s.motif(c, R_HALO, handle=R_CORONA, cell=CELL):
        for k, paint in enumerate(HAZE_LAYERS, start=1):
            grid_runs(s, (haze_level >= k).astype(np.int64), [None, paint], CELL, origin)
        for k, paint in enumerate(ACCENT_LAYERS, start=1):
            grid_runs(s, (accent_level >= k).astype(np.int64), [None, paint], CELL, origin)
