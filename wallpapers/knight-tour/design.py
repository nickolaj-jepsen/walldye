"""A closed knight's tour through the square centers, its route in four steps of brightness."""

import math

from walldye import ACCENT, BG, UI, UI_HI, Canvas, P, Rng, cached, design, mix, ramp

N = 8
SIDE = 768  # board side in canvas units; the cell is SIDE / N
CELL = SIDE / N
MOVES = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
START = (2, 2)  # a middle square; the retries below cover the closures the rule misses
TRIES = 500
GAP = 5.0  # background left where one leg of the route passes under another
ACCENT_GAP = 9.0  # wider, so the closing move reads as passing over the legs it crosses
BEAD = 5.0  # radius of the dot on each square
HEAD = 18  # length of the arrowhead on the closing move
SHADE = mix(BG, UI, 0.45)  # the dark squares
# Four wide steps, not a ramp: the first quarter just above the checker, the last at UI_HI.
BANDS = ramp(mix(BG, UI, 0.75), UI_HI, 4)

type Spot = tuple[float, float]


def exits(n: int, square: tuple[int, int], seen: set[tuple[int, int]]) -> int:
    """How many unvisited squares a knight on `square` can move to on an n x n board."""
    x, y = square
    return sum(
        1
        for dx, dy in MOVES
        if 0 <= x + dx < n and 0 <= y + dy < n and (x + dx, y + dy) not in seen
    )


def attached(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """Whether two squares are a knight's move apart."""
    return (abs(a[0] - b[0]), abs(a[1] - b[1])) in ((1, 2), (2, 1))


def crossing(a: Spot, b: Spot, c: Spot, d: Spot) -> float | None:
    """The fraction along a->b at which it crosses c->d, or None when they do not cross away
    from every end."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if den == 0:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
    return t if 0 < t < 1 and 0 < u < 1 else None


def crossed(route: tuple[tuple[int, int], ...], i: int) -> int:
    """How many other moves of the closed `route` the move starting at square `i` crosses."""
    n = len(route)
    a, b = route[i], route[(i + 1) % n]
    return sum(
        1
        for j in range(n)
        if j not in (i, (i - 1) % n, (i + 1) % n)
        and crossing(a, b, route[j], route[(j + 1) % n]) is not None
    )


def fewest_crossed(route: tuple[tuple[int, int], ...]) -> int:
    """The index of the move that crosses the fewest other moves, the earlier move on a tie."""
    best = len(route) + 1
    best_i = 0
    for i in range(len(route)):
        count = crossed(route, i)
        if count < best:
            best, best_i = count, i
    return best_i


@cached
def tour(rng: Rng, n: int) -> tuple[tuple[int, int], ...]:
    """A closed knight's tour of an n x n board as (column, row) squares in visit order, rotated
    so that the move left for last crosses the fewest other moves. From `START`, each step takes
    the unvisited square with the fewest onward exits, ties broken at random, and the stream
    keeps going until the route ends a knight's move from where it began. Raises RuntimeError
    when no route closes in TRIES passes."""
    for _ in range(TRIES):
        seen = {START}
        route = [START]
        x, y = START
        while len(route) < n * n:
            options = [
                (exits(n, (x + dx, y + dy), seen), x + dx, y + dy)
                for dx, dy in MOVES
                if 0 <= x + dx < n and 0 <= y + dy < n and (x + dx, y + dy) not in seen
            ]
            if not options:
                break
            fewest = min(count for count, _, _ in options)
            ties = [sq for count, *sq in options if count == fewest]
            x, y = rng.choice(ties)
            seen.add((x, y))
            route.append((x, y))
        if len(route) == n * n and attached(route[-1], route[0]):
            k = fewest_crossed(tuple(route)) + 1
            return tuple(route[k:] + route[:k])
    raise RuntimeError(f"no closed tour found in {TRIES} passes")


def spans(
    a: Spot, b: Spot, others: list[tuple[Spot, Spot]], gap: float
) -> list[tuple[float, float]]:
    """The fractions of the segment a->b that pass under one of `others`, each widened by half
    of `gap`, since a hidden line ends at the edge of the one in front."""
    half = gap / 2 / math.hypot(b[0] - a[0], b[1] - a[1])
    return [(t - half, t + half) for c, d in others if (t := crossing(a, b, c, d)) is not None]


def along(a: Spot, b: Spot, t: float) -> Spot:
    """The point a fraction t of the way from `a` to `b`."""
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


@design(aspects="any")
def draw(s: Canvas) -> None:
    route = tour(s.rng(1), N)
    c = s.pick(landscape=(0.60, 0.44), portrait=(0.5, 0.38))
    x0, y0 = c - (SIDE / 2, SIDE / 2)

    def at(sq: tuple[int, int]) -> tuple[float, float]:
        return (x0 + (sq[0] + 0.5) * CELL, y0 + (sq[1] + 0.5) * CELL)

    dark = P()
    for i in range(N):
        for j in range(N):
            if (i + j) % 2 == 0:
                dark.rect(x0 + i * CELL, y0 + j * CELL, CELL, CELL)
    s.fill(dark, SHADE)
    s.stroke(P().rect(x0, y0, SIDE, SIDE), UI, 1.2)

    pts = [at(sq) for sq in route]
    closing = (pts[-1], pts[0])
    quarter = len(pts) // len(BANDS)
    with s.buckets(
        BANDS, "stroke", stroke_width=1.85, stroke_linecap="butt", stroke_linejoin="round"
    ) as weave:
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            under = [(pts[j], pts[j + 1]) for j in range(i + 1, len(pts) - 1)]
            cuts = spans(a, b, under, GAP) + spans(a, b, [closing], ACCENT_GAP)
            cut = 0.0
            band = weave[min(i // quarter, len(BANDS) - 1)]
            for lo, hi in sorted(cuts):
                lo = min(max(lo, 0.0), 1.0)
                if lo > cut:
                    band.M(along(a, b, cut)).L(along(a, b, lo))
                cut = max(cut, hi)
            if cut < 1:
                band.M(along(a, b, cut)).L(b)

    # The bead takes its band's tone, so the marks climb with the route too.
    with s.buckets(BANDS, "fill") as beads:
        for i, p in enumerate(pts):
            beads[min(i // quarter, len(BANDS) - 1)].circle(p, BEAD)

    length = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
    ux, uy = (pts[0][0] - pts[-1][0]) / length, (pts[0][1] - pts[-1][1]) / length
    base = (pts[0][0] - ux * HEAD, pts[0][1] - uy * HEAD)
    s.stroke(P().M(pts[-1]).L((base[0] + ux, base[1] + uy)), ACCENT, 3.8, cap="round")
    s.fill(P().arrowhead(pts[0], HEAD, rad=math.atan2(uy, ux)), ACCENT)
