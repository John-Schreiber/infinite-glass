"""Turns a source's numbers into notes, one eighth note at a time, forever.

Pure Python with no audio, so it can be tested and dry-run on its own.
web/composer.js is a close port of this file and sources.py: change them
together (tests/ compares the two).
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import NamedTuple

from .control import Control
from .sources import GLASS_CYCLES, GLASS_OPS, SOURCES, Source


class Event(NamedTuple):
    at: float  # position inside this eighth note, 0..1
    kind: str  # "off", "on" or "tune"
    part: str
    note: int
    velocity: int
    cents: float | None  # held choir notes glide to this offset; None: untuned


TEMPO = {"glass": 122.0, "additive": 122.0, "adams": 152.0}

CONTOURS = (
    (0, 2, 1, 3, 2, 1),
    (0, 1, 2, 3, 1, 2),
    (0, 1, 2, 3, 2, 1),
    (3, 1, 2, 0, 1, 2),
)

# Additive style: play the first 3 notes of a shape, then 4, then 5...
SHAPES = (
    (0, 2, 1, 2, 3, 2, 1, 2),
    (0, 1, 2, 3, 2, 1, 2, 1),
    (0, 1, 2, 1, 3, 1, 2, 1),
    (3, 2, 1, 2, 0, 1, 2, 1),
)
# Bass on an 11-step loop, woodblock on a 7-step loop. Step: interval, length
BASS_11 = {0: (0, 3), 3: (7, 3), 6: (0, 2), 8: (7, 3)}
WOOD_7 = (0, 2, 5)

# Adams style: loops of 7, 11 and 8 steps of (interval, velocity) over a
# 12-step bass. "3" and "6" follow the chord.
STRINGS_7 = ((0, 88), (7, 62), (2, 74), (7, 58), ("3", 84), (7, 60), (2, 70))
WINDS_11 = (
    (0, 78), (2, 60), ("3", 82), (0, 64), (7, 86), ("3", 62),
    (2, 72), (0, 58), ("6", 76), (0, 60), (2, 68),
)  # fmt: skip
CHOIR_8 = ((0, 96), None, (0, 86), ("3", 92), None, (7, 90), None, None)
# The step at which each part starts to fade in
ENTRY = {"strings": 0, "arp": 32, "organ": 32, "bass": 64, "choir": 96, "brass": 96}
JUST = {0: 0.0, 3: 15.64, 4: -13.69, 7: 1.96}  # cents from equal temperament

# Moroder beat: octave-jumping sixteenths
BASSLINE = (0, 0, 12, 0, 7, 0, 12, 7)
# and a climbing synth arpeggio: six notes of the voicing (4 and up: an octave
# higher) that drift against the sixteen of the beat
SEQUENCE = (0, 1, 2, 4, 2, 1)
BUSY_SEQUENCE = (0, 2, 4, 5, 6, 5, 4, 2, 1, 2, 4, 2)
KICK, HAT, CLAP = 48, 72, 60
HIT_NOTES = {"claves": 84, "tom": 48, "shaker": 60}

Chord = tuple[int, str]  # root pitch class, "maj" or "min"


def transform_triad(root: int, quality: str, op: str) -> Chord:
    """Move one note of the triad, keeping the other two."""
    major = quality == "maj"
    if op == "P":
        return root, "min" if major else "maj"
    if op == "L":
        return ((root + 4) % 12, "min") if major else ((root + 8) % 12, "maj")
    if op == "R":
        return ((root + 9) % 12, "min") if major else ((root + 3) % 12, "maj")
    raise ValueError(f"Unknown transform: {op}")


def chord_name(chord: Chord) -> str:
    name = "C C# D Eb E F F# G Ab A Bb B".split()[chord[0]]
    return name + ("" if chord[1] == "maj" else "m")


def rounded(x: float) -> int:
    """Halves go up, as in JavaScript."""
    return math.floor(x + 0.5)


def closest_voicing(chord: Chord, prev: list[int] | None, center: int) -> list[int]:
    """Three chord tones near the previous ones, plus the lowest an octave up."""
    root, quality = chord
    pcs = {(root + iv) % 12 for iv in ((0, 4, 7) if quality == "maj" else (0, 3, 7))}
    target = center + 3.0
    if prev:  # follow the old voicing, but lean towards the wanted register
        target = 0.6 * sum(prev[:3]) / 3 + 0.4 * target
    pool = [n for n in range(center - 12, center + 19) if n % 12 in pcs]
    start = min(
        range(len(pool) - 2), key=lambda i: abs(sum(pool[i : i + 3]) / 3 - target)
    )
    triad = pool[start : start + 3]
    return triad + [triad[0] + 12]


def base_harmony(chord: Chord, load: float) -> list[int]:
    """Root in C2-B2 with its fifth, adding the third as load rises."""
    root = 36 + chord[0]
    notes = [root, root + 7]
    if load >= 0.45:
        notes.append(root + 12 + (4 if chord[1] == "maj" else 3))
    return notes


def lengths_for_load(load: float) -> tuple[int, ...]:
    if load < 0.35:
        return (3, 3, 4)
    if load < 0.70:
        return (3, 3, 4, 4, 5, 4)
    return (3, 4, 5, 5, 6, 4)


def place(pitch: int, low: int) -> int:
    """The same pitch class, within the octave that starts at low."""
    return low + (pitch - low) % 12


def soft_ceiling(velocity: float) -> int:
    """Compress velocities so that nothing jumps out."""
    return max(48, min(98, rounded(58 + 0.45 * (velocity - 58))))


class Composer:
    def __init__(self, control: Control | None = None, seed: int = 0):
        self.control = control or Control(mix_file=None)
        self.seed = seed
        self.source: Source = SOURCES[self.control.source](seed)
        self.chord: Chord = (0, "min")
        self.load = self.target = 0.25
        self.voicing = closest_voicing(self.chord, None, 59)
        self.contour = self.own_contour = 0
        self.cycles_left = 2 if self.control.freedom == "free" else GLASS_CYCLES
        self.last_op = ""
        self.route: deque[str] = deque()  # moves left before we are home again
        self.visiting = False
        self.step = self.group = self.in_group = self.bass_hits = 0
        self.size = 3  # notes per cell in the additive style
        self.lengths: tuple[int, ...] = ()
        self.style = self.beat = self.lead = ""
        self.style_step = 0  # when the current style began
        self.chord_step = -99  # when the chord last changed
        self.bass_chord = self.chord  # in the Adams style, a beat late
        self.bpm = self.control.bpm or TEMPO[self.control.style]
        self.holding: dict[str, dict[int, float | None]] = defaultdict(dict)
        self.offs: dict[int, list[Event]] = defaultdict(list)
        self.out: list[Event] = []
        self.control.describe_state = self.state

    # The loop --------------------------------------------------------------

    def next_step(self) -> list[Event]:
        self.out = []
        if self.step % 2 == 0:  # sources walk in quarter notes
            self.source.advance()
            target = self.control.held("load")
            if target is None:
                target = self.source.live_load()
            if target is None:
                target = self.target
            self.load += 0.12 * (target - self.load)
        if self.in_group == 0:
            if self.group == 0:
                self._cycle_start()
            self.bpm = self.control.bpm or TEMPO[self.style]

        if self.style == "glass":
            self._glass()
        elif self.style == "additive":
            self._additive()
        else:
            self._adams()
        if self.beat == "wood":
            self._wood()
        elif self.beat == "moroder":
            self._moroder()
        for part, strength in self.control.take_hits():
            note = HIT_NOTES.get(part, 72 + (self.chord[0] + 7) % 12)
            self._hit(part, note, strength * 127)

        self.in_group += 1
        if self.in_group >= self.lengths[self.group]:
            self.in_group = 0
            self.group = (self.group + 1) % len(self.lengths)
        self.out += self.offs.pop(self.step, ())
        self.step += 1
        return sorted(self.out, key=lambda e: (e.at, e.kind))  # off before on

    def _hit(self, part, note, velocity, length=1.0, at=0.0) -> None:
        velocity = max(1, min(127, int(velocity)))
        self.out.append(Event(at, "on", part, note, velocity, None))
        end = self.step + at + length
        self.offs[int(end)].append(Event(end % 1, "off", part, note, 0, None))

    def _hold(self, part, notes: dict[int, float | None], velocity=0, strike=False):
        """Sustain exactly these notes; those already sounding ring on."""
        held = self.holding[part]
        velocity = max(1, min(127, int(velocity)))
        for note, cents in list(held.items()):
            if strike or note not in notes:
                self.out.append(Event(0.0, "off", part, note, 0, cents))
                del held[note]
        for note, cents in notes.items():
            if note not in held:
                self.out.append(Event(0.0, "on", part, note, velocity, cents))
            elif cents is not None and abs(cents - held[note]) >= 1:
                self.out.append(Event(0.0, "tune", part, note, 0, cents))
            else:
                continue
            held[note] = cents

    # Harmony ---------------------------------------------------------------

    def _cycle_start(self) -> None:
        control = self.control
        if control.style != self.style:
            for part in list(self.holding):
                self._hold(part, {})
            self.style, self.style_step = control.style, self.step
            self.bass_chord = self.chord
        self.beat, self.lead = control.beat, control.lead

        op = control.take_op()
        if op is None and self.cycles_left <= 0:
            op = self._next_op()
        if op is not None:
            self.last_op = op
            self.chord = transform_triad(*self.chord, op)
            self.chord_step = self.step
            center = rounded(56 + self.load * 12)
            self.voicing = closest_voicing(self.chord, self.voicing, center)
        self.cycles_left -= 1
        contour = control.held("contour")
        self.contour = self.own_contour if contour is None else contour

        if self.style == "glass":
            self.lengths = lengths_for_load(self.load)
        elif self.style == "adams":
            self.lengths = (3, 3, 2) * 4
        else:  # one note longer or shorter each time, heading where load points
            want = max(3, min(8, 2 + rounded(7 * self.load)))
            grow = self.size < want or (self.size == want and want < 8)
            self.size += 1 if grow else -1
            self.lengths = (self.size,) * 4

        if self.style != "adams":
            pad = dict.fromkeys(base_harmony(self.chord, self.load))
            self._hold("pad", pad, 42 + self.load * 22)
            self._ensemble()

    def _ensemble(self) -> None:
        """Brass, then choir, gather behind the organ as the load rises."""
        organ, dark = self.lead == "organ", self._dark()
        triad = self.voicing[:3]
        brass = [n - 12 for n in triad] if dark else triad
        swell = organ and self.load >= (0.4 if dark else 0.5)
        self._hold("brass", dict.fromkeys(brass if swell else ()), 40 + self.load * 45)
        sung = self.voicing if dark and self.load >= 0.6 else ()
        self._hold("choir", dict.fromkeys(sung), 45 + self.load * 50)

    def _dark(self) -> bool:
        """The organ without a dance beat gets the heavy Koyaanisqatsi build."""
        return self.lead == "organ" and self.beat != "moroder"

    def _next_op(self) -> str:
        """The chord has run its course: ask the source what comes next."""
        control = self.control
        if control.source != self.source.name:
            self.source = SOURCES[control.source](self.seed)
        reading = self.source.read()
        self.target = reading.load
        self.own_contour = reading.contour
        strict = control.freedom == "strict"
        cycles = GLASS_CYCLES if strict else reading.cycles
        self.cycles_left = control.held("hold") or cycles

        if control.freedom == "free":
            self.route.clear()
            op = reading.op
            if self.source.wanders and op == self.last_op:
                op = "LRP"["LRP".index(op) - 1]  # repeating a move would undo it
            return op
        if not self.route:  # home again: plan the next trip
            visit = {"R": "RL", "L": "LR"}.get(reading.op, "")
            self.visiting = visit != "" and not strict and not self.visiting
            if self.visiting:  # a full trip in a nearby key, and back
                self.route.extend((*visit, *GLASS_OPS, *reversed(visit)))
            else:
                self.route.extend(GLASS_OPS)
        return self.route.popleft()

    # Styles ----------------------------------------------------------------

    def _churn(self) -> None:
        """Strings rock through the chord under the organ."""
        if self._dark() and self.load >= 0.3:
            note = self.voicing[(0, 2, 1, 2)[self.step % 4]]
            self._hit("strings", note, 35 + self.load * 50, 0.8)

    def _lead(self, note: int, velocity: float, length: float = 1.0) -> None:
        self._hit("organ" if self.lead == "organ" else "arp", note, velocity, length)

    def _pulse(self, count: int = 3) -> None:
        """The piano repeats the chord on every eighth, from count notes up."""
        velocity = self._accent()
        if self.style == "adams":
            velocity = soft_ceiling(velocity)
        velocity -= 8 * (count - 1)  # several notes at once are louder
        for note in self.voicing[:count]:
            self._hit("arp", note, velocity, 0.5)

    def _accent(self) -> float:
        return 82 + self.load * 32 if self.in_group == 0 else 48 + self.load * 26

    def _glass(self) -> None:
        self._churn()
        if self.step % 6 == 0 and self.beat != "moroder":
            # Root and fifth, crossing the additive cells. Written an octave
            # up, as the bass patch sounds an octave lower.
            note = 48 + self.chord[0] + 7 * (self.bass_hits % 2)
            self.bass_hits += 1
            self._hit("bass", note, 66 + self.load * 26, 6)
        if self.lead == "pulse":
            return self._pulse()
        contour = CONTOURS[self.contour]
        self._lead(self.voicing[contour[self.in_group % len(contour)]], self._accent())

    def _additive(self) -> None:
        self._churn()
        if self.beat != "moroder" and self.step % 11 in BASS_11:
            interval, length = BASS_11[self.step % 11]
            note = 48 + self.chord[0] + interval
            self._hit("bass", note, 66 + self.load * 26, length)
        if self.lead == "pulse":
            return self._pulse()
        self._lead(self.voicing[SHAPES[self.contour][self.in_group]], self._accent())

    def _adams(self) -> None:
        age = self.step - self.style_step
        since_chord = self.step - self.chord_step
        if since_chord == 2:
            self.bass_chord = self.chord
        root = self.chord[0]
        third, sixth = (4, 9) if self.chord[1] == "maj" else (3, 10)

        def cell(pattern, low):
            """This step's note and velocity in a loop, or None."""
            hit = pattern[self.step % len(pattern)]
            if hit is None:
                return None
            interval = {"3": third, "6": sixth}.get(hit[0], hit[0])
            return place(root + interval, low), soft_ceiling(hit[1])

        self._hit("strings", *cell(STRINGS_7, 60), 0.72)
        bloom = self.bloom() if age >= ENTRY["choir"] else 0.0
        if age < ENTRY["arp"]:
            pass
        elif self.lead == "pulse":  # opens from one repeated note, like the choir
            self._pulse(1 + (bloom >= 0.2) + (bloom >= 0.4) + (bloom >= 0.78))
        else:
            self._lead(*cell(WINDS_11, 67), 0.72)

        # Old bass notes ring for a beat after the chord above them moves
        if self.beat == "moroder" or age < ENTRY["bass"]:
            self._hold("bass", {})
        elif since_chord == 2 or (since_chord > 2 and self.step % 6 == 0):
            fifth = 7 if since_chord > 2 and self.step % 12 == 6 else 0
            note = 48 + self.bass_chord[0] + fifth
            self._hold("bass", {note: None}, 72, strike=True)

        if age < ENTRY["choir"]:
            return
        stab = cell(CHOIR_8, 60)
        if stab and 0.35 <= self.load <= 0.75:
            self._hit("choir", *stab, 0.48)
            self._hit("brass", stab[0] - 12, stab[1] * 0.4, 0.48)
        base = place(root, 55)
        voices = (  # from a single note to a wide choir
            (0.00, base, 0),
            (0.20, base + 7, 7),
            (0.40, base + third, third),
            (0.60, place(self.bass_chord[0], 43), 0),
            (0.78, base + 12, 0),
            (0.90, base + 19, 7),
        )
        sung = {note: JUST[iv] * bloom for at, note, iv in voices if bloom >= at}
        self._hold("choir", sung, 70)

    def bloom(self) -> float:
        """A slow wave of about 40 seconds that ignores chords and never loops."""
        turn = 2 * math.pi * (self.step - self.style_step - ENTRY["choir"]) / 211
        wave = 0.5 - 0.35 * math.cos(turn) - 0.2 * math.cos(turn / math.sqrt(2))
        return max(0.0, min(1.0, wave))

    def gains(self) -> dict[str, float]:
        """Slow volume changes per part; a part not listed stays at 1."""
        if self.style != "adams":
            return {}
        age, bloom = self.step - self.style_step, self.bloom()
        gains = {p: max(0.0, min(1.0, (age - at) / 32)) for p, at in ENTRY.items()}
        gains["strings"] = max(0.15, gains["strings"]) * (0.55 + 0.45 * bloom)
        gains["choir"] *= 0.25 + 0.75 * bloom
        return gains

    # Beats -----------------------------------------------------------------

    def _wood(self) -> None:
        load, root = self.load, self.chord[0]
        additive = self.style == "additive"
        if self.in_group == 0:  # every seam between additive cells
            if self.group == 0:
                self._hit("claves", 84, 74 + load * 30)
            elif not additive:
                self._hit("wood", 72 + (root + 7) % 12, 52 + load * 28)
        # A steady pulse that crosses the bass
        if self.step % 7 in WOOD_7 if additive else self.step % 4 == 0:
            self._hit("wood", 60 + root, 44 + load * 26)
        if self.step % 12 == 0 and load >= 0.55:
            self._hit("tom", 48, 50 + load * 32, 2)
        if load >= 0.35 and self.in_group > 0 and self.step % 2 == 1:
            self._hit("shaker", 60, 24 + (load - 0.35) * 48)

    def _moroder(self) -> None:
        load, step = self.load, self.step
        for half in (0, 1):  # sixteenths
            interval = BASSLINE[(2 * step + half) % len(BASSLINE)]
            velocity = (62 if half else 80) + load * 24
            note = 36 + self.chord[0] + interval
            self._hit("synthbass", note, velocity, 0.4, half / 2)
        sequence = BUSY_SEQUENCE if load >= 0.5 else SEQUENCE
        for half in (0, 1):
            sixteenth = 2 * step + half
            index = sequence[sixteenth % len(sequence)]
            octave, degree = divmod(index, 4)
            note = self.voicing[degree] + 12 + 12 * octave
            accent = 24 if sixteenth % 4 == 0 else 8 if sixteenth % 4 == 2 else 0
            self._hit("synth", note, 48 + accent + load * 36, 0.3, half / 2)
        if step % 2 == 0:
            self._hit("kick", KICK, 92 + load * 20)
        else:
            self._hit("hat", HAT, 60 + load * 30, 0.4)
        if load >= 0.6:
            self._hit("hat", HAT, 34 + load * 20, 0.4, 0.5)
        if load >= 0.3 and step % 4 == 2:
            self._hit("clap", CLAP, 60 + load * 30)

    # For people ------------------------------------------------------------

    def upcoming(self, count: int = 3) -> list[str]:
        """The next chords, as far as they are known in advance."""
        ops = list(self.control.ops)
        if self.control.freedom != "free":
            ops += self.route.copy()
            if self.control.freedom == "strict":
                ops += GLASS_OPS
        names, chord = [], self.chord
        for op in ops[:count]:
            chord = transform_triad(*chord, op)
            names.append(chord_name(chord))
        return names

    def describe(self) -> str:
        cells = "+".join(map(str, self.lengths))
        line = f"{chord_name(self.chord):<3} load {self.load:.2f}  {cells:<11}"
        line += f"  {self.source.name} {self.control.freedom}"
        if self.source.name == "ecc":
            n1, n2, n3 = self.source.n
            line += f"  Q = {n1}A + {n2}B + {n3}C"
        return line

    def state(self) -> dict:
        control = self.control
        return {
            "v": 1, "chord": chord_name(self.chord), "load": round(self.load, 3),
            "source": control.source, "freedom": control.freedom,
            "style": control.style, "beat": control.beat, "lead": control.lead,
            "bpm": self.bpm, "playing": control.playing,
            "muted": sorted(control.muted), "dropped": control.dropped,
        }  # fmt: skip
