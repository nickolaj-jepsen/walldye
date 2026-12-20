"""One-triode regenerative radio receiver schematic on a dotted drafting grid."""

import math
from dataclasses import dataclass

from walldye import (
    ACCENT,
    ACCENT_3,
    BG,
    BG_ALT,
    UI_ALT,
    UI_HI,
    Canvas,
    P,
    Params,
    Path,
    Rect,
    Vec,
    design,
    mix,
)
from walldye.geom import Affine

# All schematic geometry lives on this pitch lattice before scaling onto the canvas.
PITCH = 40
BOUNDS = Rect(80, 100, 1200, 640)
LANDSCAPE_SCALE = 1.0
PORTRAIT_MARGIN = 64
EDGE_MARGIN = 112
GND_Y = 680
PART_COLOR = mix(UI_ALT, UI_HI, 0.65)
DOT_R = 4.5
ARROW_LEN = 12.0
ARROW_W = 8.5


@dataclass(frozen=True)
class Schematic:
    """Geometry buckets for the receiver schematic in local schematic units."""

    wires: Path
    parts: Path
    electrodes: Path
    cores: Path
    tube_mask: Path
    feedback: Path
    fb_arrows: Path
    coupling: Path
    coupling_arrows: Path
    part_arrows: Path
    dots: list[tuple[float, float]]


def _resistor(body: Path, wire: Path, a: Vec, b: Vec, size: float = 64, amp: float = 9) -> None:
    """Six-half-wave zigzag resistor centered between a and b."""
    u = (b - a).unit()
    t0 = (abs(b - a) - size) / 2
    zig = [a + u * (t0 + size * (2 * k + 1) / 12) + u.perp() * amp * (-1) ** k for k in range(6)]
    body.poly([a + u * t0, *zig, a + u * (t0 + size)])
    wire.poly([a, a + u * t0]).poly([a + u * (t0 + size), b])


def _capacitor(body: Path, wire: Path, a: Vec, b: Vec, gap: float = 12, plate: float = 36) -> None:
    """Parallel-plate capacitor centered between a and b."""
    u = (b - a).unit()
    t0, t1 = (abs(b - a) - gap) / 2, (abs(b - a) + gap) / 2
    wire.poly([a, a + u * t0]).poly([a + u * t1, b])
    for t in (t0, t1):
        c = a + u * t
        body.poly([c - u.perp() * (plate / 2), c + u.perp() * (plate / 2)])


def _variable_capacitor(
    body: Path,
    arrows: Path,
    wire: Path,
    a: Vec,
    b: Vec,
    gap: float = 14,
    plate: float = 50,
) -> None:
    """Parallel-plate capacitor with a diagonal adjustment arrow."""
    _capacitor(body, wire, a, b, gap=gap, plate=plate)
    c = (a + b) * 0.5
    tail = c + Vec(-36, 36)
    tip = c + Vec(38, -38)
    body.M(tail).L(c + Vec(30, -30))
    arrows.arrowhead(tip, ARROW_LEN, deg=-45, width=ARROW_W)


def _coil(
    body: Path,
    x: float,
    y0: float,
    turns: int,
    step: float = 40,
    bulge_right: bool = False,
) -> None:
    """Vertical inductor of semicircular loops descending from (x, y0)."""
    r = step / 2
    body.M(x, y0)
    for k in range(turns):
        body.A(r, r, 0, False, bulge_right, x, y0 + (k + 1) * step)


def _ground(body: Path, wire: Path, x: float, y: float, lead: float = 20) -> None:
    """Three-bar ground symbol descending from (x, y)."""
    wire.M(x, y).V(y + lead)
    for k, half in enumerate((18, 11, 5)):
        body.M(x - half, y + lead + 8 * k).H(x + half)


def _antenna(body: Path, wire: Path, x: float, y_top: float, y_end: float) -> None:
    """Inverted-triangle aerial crown above a vertical mast lead."""
    wire.M(x, y_top).V(y_end)
    body.M(x - 28, y_top).H(x + 28)
    body.M(x - 28, y_top).L(x, y_top + 48).L(x + 28, y_top)


def _triode(sc: Schematic, cx: float, cy: float, r: float = 88) -> tuple[Vec, Vec, Vec]:
    """Vacuum-tube triode envelope with plate, dashed grid, and cathode bar.

    Returns the (plate, grid, cathode) connection points on the envelope.
    """
    sc.tube_mask.circle((cx, cy), r)
    sc.parts.circle((cx, cy), r)

    # Control grid: five heavier horizontal dashes aligned with the left grid lead.
    gx0 = cx - 48
    sc.wires.M(cx - r, cy).H(gx0)
    for k in range(5):
        sx = gx0 + k * 21
        sc.electrodes.M(sx, cy).H(sx + 12)

    # Plate (anode): solid horizontal bar near top, carrying the feedback node.
    py = cy - 42
    sc.feedback.M(cx - 44, py).H(cx + 44)
    sc.feedback.M(cx, py).V(cy - r)

    # Indirectly heated cathode bar with shallow downward lips.
    ky = cy + 40
    sc.electrodes.M(cx - 32, ky + 10).V(ky).H(cx + 32).V(ky + 10)
    sc.wires.M(cx, ky).V(cy + r)

    return Vec(cx, cy - r), Vec(cx - r, cy), Vec(cx, cy + r)


def _headphones(body: Path, wire: Path, x_bus: float, cy: float) -> tuple[float, float]:
    """Double-earcup vintage headset mounted to the right of x_bus."""
    y_top, y_bot = cy - 52, cy + 52
    ear_x = x_bus + 48
    cup_r = 24
    wire.M(x_bus, y_top).H(ear_x)
    wire.M(x_bus, y_bot).H(ear_x)
    # Earcups: vertical diaphragm face with semicircular back shell facing right.
    for ey in (y_top, y_bot):
        body.M(ear_x, ey - cup_r).V(ey + cup_r)
        body.M(ear_x, ey - cup_r).A(cup_r * 0.9, cup_r, 0, False, True, ear_x, ey + cup_r)
        body.M(ear_x + 4, ey - cup_r + 6).V(ey + cup_r - 6)
    # Headband arch joining the backs of both earcups with short yokes.
    hx = ear_x + 22
    body.M(hx, y_top).H(hx + 8)
    body.M(hx, y_bot).H(hx + 8)
    body.M(hx + 8, y_top).C(hx + 64, y_top, hx + 64, y_bot, hx + 8, y_bot)
    return y_top, y_bot


def _battery(body: Path, wire: Path, x: float, y0: float, y1: float) -> None:
    """Three-cell DC supply stack between y0 (top) and y1 (bottom)."""
    mid = (y0 + y1) / 2
    pitch = 16
    top = mid - 2.5 * pitch
    bot = mid + 2.5 * pitch
    wire.M(x, y0).V(top).M(x, bot).V(y1)
    for k in range(6):
        by = top + k * pitch
        half = 30 if k % 2 == 0 else 14
        body.M(x - half, by).H(x + half)


def build_schematic() -> Schematic:
    """Construct the one-triode Armstrong regenerative receiver schematic."""
    sc = Schematic(P(), P(), P(), P(), P(), P(), P(), P(), P(), P(), [])
    wires, parts, cores = sc.wires, sc.parts, sc.cores
    feedback, coupling = sc.feedback, sc.coupling

    # Antenna primary coil (left) magnetically coupled to the tuned tank coil.
    ant_x = 160
    _antenna(parts, wires, ant_x, 120, 480)
    _coil(parts, ant_x, 480, turns=3, step=40, bulge_right=True)
    wires.M(ant_x, 600).V(GND_Y)
    _ground(parts, wires, ant_x, GND_Y)

    # Core bars between antenna coil and tank coil.
    for cx in (214, 226):
        cores.M(cx, 456).V(624)

    # Tuned tank coil (5 turns) and parallel variable tuning capacitor.
    tank_x = 280
    tank_y0 = 440
    _coil(parts, tank_x, tank_y0, turns=5, step=40, bulge_right=False)
    wires.M(tank_x, 640).V(GND_Y)
    wires.M(tank_x, tank_y0).H(400)
    _variable_capacitor(parts, sc.part_arrows, wires, Vec(400, 440), Vec(400, GND_Y))

    # Grid-leak parallel RC network feeding the triode control grid.
    gl_x0, gl_x1 = 480, 600
    wires.M(400, 440).H(gl_x0)
    wires.M(gl_x0, 440).V(400).M(gl_x0, 440).V(480)
    _capacitor(parts, wires, Vec(gl_x0, 400), Vec(gl_x1, 400))
    _resistor(parts, wires, Vec(gl_x0, 480), Vec(gl_x1, 480))
    wires.M(gl_x1, 400).V(480)

    # Triode envelope at center-right; r=91 centers the ring between nearby grid dots.
    plate_pt, grid_pt, cath_pt = _triode(sc, 760, 440, r=91)
    wires.M(gl_x1, 440).H(grid_pt.x)
    wires.M(cath_pt).V(GND_Y)
    _ground(parts, wires, 760, GND_Y)

    # Common return ground rail spanning antenna, tank, cathode, bypass cap, and supply.
    out_x = 1120
    wires.M(ant_x, GND_Y).H(out_x)

    # Regenerative feedback loop: plate -> bus -> tickler coil -> coupling to tank.
    fb_y = 280
    tick_y0 = 120
    feedback.M(plate_pt).V(fb_y).H(tank_x)
    _coil(feedback, tank_x, tick_y0, turns=4, step=40, bulge_right=False)
    # Variable-coupling adjustment arrow centered through (265, 200) at -45 deg.
    tick_tail = Vec(229, 236)
    tick_tip = Vec(296, 169)
    feedback.M(tick_tail).L(tick_tip + Vec(-7, 7))
    sc.fb_arrows.arrowhead(tick_tip, ARROW_LEN, deg=-45, width=ARROW_W)

    # Coupled core bars bridging tickler and tank, broken around the feedback and tank buses.
    for cx in (310, 324):
        coupling.M(cx, 128).V(262)
        coupling.M(cx, 298).V(426)
        coupling.M(cx, 454).V(632)
    # Curved flux indicator showing feedback returning down from tickler into the tank.
    flux_ctrl, flux_end = Vec(230, 360), Vec(268, 418)
    flux_dir = flux_end - flux_ctrl
    flux_deg = math.degrees(math.atan2(flux_dir.y, flux_dir.x))
    flux_tip = flux_end + flux_dir.unit() * (ARROW_LEN - 2.0)
    coupling.M(274, 296).Q(flux_ctrl, flux_end)
    sc.coupling_arrows.arrowhead(flux_tip, ARROW_LEN, deg=flux_deg, width=ARROW_W)

    # Plate DC supply / audio output path: tickler top -> bypass cap -> headphones -> B+.
    wires.M(tank_x, tick_y0).H(out_x)

    # RF bypass capacitor grounding radio frequencies before the headphones.
    bypass_x = 960
    wires.M(bypass_x, tick_y0).V(360)
    _capacitor(parts, wires, Vec(bypass_x, 360), Vec(bypass_x, 440))
    wires.M(bypass_x, 440).V(GND_Y)

    # Headphones in series with the three-cell plate supply battery.
    hp_top, hp_bot = _headphones(parts, wires, out_x, 340)
    wires.M(out_x, tick_y0).V(hp_top)
    wires.M(out_x, hp_bot).V(480)
    _battery(parts, wires, out_x, 480, GND_Y)

    # Junction dots at T-connections.
    sc.dots.extend(
        [
            (ant_x, GND_Y),
            (tank_x, GND_Y),
            (400, 440),
            (400, GND_Y),
            (gl_x0, 440),
            (gl_x1, 440),
            (760, GND_Y),
            (bypass_x, tick_y0),
            (bypass_x, GND_Y),
        ]
    )
    return sc


@design(aspects="any")
def draw(s: Canvas[Params]) -> None:
    scale = LANDSCAPE_SCALE if s.landscape else (s.w - 2 * PORTRAIT_MARGIN) / BOUNDS.w
    step = PITCH * scale

    # Full-bleed dotted drafting grid anchored independently of motif placement.
    with s.pattern(step, step) as pat:
        pat.fill(P().circle((step / 2, step / 2), 1.6), BG_ALT)
    s.fill(P().rect(0, 0, s.w, s.h), pat.ref)

    c = s.pick(landscape=(0.6, 0.5), portrait=(0.5, 0.44))
    if s.landscape:
        half_w = BOUNDS.w * scale / 2
        c = Vec(min(c.x, s.w - EDGE_MARGIN - half_w), c.y)

    half_w = BOUNDS.w * scale / 2
    half_h = BOUNDS.h * scale / 2
    local_origin = -BOUNDS.center * scale
    # Align schematic integer-pitch joints onto the background dot lattice.
    c = Vec(
        round((c.x + local_origin.x - step / 2) / step) * step + step / 2 - local_origin.x,
        round((c.y + local_origin.y - step / 2) / step) * step + step / 2 - local_origin.y,
    )
    extent = Rect(-half_w - 40, -half_h - 40, 2 * half_w + 80, 2 * half_h + 80)
    m = Affine.translate(*local_origin) @ Affine.scale(scale)

    sc = build_schematic()
    wire_w = 1.9 / scale
    part_w = 2.0 / scale
    elec_w = 3.2 / scale
    core_w = 1.9 / scale
    hot_w = 3.0 / scale

    with s.motif(c, extent), s.group(transform=m):
        # Knock out background dots inside the vacuum tube envelope.
        s.fill(sc.tube_mask, BG)
        s.stroke(sc.cores, UI_ALT, core_w, cap="butt")
        s.stroke(sc.coupling, ACCENT_3, 2.1 / scale, cap="butt", dash=(9, 6))
        s.fill(sc.coupling_arrows, ACCENT_3)
        s.stroke(sc.wires, UI_ALT, wire_w, cap="round", join="round")
        s.stroke(sc.parts, PART_COLOR, part_w, cap="round", join="round")
        s.fill(sc.part_arrows, PART_COLOR)
        s.stroke(sc.electrodes, PART_COLOR, elec_w, cap="butt", join="miter")
        s.fill(P().dots(sc.dots, DOT_R / scale), PART_COLOR)
        s.stroke(sc.feedback, ACCENT, hot_w, cap="butt", join="round")
        s.fill(sc.fb_arrows, ACCENT)
