"""Small CPU renderer: the drawn bow, its shot and Unicode Braille.

No terminal I/O or dependencies live here. The mark is rasterized into a bounded
2 × 4 dot grid; the view owns colors and writes the resulting cells.
"""

from dataclasses import dataclass
from functools import lru_cache
import math

FRAME_SECONDS = 1 / 30
# Trace the limbs, pull the string, shoot across the screen, draw again, one highlight.
OPENING_SECONDS = 2.8
TRACE_SECONDS = .5
SHOT_AT = 1.2
REARM_AT = 1.7
WAKE_SECONDS = .9
GLINT_AT = 2.3
MAX_COLUMNS, MAX_ROWS = 36, 16
MAX_TRAIL = 240  # Extra columns to the right of the mark, crossed by the arrow.
DOT_BITS = ((1, 8), (2, 16), (4, 32), (64, 128))
DIM, LIT, BRIGHT = 2, 9, 14
SEGMENTS = 20
ARROW_LENGTH, NOCK = 1.94, -.94
HEAD_LENGTH, HEAD_SLOPE = .36, .6

# Pixel letters, 5 × 6; two pixel rows share one terminal row through half blocks.
LETTERS = {
    'C': ('.####', '#....', '#....', '#....', '#....', '.####'),
    'E': ('#####', '#....', '####.', '#....', '#....', '#####'),
    'N': ('#...#', '##..#', '#.#.#', '#.#.#', '#..##', '#...#'),
    'T': ('#####', '..#..', '..#..', '..#..', '..#..', '..#..'),
    'A': ('.###.', '#...#', '#...#', '#####', '#...#', '#...#'),
    'U': ('#...#', '#...#', '#...#', '#...#', '#...#', '.###.'),
    'R': ('####.', '#...#', '#...#', '####.', '#..#.', '#...#'),
}
LETTER_WIDTH, LETTER_GAP, LETTER_ROWS = 5, 2, 3


@lru_cache(maxsize=None)
def block_letter(letter):
    """Three rows of half blocks for one letter of the wordmark."""
    pixels = LETTERS[letter]
    return tuple(''.join(' ▀▄█'[(top == '#') + 2 * (bottom == '#')] for top, bottom in zip(pixels[row], pixels[row + 1]))
                 for row in range(0, 6, 2))


def clamp(value):
    return max(0.0, min(1.0, value))


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def settle_out(t):
    return 1 - (1 - clamp(t)) ** 3


@dataclass(frozen=True)
class Pose:
    """What the bow is doing at one instant; the defaults are the resting mark."""
    pull: float = 1.0    # 0 is the relaxed string, 1 fully drawn; negative while it recoils.
    arrow: float = 1.0   # Visible fraction of the arrow.
    flight: float = 0.0  # 0..1 of the way out of the stage.
    wake: float = 0.0    # Density of the trail left by the shot.
    trace: float = 1.0   # Limbs drawn from the grip to the tips.
    glint: float = None  # Position of the passing highlight.
    tense: bool = False


def pose_at(seconds):
    if seconds >= OPENING_SECONDS:
        return Pose()
    flight = 0.0
    if seconds < SHOT_AT:
        pull, arrow = smooth((seconds - .4) / .65), smooth((seconds - .35) / .4)
    elif seconds < REARM_AT:
        since, arrow = seconds - SHOT_AT, 1.0
        flight = (since / .24) ** 1.5
        pull = (1 - since / .05 if since < .05 else
                -.26 * math.exp(-7 * (since - .05)) * math.cos(38 * (since - .05)))
    else:
        pull, arrow = settle_out((seconds - REARM_AT) / .7), settle_out((seconds - REARM_AT) / .6)
    return Pose(pull=pull, arrow=arrow, flight=flight,
                wake=clamp(1 - (seconds - SHOT_AT) / WAKE_SECONDS) if seconds >= SHOT_AT else 0.0,
                trace=smooth(seconds / TRACE_SECONDS),
                glint=-1.4 + 2.9 * (seconds - GLINT_AT) / .5 if seconds > GLINT_AT else None,
                tense=1.0 < seconds < SHOT_AT)


def limb(pull):
    """Centre line of one limb, from the grip to the tip; the other limb mirrors it."""
    control = ((.31, .13), (.37, .56), (.13 - .06 * pull, .82), (-.1 - .3 * pull, .97 - .09 * pull))
    points = []
    for step in range(SEGMENTS + 1):
        t = step / SEGMENTS
        u = 1 - t
        weights = (u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3)
        points.append(tuple(sum(w * point[axis] for w, point in zip(weights, control)) for axis in (0, 1)))
    return points


@dataclass(frozen=True)
class Cell:
    glyph: str
    shade: int = 0
    accent: bool = False


def rasterize(columns, rows, pose, trail=0):
    """Lit dots as {(x, y): (shade, accent)}. Human judgment is silver, AI execution green."""
    width, half = columns * 2, rows * 2
    stage = width + trail * 2
    scale = max(.5, min((min(width, half * 2.25) - 3) / 1.98, (half * 2 - 3) / 1.82))

    def column(x):
        return (x - .03) * scale + (width - 1) / 2

    def world(i):
        return (i - (width - 1) / 2) / scale + .03

    def span(left, right):
        return range(max(0, math.ceil(column(left))), min(stage - 1, math.floor(column(right))) + 1)

    dots = {}

    def mirrored(i, r, shade):
        dots[i, half - 1 - r] = shade, False
        dots[i, half + r] = shade, True

    points = limb(pose.pull)
    tip_x, tip_y = points[-1]
    nock = tip_x + (NOCK - tip_x) * max(0.0, pose.pull) - .35 * min(0.0, pose.pull)
    # The string appears once both limbs are traced.
    if pose.trace > .98:
        reach = .56 / scale * math.hypot(tip_x - nock, tip_y) / tip_y
        for r in range(half):
            distance = (r + .5) / scale
            if distance >= tip_y:
                break
            x = nock + (tip_x - nock) * distance / tip_y
            for i in span(x - reach, x + reach):
                mirrored(i, r, LIT if pose.tense else DIM)
    # Only the dots around each segment are measured; both limbs share the result.
    nearest = {}
    for step, ((ax, ay), (bx, by)) in enumerate(zip(points, points[1:])):
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        margin = max(.105 * (1 - step / SEGMENTS) ** .7 + .026, .8 / scale)
        top = max(0, math.ceil((min(ay, by) - margin) * scale - .5))
        bottom = min(half - 1, math.floor((max(ay, by) + margin) * scale - .5))
        for i in span(min(ax, bx) - margin, max(ax, bx) + margin):
            x = world(i) - ax
            for r in range(top, bottom + 1):
                y = (r + .5) / scale - ay
                along = clamp((x * dx + y * dy) / length)
                ex, ey = x - along * dx, y - along * dy
                distance = math.hypot(ex, ey)
                if distance < nearest.get((i, r), (math.inf,))[0]:
                    nearest[i, r] = distance, (step + along) / SEGMENTS, ex * dy - ey * dx > 0
    for (i, r), (distance, at, outer) in nearest.items():
        band = max(.105 * (1 - at) ** .7 + .026, .8 / scale)
        if distance > band or (pose.trace < 1 and at >= pose.trace) or (r + .5) / scale <= .1:
            continue
        shade = BRIGHT if outer and distance > band * .3 else DIM if not outer and distance > band * .45 else LIT
        if pose.trace < 1 and pose.trace - at < .12:
            shade = BRIGHT  # The bright point that draws the limb.
        mirrored(i, r, shade)

    edge = world(stage)
    tail = nock + pose.flight * (edge + 1.2)
    head = tail + ARROW_LENGTH * pose.arrow
    shaft = [r for r in range(half) if (r + .5) / scale <= max(.026, .62 / scale)]
    if pose.wake > 0:
        for i in span(.4, min(tail, edge)):
            for r in shaft:
                for y in (half - 1 - r, half + r):
                    if ((i * 7 + y * 13) % 17) / 17 < pose.wake * 1.25 - .4 * world(i) / edge:
                        dots[i, y] = LIT if pose.wake > .6 else DIM, True
    if pose.arrow > .02:
        if pose.arrow > .5:
            for i in span(head - HEAD_LENGTH, head):
                for r in range(half):
                    distance = (r + .5) / scale
                    if distance > (head - world(i)) * HEAD_SLOPE:
                        break
                    for y in (half - 1 - r, half + r):
                        dots[i, y] = BRIGHT if distance < .07 else LIT, True
        for i in span(tail, head - .1):
            for r in shaft:
                for y in (half - 1 - r, half + r):
                    dots[i, y] = BRIGHT, True
    if pose.glint is not None:
        for (i, y), (_, accent) in dots.items():
            if abs(world(i) + .4 * (y - half + .5) / scale - pose.glint) < .16:
                dots[i, y] = BRIGHT, accent
    return dots


@lru_cache(maxsize=4)
def flat_symbol(columns, rows, ascii_only=False):
    """Static block/ASCII fallback derived from the same dots."""
    halves = {}
    for (x, y), (_, accent) in rasterize(columns, rows, Pose()).items():
        key = x // 2, y // 2
        halves[key] = halves.get(key, 0) + (1 if accent else -1)
    lines = []
    for row in range(rows):
        line = []
        for col in range(columns):
            top, bottom = (halves.get((col, row * 2 + offset)) for offset in (0, 1))
            lit = (top is not None) + 2 * (bottom is not None)
            glyph = '#' if ascii_only and lit else ' ▀▄█'[lit]
            line.append(Cell(glyph, LIT, bool(lit) and (top or 0) + (bottom or 0) >= 0))
        lines.append(tuple(line))
    return tuple(lines)


class Renderer:
    def frame(self, columns, rows, progress=1.0, trail=0):
        """progress covers the whole opening; trail adds columns for the arrow to cross."""
        if not (1 <= columns <= MAX_COLUMNS and 1 <= rows <= MAX_ROWS and 0 <= trail <= MAX_TRAIL):
            raise ValueError('Graphic stage exceeds the bounded renderer.')
        dots = rasterize(columns, rows, pose_at(clamp(progress) * OPENING_SECONDS), trail)
        cells = {}
        for (x, y), (shade, accent) in dots.items():
            cell = cells.setdefault((x // 2, y // 4), [0, 0, 0, 0])
            cell[0] |= DOT_BITS[y % 4][x % 2]
            cell[1] += shade
            cell[2] += 1
            cell[3] += accent
        blank = Cell(' ')
        return tuple(tuple(
            Cell(chr(0x2800 + cell[0]), round(cell[1] / cell[2]), cell[3] * 2 >= cell[2])
            if (cell := cells.get((col, row))) else blank
            for col in range(columns + trail)) for row in range(rows))


class WelcomeAnimation:
    """Visible-time clock; hidden panes pause and idle poses stop rendering."""
    opening_played = False  # Set by the startup screen once the user has watched the opening there.

    def __init__(self):
        self.renderer = Renderer()
        self.elapsed = OPENING_SECONDS if WelcomeAnimation.opening_played else 0.0
        self.previous = None
        self.cached_key = None
        self.cached_frame = None
        self.active = False

    def pause(self):
        self.previous = None
        self.active = False

    def settle(self):
        """Skip to the final pose, e.g. when the opening already played on the previous screen."""
        self.elapsed = OPENING_SECONDS
        self.pause()

    def staged(self, start, duration=0.0):
        """0..1 progress of an accompanying element; 1 whenever the mark is not moving."""
        if not self.active:
            return 1.0
        return 1.0 if duration <= 0 and self.elapsed >= start else 0.0 if duration <= 0 else smooth((self.elapsed - start) / duration)

    def replay(self):
        self.elapsed = 0.0
        self.previous = None
        self.cached_key = None

    def frame(self, columns, rows, now, reduced=False, editing=False, trail=0):
        if reduced or editing:
            self.pause()
            if editing:
                self.elapsed = OPENING_SECONDS
            progress = 1.0
        else:
            if self.previous is not None:
                self.elapsed = min(OPENING_SECONDS, self.elapsed + max(0, now - self.previous))
            self.previous = now
            progress = self.elapsed / OPENING_SECONDS
            self.active = self.elapsed < OPENING_SECONDS
        trail = trail if progress < 1 else 0  # Only the shot leaves the mark's own box.
        key = (columns, rows, trail, int(round(progress * OPENING_SECONDS / FRAME_SECONDS)))
        if key != self.cached_key:
            sampled_progress = min(1.0, key[3] * FRAME_SECONDS / OPENING_SECONDS)
            self.cached_frame = self.renderer.frame(columns, rows, sampled_progress, trail=trail)
            self.cached_key = key
        return self.cached_frame
