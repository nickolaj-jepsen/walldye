"""Four-part eight-shaft loom weaving draft on a snapped cell grid with one framed repeat."""

import math

import numpy as np
from numpy.typing import NDArray

from walldye import (
    ACCENT,
    ACCENT_2,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    P,
    design,
)
from walldye.pixel import grid_runs

CELL = 6
SHAFTS = 8
TREADLES = 8
GAP_CELLS = 3

# 16-end doubled point twill repeat on 8 shafts (centered diamond medallion per repeat box)
POINT_SEQ = (7, 6, 5, 4, 3, 2, 1, 0, 0, 1, 2, 3, 4, 5, 6, 7)
REPEAT_LEN = len(POINT_SEQ)
WARP_REPS = 5
WEFT_REPS = 4
# Single connected pattern repeat inside the drawdown (column rep, row rep)
HI_REP = (3, 1)


def _build_draft() -> tuple[
    NDArray[np.int64],
    NDArray[np.int64],
    NDArray[np.int64],
    NDArray[np.int64],
]:
    """Build threading, tie-up, treadling, and drawdown integer index matrices."""
    n_warp = WARP_REPS * REPEAT_LEN
    n_weft = WEFT_REPS * REPEAT_LEN

    threading = np.zeros((SHAFTS, n_warp), dtype=np.int64)
    for c in range(n_warp):
        shaft = POINT_SEQ[c % REPEAT_LEN]
        # Top row is highest shaft (traditional draft layout)
        threading[SHAFTS - 1 - shaft, c] = 1

    # Balanced 3/1/2/2 twill tie-up creates crisp nested diamond bands
    pattern_row = (1, 1, 1, 0, 1, 1, 0, 0)
    tieup = np.zeros((SHAFTS, TREADLES), dtype=np.int64)
    for t in range(TREADLES):
        for s_idx in range(SHAFTS):
            if pattern_row[(s_idx - t) % SHAFTS]:
                tieup[SHAFTS - 1 - s_idx, t] = 1

    treadling = np.zeros((n_weft, TREADLES), dtype=np.int64)
    for r in range(n_weft):
        treadle = POINT_SEQ[r % REPEAT_LEN]
        treadling[r, treadle] = 1

    # Drawdown cell is warp-up (1) when the warp's shaft is tied to the row's treadle
    drawdown = np.zeros((n_weft, n_warp), dtype=np.int64)
    hi_c0 = HI_REP[0] * REPEAT_LEN
    hi_r0 = HI_REP[1] * REPEAT_LEN
    for r in range(n_weft):
        tr = POINT_SEQ[r % REPEAT_LEN]
        in_hi_r = hi_r0 <= r < hi_r0 + REPEAT_LEN
        for c in range(n_warp):
            sh = POINT_SEQ[c % REPEAT_LEN]
            if tieup[SHAFTS - 1 - sh, tr]:
                if in_hi_r and hi_c0 <= c < hi_c0 + REPEAT_LEN:
                    # Split the framed repeat along its two twill float bands (2-cell vs 3-cell)
                    phase = (sh - tr) % SHAFTS
                    drawdown[r, c] = 3 if phase in (4, 5) else 2
                else:
                    drawdown[r, c] = 1

    return threading, tieup, treadling, drawdown


def _draw_grid(
    s: Canvas,
    x0: float,
    y0: float,
    cols: int,
    rows: int,
    major_step: int | None = None,
) -> None:
    """Draw single-edge cell hairlines and an outer frame for one draft matrix."""
    x1 = x0 + cols * CELL
    y1 = y0 + rows * CELL

    minor = P()
    major = P()
    for i in range(1, cols):
        x = x0 + i * CELL
        target = major if major_step and i % major_step == 0 else minor
        target.M(x, y0).V(y1)
    for j in range(1, rows):
        y = y0 + j * CELL
        target = major if major_step and j % major_step == 0 else minor
        target.M(x0, y).H(x1)

    s.stroke(minor, BG_ALT, 0.9, cap="butt")
    if major_step:
        s.stroke(major, UI, 1.0, cap="butt")
    s.stroke(P().rect(x0, y0, cols * CELL, rows * CELL), UI, 1.2, join="miter")


@design(aspects="any")
def draw(s: Canvas) -> None:
    threading, tieup, treadling, drawdown = _build_draft()
    n_weft, n_warp = drawdown.shape

    total_cols = n_warp + GAP_CELLS + TREADLES
    total_rows = SHAFTS + GAP_CELLS + n_weft

    # Snap top-left corner relative to the motif anchor onto exact CELL multiples
    half_cols = math.ceil(total_cols / 2)
    half_rows = math.ceil(total_rows / 2)
    ox = -half_cols * CELL
    oy = -half_rows * CELL

    draw_x = ox
    draw_y = oy + (SHAFTS + GAP_CELLS) * CELL
    right_x = ox + (n_warp + GAP_CELLS) * CELL
    top_y = oy

    # Radius covering the outermost corner plus stroke margin
    bound_r = math.hypot(half_cols * CELL, half_rows * CELL) + 4.0

    anchor = s.pick(landscape=(0.64, 0.47), portrait=(0.50, 0.48), snap=CELL)

    with s.motif(anchor, bound_r, cell=CELL):
        # Filled cell runs first so crisp hairlines keep every cell legible
        grid_runs(s, threading, [None, UI_ALT], CELL, (draw_x, top_y))
        grid_runs(s, tieup, [None, UI_ALT], CELL, (right_x, top_y))
        grid_runs(s, treadling, [None, UI_ALT], CELL, (right_x, draw_y))
        grid_runs(s, drawdown, [None, UI, ACCENT_2, ACCENT], CELL, (draw_x, draw_y))

        _draw_grid(s, draw_x, top_y, n_warp, SHAFTS, major_step=REPEAT_LEN)
        _draw_grid(s, right_x, top_y, TREADLES, SHAFTS)
        _draw_grid(s, right_x, draw_y, TREADLES, n_weft, major_step=REPEAT_LEN)
        _draw_grid(s, draw_x, draw_y, n_warp, n_weft, major_step=REPEAT_LEN)

        # Thin frame hugging the single highlighted repeat tile inside the drawdown
        hi_x = draw_x + HI_REP[0] * REPEAT_LEN * CELL
        hi_y = draw_y + HI_REP[1] * REPEAT_LEN * CELL
        hi_size = REPEAT_LEN * CELL
        s.stroke(P().rect(hi_x, hi_y, hi_size, hi_size), ACCENT, 1.2, join="miter")
