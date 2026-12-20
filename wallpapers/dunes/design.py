"""One dune crest: windward iso-line ripples, a shaded slip face and a tapered crest ribbon."""

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from shapely.geometry import Polygon
from skimage.measure import approximate_polygon

from walldye import (
    ACCENT,
    ACCENT_1,
    ACCENT_3,
    ACCENT_HI,
    BG_ALT,
    BG_DEEP,
    UI,
    UI_ALT,
    Canvas,
    P,
    by_regime,
    design,
    ladder,
    lerp,
    mix,
    smoothstep,
)
from walldye.field import cells, falloff, gauss, iso_lines, noise_grid, runs
from walldye.geom import Polyline, spline_points

# Crest profile at 16:9, extended beyond both edges for ultrawide screens.
CREST = np.array(
    [
        (-560, 1040),
        (-300, 925),
        (-40, 792),
        (0, 770),
        (320, 672),
        (640, 522),
        (960, 430),
        (1240, 450),
        (1600, 496),
        (1920, 520),
        (1960, 521),
        (2200, 529),
        (2400, 531),
    ]
)
KMAX = 1.4  # maximum flank stretch; wider screens reveal more of the profile
# Slip-face brink bowing right from just past the summit to below the bottom edge.
BRINK = np.array(
    [
        (1149, 538),
        (1209, 642),
        (1263, 750),
        (1303, 863),
        (1330, 981),
        (1345, 1100),
        (1356, 1230),
        (1366, 1400),
        (1374, 1700),
        (1380, 2100),
        (1384, 2600),
    ]
)
LEAVE = 80  # horizontal offset from the summit where the brink separates
CELL = 3  # ripple field sample spacing
SIMPLIFY = 0.45  # ripple polyline tolerance before spline fitting
S0, GROW, FAR = 9.2, 0.52, 650  # ripple spacing at the crest, growth, and plateau distance

# Lee slip face tone and raked sand line tone for dark and light grounds.
SHADE = by_regime(BG_DEEP, mix(BG_ALT, UI, 0.65))
RAKE_TONE = by_regime(BG_ALT, UI_ALT)
BRINK_TONE = by_regime(UI, UI_ALT)
FLANK_TONE = by_regime(UI, UI_ALT)
# Smooth crest ribbon ladder from quiet flanks through ACCENT_3 -> ACCENT_1 -> ACCENT.
RIBBON_STEPS = ladder((ACCENT_3, ACCENT_1, ACCENT), 8)


def distance(
    line: NDArray[np.float64], xs: NDArray[np.float64], ys: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Distance from each grid point (xs, ys) to the resampled polyline `line`."""
    dense = Polyline(line).resample(2.0).pts
    dist, _ = cKDTree(dense).query(np.c_[xs.ravel(), ys.ravel()])
    return np.asarray(dist).reshape(xs.shape)


def _ribbon_polygon(
    pts: NDArray[np.float64],
    normals: NDArray[np.float64],
    hw: NDArray[np.float64],
    up_bias: float = 0.65,
) -> NDArray[np.float64]:
    """Build a closed tapered band offset across the crest normals."""
    top = pts + normals * (hw[:, None] * up_bias)
    bot = pts - normals * (hw[:, None] * (1.0 - up_bias))
    return np.r_[top, bot[::-1]]


def _draw_crest_ribbon(s: Canvas, crest: NDArray[np.float64], top_index: int) -> None:
    """Draw the tapered crest band from quiet flanks through a smooth peak highlight."""
    ridge = Polyline(crest)
    along = np.arange(0.0, ridge.length + 1.0, 2.0)
    along = np.minimum(along, ridge.length)
    pts = ridge.at(along)
    tangents = np.gradient(pts, axis=0)
    lengths = np.maximum(np.hypot(tangents[:, 0], tangents[:, 1]), 1e-6)
    # Normal points upward toward the open sky (negative y).
    normals = np.c_[tangents[:, 1] / lengths, -tangents[:, 0] / lengths]

    summit = Polyline(crest[: top_index + 1]).length
    dist = np.abs(along - summit)
    # Bias light slightly onto the windward (left) shoulder.
    shifted = np.abs(along - (summit - 24.0))
    light_val = gauss(np.maximum(0.0, shifted - 48.0), 195.0)
    half_width = 0.92 + 2.08 * gauss(np.maximum(0.0, dist - 42.0), 215.0)

    # Full-crest quiet flank base gives an uninterrupted horizon on both grounds.
    base = P().poly(_ribbon_polygon(pts, normals, half_width), closed=True)
    s.fill(base, FLANK_TONE)

    # Smooth overlapping bands eliminate stepped color seams along the ribbon.
    n_steps = len(RIBBON_STEPS)
    for k in range(n_steps):
        threshold = 0.08 + 0.82 * (k / (n_steps - 1))
        band = P()
        for a, b in runs(light_val >= threshold):
            lo = max(0, a - 1)
            hi = min(len(pts), b + 1)
            if hi - lo < 2:
                continue
            seg_pts = pts[lo:hi]
            seg_n = normals[lo:hi]
            seg_hw = half_width[lo:hi].copy()
            if lo > 0:
                seg_hw[0] *= 0.2
            if hi < len(pts):
                seg_hw[-1] *= 0.2
            band.poly(_ribbon_polygon(seg_pts, seg_n, seg_hw), closed=True)
        s.fill(band, RIBBON_STEPS[k])

    # Razor glint along the very crown of the peak.
    glint = P()
    for a, b in runs(light_val >= 0.94):
        if b - a >= 2:
            seg_hw = half_width[a:b] * 0.34
            glint.poly(_ribbon_polygon(pts[a:b], normals[a:b], seg_hw, up_bias=0.82), closed=True)
    s.fill(glint, ACCENT_HI)


def _draw_lee_raking(
    s: Canvas,
    lee: Polygon,
    brink: NDArray[np.float64],
    right_crest: NDArray[np.float64],
) -> None:
    """Draw parallel slip-face striations anchored to the brink curve across the full face."""
    rng = s.np_rng(17)
    _, _, x1, y1 = lee.bounds
    bx0, by0 = float(brink[0, 0]), float(brink[0, 1])

    # Resample the brink vertically so every raking line follows its exact curvature.
    ys_brink = np.linspace(by0, max(y1 + 40.0, float(brink[-1, 1])), 120)
    xs_brink = np.interp(ys_brink, brink[:, 1], brink[:, 0])

    # Denser near the brink shadow lip, relaxing wider downrange to the right.
    offsets: list[float] = []
    pos = 14.0
    max_off = (x1 - bx0) + 180.0
    while pos < max_off:
        offsets.append(pos)
        pos += 14.0 + 24.0 * smoothstep(0.0, 680.0, pos)

    rake = P()
    rake_far = P()
    for off in offsets:
        xs = xs_brink + off
        # Gentle progressive shear and slight irregular drift soften strict parallelism.
        dy = ys_brink - by0
        shear = 0.045 * np.clip(off / 500.0, 0.0, 1.0)
        drift = 2.2 * gaussian_filter(rng.standard_normal(len(ys_brink)), sigma=14.0)
        xs = xs + dy * shear + drift
        # Clip top edge gently against the lee crest.
        y_crest = np.interp(xs, right_crest[:, 0], right_crest[:, 1])
        inside = ys_brink >= y_crest - 6.0
        # Non-periodic multi-scale noise varies slide lengths organically without uniform dashes.
        long_env = gaussian_filter(rng.standard_normal(len(ys_brink)), sigma=18.0)
        short_env = gaussian_filter(rng.standard_normal(len(ys_brink)), sigma=6.5)
        profile = 0.72 * long_env + 0.28 * short_env
        profile = profile / max(float(np.std(profile)), 1e-6)
        fall = smoothstep(0.0, 680.0, off)
        thresh = -0.35 + 0.85 * fall
        keep = inside & (profile > thresh)
        target = rake if off < 260.0 else rake_far
        for a, b in runs(keep):
            if b - a >= 4:
                target.poly(np.c_[xs[a:b], ys_brink[a:b]])

    with s.clip() as lee_clip:
        lee_clip.add(P().shape(lee))
    with s.group(clip_path=lee_clip.ref):
        s.stroke(rake, RAKE_TONE, 1.25, cap="round", join="round")
        s.stroke(rake_far, RAKE_TONE, 0.95, cap="round", join="round")


@design(aspects="any")
def draw(s: Canvas) -> None:
    profile = CubicSpline(CREST[:, 0], CREST[:, 1], bc_type="natural")
    grid = np.linspace(0, 1920, 1921)
    sx = float(grid[np.argmin(profile(grid))])
    sy = float(profile(sx))
    peak = s.pick(landscape=(sx / 1920, sy / 1080), portrait=(0.56, 0.4))
    # Stretch or compress each flank to meet the canvas edges within KMAX.
    kl, kr = min(KMAX, peak.x / sx), min(KMAX, (s.w - peak.x) / (1920 - sx))
    # Keep the 16:9 slip-face angle on wide screens and steepen on narrow ones.
    kb = min(1.0, kr)
    ul = np.linspace(sx - (peak.x + 40) / kl, sx, 600)
    ur = np.linspace(sx, sx + (s.w - peak.x + 40) / kr, 600)[1:]
    top = len(ul) - 1
    crest = np.c_[
        peak.x + np.r_[(ul - sx) * kl, (ur - sx) * kr], peak.y + profile(np.r_[ul, ur]) - sy
    ]
    bx0 = peak.x + LEAVE * kb
    by0 = float(np.interp(bx0, crest[:, 0], crest[:, 1]))
    ctrl = np.r_[[(bx0, by0)], np.c_[peak.x + (BRINK[:, 0] - sx) * kb, peak.y + BRINK[:, 1] - sy]]
    brink = spline_points(ctrl, 60)
    # Trim one sample past the bottom edge.
    brink = brink[: int(np.argmax(brink[:, 1] > s.h + 20)) + 1]
    foot = s.h + 40
    left, right = crest[crest[:, 0] < bx0], crest[crest[:, 0] > bx0]
    windward = Polygon(np.r_[left, brink, [(brink[-1, 0], foot), (-40, foot)]])
    lee = Polygon(np.r_[right, [(s.w + 40, foot), (brink[-1, 0], foot)], brink[::-1]])

    xs, ys = cells(s.inset(-2 * CELL), CELL)
    rows, cols = xs.shape
    origin = (float(xs[0, 0]), float(ys[0, 0]))
    d = distance(crest, xs, ys)
    # Smooth deeper contours and gradually relax the ridge curvature downward so ripples
    # flatten across the lower canvas instead of closing into an arch at the bottom center.
    d = lerp(d, gaussian_filter(d, 12), smoothstep(0, 150, d))
    y_crest_grid = np.interp(xs, crest[:, 0], crest[:, 1])
    y_flat = ys - (0.38 * y_crest_grid + 0.62 * peak.y)
    d = lerp(d, np.maximum(0.0, y_flat), 0.58 * smoothstep(220.0, 680.0, d))
    db = distance(brink, xs, ys)
    # Widen ripple spacing smoothly down the windward slope for perspective.
    k = GROW / FAR
    phi = np.log1p(k * np.minimum(d, FAR)) / (k * S0) + np.maximum(d - FAR, 0) / (S0 * (1 + GROW))
    phi += 2.2 * noise_grid(cols, rows, 240, s.np_rng(3), octaves=3)
    grain = 0.55 * noise_grid(cols, rows, 20, s.np_rng(8), octaves=2)
    near = falloff(db, 190)
    lit = falloff(d, 480)
    coin = s.np_rng(5)

    ripple_paths = (P(), P(), P())  # BG_ALT, UI, UI_ALT

    def emit(c: NDArray[np.float64], max_tier: int = 2) -> None:
        # Drop tiny fragments and near-closed loops that read as spots or hooks.
        if np.hypot(*np.diff(c, axis=0).T).sum() < 36 or np.hypot(*(c[0] - c[-1])) < 46:
            return
        j, i = ((c[len(c) // 2] - origin) / CELL).astype(int)
        i = int(np.clip(i, 0, rows - 1))
        j = int(np.clip(j, 0, cols - 1))
        score = (
            0.62 * float(near[i, j]) + 0.54 * float(lit[i, j]) + float(coin.uniform(-0.08, 0.08))
        )
        if score >= 0.64 and max_tier >= 2:
            ripple_paths[2].spline(c)
        elif score >= 0.24 and max_tier >= 1:
            ripple_paths[1].spline(c)
        else:
            ripple_paths[0].spline(c)

    for c in iso_lines(np.sin(np.pi * phi) + grain, 0, cell=CELL, origin=origin, simplify=SIMPLIFY):
        emit(c)
    # Half-phase ripples interleave selectively near the brink, tapered below the summit.
    for c in iso_lines(np.cos(np.pi * phi) + grain, 0, cell=CELL, origin=origin):
        ji = np.clip(((c - origin) / CELL).astype(int), 0, [cols - 1, rows - 1])
        d_vals = d[ji[:, 1], ji[:, 0]]
        reach = coin.uniform(28, 150) * smoothstep(24.0, 150.0, d_vals)
        inside = db[ji[:, 1], ji[:, 0]] < reach
        for a, b in runs(inside):
            if b - a > 6 and coin.random() < 0.62:
                emit(approximate_polygon(c[a:b], SIMPLIFY), max_tier=1)

    with s.clip() as slope:
        slope.add(P().shape(windward))
    with s.group(clip_path=slope.ref):
        s.stroke(ripple_paths[0], BG_ALT, 1.4, cap="round")
        s.stroke(ripple_paths[1], UI, 1.5, cap="round")
        s.stroke(ripple_paths[2], UI_ALT, 1.6, cap="round")

    # Shaded slip face with brink-aligned sand striations and a crisp separating edge.
    s.fill(P().shape(lee), SHADE)
    _draw_lee_raking(s, lee, brink, right)
    s.stroke(P().poly(brink), BRINK_TONE, 1.6, cap="round")

    _draw_crest_ribbon(s, crest, top)
