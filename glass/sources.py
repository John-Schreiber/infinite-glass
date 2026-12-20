"""Where the music's numbers come from.

Every source answers the same question whenever a chord ends: what next?
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    load: float  # target intensity, 0..1
    op: str  # next P/L/R chord move
    contour: int  # arpeggio shape, 0..3
    cycles: int  # how often the rhythmic cycle repeats on this chord


class Source:
    name = ""
    wanders = True  # may ask for the same move twice, which would undo it

    def advance(self) -> None:
        """Called every beat."""

    def read(self) -> Reading:
        """Called once per chord."""
        raise NotImplementedError

    def live_load(self) -> float | None:
        """A load that keeps moving during a chord, if the source has one."""
        return None


# The original progression. It is a palindrome, and each move undoes itself,
# so it always ends on the chord where it began.
GLASS_OPS = ("L", "R", "P", "L", "L", "P", "R", "L")
GLASS_CYCLES = 4  # rhythmic cycles per chord


class Glass(Source):
    """The eight original moves; load swells mid-way and is calm back home."""

    name = "glass"
    wanders = False

    def __init__(self, seed: int = 0):
        self.position = 0

    def read(self) -> Reading:
        op = GLASS_OPS[self.position]
        self.position = (self.position + 1) % len(GLASS_OPS)
        swell = math.sin(math.pi * self.position / len(GLASS_OPS)) ** 2
        return Reading(0.25 + 0.5 * swell, op, 0, GLASS_CYCLES)


class Computer(Glass):
    """CPU use sets the load; the rest follows Glass."""

    name = "computer"

    def __init__(self, seed: int = 0):
        import psutil

        super().__init__()
        self.cpu_percent = psutil.cpu_percent
        self.cpu_percent()  # the first call only starts the measurement
        self.load = 0.25

    def advance(self) -> None:
        self.load = self.cpu_percent() / 100

    def live_load(self) -> float:
        return self.load


def digit_sum(n: int, base: int) -> int:
    total = 0
    while n:
        n, digit = divmod(n, base)
        total += digit
    return total


class ThueMorse(Source):
    """Digit sums of a chord counter: patterns inside patterns, no repeats."""

    name = "thue-morse"

    def __init__(self, seed: int = 0):
        self.n = abs(seed)

    def read(self) -> Reading:
        n = self.n
        self.n += 1
        fast, middle, slow = (digit_sum(n >> k, 2) % 2 for k in (0, 1, 3))
        return Reading(
            load=0.05 + 0.2 * fast + 0.3 * middle + 0.4 * slow,
            op="LRP"[digit_sum(n, 3) % 3],
            contour=fast + 2 * middle,
            cycles=2 + digit_sum(n // 2, 3) % 3,
        )


class Golden(Source):
    """Steps of the golden ratio and sqrt(2) around a circle.

    Always computed from the counters, so rounding errors never build up.
    """

    name = "golden"
    PHI = (math.sqrt(5) - 1) / 2
    ROOT2 = math.sqrt(2) - 1

    def __init__(self, seed: int = 0):
        self.chord = abs(seed)
        self.beat = 32 * abs(seed)

    def advance(self) -> None:
        self.beat += 1

    def live_load(self) -> float:
        turn = self.beat * self.ROOT2 / 32 % 1.0  # about 77 beats each
        return 0.5 - 0.42 * math.cos(2 * math.pi * turn)

    def read(self) -> Reading:
        self.chord += 1
        turn = self.chord * self.PHI % 1.0
        return Reading(
            load=self.live_load(),
            op="LRP"[int(turn * 3)],
            contour=int(turn * 12) % 4,
            cycles=2 + int(self.chord * self.ROOT2 % 1.0 * 3),
        )


class Lorenz(Source):
    """The Lorenz attractor: calm stretches, sudden swings."""

    name = "lorenz"
    DT = 0.012  # about 60 beats to circle one wing

    def __init__(self, seed: int = 0):
        self.p = (1.0 + seed % 20000 / 100, 1.0, 20.0)  # a far start blows up

    @staticmethod
    def _slope(p):
        x, y, z = p
        return 10.0 * (y - x), x * (28.0 - z) - y, x * y - 8.0 / 3.0 * z

    def _moved(self, slope, h):
        return tuple(v + h * s for v, s in zip(self.p, slope))

    def advance(self) -> None:  # one Runge-Kutta step
        h = self.DT
        k1 = self._slope(self.p)
        k2 = self._slope(self._moved(k1, h / 2))
        k3 = self._slope(self._moved(k2, h / 2))
        k4 = self._slope(self._moved(k3, h))
        mean = (
            (a + 2 * b + 2 * c + d) / 6 for a, b, c, d in zip(k1, k2, k3, k4)
        )
        self.p = self._moved(mean, h)

    def live_load(self) -> float:
        return min(0.95, max(0.05, self.p[2] / 48))

    def read(self) -> Reading:
        x, y, _ = self.p
        return Reading(
            load=self.live_load(),
            op="P" if abs(x) < 4 else "L" if x > 0 else "R",
            contour=int(abs(y)) % 4,
            cycles=2 + int(abs(x)) % 3,
        )


def agm(a: float, b: float) -> float:
    """Arithmetic-geometric mean, which gives the curve's periods."""
    while abs(a - b) > 1e-15 * a:
        a, b = (a + b) / 2, math.sqrt(a * b)
    return a


class Ecc(Source):
    """Endless walk Q = n1*G1 + n2*G2 + n3*G3 on y^2 + y = x^3 - 7x + 6.

    The curve has rank 3 and the generators are independent, so Q never
    repeats. Exact fractions would grow without limit, so each point is stored
    as its elliptic logarithm: an angle in R/Z plus a bit saying which of the
    curve's two real components it is on. Adding points is adding angles.

    With Y = 2y + 1 the curve reads Y^2 = 4x^3 - 28x + 25, which is the
    Weierstrass form, so x and Y are the functions P(z) and P'(z).
    """

    name = "ecc"
    GENERATORS = ((1, 0), (2, 0), (0, 2))
    PERIODS = (3, 4, 5)  # each generator is added every 3, 4 or 5 beats

    def __init__(self, seed: int = 0):
        # Roots e1 > e2 > e3 of 4x^3 - 28x + 25 (trigonometric formula).
        r = 2 * math.sqrt(7 / 3)
        phi = math.acos(-(25 / 4) / 2 / math.sqrt((7 / 3) ** 3)) / 3
        e1, e2, e3 = sorted(
            (r * math.cos(phi - 2 * math.pi * k / 3) for k in range(3)), reverse=True
        )
        self.omega = math.pi / agm(math.sqrt(e1 - e3), math.sqrt(e1 - e2))
        omega2 = math.pi / agm(math.sqrt(e1 - e3), math.sqrt(e2 - e3))  # times i
        self.q = math.exp(-2 * math.pi * omega2 / self.omega)
        self.e2 = e2
        self.logs = [self._log(x, y) for x, y in self.GENERATORS]
        self.beat = 0
        # A seed just starts the walk somewhere else on the lattice.
        self.n = [seed, seed // 2, -(seed // 3)]

    def xy(self, theta: float, egg: int) -> tuple[float, float]:
        """Curve point for an angle; egg=1 selects the closed component."""
        q = self.q
        u = cmath.exp(2j * math.pi * theta) * (math.sqrt(q) if egg else 1.0)
        s, d = 1 / 12 + 0j, 0j
        for n in range(-12, 13):
            # w/(1-w)^2 is unchanged by w -> 1/w, but its derivative flips sign
            w = q**n * u if n >= 0 else q**-n / u
            s += w / (1 - w) ** 2
            d += math.copysign(1, n) * w * (1 + w) / (1 - w) ** 3
            if n > 0:
                s -= 2 * q**n / (1 - q**n) ** 2
        c = 2j * math.pi / self.omega
        return (c**2 * s).real, ((c**3 * d).real - 1) / 2

    def _log(self, x: float, y: float) -> tuple[float, int]:
        """Elliptic logarithm, by bisection: x is monotone on (0, 1/2)."""
        egg = int(x <= self.e2)
        lo, hi = 1e-6, 0.5
        for _ in range(80):
            mid = (lo + hi) / 2
            # x falls with theta on the unbounded part and rises on the egg
            if (self.xy(mid, egg)[0] > x) != bool(egg):
                lo = mid
            else:
                hi = mid
        theta = (lo + hi) / 2
        if (self.xy(theta, egg)[1] > -0.5) != (y > -0.5):
            theta = 1 - theta
        return theta, egg

    def advance(self) -> None:
        """One beat: add every generator whose polyrhythm lands here."""
        for i, period in enumerate(self.PERIODS):
            if self.beat % period == 0:
                self.n[i] += 1
        self.beat += 1

    def position(self) -> tuple[float, int]:
        theta = math.fsum(n * t for n, (t, _) in zip(self.n, self.logs)) % 1.0
        return theta, sum(n * e for n, (_, e) in zip(self.n, self.logs)) % 2

    def read(self) -> Reading:
        theta, egg = self.position()
        if min(theta, 1 - theta) < 1e-9 and not egg:
            return Reading(0.95, "L", 0, 3)  # the point at infinity
        x, y = self.xy(theta, egg)
        sector = theta * 3
        return Reading(
            load=min(0.95, max(0.05, abs(x) / (abs(x) + 2.0))),
            op="LRP"[int(sector) % 3],
            contour=int(sector % 1.0 * 4) % 4,
            cycles=2 + egg + (y > -0.5),
        )


class Zeta(Source):
    """One chord per non-trivial zero of the Riemann zeta function.

    The zeros found so far all lie on the line 1/2 + it. Hardy's function Z(t) is
    real and has the same size as zeta there, so its sign changes are the zeros.
    It comes from the Riemann-Siegel formula, with two correction terms.

    Zeros keep their distance from each other, like energy levels of a heavy
    atom. A wide gap leaves room for a high peak: a long, intense chord. The
    move and the shape are the phases of 2^(it) and 3^(it), as the zeros are
    tied to the primes.
    """

    name = "zeta"
    # Power series of the correction terms in z, for z from -1/2 to 1/2
    EVEN = (
        0.3826834323650898, 1.7489618723100817, 2.118025207685496, -0.8707216670511481,
        -3.4733112243465167, -1.6626947308999325, 1.216731288919232, 1.3014304161007977,
        0.03051102182736167, -0.3755803051545095, -0.1085784416564066, 0.051832902999549624,
    )  # fmt: skip
    ODD = (
        -0.053650205256750697, 0.11027818741081483, 1.2317200154315227, 1.2634964862799458,
        -1.695108997559503, -2.9998711967650102, -0.1081994495989921, 1.9407662946212714,
        0.7838423561500687, -0.5054829667900366, -0.38450723496057976, 0.03747264646531532,
    )  # fmt: skip
    STEPS = 24  # looks per average gap; a closer pair of zeros could be missed

    def __init__(self, seed: int = 0):
        self.t = 13.0 + 10 * (seed % 10000)  # the first zero is at 14.13

    @classmethod
    def hardy(cls, t: float) -> float:
        turns = t / (2 * math.pi)
        root = math.sqrt(turns)
        count = int(root)
        z = root - count - 0.5
        theta = t / 2 * (math.log(turns) - 1) - math.pi / 8 + 1 / (48 * t) + 7 / (5760 * t**3)
        total = 0.0
        for n in range(1, count + 1):
            total += math.cos(theta - t * math.log(n)) / math.sqrt(n)
        even = odd = 0.0
        for a, b in zip(reversed(cls.EVEN), reversed(cls.ODD)):
            even, odd = even * z * z + a, odd * z * z + b
        sign = 1 if count % 2 else -1
        return 2 * total + sign * (even + odd * z / root) / math.sqrt(root)

    def next_zero(self) -> tuple[float, float]:
        """Move to the next zero. Gives the gap, 1 being average, and the peak."""
        start, gap = self.t, 2 * math.pi / math.log(self.t / (2 * math.pi))
        low = start + gap / self.STEPS / 4  # just past the zero we are on
        positive = self.hardy(low) > 0
        peak = 0.0
        while True:
            high = low + gap / self.STEPS
            value = self.hardy(high)
            if (value > 0) != positive:
                break
            low, peak = high, max(peak, abs(value))
        for _ in range(40):
            middle = (low + high) / 2
            if (self.hardy(middle) > 0) == positive:
                low = middle
            else:
                high = middle
        self.t = (low + high) / 2
        return (self.t - start) / gap, peak

    def read(self) -> Reading:
        gap, peak = self.next_zero()
        two, three = (self.t * math.log(p) / (2 * math.pi) % 1.0 for p in (2, 3))
        return Reading(
            load=min(0.95, max(0.05, peak / (peak + 2))),
            op="LRP"[int(two * 3)],
            contour=int(three * 4),
            cycles=2 + (gap > 0.8) + (gap > 1.15),
        )


SOURCES = {c.name: c for c in (Glass, Ecc, Zeta, ThueMorse, Golden, Lorenz, Computer)}
