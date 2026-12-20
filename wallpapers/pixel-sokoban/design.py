"""A top-down Sokoban puzzle room on a single pixel grid with the final crate sliding onto its goal."""

from walldye import (
    ACCENT,
    ACCENT_3,
    ACCENT_HI,
    BG,
    BG_ALT,
    BG_DEEP,
    UI,
    UI_ALT,
    UI_HI,
    Canvas,
    Rect,
    by_regime,
    design,
)
from walldye.pixel import Pixels

CELL = 4
TILE = 16

# 0 is transparent BG; indices 1..5 hold the structural room tones, 6..8 the active crate and goal.
# Light themes invert BG_DEEP brighter than BG, so mortar and highlights swap cleanly via by_regime.
PALETTE = (
    None,
    by_regime(BG_DEEP, UI_HI),  # 1: mortar, recesses, cast shadows, outlines
    BG_ALT,  # 2: quiet floor check, shaded masonry face
    UI,  # 3: mid stone, wood planks, pusher coat
    by_regime(UI_ALT, BG_ALT),  # 4: lit wall lip, crate frame, pusher hardhat
    by_regime(UI_HI, BG),  # 5: bevel glints, corner rivets, hardhat highlight
    ACCENT_3,  # 6: recessed goal rim and shaded crate planks
    ACCENT,  # 7: active crate body
    ACCENT_HI,  # 8: active crate top-left bevel glint
)

CHAR_MAP = {
    "d": 1,
    "b": 2,
    "u": 3,
    "a": 4,
    "h": 5,
    "D": 6,
    "A": 7,
    "H": 8,
}

# Watertight 11x8 room; '.' is exterior void, '#' wall, ' ' floor, '*' parked crate,
# '@' pusher, '$' active crate origin, 'G' final empty goal tile.
ROOM = (
    ".######....",
    "##    ##...",
    "# * *  ###.",
    "# *      #.",
    "#   # @$G#.",
    "#   #    #.",
    "##    ####.",
    ".######....",
)

# Seated crate parked over a goal: clean beveled frame, closed inner border, recessed center diamond.
CRATE_PARKED = (
    ".dddddddddddddd.",
    "dahhhhhhhhhhhhad",
    "daaaaaaaaaaaaaad",
    "daudddddddddduad",
    "dauduuuuuuuuduad",
    "dauduauuuuauduad",
    "dauduuauuauuduad",
    "dauduuuaauuuduad",
    "dauduuuaauuuduad",
    "dauduuauuauuduad",
    "dauduauuuuauduad",
    "dauduuuuuuuuduad",
    "daudddddddddduad",
    "dauuuuuuuuuuuuad",
    "dabbbbbbbbbbbbad",
    ".dddddddddddddd.",
)

# Final crate sliding toward the last goal: mitered frame and continuous X-brace over recessed panel.
CRATE_ACTIVE = (
    ".dddddddddddddd.",
    "dAHHHHHHHHHHHHAd",
    "dAAAAAAAAAAAAAAd",
    "dAAAADDDDDDAAAAd",
    "dAADAADDDDAADAAd",
    "dAADDAADDAADDAAd",
    "dAADDDAAAADDDAAd",
    "dAADDDAAAADDDAAd",
    "dAADDAADDAADDAAd",
    "dAADAADDDDAADAAd",
    "dAAAADDDDDDAAAAd",
    "dAAAAAAAAAAAAAAd",
    "dAAAAAAAAAAAAAAd",
    "dADDDDDDDDDDDDAd",
    "ddDDDDDDDDDDDDdd",
    ".dddddddddddddd.",
)

# Top-down warehouse keeper facing right: broad shoulders, solid rounded hardhat, arms pressing crate.
PUSHER = (
    "................",
    "................",
    ".....dddddd.....",
    "....duuuuuuddddd",
    "....duuuuuuuuaah",
    "....duuddddddddd",
    "...duudhhhaad...",
    "...duudhhhaaad..",
    "...duudhaaaaad..",
    "...duudaaaaad...",
    "....duuddddddddd",
    "....duuuuuuuuaah",
    "....duuuuuuddddd",
    ".....dddddd.....",
    "................",
    "................",
)

# Recessed goal marker drawn cleanly ahead of the active crate on its destination tile.
GOAL_ACTIVE = (
    "................",
    "................",
    "..DDD......DDD..",
    "..D..........D..",
    "..D..........D..",
    ".......DD.......",
    "......DAAD......",
    ".....DAHHAD.....",
    ".....DAHHAD.....",
    "......DAAD......",
    ".......DD.......",
    "..D..........D..",
    "..D..........D..",
    "..DDD......DDD..",
    "................",
    "................",
)


def _is_wall(r: int, c: int) -> bool:
    return 0 <= r < len(ROOM) and 0 <= c < len(ROOM[0]) and ROOM[r][c] == "#"


def _is_void(r: int, c: int) -> bool:
    return not (0 <= r < len(ROOM) and 0 <= c < len(ROOM[0])) or ROOM[r][c] == "."


def _draw_wall(px: Pixels, tx: int, ty: int, r: int, c: int) -> None:
    """Paint one 16x16 beveled masonry wall tile aware of neighboring walls."""
    g = px.grid
    top_n = _is_wall(r - 1, c)
    bot_n = _is_wall(r + 1, c)
    left_n = _is_wall(r, c - 1)
    right_n = _is_wall(r, c + 1)
    top_left_n = _is_wall(r - 1, c - 1)
    top_right_n = _is_wall(r - 1, c + 1)

    face_start = TILE if bot_n else 11

    # Running-bond ashlar top slab.
    g[ty : ty + face_start, tx : tx + TILE] = 3
    for ry in (0, 5, 10):
        if ry < face_start:
            g[ty + ry, tx : tx + TILE] = 1
    offset = 4 if (r % 2) else 0
    for rx in range(offset, TILE, 8):
        g[ty : min(ty + 5, ty + face_start), tx + rx] = 1
    for rx in range((offset + 4) % 8, TILE, 8):
        if face_start > 5:
            g[ty + 5 : min(ty + 10, ty + face_start), tx + rx] = 1

    # Subtle top bevel across exposed courses.
    if face_start > 2:
        g[ty + 1, tx + 1 : tx + TILE - 1] = 4
        if face_start > 6:
            g[ty + 6, tx + 1 : tx + TILE - 1] = 4

    # Vertical front face on south-exposed walls for 3/4 depth.
    if not bot_n:
        g[ty + face_start : ty + TILE, tx : tx + TILE] = 2
        g[ty + face_start, tx : tx + TILE] = 4
        g[ty + face_start + 1, tx : tx + TILE] = 1
        g[ty + TILE - 1, tx : tx + TILE] = 1
        for rx in (4, 12):
            g[ty + face_start + 1 : ty + TILE, tx + rx] = 1
        if not left_n:
            g[ty + face_start, tx + 1] = 5

    # Silhouette edges where masonry meets floor or void.
    if not top_n:
        g[ty, tx : tx + TILE] = 1
        end_x = tx + TILE - (1 if not right_n else 0)
        g[ty + 1, tx + 1 : end_x] = 4
    if not left_n:
        g[ty : ty + TILE, tx] = 1
        lip_top = ty + 2 if not top_n else ty + 1
        lip_bot = ty + face_start - (1 if not bot_n else 0)
        if lip_top < lip_bot:
            g[lip_top:lip_bot, tx + 1] = 4
    if not right_n:
        g[ty : ty + TILE, tx + TILE - 1] = 1
    if not top_n and not left_n:
        g[ty + 1, tx + 1] = 5
    if left_n and top_n and not top_left_n:
        g[ty, tx] = 1
    if right_n and top_n and not top_right_n:
        g[ty, tx + TILE - 1] = 1


def _draw_floor(px: Pixels, tx: int, ty: int, r: int, c: int) -> None:
    """Paint a quiet checkered flagstone tile with short grounded wall shadows."""
    g = px.grid
    if (r + c) % 2 == 0:
        g[ty : ty + TILE, tx : tx + TILE] = 2

    if _is_wall(r - 1, c):
        g[ty : ty + 2, tx : tx + TILE] = 1
    if _is_wall(r, c - 1):
        g[ty : ty + TILE, tx : tx + 2] = 1


def _build_room() -> Pixels:
    rows, cols = len(ROOM), len(ROOM[0])
    # Two-cell margin on bottom/right holds the exterior shadow cleanly inside the motif box.
    px = Pixels(cols * TILE + 2, rows * TILE + 2, PALETTE)

    for r, row in enumerate(ROOM):
        for c, ch in enumerate(row):
            if ch != ".":
                tx, ty = c * TILE, r * TILE
                if _is_void(r + 1, c):
                    sx = tx if not _is_void(r + 1, c - 1) else tx + 2
                    px.grid[ty + TILE : ty + TILE + 2, sx : tx + TILE + 2] = 1
                if _is_void(r, c + 1):
                    sy = ty if not _is_void(r - 1, c + 1) else ty + 2
                    px.grid[sy : ty + TILE + 2, tx + TILE : tx + TILE + 2] = 1

    for r, row in enumerate(ROOM):
        for c, ch in enumerate(row):
            if ch == ".":
                continue
            tx, ty = c * TILE, r * TILE
            if ch == "#":
                _draw_wall(px, tx, ty, r, c)
            else:
                _draw_floor(px, tx, ty, r, c)

    for r, row in enumerate(ROOM):
        for c, ch in enumerate(row):
            if ch == "G":
                px.stamp(GOAL_ACTIVE, c * TILE, r * TILE, CHAR_MAP)

    for r, row in enumerate(ROOM):
        for c, ch in enumerate(row):
            if ch == "*":
                tx, ty = c * TILE, r * TILE
                px.grid[ty + TILE - 1, tx + 2 : tx + TILE] = 1
                px.stamp(CRATE_PARKED, tx, ty, CHAR_MAP)

    for r, row in enumerate(ROOM):
        for c, ch in enumerate(row):
            if ch == "$":
                # Stop one cell before tile 8 so the entire goal diamond and brackets stay unclipped.
                tx, ty = c * TILE + 1, r * TILE
                px.grid[ty + 15, tx + 1 : tx + TILE - 1] = 1
                px.stamp(CRATE_ACTIVE, tx, ty, CHAR_MAP)
            elif ch == "@":
                # Place pusher so fingertips at col 15 sit flush against the active crate at x=113.
                tx, ty = c * TILE + 1, r * TILE
                px.grid[ty + 12 : ty + 14, tx + 4 : tx + 13] = 1
                px.stamp(PUSHER, tx, ty, CHAR_MAP)

    return px


_ROOM_GRID = _build_room()


@design(aspects="any")
def draw(s: Canvas) -> None:
    c = s.pick(landscape=(0.60, 0.50), portrait=(0.50, 0.44), snap=CELL)
    rw = _ROOM_GRID.cols * CELL
    rh = _ROOM_GRID.rows * CELL
    ox = -((_ROOM_GRID.cols) // 2) * CELL
    oy = -((_ROOM_GRID.rows) // 2) * CELL
    with s.motif(c, Rect(ox, oy, rw, rh), cell=CELL):
        _ROOM_GRID.draw(s, CELL, (ox, oy))
