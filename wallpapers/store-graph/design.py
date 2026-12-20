"""A layered derivation store dependency graph with one critical build path in cubic Bezier drafting lines."""

import math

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
    Path,
    Rect,
    by_regime,
    design,
)

# (id, layer, slot, kind) for a 7-layer build closure converging to one root output.
# Leaf sources sit on layer 0, intermediate derivations across layers 1..5, root on layer 6.
NODES: tuple[tuple[int, int, float, str], ...] = (
    # Layer 0: leaf source inputs
    (0, 0, -0.84, "leaf"),
    (1, 0, -0.56, "leaf"),
    (2, 0, -0.26, "leaf"),
    (3, 0, 0.02, "leaf"),
    (4, 0, 0.30, "leaf"),
    (5, 0, 0.58, "leaf"),
    (6, 0, 0.86, "leaf"),
    # Layer 1: bootstrap tools and fetchers
    (7, 1, -0.70, "drv"),
    (8, 1, -0.34, "drv"),
    (9, 1, 0.04, "drv"),
    (10, 1, 0.38, "drv"),
    (11, 1, 0.72, "drv"),
    # Layer 2: core libraries
    (12, 2, -0.82, "drv"),
    (13, 2, -0.46, "drv"),
    (14, 2, -0.10, "drv"),
    (15, 2, 0.22, "drv"),
    (16, 2, 0.54, "drv"),
    (17, 2, 0.84, "drv"),
    # Layer 3: compilers and runtimes
    (18, 3, -0.68, "drv"),
    (19, 3, -0.28, "drv"),
    (20, 3, 0.08, "drv"),
    (21, 3, 0.44, "drv"),
    (22, 3, 0.76, "drv"),
    # Layer 4: packages and services
    (23, 4, -0.42, "drv"),
    (24, 4, -0.06, "drv"),
    (25, 4, 0.30, "drv"),
    (26, 4, 0.64, "drv"),
    # Layer 5: environment profiles
    (27, 5, -0.32, "drv"),
    (28, 5, 0.04, "drv"),
    (29, 5, 0.40, "drv"),
    # Layer 6: single root output
    (30, 6, 0.00, "root"),
)

NODE_BY_ID: dict[int, tuple[int, int, float, str]] = {n[0]: n for n in NODES}

# Directed edges (dependency -> dependent); mostly single-layer plus a few quiet skip edges.
EDGES: tuple[tuple[int, int], ...] = (
    # Layer 0 -> 1
    (0, 7),
    (1, 7),
    (1, 8),
    (2, 8),
    (2, 9),
    (3, 9),
    (4, 9),
    (4, 10),
    (5, 10),
    (5, 11),
    (6, 11),
    # Layer 1 -> 2
    (7, 12),
    (7, 13),
    (8, 13),
    (8, 14),
    (9, 13),
    (9, 14),
    (9, 15),
    (10, 15),
    (10, 16),
    (11, 16),
    (11, 17),
    # Layer 2 -> 3
    (12, 18),
    (13, 18),
    (13, 19),
    (14, 19),
    (14, 20),
    (15, 19),
    (15, 20),
    (15, 21),
    (16, 21),
    (16, 22),
    (17, 22),
    # Layer 3 -> 4
    (18, 23),
    (19, 23),
    (19, 24),
    (20, 24),
    (20, 25),
    (21, 24),
    (21, 25),
    (21, 26),
    (22, 26),
    # Layer 4 -> 5
    (23, 27),
    (24, 27),
    (24, 28),
    (25, 28),
    (25, 29),
    (26, 29),
    # Layer 5 -> 6 (converging on single root)
    (27, 30),
    (28, 30),
    (29, 30),
    # Quiet transitive skip edges routed cleanly outside intermediate rows.
    (0, 12),
    (6, 17),
    (17, 26),
    (18, 27),
)

# One connected critical build path from a single leaf input to the root derivation.
CRITICAL_PATH: tuple[int, ...] = (5, 10, 15, 20, 24, 28, 30)
CRITICAL_NODES: frozenset[int] = frozenset(CRITICAL_PATH)
CRITICAL_EDGES: frozenset[tuple[int, int]] = frozenset(
    ((5, 10), (10, 15), (15, 20), (20, 24), (24, 28), (28, 30))
)

# Drafting geometry dimensions in canvas units (short side is 1080).
CAP_W, CAP_H = 38.0, 18.0
LEAF_R = 8.0
ROOT_W, ROOT_H = 54.0, 26.0
ROOT_PAD = 14.0

GUIDE_COLOR = BG_ALT
EDGE_COLOR = by_regime(UI, UI_ALT)
SKIP_COLOR = by_regime(BG_ALT, UI)
NODE_STROKE = by_regime(UI_ALT, UI_HI)
NODE_DOT = by_regime(UI, UI_ALT)
PATH_COLOR = ACCENT
PATH_RING = ACCENT_3


def _node_pos(
    layer: int, slot: float, span_x: float, span_y: float, horiz: bool
) -> tuple[float, float]:
    """Local coordinates around the motif anchor; L->R on landscape, B->T on portrait."""
    t = (layer / 6.0) - 0.5
    if horiz:
        return (t * span_x, slot * span_y)
    return (slot * span_y, -t * span_x)


def _port_offset(kind: str, is_crit: bool) -> float:
    """Distance from node center along the flow axis where an edge meets the node rim."""
    if kind == "leaf":
        return LEAF_R
    if kind == "root":
        inner = ROOT_W / 2.0
        # Non-critical edges stop at the root's outer socket ring; critical path enters the inner node.
        return inner if is_crit else inner + ROOT_PAD / 2.0
    return CAP_W / 2.0


def _root_arrival_port(
    u: int, x1: float, y1: float, is_crit: bool, horiz: bool
) -> tuple[float, float]:
    """Fan incoming dependencies onto distinct points along the root's outer socket arc."""
    if is_crit:
        off = ROOT_W / 2.0
        return (x1 - off, y1) if horiz else (x1, y1 + off)
    # Non-critical root edges (27 from negative slot, 29 from positive slot) attach symmetrically.
    side = -1.0 if u == 27 else 1.0
    lat = side * 11.0
    outer_r = (ROOT_H + ROOT_PAD) / 2.0
    outer_half = (ROOT_W + ROOT_PAD) / 2.0 - outer_r
    along = outer_half + math.sqrt(outer_r * outer_r - lat * lat)
    return (x1 - along, y1 + lat) if horiz else (x1 + lat, y1 + along)


def _edge_curve(
    d: Path,
    p0: tuple[float, float],
    p1: tuple[float, float],
    horiz: bool,
    skip: bool,
) -> None:
    """Append a C1-continuous cubic Bezier connector departing squarely from each node port."""
    x0, y0 = p0
    x1, y1 = p1
    if horiz:
        bend = 0.52 * (x1 - x0)
        if skip:
            bow = -62.0 if (y0 + y1) < 0 else 62.0
            d.M(x0, y0).C(x0 + bend * 0.65, y0 + bow, x1 - bend * 0.65, y1 + bow, x1, y1)
        else:
            d.M(x0, y0).C(x0 + bend, y0, x1 - bend, y1, x1, y1)
    else:
        bend = 0.52 * (y1 - y0)
        if skip:
            bow = -62.0 if (x0 + x1) < 0 else 62.0
            d.M(x0, y0).C(x0 + bow, y0 + bend * 0.65, x1 + bow, y1 - bend * 0.65, x1, y1)
        else:
            d.M(x0, y0).C(x0, y0 + bend, x1, y1 - bend, x1, y1)


def _capsule(d: Path, cx: float, cy: float, w: float, h: float, horiz: bool) -> None:
    r = h / 2.0
    half = w / 2.0 - r
    if horiz:
        d.M(cx - half, cy - r).H(cx + half).A(r, r, 0, 0, 1, cx + half, cy + r)
        d.H(cx - half).A(r, r, 0, 0, 1, cx - half, cy - r).Z()
    else:
        d.M(cx - r, cy - half).A(r, r, 0, 0, 1, cx + r, cy - half).V(cy + half)
        d.A(r, r, 0, 0, 1, cx - r, cy + half).V(cy - half).Z()


def _diamond(d: Path, cx: float, cy: float, r: float) -> None:
    d.M(cx, cy - r).L(cx + r, cy).L(cx, cy + r).L(cx - r, cy).Z()


@design(aspects="any")
def draw(s: Canvas) -> None:
    horiz = s.landscape
    if horiz:
        c = s.pick(landscape=(0.58, 0.50), portrait=(0.50, 0.50), snap=1)
        span_x, span_y = 840.0, 290.0
        pad_x, pad_y = 70.0, 62.0
        bounds = Rect(
            -span_x / 2 - pad_x, -span_y - pad_y, span_x + 2 * pad_x, 2 * span_y + 2 * pad_y
        )
    else:
        c = s.pick(landscape=(0.50, 0.50), portrait=(0.50, 0.48), snap=1)
        span_x, span_y = 920.0, 310.0
        pad_x, pad_y = 62.0, 70.0
        bounds = Rect(
            -span_y - pad_x, -span_x / 2 - pad_y, 2 * span_y + 2 * pad_x, span_x + 2 * pad_y
        )

    pos = {nid: _node_pos(layer, slot, span_x, span_y, horiz) for nid, layer, slot, _ in NODES}

    guides = P()
    for layer in range(7):
        t = (layer / 6.0) - 0.5
        if horiz:
            gx = t * span_x
            guides.M(gx, -span_y - 26).V(span_y + 26)
        else:
            gy = -t * span_x
            guides.M(-span_y - 26, gy).H(span_y + 26)

    skip_edges = P()
    norm_edges = P()
    crit_edges = P()

    for u, v in EDGES:
        _, lu, _, ku = NODE_BY_ID[u]
        _, lv, _, kv = NODE_BY_ID[v]
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        is_crit = (u, v) in CRITICAL_EDGES
        is_skip = (lv - lu) > 1
        off_u = _port_offset(ku, is_crit)
        if horiz:
            p0 = (x0 + off_u, y0)
            p1 = (
                _root_arrival_port(u, x1, y1, is_crit, horiz)
                if kv == "root"
                else (x1 - _port_offset(kv, is_crit), y1)
            )
        else:
            p0 = (x0, y0 - off_u)
            p1 = (
                _root_arrival_port(u, x1, y1, is_crit, horiz)
                if kv == "root"
                else (x1, y1 + _port_offset(kv, is_crit))
            )
        if is_crit:
            _edge_curve(crit_edges, p0, p1, horiz, False)
        elif is_skip:
            _edge_curve(skip_edges, p0, p1, horiz, True)
        else:
            _edge_curve(norm_edges, p0, p1, horiz, False)

    leaf_norm = P()
    leaf_crit = P()
    drv_norm = P()
    drv_crit = P()
    root_outer = P()
    root_inner = P()
    dots_norm = P()
    dots_crit = P()

    for nid, _, _, kind in NODES:
        x, y = pos[nid]
        on_path = nid in CRITICAL_NODES
        if kind == "leaf":
            _diamond(leaf_crit if on_path else leaf_norm, x, y, LEAF_R)
            (dots_crit if on_path else dots_norm).circle((x, y), 2.5 if on_path else 1.8)
        elif kind == "root":
            _capsule(root_outer, x, y, ROOT_W + ROOT_PAD, ROOT_H + ROOT_PAD, horiz)
            _capsule(root_inner, x, y, ROOT_W, ROOT_H, horiz)
            dots_crit.circle((x, y), 4.2)
        else:
            _capsule(drv_crit if on_path else drv_norm, x, y, CAP_W, CAP_H, horiz)
            if on_path:
                dots_crit.circle((x, y), 3.1)
            else:
                dots_norm.circle((x, y), 1.9)

    with s.motif(c, bounds):
        # Quiet depth guides remain contained within the DAG height.
        s.stroke(guides, GUIDE_COLOR, 1.0, dash=(3, 7))
        s.stroke(skip_edges, SKIP_COLOR, 1.2, dash=(4, 4))
        s.stroke(norm_edges, EDGE_COLOR, 1.3)

        s.path(leaf_norm, fill=BG, stroke=NODE_STROKE, stroke_width=1.4)
        s.path(drv_norm, fill=BG, stroke=NODE_STROKE, stroke_width=1.4)
        s.fill(dots_norm, NODE_DOT)

        # Outer root socket sits beneath the critical path so the active edge enters the inner root cleanly.
        s.path(root_outer, fill=BG, stroke=PATH_RING, stroke_width=1.3)
        s.stroke(crit_edges, PATH_COLOR, 2.2)
        s.path(leaf_crit, fill=BG, stroke=PATH_COLOR, stroke_width=2.0)
        s.path(drv_crit, fill=BG, stroke=PATH_COLOR, stroke_width=2.0)
        s.path(root_inner, fill=BG, stroke=PATH_COLOR, stroke_width=2.2)
        s.fill(dots_crit, PATH_COLOR)
