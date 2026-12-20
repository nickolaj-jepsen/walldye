"""RFC 793 TCP connection state-transition diagram as an unlabeled orthogonal drafting schematic."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from walldye import (
    ACCENT,
    ACCENT_3,
    BG,
    BG_ALT,
    UI,
    UI_ALT,
    Canvas,
    P,
    Path,
    Rect,
    Vec,
    design,
    mix,
)
from walldye.geom import Affine

# Node boxes in diagram-local units; ESTABLISHED sits larger as the central hub.
BW, BH, BR = 128.0, 56.0, 5.0
EW, EH = 152.0, 64.0
FILLET = 12.0
GRID_PITCH = 44
GRID_DOT = mix(BG, BG_ALT, 0.72)
QUIET_LINE = UI
RULE_INK = UI
BAR_INK = mix(UI, UI_ALT, 0.7)
SYN_INK = mix(ACCENT_3, ACCENT, 0.35)

# Interior rule lengths scale from each RFC 793 state name character count.
LABEL_LEN: dict[str, int] = {
    "CLOSED": 6,
    "LISTEN": 6,
    "SYN-SENT": 8,
    "SYN-RCVD": 8,
    "ESTABLISHED": 11,
    "FIN-WAIT-1": 10,
    "FIN-WAIT-2": 10,
    "CLOSING": 7,
    "CLOSE-WAIT": 10,
    "LAST-ACK": 8,
    "TIME-WAIT": 9,
}

HUB_NODES = frozenset({"ESTABLISHED"})
TERM_NODES = frozenset({"CLOSED"})


@dataclass(frozen=True)
class Edge:
    """Directed transition between two states, routed through orthogonal waypoints."""

    pts: tuple[tuple[float, float], ...]
    kind: str  # "quiet" | "main" | "dashed" | "active"


@dataclass(frozen=True)
class Layout:
    """Precomputed node rectangles, edges, junction dots, origin dots, and bounding box."""

    nodes: dict[str, Rect]
    edges: tuple[Edge, ...]
    junctions: tuple[tuple[float, float], ...]
    origins: tuple[tuple[float, float], ...]
    active_origins: tuple[tuple[float, float], ...]
    bounds: Rect


def node_rect(name: str, cx: float, cy: float) -> Rect:
    w, h = (EW, EH) if name in HUB_NODES else (BW, BH)
    return Rect(cx - w / 2, cy - h / 2, w, h)


def add_ortho_arrow(
    line: Path,
    arrow: Path,
    pts: Sequence[tuple[float, float]],
    fillet: float = FILLET,
    arrow_len: float = 8.5,
    arrow_w: float = 5.8,
) -> None:
    """Append a filleted orthogonal polyline and its terminal arrowhead."""
    verts = [Vec(x, y) for x, y in pts]
    if len(verts) < 2:
        return

    # Shorten the final segment so the stroke ends cleanly inside the arrowhead base.
    end_dir = (verts[-1] - verts[-2]).unit()
    tip = verts[-1]
    stop = tip - end_dir * (arrow_len * 0.72)
    trimmed = [*verts[:-1], stop]

    line.M(trimmed[0].x, trimmed[0].y)
    for i in range(1, len(trimmed) - 1):
        prev_v, cur_v, next_v = trimmed[i - 1], trimmed[i], trimmed[i + 1]
        v_in = cur_v - prev_v
        v_out = next_v - cur_v
        len_in, len_out = abs(v_in), abs(v_out)
        r = min(fillet, len_in * 0.45, len_out * 0.45)
        if r < 1.0:
            line.L(cur_v.x, cur_v.y)
            continue
        u_in, u_out = v_in / len_in, v_out / len_out
        cross = u_in.x * u_out.y - u_in.y * u_out.x
        if abs(cross) < 1e-6:
            line.L(cur_v.x, cur_v.y)
            continue
        a = cur_v - u_in * r
        b = cur_v + u_out * r
        line.L(a.x, a.y).A(r, r, 0, False, cross > 0, b.x, b.y)
    line.L(trimmed[-1].x, trimmed[-1].y)

    deg = math.degrees(math.atan2(end_dir.y, end_dir.x))
    arrow.arrowhead(tip, arrow_len, deg=deg, width=arrow_w)


def landscape_layout() -> Layout:
    """Horizontal seven-column RFC 793 state diagram with planar orthogonal routing."""
    centers: dict[str, tuple[float, float]] = {
        "CLOSED": (-636.0, 0.0),
        "LISTEN": (-428.0, -148.0),
        "SYN-SENT": (-428.0, 148.0),
        "SYN-RCVD": (-220.0, 0.0),
        "ESTABLISHED": (0.0, 0.0),
        "FIN-WAIT-1": (220.0, -148.0),
        "CLOSE-WAIT": (220.0, 148.0),
        "FIN-WAIT-2": (428.0, -148.0),
        "CLOSING": (428.0, 0.0),
        "LAST-ACK": (428.0, 148.0),
        "TIME-WAIT": (636.0, 0.0),
    }
    nodes = {k: node_rect(k, x, y) for k, (x, y) in centers.items()}

    ret_y = 238.0
    top_y = -218.0
    edges = (
        # CLOSED -> LISTEN (passive open)
        Edge(((-636.0, -28.0), (-636.0, -148.0), (-492.0, -148.0)), "quiet"),
        # CLOSED -> SYN-SENT (active open, three-way handshake)
        Edge(((-572.0, 0.0), (-532.0, 0.0), (-532.0, 148.0), (-492.0, 148.0)), "active"),
        # LISTEN -> SYN-SENT (SEND)
        Edge(((-428.0, -120.0), (-428.0, 120.0)), "quiet"),
        # LISTEN -> SYN-RCVD (receive SYN)
        Edge(((-364.0, -158.0), (-220.0, -158.0), (-220.0, -28.0)), "quiet"),
        # SYN-RCVD -> LISTEN (receive RST)
        Edge(((-256.0, -28.0), (-256.0, -136.0), (-364.0, -136.0)), "dashed"),
        # SYN-SENT -> SYN-RCVD (simultaneous open)
        Edge(((-364.0, 136.0), (-236.0, 136.0), (-236.0, 28.0)), "quiet"),
        # SYN-SENT -> ESTABLISHED (receive SYN+ACK, three-way handshake)
        Edge(((-364.0, 158.0), (-24.0, 158.0), (-24.0, 32.0)), "active"),
        # SYN-RCVD -> ESTABLISHED (receive ACK)
        Edge(((-156.0, 0.0), (-76.0, 0.0)), "main"),
        # SYN-RCVD -> FIN-WAIT-1 (CLOSE)
        Edge(((-184.0, -28.0), (-184.0, -158.0), (156.0, -158.0)), "quiet"),
        # ESTABLISHED -> FIN-WAIT-1 (active close)
        Edge(((24.0, -32.0), (24.0, -136.0), (156.0, -136.0)), "main"),
        # ESTABLISHED -> CLOSE-WAIT (passive close)
        Edge(((24.0, 32.0), (24.0, 148.0), (156.0, 148.0)), "main"),
        # FIN-WAIT-1 -> FIN-WAIT-2 (receive ACK of FIN)
        Edge(((284.0, -148.0), (364.0, -148.0)), "main"),
        # FIN-WAIT-1 -> CLOSING (simultaneous close)
        Edge(((220.0, -120.0), (220.0, 0.0), (364.0, 0.0)), "quiet"),
        # FIN-WAIT-1 -> TIME-WAIT (receive FIN+ACK)
        Edge(((220.0, -176.0), (220.0, top_y), (652.0, top_y), (652.0, -28.0)), "quiet"),
        # FIN-WAIT-2 -> TIME-WAIT (receive FIN)
        Edge(((492.0, -148.0), (620.0, -148.0), (620.0, -28.0)), "main"),
        # CLOSING -> TIME-WAIT (receive ACK of FIN)
        Edge(((492.0, 0.0), (572.0, 0.0)), "quiet"),
        # CLOSE-WAIT -> LAST-ACK (CLOSE)
        Edge(((284.0, 148.0), (364.0, 148.0)), "main"),
        # TIME-WAIT -> CLOSED (2 MSL timeout)
        Edge(((636.0, 28.0), (636.0, ret_y), (-636.0, ret_y), (-636.0, 28.0)), "main"),
        # LAST-ACK -> CLOSED (joins return rail)
        Edge(((428.0, 176.0), (428.0, ret_y)), "main"),
    )
    junctions = ((428.0, ret_y),)
    origins = (
        (-636.0, -28.0),
        (-428.0, -120.0),
        (-364.0, -158.0),
        (-256.0, -28.0),
        (-364.0, 136.0),
        (-156.0, 0.0),
        (-184.0, -28.0),
        (24.0, -32.0),
        (24.0, 32.0),
        (284.0, -148.0),
        (220.0, -120.0),
        (220.0, -176.0),
        (492.0, -148.0),
        (492.0, 0.0),
        (284.0, 148.0),
        (636.0, 28.0),
        (428.0, 176.0),
    )
    return Layout(
        nodes=nodes,
        edges=edges,
        junctions=junctions,
        origins=origins,
        active_origins=((-572.0, 0.0), (-364.0, 158.0)),
        bounds=Rect(-700.0, top_y, 1400.0, ret_y - top_y),
    )


def portrait_layout() -> Layout:
    """Vertical three-column RFC 793 state diagram matching Figure 6 orientation."""
    centers: dict[str, tuple[float, float]] = {
        "CLOSED": (0.0, -490.0),
        "LISTEN": (-210.0, -340.0),
        "SYN-SENT": (210.0, -340.0),
        "SYN-RCVD": (0.0, -190.0),
        "ESTABLISHED": (0.0, -30.0),
        "FIN-WAIT-1": (-210.0, 130.0),
        "CLOSE-WAIT": (210.0, 130.0),
        "FIN-WAIT-2": (-210.0, 290.0),
        "CLOSING": (0.0, 290.0),
        "LAST-ACK": (210.0, 290.0),
        "TIME-WAIT": (0.0, 450.0),
    }
    nodes = {k: node_rect(k, x, y) for k, (x, y) in centers.items()}

    left_x = -336.0
    right_x = 336.0
    top_y = -548.0
    edges = (
        # CLOSED -> LISTEN (passive open)
        Edge(((-64.0, -490.0), (-210.0, -490.0), (-210.0, -368.0)), "quiet"),
        # CLOSED -> SYN-SENT (active open, three-way handshake)
        Edge(((64.0, -490.0), (210.0, -490.0), (210.0, -368.0)), "active"),
        # LISTEN -> SYN-SENT (SEND)
        Edge(((-146.0, -340.0), (146.0, -340.0)), "quiet"),
        # LISTEN -> SYN-RCVD (receive SYN)
        Edge(((-224.0, -312.0), (-224.0, -190.0), (-64.0, -190.0)), "quiet"),
        # SYN-RCVD -> LISTEN (receive RST)
        Edge(((-32.0, -218.0), (-32.0, -258.0), (-196.0, -258.0), (-196.0, -312.0)), "dashed"),
        # SYN-SENT -> SYN-RCVD (simultaneous open)
        Edge(((196.0, -312.0), (196.0, -190.0), (64.0, -190.0)), "quiet"),
        # SYN-SENT -> ESTABLISHED (receive SYN+ACK, three-way handshake)
        Edge(((224.0, -312.0), (224.0, -30.0), (76.0, -30.0)), "active"),
        # SYN-RCVD -> ESTABLISHED (receive ACK)
        Edge(((0.0, -162.0), (0.0, -62.0)), "main"),
        # SYN-RCVD -> FIN-WAIT-1 (CLOSE)
        Edge(((-38.0, -162.0), (-38.0, -116.0), (-236.0, -116.0), (-236.0, 102.0)), "quiet"),
        # ESTABLISHED -> FIN-WAIT-1 (active close)
        Edge(((-38.0, 2.0), (-38.0, 58.0), (-184.0, 58.0), (-184.0, 102.0)), "main"),
        # ESTABLISHED -> CLOSE-WAIT (passive close)
        Edge(((38.0, 2.0), (38.0, 58.0), (210.0, 58.0), (210.0, 102.0)), "main"),
        # FIN-WAIT-1 -> FIN-WAIT-2 (receive ACK of FIN)
        Edge(((-210.0, 158.0), (-210.0, 262.0)), "main"),
        # FIN-WAIT-1 -> CLOSING (simultaneous close)
        Edge(((-146.0, 130.0), (0.0, 130.0), (0.0, 262.0)), "quiet"),
        # FIN-WAIT-1 -> TIME-WAIT (receive FIN+ACK)
        Edge(((-274.0, 130.0), (left_x, 130.0), (left_x, 464.0), (-64.0, 464.0)), "quiet"),
        # FIN-WAIT-2 -> TIME-WAIT (receive FIN)
        Edge(((-210.0, 318.0), (-210.0, 436.0), (-64.0, 436.0)), "main"),
        # CLOSING -> TIME-WAIT (receive ACK of FIN)
        Edge(((0.0, 318.0), (0.0, 422.0)), "quiet"),
        # CLOSE-WAIT -> LAST-ACK (CLOSE)
        Edge(((210.0, 158.0), (210.0, 262.0)), "main"),
        # TIME-WAIT -> CLOSED (2 MSL timeout)
        Edge(
            ((64.0, 450.0), (right_x, 450.0), (right_x, top_y), (0.0, top_y), (0.0, -518.0)),
            "main",
        ),
        # LAST-ACK -> CLOSED (joins return rail)
        Edge(((274.0, 290.0), (right_x, 290.0)), "main"),
    )
    junctions = ((right_x, 290.0),)
    origins = (
        (-64.0, -490.0),
        (-146.0, -340.0),
        (-224.0, -312.0),
        (-32.0, -218.0),
        (196.0, -312.0),
        (0.0, -162.0),
        (-38.0, -162.0),
        (-38.0, 2.0),
        (38.0, 2.0),
        (-210.0, 158.0),
        (-146.0, 130.0),
        (-274.0, 130.0),
        (-210.0, 318.0),
        (0.0, 318.0),
        (210.0, 158.0),
        (64.0, 450.0),
        (274.0, 290.0),
    )
    return Layout(
        nodes=nodes,
        edges=edges,
        junctions=junctions,
        origins=origins,
        active_origins=((64.0, -490.0), (224.0, -312.0)),
        bounds=Rect(left_x, top_y, right_x - left_x, 478.0 - top_y),
    )


def draw_layout(s: Canvas, layout: Layout) -> None:
    """Draw edges, boxes, interior rules, ports, and the active handshake path."""
    quiet_lines, quiet_arrows = P(), P()
    main_lines, main_arrows = P(), P()
    dashed_lines, dashed_arrows = P(), P()
    active_lines, active_arrows = P(), P()

    for edge in layout.edges:
        # Stub edges merging into the return rail end at a junction dot with no arrowhead.
        if len(edge.pts) == 2 and edge.pts[-1] in layout.junctions:
            target = main_lines if edge.kind == "main" else quiet_lines
            target.M(edge.pts[0][0], edge.pts[0][1]).L(edge.pts[1][0], edge.pts[1][1])
            continue
        if edge.kind == "active":
            add_ortho_arrow(
                active_lines, active_arrows, edge.pts, fillet=13.0, arrow_len=10.5, arrow_w=7.0
            )
        elif edge.kind == "main":
            add_ortho_arrow(
                main_lines, main_arrows, edge.pts, fillet=FILLET, arrow_len=8.5, arrow_w=5.8
            )
        elif edge.kind == "dashed":
            add_ortho_arrow(
                dashed_lines, dashed_arrows, edge.pts, fillet=FILLET, arrow_len=8.0, arrow_w=5.4
            )
        else:
            add_ortho_arrow(
                quiet_lines, quiet_arrows, edge.pts, fillet=FILLET, arrow_len=8.0, arrow_w=5.4
            )

    box_fills = P()
    std_boxes, term_outer, term_inner, syn_box, hub_outer, hub_inner = (
        P(),
        P(),
        P(),
        P(),
        P(),
        P(),
    )
    std_bars, std_divs = P(), P()
    active_bars, active_divs = P(), P()
    hub_bars, hub_divs = P(), P()

    for name, r in layout.nodes.items():
        box_fills.rrect(r.x, r.y, r.w, r.h, BR)
        if name in HUB_NODES:
            hub_outer.rrect(r.x, r.y, r.w, r.h, BR)
            hub_inner.rrect(r.x + 5, r.y + 5, r.w - 10, r.h - 10, 2.5)
        elif name == "SYN-SENT":
            syn_box.rrect(r.x, r.y, r.w, r.h, BR)
        elif name in TERM_NODES:
            term_outer.rrect(r.x, r.y, r.w, r.h, BR)
            term_inner.rrect(r.x + 5, r.y + 5, r.w - 10, r.h - 10, 2.5)
        else:
            std_boxes.rrect(r.x, r.y, r.w, r.h, BR)

        # Centered bar scaled to each state name's length above a quiet compartment rule.
        pad = 14.0
        bar_y = r.y + r.h * 0.36
        div_y = r.y + r.h * 0.62
        bar_w = min(r.w - 2 * pad - 8.0, LABEL_LEN[name] * 6.8)
        cx = r.x + r.w / 2
        if name in HUB_NODES:
            hub_bars.M(cx - bar_w / 2, bar_y).H(cx + bar_w / 2)
            hub_divs.M(r.x + pad, div_y).H(r.x1 - pad)
        elif name == "SYN-SENT":
            active_bars.M(cx - bar_w / 2, bar_y).H(cx + bar_w / 2)
            active_divs.M(r.x + pad, div_y).H(r.x1 - pad)
        else:
            std_bars.M(cx - bar_w / 2, bar_y).H(cx + bar_w / 2)
            std_divs.M(r.x + pad, div_y).H(r.x1 - pad)

    s.stroke(quiet_lines, QUIET_LINE, 1.5, cap="butt", join="round")
    s.stroke(dashed_lines, QUIET_LINE, 1.4, cap="butt", join="round", dash=(6, 5))
    s.stroke(main_lines, UI_ALT, 1.85, cap="butt", join="round")
    s.fill(quiet_arrows, QUIET_LINE)
    s.fill(dashed_arrows, QUIET_LINE)
    s.fill(main_arrows, UI_ALT)

    s.fill(box_fills, BG)
    s.stroke(std_boxes, UI_ALT, 1.55, join="round")
    s.stroke(term_outer, UI_ALT, 1.9, join="round")
    s.stroke(term_inner, UI, 1.0, join="round")
    s.stroke(std_divs, RULE_INK, 1.0, cap="round")
    s.stroke(std_bars, BAR_INK, 1.4, cap="round")

    # Active handshake path and endpoint boxes layered above the surrounding structure.
    s.stroke(active_lines, ACCENT, 2.9, cap="butt", join="round")
    s.fill(active_arrows, ACCENT)
    s.stroke(syn_box, SYN_INK, 2.0, join="round")
    s.stroke(active_divs, RULE_INK, 1.0, cap="round")
    s.stroke(active_bars, SYN_INK, 1.5, cap="round")
    s.stroke(hub_outer, ACCENT, 2.5, join="round")
    s.stroke(hub_inner, ACCENT_3, 1.1, join="round")
    s.stroke(hub_divs, RULE_INK, 1.0, cap="round")
    s.stroke(hub_bars, ACCENT, 1.6, cap="round")

    s.fill(P().dots(layout.origins, 2.4), UI_ALT)
    s.fill(P().dots(layout.junctions, 3.4), UI_ALT)
    s.fill(P().dots(layout.active_origins, 3.6), ACCENT)


LANDSCAPE = landscape_layout()
PORTRAIT = portrait_layout()


@design(aspects="any")
def draw(s: Canvas) -> None:
    layout = LANDSCAPE if s.landscape else PORTRAIT
    # Landscape stays low and horizontal; portrait sits slightly above the bottom dock.
    c = s.pick(landscape=(0.5, 0.55), portrait=(0.5, 0.47))

    avail_w = s.w - (180.0 if s.landscape else 140.0)
    avail_h = s.h - (220.0 if s.landscape else 240.0)
    scale = min(1.0, avail_w / layout.bounds.w, avail_h / layout.bounds.h)
    offset = layout.bounds.center

    with s.pattern(GRID_PITCH, GRID_PITCH) as pat:
        pat.fill(P().circle((GRID_PITCH / 2, GRID_PITCH / 2), 1.3), GRID_DOT)
    s.fill(P().rect(0, 0, s.w, s.h), pat.ref)

    pad = 12.0
    bw, bh = layout.bounds.w * scale + 2 * pad, layout.bounds.h * scale + 2 * pad
    extent = Rect(-bw / 2, -bh / 2, bw, bh)
    m = Affine.scale(scale) @ Affine.translate(-offset.x, -offset.y)
    with s.motif(c, extent), s.group(transform=m):
        draw_layout(s, layout)
