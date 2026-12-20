"""Perspective ground grid, wireframe terrain ridges, and a sliced sun."""

import math

import numpy as np
from numpy.typing import NDArray

from walldye import (
    ACCENT,
    ACCENT_1,
    ACCENT_3,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    Color,
    P,
    Path,
    design,
)

# One-point perspective camera parameters (canvas short side = 1080).
FOCAL = 760.0
CAM_H = 195.0
Z_NEAR = 210.0
Z_HORIZON_CLIP = 50000.0
Z_GRID_ROW_END = 14000.0
GRID_SPACING_X = 115.0
GRID_SPACING_Z = 165.0
GRID_HALF_COLS = 56

SUN_R = 152.0
SUN_LIFT = 22.0  # disc center offset above horizon line

TERRAIN_HALF_COLS = 37  # odd so ridge ribs hit both endpoints symmetrically
TERRAIN_ROWS = 6
VALLEY_HALF_W = 460.0  # clear central corridor matching the grid beneath the sun


def _ridge_elevation(xw: np.ndarray, zw: float) -> np.ndarray:
    """Return world-space terrain elevation on the outer flanks (0 inside the valley)."""
    ax = np.abs(xw)
    corridor = np.clip((ax - VALLEY_HALF_W) / 620.0, 0.0, 1.0)
    corridor = corridor * corridor * (3.0 - 2.0 * corridor)

    depth_fade = math.sin(max(0.0, min(1.0, (zw - 1500.0) / 3600.0)) * math.pi)
    asym = np.where(xw < 0, 1.15, 0.90)

    waves = (
        0.54
        + 0.28 * np.sin(xw * 0.0023 + zw * 0.0011 + 0.5)
        + 0.16 * np.sin(xw * 0.0054 - zw * 0.0019 + 1.8)
        + 0.08 * np.cos(xw * 0.0110 + zw * 0.0031)
    )
    return corridor * (0.30 + 0.70 * depth_fade) * asym * np.clip(waves, 0.08, None) * 310.0


def _project(
    xw: NDArray[np.float64], yw: NDArray[np.float64], zw: float, vp_x: float, hy: float
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Project world coordinates (x right, y up, z into screen) onto canvas coordinates."""
    return vp_x + (xw * FOCAL) / zw, hy + ((CAM_H - yw) * FOCAL) / zw


def _draw_sun(s: Canvas, vp_x: float, hy: float) -> None:
    """Draw a horizontally sliced sun with restrained accent tones on the upper slices."""
    cy = hy - SUN_LIFT

    # Thin upper bands carry the accent ramp; gaps widen strictly from top to bottom.
    bands: list[tuple[float, float, Color]] = [
        (-152.0, -138.0, ACCENT),
        (-134.0, -112.0, ACCENT),
        (-106.0, -84.0, ACCENT_1),
        (-76.0, -56.0, ACCENT_3),
        (-46.0, -28.0, UI_ALT),
        (-16.0, -1.0, UI),
        (13.0, 22.0, BG_ALT),
    ]

    by_tone: dict[Color, Path] = {}
    for y0_rel, y1_rel, tone in bands:
        y0 = max(cy + y0_rel, cy - SUN_R)
        y1 = min(cy + y1_rel, hy - 1.0)
        if y1 <= y0:
            continue
        steps = 20
        left_pts: list[tuple[float, float]] = []
        right_pts: list[tuple[float, float]] = []
        for i in range(steps + 1):
            yy = y0 + (y1 - y0) * (i / steps)
            dy = yy - cy
            if abs(dy) > SUN_R:
                continue
            dx = math.sqrt(max(SUN_R * SUN_R - dy * dy, 0.0))
            left_pts.append((vp_x - dx, yy))
            right_pts.append((vp_x + dx, yy))
        if len(left_pts) < 2:
            continue
        by_tone.setdefault(tone, P()).poly([*left_pts, *right_pts[::-1]], closed=True)

    for tone in (BG_ALT, UI, UI_ALT, ACCENT_3, ACCENT_1, ACCENT):
        path = by_tone.get(tone)
        if path:
            s.fill(path, tone)


def _draw_ridges(s: Canvas, vp_x: float, hy: float) -> None:
    """Draw low hidden-line 3D wireframe flanks leaving the central valley corridor open."""
    w = s.w
    half_span_w = max(w * 2.4, 4600.0)
    # Snap front row onto a ground-grid row (Z_NEAR + 9 * GRID_SPACING_Z = 1695) so occlusion aligns.
    z_vals = np.linspace(Z_NEAR + 9 * GRID_SPACING_Z, 4800.0, TERRAIN_ROWS)

    for side in (-1.0, 1.0):
        # Strictly outside the central valley so no mask touches the sun or center grid.
        if side < 0:
            x_vals = np.linspace(-half_span_w, -VALLEY_HALF_W, TERRAIN_HALF_COLS)
        else:
            x_vals = np.linspace(VALLEY_HALF_W, half_span_w, TERRAIN_HALF_COLS)

        prev_sx: np.ndarray | None = None
        prev_sy: np.ndarray | None = None
        prev_elev: np.ndarray | None = None
        for row_idx in range(TERRAIN_ROWS - 1, -1, -1):
            zw = float(z_vals[row_idx])
            elev = _ridge_elevation(x_vals, zw)
            sx, sy = _project(x_vals, elev, zw, vp_x, hy)
            base_y = hy + (CAM_H * FOCAL) / zw

            # Fill occlusion skirt only beneath elevated flank terrain.
            mask_pts = [(float(px), float(py)) for px, py in zip(sx, sy, strict=True)]
            mask_pts.extend([(float(sx[-1]), base_y), (float(sx[0]), base_y)])
            s.fill(P().poly(mask_pts, closed=True), BG)

            if prev_sx is not None and prev_sy is not None and prev_elev is not None:
                ribs = P()
                for col in range(0, TERRAIN_HALF_COLS, 2):
                    if elev[col] < 0.5 and prev_elev[col] < 0.5:
                        continue
                    x0, y0 = float(prev_sx[col]), float(prev_sy[col])
                    x1, y1 = float(sx[col]), float(sy[col])
                    if max(x0, x1) < -24 or min(x0, x1) > w + 24:
                        continue
                    ribs.M(x0, y0).L(x1, y1)
                if ribs:
                    s.stroke(ribs, BG_ALT if row_idx > 2 else UI, 1.0)

            crest_pts = [(float(px), float(py)) for px, py in zip(sx, sy, strict=True)]
            crest_tone = BG_ALT if row_idx >= 4 else (UI if row_idx >= 1 else UI_ALT)
            crest_w = 1.0 if row_idx >= 2 else 1.15
            s.stroke(P().poly(crest_pts), crest_tone, crest_w)

            prev_sx, prev_sy, prev_elev = sx, sy, elev


def _draw_ground_grid(s: Canvas, vp_x: float, hy: float) -> list[float]:
    """Draw a one-point perspective ground plane from Z_HORIZON_CLIP down past the bottom edge."""
    w, h = s.w, s.h
    y_far = hy + (CAM_H * FOCAL) / Z_HORIZON_CLIP
    y_near = h + 6.0
    z_bot = (CAM_H * FOCAL) / max(y_near - hy, 1.0)
    z_near_end = max(z_bot, 40.0)
    # Place the row-tone shift deep near the horizon where rows compress closely together.
    z_row_fade = 2800.0

    # Full-width horizon baseline anchors sky and ground cleanly.
    s.stroke(P().M(-2, hy).H(w + 2), UI, 1.15)

    h_far = P()
    h_near = P()
    refl_ys: list[float] = []
    # Pick horizontal grid rows where odd and half meridians terminate to avoid horizon crowding.
    y_stop_odd = hy
    y_stop_half = hy
    last_y = hy
    k_max = int((Z_HORIZON_CLIP - Z_NEAR) / GRID_SPACING_Z)
    for k in range(k_max, -1, -1):
        zk = Z_NEAR + k * GRID_SPACING_Z
        yk = hy + (CAM_H * FOCAL) / zk
        if yk > h + 4:
            continue
        min_gap = 4.8 if zk > z_row_fade else 6.5
        if yk - last_y < min_gap:
            continue
        last_y = yk
        (h_far if zk > z_row_fade else h_near).M(-2, yk).H(w + 2)
        if y_stop_half == hy and yk >= hy + 8.0:
            y_stop_half = yk
        if y_stop_odd == hy and yk >= hy + 16.0:
            y_stop_odd = yk
        if zk >= 800.0 and zk <= Z_GRID_ROW_END:
            refl_ys.append(yk)

    if y_stop_half == hy:
        y_stop_half = y_far
    if y_stop_odd == hy:
        y_stop_odd = y_far

    # Single-tone meridians taper by subdivision at far horizontal rows with no mid seam or crowding.
    meridians = P()
    for i in range(-GRID_HALF_COLS, GRID_HALF_COLS + 1):
        xw = i * GRID_SPACING_X
        if i % 4 == 0:
            y_top = y_far
        elif i % 2 == 0:
            y_top = y_stop_half
        else:
            y_top = y_stop_odd
        z_top = (CAM_H * FOCAL) / max(y_top - hy, 1.0)
        x_top = vp_x + (xw * FOCAL) / z_top
        x_near = vp_x + (xw * FOCAL) / z_near_end
        if min(x_top, x_near) > w + 24 or max(x_top, x_near) < -24:
            continue
        meridians.M(x_top, y_top).L(x_near, hy + (CAM_H * FOCAL) / z_near_end)

    s.stroke(h_far, BG_ALT, 1.0)
    s.stroke(meridians, UI, 1.0)
    s.stroke(h_near, UI, 1.1)
    return refl_ys


def _draw_reflection(s: Canvas, vp_x: float, refl_ys: list[float]) -> None:
    """Draw a tapering specular reflection strip aligned strictly to perspective grid rows."""
    if not refl_ys:
        return
    selected = refl_ys[:11]
    accent_seg = P()
    dim_seg = P()
    n = max(len(selected) - 1, 1)
    for idx, ry in enumerate(selected):
        t = idx / n
        half_w = (SUN_R * 0.62) * (1.0 - 0.80 * t)
        if idx < 4:
            accent_seg.M(vp_x - half_w, ry).H(vp_x + half_w)
        else:
            dim_seg.M(vp_x - half_w, ry).H(vp_x + half_w)
    if accent_seg:
        s.stroke(accent_seg, ACCENT_3, 1.85, cap="butt")
    if dim_seg:
        s.stroke(dim_seg, UI_ALT, 1.5, cap="butt")


@design(aspects="any")
def draw(s: Canvas) -> None:
    vp = s.pick(landscape=(0.64, 0.58), portrait=(0.56, 0.50))
    vp_x, hy = vp.x, vp.y

    _draw_sun(s, vp_x, hy)
    refl_ys = _draw_ground_grid(s, vp_x, hy)
    _draw_ridges(s, vp_x, hy)
    _draw_reflection(s, vp_x, refl_ys)
    # Keep the center axis meridian subtly emphasized below the reflection strip.
    if refl_ys:
        last_refl_y = refl_ys[:11][-1]
        s.stroke(P().M(vp_x, last_refl_y).L(vp_x, s.h + 2), UI_ALT, 1.1)
