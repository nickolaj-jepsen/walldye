"""A layered cumulus and stratus cloudbank in Jarvis error-diffusion dither with one sunlit crest rim."""

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import gaussian_filter, label

from walldye import (
    ACCENT,
    ACCENT_3,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    design,
)
from walldye.pixel import dither, grid_runs

type Field = NDArray[np.float64]

CELL = 4

# Indices 0..3 hold the quiet cloud body tones; 4..5 hold the narrow crest rim catching forward scatter.
PALETTE = (
    None,
    BG_ALT,
    UI,
    UI_ALT,
    ACCENT_3,
    ACCENT,
)

# Relative puff specs: (dx_units, dy_from_base, rx, ry, is_crown) forming flat-based cumulus lobes.
MAIN_PUFFS: tuple[tuple[float, float, float, float, bool], ...] = (
    # Level billowing lower cumulus shoulder lobes along a shared condensation base.
    (-245.0, 48.0, 145.0, 96.0, False),
    (-95.0, 94.0, 172.0, 136.0, False),
    (70.0, 118.0, 188.0, 152.0, False),
    (255.0, 92.0, 172.0, 132.0, False),
    (385.0, 44.0, 135.0, 82.0, False),
    # Two distinct rounded cauliflower upper domes; rightmost dome holds the sunlit crest crown.
    (-35.0, 176.0, 142.0, 128.0, False),
    (138.0, 218.0, 156.0, 148.0, True),
    (290.0, 152.0, 124.0, 108.0, False),
    # Solid lower interior keeps the flat condensation base calm and full.
    (70.0, 56.0, 325.0, 86.0, False),
)

# Smaller secondary cumulus cloud separated cleanly to the left with empty sky between.
SIDE_PUFFS: tuple[tuple[float, float, float, float], ...] = (
    (-765.0, 28.0, 108.0, 54.0),
    (-655.0, 58.0, 122.0, 84.0),
    (-555.0, 28.0, 102.0, 50.0),
)


def _soft_union(a: Field, b: Field, k: float = 0.14) -> Field:
    """Polynomial smooth maximum blending rounded lobes while keeping scalloped cloud edges."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return a * (1.0 - h) + b * h + k * h * (1.0 - h)


def _puff_envelope(
    xs: Field,
    ys: Field,
    cx: float,
    y_base: float,
    puffs: tuple[tuple[float, float, float, float, bool], ...],
    warp_x: Field,
    warp_y: Field,
) -> tuple[Field, Field]:
    """Smooth hemispherical density field of overlapping cumulus domes and its upper crown subset."""
    body = np.zeros_like(xs)
    crown = np.zeros_like(xs)
    for dx, dy, rx, ry, is_crown in puffs:
        px = cx + dx
        py = y_base - dy
        d = np.hypot((xs + warp_x - px) / rx, (ys + warp_y - py) / ry)
        v = np.sqrt(np.clip(1.0 - d * d, 0.0, 1.0))
        body = _soft_union(body, v, k=0.14)
        if is_crown:
            crown = _soft_union(crown, v, k=0.12)
    return body, crown


def _keep_largest(mask: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Return only the single largest 8-connected component so no stray flecks survive."""
    labeled, count = label(mask, structure=np.ones((3, 3), dtype=int))
    if count <= 1:
        return mask
    sizes = np.bincount(labeled.ravel())[1:]
    return labeled == (int(np.argmax(sizes)) + 1)


def _build_clouds(
    xs: Field,
    ys: Field,
    cx: float,
    y_base: float,
    y_horizon: float,
    warp_x: Field,
    warp_y: Field,
    detail: Field,
    micro: Field,
    include_side: bool,
) -> NDArray[np.int64]:
    """Build multi-octave warped cloud density fields and quantize into airy billows plus crest rim."""
    main_body, crown = _puff_envelope(
        xs,
        ys,
        cx,
        y_base,
        MAIN_PUFFS,
        warp_x * 42.0 + micro * 12.0,
        warp_y * 30.0 + micro * 10.0,
    )

    if include_side:
        side_body = np.zeros_like(xs)
        for dx, dy, rx, ry in SIDE_PUFFS:
            d = np.hypot(
                (xs + warp_x * 32.0 - (cx + dx)) / rx,
                (ys + warp_y * 22.0 - (y_base + 18.0 - dy)) / ry,
            )
            v = np.sqrt(np.clip(1.0 - d * d, 0.0, 1.0))
            side_body = _soft_union(side_body, v, k=0.14)
        cumulus = _soft_union(main_body, side_body * 0.92, k=0.12)
    else:
        cumulus = main_body
    # Level condensation base keeps the cumulus clouds floating clearly above the horizon shelf.
    base_cut = np.clip((y_base + 2.0 + warp_y * 8.0 - ys) / 34.0, 0.0, 1.0)
    cumulus = cumulus * (0.20 + 0.80 * base_cut) * np.clip((y_base + 34.0 - ys) / 28.0, 0.0, 1.0)

    # Continuous undulating low horizon stratus deck spanning full screen width at every aspect.
    horizon_wave = warp_y * 18.0 + detail * 10.0
    shelf_top = y_horizon - 8.0 + horizon_wave
    shelf = np.clip((ys - shelf_top) / 48.0, 0.0, 1.0) * 0.56

    raw = np.maximum(cumulus, shelf)
    raw = np.clip(raw + 0.08 * detail * np.clip(raw * 2.5, 0.0, 1.0), 0.0, 1.0)
    field = gaussian_filter(raw, sigma=1.8)
    crown_f = gaussian_filter(crown, sigma=1.5)

    # Keep the upper sky completely empty above the cloud silhouette threshold.
    mask = field > 0.28

    # Surface gradient points into cloud interior; sun sits high just behind the rounded crown.
    gy, gx = np.gradient(field)
    gn = np.hypot(gx, gy) + 1e-6
    nx_s = -gx / gn
    ny_s = -gy / gn
    ndotl = np.clip(nx_s * 0.14 + ny_s * -0.99, 0.0, 1.0)

    # Volumetric airy shading: quiet flat base lifting smoothly into bright billowing upper domes.
    height_rel = np.clip((y_base - ys) / 390.0, 0.0, 1.0)
    dome_lit = np.clip(field * 1.15, 0.0, 1.0)
    horizon_fade = np.clip(1.0 - np.maximum(0.0, ys - (y_horizon + 12.0)) / 120.0, 0.30, 1.0)
    is_horizon = ys > (y_base + 36.0)
    body_tone = np.where(
        is_horizon,
        (0.18 + 0.20 * np.clip(detail + 0.3, 0.0, 1.0)) * horizon_fade,
        0.16 + 0.44 * height_rel + 0.24 * ndotl * dome_lit + 0.10 * np.clip(detail, -0.5, 0.5),
    )
    body_tone = np.clip(body_tone * np.clip((field - 0.22) / 0.14, 0.0, 1.0), 0.0, 0.88)
    body_tone = np.where(mask, body_tone, 0.0)

    # Jarvis error diffusion produces wide, smooth tonal gradients across the billowing cloudbank.
    body_grid = dither(body_tone, 4, method="jarvis", serpentine=True)
    body_grid[~mask] = 0

    # One continuous narrow silver-lining strictly crowning the top of the highest rounded dome.
    crown_edge = np.exp(-(((field - 0.34) / 0.095) ** 2))
    crest_focus = np.exp(-(((xs - (cx + 138.0)) / 115.0) ** 2)) * np.clip(
        (crown_f - 0.16) / 0.20, 0.0, 1.0
    )
    rim_intensity = crown_edge * crest_focus * np.clip((ndotl - 0.68) / 0.30, 0.0, 1.0)
    # Keep rim tightly capped near the upper convex crown so no tail runs down the right shoulder.
    rim_core = mask & (rim_intensity > 0.26) & (ys < y_base - 300.0)
    rim_core = _keep_largest(rim_core)

    glint_norm = np.clip((rim_intensity - 0.42) / 0.44, 0.0, 1.0)
    glint_dither = dither(glint_norm, 2, method="jarvis", serpentine=True)
    glint_mask = _keep_largest(rim_core & (glint_dither == 1))

    out = body_grid.copy()
    out[rim_core] = 4
    out[glint_mask] = 5
    return out


@design(aspects="any")
def draw(s: Canvas) -> None:
    cols = s.w // CELL
    rows = s.h // CELL
    ys_idx, xs_idx = np.mgrid[0:rows, 0:cols]
    xs = (xs_idx + 0.5) * CELL
    ys = (ys_idx + 0.5) * CELL

    n = s.noise(17)
    nx = xs / 235.0
    ny = ys / 205.0
    warp_x = n.fbm(nx, ny, octaves=3)
    warp_y = n.fbm(nx + 4.7, ny + 2.3, octaves=3)
    detail = n.fbm(nx * 2.2 + 9.2, ny * 2.2 + 5.1, octaves=3)
    micro = n.fbm(nx * 4.5 + 1.8, ny * 4.5 + 7.4, octaves=2)

    if s.landscape:
        cx = s.w * 0.58
        y_base = s.h * 0.78
        y_horizon = s.h * 0.91
    else:
        cx = s.w * 0.48
        y_base = s.h * 0.80
        y_horizon = s.h * 0.92

    grid = _build_clouds(
        xs, ys, cx, y_base, y_horizon, warp_x, warp_y, detail, micro, include_side=s.landscape
    )
    grid_runs(s, grid, PALETTE, CELL, (0, 0))
