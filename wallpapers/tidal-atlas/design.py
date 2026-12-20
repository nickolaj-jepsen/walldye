"""Tidal stream arrows in a constricted strait, from a Laplace potential-flow solve."""

import math
from collections import deque
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage, sparse
from scipy.sparse import linalg as spla

from walldye import (
    ACCENT,
    ACCENT_3,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    NpRng,
    P,
    Path,
    Vec,
    by_regime,
    cached,
    clamp,
    design,
    lerp,
    mix,
    smoothstep,
)
from walldye.field import gauss, iso_lines, noise_grid
from walldye.geom import Affine

type Field = NDArray[np.float64]

# Canonical strait sheet coordinates centered on the narrows.
SHEET_W = 4800
SHEET_H = 2800
SOLVE_STEP = 16
COLS = SHEET_W // SOLVE_STEP + 1
ROWS = SHEET_H // SOLVE_STEP + 1
X0 = -SHEET_W / 2
Y0 = -SHEET_H / 2

# Arrow lattice, shoreline clearance, and coastal engraving constants.
GRID_PITCH = 84
SHORE_CLEARANCE = 40.0
MIN_DRAWN_KNOTS = 0.48
HATCH_PITCH = 12.0
HATCH_DEG = -42.0
PEAK_KNOTS = 4.6

SHALLOW_WASH = by_regime(mix(BG, BG_ALT, 0.45), mix(BG, BG_ALT, 0.35))
LAND_FILL = BG_ALT
LAND_HATCH = by_regime(mix(BG_ALT, UI, 0.46), mix(BG_ALT, UI, 0.52))
UPLAND_LINE = UI
SHORE_LINE = UI_ALT
DEPTH_LINE = by_regime(mix(UI, UI_ALT, 0.18), UI)
DEPTH_DEEP = by_regime(mix(BG_ALT, UI, 0.86), mix(BG_ALT, UI, 0.90))

ARROW_QUIET = by_regime(mix(UI, UI_ALT, 0.22), mix(UI, UI_ALT, 0.45))
ARROW_MID = by_regime(UI_ALT, mix(UI, UI_ALT, 0.85))
ARROW_SHOULDER = ACCENT_3
ARROW_CORE = ACCENT

# Bathymetric contour depths (sheet units), dash patterns, and stroke widths.
DEPTH_LEVELS: tuple[tuple[float, tuple[float, ...] | None, float], ...] = (
    (46.0, None, 1.15),
    (118.0, (12.0, 7.0), 1.25),
    (225.0, (18.0, 8.0, 3.0, 8.0), 1.15),
)


@dataclass(frozen=True)
class StraitModel:
    land: Field
    depth: Field
    land_dist: Field
    ux: Field
    uy: Field
    knots: Field


@cached
def solve_strait(rng: NpRng) -> tuple[Field, Field, Field, Field, Field, Field]:
    """Build headland terrain, bathymetry, and Laplace flow fields for the canonical strait.

    Args:
        rng: NumPy random generator for deterministic coastal relief noise.
    Returns:
        Tuple of (land, depth, land_dist, dir_x, dir_y, knots) arrays over the canonical sheet.
    """
    xs = np.linspace(X0, X0 + SHEET_W, COLS)
    ys = np.linspace(Y0, Y0 + SHEET_H, ROWS)
    x, y = np.meshgrid(xs, ys)

    big_noise = noise_grid(COLS, ROWS, 45.0, rng, octaves=3, gain=0.52)
    med_noise = noise_grid(COLS, ROWS, 16.0, rng, octaves=3, gain=0.54)
    fine_noise = noise_grid(COLS, ROWS, 7.5, rng, octaves=2, gain=0.44)
    relief = 1.0 * big_noise + 0.62 * med_noise + 0.22 * fine_noise

    # North headland: rocky asymmetric promontory with a steeper western shoulder,
    # a deeper flanking western bay, and a projecting eastern bluff.
    north_edge = (
        -690.0
        + 480.0 * gauss(x + 110.0, 290.0)
        + 115.0 * gauss(x + 310.0, 145.0)
        + 215.0 * gauss(x - 620.0, 260.0)
        - 240.0 * gauss(x + 780.0, 340.0)
        + 295.0 * gauss(x + 2180.0, 410.0)
        + 265.0 * gauss(x - 2180.0, 460.0)
        + 112.0 * relief
    )

    # South headland: opposing asymmetric promontory shifted east of the north cape
    # with a sharper tip and a deeper eastern cove so the channel curves naturally.
    south_edge = (
        700.0
        - 490.0 * gauss(x - 140.0, 305.0)
        - 105.0 * gauss(x - 335.0, 150.0)
        - 195.0 * gauss(x + 710.0, 300.0)
        + 240.0 * gauss(x - 860.0, 330.0)
        - 295.0 * gauss(x - 2200.0, 450.0)
        - 265.0 * gauss(x + 2180.0, 430.0)
        + 112.0 * (0.78 * relief + 0.44 * noise_grid(COLS, ROWS, 20.0, rng, octaves=2))
    )

    north_edge = np.minimum(north_edge, -125.0)
    south_edge = np.maximum(south_edge, 125.0)

    # Signed elevation: positive on land, negative in water.
    land_north = (north_edge - y) / 100.0
    land_south = (y - south_edge) / 100.0
    land = np.maximum(land_north, land_south)

    # Guarantee solid land along top and bottom boundaries for a clean flow channel.
    edge_guard = np.maximum((-1120.0 - y) / 80.0, (y - 1120.0) / 80.0)
    land = ndimage.gaussian_filter(np.maximum(land, edge_guard), sigma=0.9)

    wet = land <= 0.0
    shore_dist = ndimage.distance_transform_edt(wet) * SOLVE_STEP
    land_dist_raw = ndimage.distance_transform_edt(~wet) * SOLVE_STEP
    # Smooth inland distance to eliminate medial-axis corners on upland contours.
    land_dist = ndimage.gaussian_filter(np.where(~wet, land_dist_raw, 0.0), sigma=5.0)

    # Dirichlet boundaries on the stream function: psi = 0 north, psi = 1 south.
    north_mask = (~wet) & (land_north >= land_south)
    south_mask = (~wet) & (land_south > land_north)

    n = ROWS * COLS
    idx = np.arange(n, dtype=np.int32).reshape(ROWS, COLS)

    row_list: list[NDArray[np.int32]] = []
    col_list: list[NDArray[np.int32]] = []
    val_list: list[Field] = []
    rhs = np.zeros(n, dtype=np.float64)

    fixed_idx = idx[~wet]
    row_list.append(fixed_idx)
    col_list.append(fixed_idx)
    val_list.append(np.ones(fixed_idx.size, dtype=np.float64))
    rhs[idx[north_mask]] = 0.0
    rhs[idx[south_mask]] = 1.0

    # Interior wet cells: 5-point Laplace stencil with zero-flux Neumann west/east walls.
    ii, jj = np.where(wet)
    center = idx[ii, jj]
    j_left = np.where(jj > 0, jj - 1, 1)
    j_right = np.where(jj < COLS - 1, jj + 1, COLS - 2)
    i_up = np.maximum(ii - 1, 0)
    i_dn = np.minimum(ii + 1, ROWS - 1)

    row_list.append(center)
    col_list.append(center)
    val_list.append(np.full(center.size, -4.0, dtype=np.float64))

    for ni, nj in ((i_up, jj), (i_dn, jj), (ii, j_left), (ii, j_right)):
        row_list.append(center)
        col_list.append(idx[ni, nj])
        val_list.append(np.ones(center.size, dtype=np.float64))

    mat = sparse.csr_matrix(
        (np.concatenate(val_list), (np.concatenate(row_list), np.concatenate(col_list))),
        shape=(n, n),
    )
    psi = spla.spsolve(mat, rhs).reshape(ROWS, COLS)

    # Potential velocity: u = dpsi/dy, v = -dpsi/dx (tangent to coast, eastbound positive).
    dpsi_dy, dpsi_dx = np.gradient(psi, SOLVE_STEP)
    ux = ndimage.gaussian_filter(dpsi_dy, sigma=1.6)
    uy = ndimage.gaussian_filter(-dpsi_dx, sigma=1.6)
    speed_pot = np.hypot(ux, uy)

    # Seabed depth: distance from shore + gentle shoal relief + scoured central trough.
    shoal = noise_grid(COLS, ROWS, 28.0, rng, octaves=2, gain=0.5)
    scour = 145.0 * np.exp(-((x / 430.0) ** 2 + (y / 215.0) ** 2))
    depth = ndimage.gaussian_filter(
        shore_dist * (1.0 + 0.18 * shoal) + scour * smoothstep(42.0, 175.0, shore_dist),
        sigma=1.8,
    )
    depth = np.where(wet, depth, 0.0)

    # Shallow-water and coastal boundary-layer friction slows inshore water and keeps
    # peak stream velocity centered as one continuous jet through the deep narrows.
    bl_factor = 0.22 + 0.78 * smoothstep(16.0, 215.0, shore_dist)
    depth_factor = 0.68 + 0.32 * smoothstep(28.0, 225.0, depth)
    speed_eff = np.where(wet, speed_pot * bl_factor * depth_factor, 0.0)
    speed_eff = ndimage.gaussian_filter(speed_eff, sigma=1.5)

    safe_pot = np.maximum(speed_pot, 1e-9)
    dir_x = np.where(wet, ux / safe_pot, 0.0)
    dir_y = np.where(wet, uy / safe_pot, 0.0)

    wet_speeds = speed_eff[wet]
    ref = float(np.percentile(wet_speeds, 99.7)) if wet_speeds.size else 1.0
    knots = np.clip((speed_eff / max(ref, 1e-9)) * PEAK_KNOTS, 0.0, PEAK_KNOTS * 1.03)

    return land, depth, land_dist, dir_x, dir_y, knots


def sample_sheet(field: Field, sx: Field, sy: Field) -> Field:
    """Bilinearly sample a canonical strait field at sheet coordinates (sx, sy)."""
    gx = (sx - X0) / SOLVE_STEP
    gy = (sy - Y0) / SOLVE_STEP
    return ndimage.map_coordinates(field, [gy, gx], order=1, mode="nearest")


def sample_scalar(field: Field, sx: float, sy: float) -> float:
    """Bilinearly sample a single value from a canonical strait field."""
    gx = clamp((sx - X0) / SOLVE_STEP, 0.0, COLS - 1.001)
    gy = clamp((sy - Y0) / SOLVE_STEP, 0.0, ROWS - 1.001)
    ix = int(gx)
    iy = int(gy)
    fx = gx - ix
    fy = gy - iy
    v00 = float(field[iy, ix])
    v10 = float(field[iy, ix + 1])
    v01 = float(field[iy + 1, ix])
    v11 = float(field[iy + 1, ix + 1])
    return lerp(lerp(v00, v10, fx), lerp(v01, v11, fx), fy)


def trace_arrow_curve(
    model: StraitModel,
    frame: Affine,
    sx0: float,
    sy0: float,
    length: float,
) -> tuple[list[Vec], bool]:
    """Trace a curved arrow shaft in canvas space centered on sheet point (sx0, sy0).

    Uses RK2 stepping along the unit potential flow direction; returns canvas points and
    whether the entire curve stays safely clear of land.
    """
    half = length / 2.0
    n_half = 5
    step = half / n_half

    def vel(sx: float, sy: float) -> tuple[float, float]:
        vx = sample_scalar(model.ux, sx, sy)
        vy = sample_scalar(model.uy, sx, sy)
        mag = math.hypot(vx, vy)
        if mag < 1e-6:
            return 1.0, 0.0
        return vx / mag, vy / mag

    def walk(sign: float) -> tuple[list[tuple[float, float]], bool]:
        pts: list[tuple[float, float]] = []
        cx, cy = sx0, sy0
        for _ in range(n_half):
            vx1, vy1 = vel(cx, cy)
            mx = cx + sign * 0.5 * step * vx1
            my = cy + sign * 0.5 * step * vy1
            vx2, vy2 = vel(mx, my)
            nx = cx + sign * step * vx2
            ny = cy + sign * step * vy2
            if sample_scalar(model.land, nx, ny) > -SHORE_CLEARANCE / 110.0:
                return pts, False
            pts.append((nx, ny))
            cx, cy = nx, ny
        return pts, True

    back, ok_b = walk(-1.0)
    fwd, ok_f = walk(1.0)
    if not (ok_b and ok_f):
        return [], False

    sheet_pts = list(reversed(back)) + [(sx0, sy0)] + fwd
    canvas_pts = [frame(Vec(px, py)) for px, py in sheet_pts]
    return canvas_pts, True


def largest_component(mask: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Return a boolean mask holding only the largest 4-connected component."""
    rows, cols = mask.shape
    seen = np.zeros_like(mask)
    best: list[tuple[int, int]] = []
    for r in range(rows):
        for c in range(cols):
            if not mask[r, c] or seen[r, c]:
                continue
            comp: list[tuple[int, int]] = []
            q: deque[tuple[int, int]] = deque([(r, c)])
            seen[r, c] = True
            while q:
                cr, cc = q.popleft()
                comp.append((cr, cc))
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = cr + dr, cc + dc
                    if 0 <= nr < rows and 0 <= nc < cols and mask[nr, nc] and not seen[nr, nc]:
                        seen[nr, nc] = True
                        q.append((nr, nc))
            if len(comp) > len(best):
                best = comp
    out = np.zeros_like(mask)
    for r, c in best:
        out[r, c] = True
    return out


def prune_spurs(mask: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Remove single-node degree-1 spurs from a 4-connected mask, preserving the largest blob."""
    cur = largest_component(mask)
    rows, cols = cur.shape
    deg = np.zeros((rows, cols), dtype=np.int32)
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        src_r = slice(max(0, -dr), min(rows, rows - dr))
        src_c = slice(max(0, -dc), min(cols, cols - dc))
        dst_r = slice(max(0, dr), min(rows, rows + dr))
        dst_c = slice(max(0, dc), min(cols, cols + dc))
        deg[dst_r, dst_c] += cur[src_r, src_c].astype(np.int32)
    # Keep only nodes with at least 2 neighbors, falling back to largest component if tiny.
    pruned = largest_component(cur & (deg >= 2))
    return pruned if int(pruned.sum()) >= 10 else cur


def add_feathered_arrow(
    shaft_path: Path,
    barb_path: Path,
    head_path: Path,
    pts: list[Vec],
    knots: float,
    tier: int,
) -> None:
    """Append a curved feathered tidal-stream arrow (shaft, barbs, and head) to paths."""
    shaft_path.spline(pts)

    tip = pts[-1]
    t_head = (pts[-1] - pts[-2]).unit()
    n_head = t_head.perp()
    head_len = lerp(7.8, 12.6, clamp((knots - 0.5) / 4.0, 0.0, 1.0))
    head_w = head_len * 0.42

    if tier >= 3:
        back_center = tip - t_head * (head_len * 0.74)
        head_path.M(tip).L(tip - t_head * head_len + n_head * head_w).L(back_center).L(
            tip - t_head * head_len - n_head * head_w
        ).Z()
    else:
        barb_path.M(tip - t_head * head_len + n_head * head_w).L(tip).L(
            tip - t_head * head_len - n_head * head_w
        )

    # Tail feather count encodes discrete speed tier in knots.
    n_barbs = (
        0
        if knots < 0.85
        else 1
        if knots < 1.65
        else 2
        if knots < 2.55
        else 3
        if knots < 3.45
        else 4
    )
    if n_barbs == 0:
        return

    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + abs(pts[i] - pts[i - 1]))
    total = cum[-1]

    barb_spacing = 6.6
    barb_base = lerp(7.0, 9.6, clamp(tier / 4.0, 0.0, 1.0))
    sweep_cos = math.cos(math.radians(144.0))
    sweep_sin = math.sin(math.radians(144.0))

    def at_arc(d: float) -> tuple[Vec, Vec]:
        d = clamp(d, 0.0, total)
        for i in range(len(cum) - 1):
            if cum[i + 1] >= d:
                span = max(cum[i + 1] - cum[i], 1e-6)
                u = (d - cum[i]) / span
                p = pts[i] + (pts[i + 1] - pts[i]) * u
                t = (pts[i + 1] - pts[i]).unit()
                return p, t
        return pts[-1], (pts[-1] - pts[-2]).unit()

    for k in range(n_barbs):
        d = 4.0 + k * barb_spacing
        if d > total - head_len - 4.5:
            break
        p, t = at_arc(d)
        n = t.perp()
        # Gently taper feather wings inward toward the shaft tip.
        wing_len = barb_base * (1.0 - 0.06 * k)
        wing_a = (t * sweep_cos + n * sweep_sin) * wing_len
        wing_b = (t * sweep_cos - n * sweep_sin) * wing_len
        barb_path.M(p + wing_a).L(p).L(p + wing_b)


def closed_iso_path(field: Field, level: float, cell: int, origin: tuple[int, int]) -> Path:
    """Build closed smooth contour outlines for `field > level`, closing off-canvas cleanly."""
    padded = np.pad(field, 1, constant_values=level - 10.0)
    pad_origin = (origin[0] - cell, origin[1] - cell)
    path = P()
    for ring in iso_lines(padded, level, cell=cell, origin=pad_origin, simplify=0.45):
        if len(ring) >= 4:
            path.spline(ring[:-1], closed=True)
    return path


@design(aspects="any")
def draw(s: Canvas) -> None:
    model = StraitModel(*solve_strait(s.np_rng("strait")))

    # Map canonical sheet into canvas coordinates.
    # Landscape sweeps diagonally WSW -> ENE with the narrows off-center at x = 0.57.
    # Portrait rotates the sheet so headlands crop along the left and right edges.
    if s.landscape:
        frame = Affine.translate(s.w * 0.57, s.h * 0.51) @ Affine.rotate(deg=-19.0)
    else:
        frame = Affine.translate(s.w * 0.50, s.h * 0.52) @ Affine.rotate(deg=82.0)

    inv = frame.inverse()

    # Canvas-aligned contour sampling grid padded well beyond the frame edges.
    c_step = 6
    pad = 6
    cols_c = s.w // c_step + 1 + 2 * pad
    rows_c = s.h // c_step + 1 + 2 * pad
    origin_c = (-pad * c_step, -pad * c_step)
    gx = (np.arange(cols_c) - pad) * c_step
    gy = (np.arange(rows_c) - pad) * c_step
    px, py = np.meshgrid(gx, gy)
    uv = inv.apply(np.stack([px.ravel(), py.ravel()], axis=1))
    sx = uv[:, 0].reshape(px.shape)
    sy = uv[:, 1].reshape(py.shape)

    land_c = sample_sheet(model.land, sx, sy)
    depth_c = sample_sheet(model.depth, sx, sy)
    land_dist_c = sample_sheet(model.land_dist, sx, sy)

    # 1. Inshore shallows tint up to the first bathymetric contour.
    shallow_field = np.where(land_c <= 0.0, DEPTH_LEVELS[0][0] - depth_c, 1.0)
    shallow_path = closed_iso_path(shallow_field, 0.0, c_step, origin_c)
    s.fill(shallow_path, SHALLOW_WASH, rule="evenodd")

    # 2. Bathymetric depth contours (shallow shelf solid, deeper troughs dashed).
    for idx_d, (level, dash, width) in enumerate(DEPTH_LEVELS):
        dpath = P()
        for line in iso_lines(depth_c, level, cell=c_step, origin=origin_c, simplify=0.55):
            if len(line) >= 3:
                dpath.spline(line)
        tone = DEPTH_DEEP if idx_d == len(DEPTH_LEVELS) - 1 else DEPTH_LINE
        s.stroke(dpath, tone, width, dash=dash)

    # 3. Landmasses: single closed path reused for fill, hatch clip, and shoreline stroke.
    land_path = closed_iso_path(land_c, 0.0, c_step, origin_c)
    s.fill(land_path, LAND_FILL, rule="evenodd")
    with s.clip() as land_clip:
        land_clip.add(land_path, rule="evenodd")
    with s.group(clip_path=land_clip.ref):
        diag = math.hypot(s.w, s.h)
        rad = math.radians(HATCH_DEG)
        dx, dy = math.cos(rad), math.sin(rad)
        nx, ny = -dy, dx
        cx, cy = s.w / 2.0, s.h / 2.0
        n_lines = int(diag / HATCH_PITCH) + 2
        hatch_lines = P()
        for k in range(-n_lines, n_lines + 1):
            ox = cx + nx * (k * HATCH_PITCH)
            oy = cy + ny * (k * HATCH_PITCH)
            hatch_lines.M(ox - dx * diag, oy - dy * diag).L(ox + dx * diag, oy + dy * diag)
        s.stroke(hatch_lines, LAND_HATCH, 1.05)

        # Two smooth inland relief contours echoing the sculpted headlands.
        for upland_level in (96.0, 220.0):
            upland = P()
            for line in iso_lines(
                land_dist_c, upland_level, cell=c_step, origin=origin_c, simplify=0.7
            ):
                if len(line) >= 3:
                    upland.spline(line)
            s.stroke(upland, UPLAND_LINE, 1.2)

    s.stroke(land_path, SHORE_LINE, 1.7, join="round")

    # 4. Regular canvas-aligned lattice of curved feathered tidal-stream arrows.
    n_cols = math.ceil(s.w / GRID_PITCH) + 2
    n_rows = math.ceil(s.h / GRID_PITCH) + 2
    start_x = round((s.w - (n_cols - 1) * GRID_PITCH) / 2.0)
    start_y = round((s.h - (n_rows - 1) * GRID_PITCH) / 2.0)

    knots_grid = np.zeros((n_rows, n_cols), dtype=np.float64)
    valid_grid = np.zeros((n_rows, n_cols), dtype=np.bool_)
    curves: dict[tuple[int, int], list[Vec]] = {}

    for r in range(n_rows):
        cy_pt = start_y + r * GRID_PITCH
        for c in range(n_cols):
            cx_pt = start_x + c * GRID_PITCH
            if cx_pt < -GRID_PITCH * 0.35 or cx_pt > s.w + GRID_PITCH * 0.35:
                continue
            if cy_pt < -GRID_PITCH * 0.35 or cy_pt > s.h + GRID_PITCH * 0.35:
                continue
            sp = inv(Vec(cx_pt, cy_pt))
            if sample_scalar(model.land, sp.x, sp.y) > -SHORE_CLEARANCE / 110.0:
                continue
            kn = sample_scalar(model.knots, sp.x, sp.y)
            if kn < MIN_DRAWN_KNOTS:
                continue
            length = lerp(
                24.0, 64.0, clamp((kn - MIN_DRAWN_KNOTS) / (PEAK_KNOTS - MIN_DRAWN_KNOTS), 0.0, 1.0)
            )
            pts, ok = trace_arrow_curve(model, frame, sp.x, sp.y, length)
            if not ok or len(pts) < 3:
                continue
            knots_grid[r, c] = kn
            valid_grid[r, c] = True
            curves[(r, c)] = pts

    # Keep only the single largest connected component for the central race corridor.
    peak_val = float(knots_grid[valid_grid].max()) if valid_grid.any() else 1.0
    corridor_raw = valid_grid & (knots_grid >= peak_val * 0.72)
    corridor = prune_spurs(corridor_raw)
    core_raw = corridor & (knots_grid >= peak_val * 0.84)
    core = largest_component(core_raw)

    shaft_paths = [P() for _ in range(5)]
    barb_paths = [P() for _ in range(5)]
    head_paths = [P() for _ in range(5)]

    for (r, c), pts in curves.items():
        kn = float(knots_grid[r, c])
        if core[r, c]:
            tier = 4
        elif corridor[r, c]:
            tier = 3
        elif kn >= peak_val * 0.45:
            tier = 2
        elif kn >= peak_val * 0.25:
            tier = 1
        else:
            tier = 0
        add_feathered_arrow(shaft_paths[tier], barb_paths[tier], head_paths[tier], pts, kn, tier)

    # Render weakest tiers first so the central corridor sits cleanly on top.
    tier_styles = (
        (ARROW_QUIET, 1.30, 1.15),
        (ARROW_QUIET, 1.42, 1.24),
        (ARROW_MID, 1.56, 1.34),
        (ARROW_SHOULDER, 1.85, 1.55),
        (ARROW_CORE, 2.05, 1.65),
    )
    for i, (color, shaft_w, barb_w) in enumerate(tier_styles):
        s.stroke(shaft_paths[i], color, shaft_w, cap="round", join="round")
        s.stroke(barb_paths[i], color, barb_w, cap="round", join="round")
        if i >= 3:
            s.fill(head_paths[i], color)
