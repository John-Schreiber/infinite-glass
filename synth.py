#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pygame-ce", "sounddevice; sys_platform == 'win32'"]
# ///
"""Fullscreen touch instrument that sounds good however it is played.

X is pitch, Y is loudness and brightness. Play with fingers, the mouse, or the
letter, digit and space keys. A bass and a soft beat join in while you play.
To quit, hold Esc or the top right corner for two seconds.

On Debian: apt install python3-numpy python3-pygame, then python3 synth.py
"""

import argparse
import ctypes
import math
import os
import sys
import threading
import time
from collections import deque

import numpy as np

RATE = 48000
BLOCK = 480  # 10 ms
EIGHTH = 32 * BLOCK  # one step of the backing: 93.75 beats per minute

# Two octaves of C pentatonic in just intonation. Whole numbers of Hz, so one
# second of any note, harmonics included, loops without a seam.
SCALE = [264, 297, 330, 396, 440, 528, 594, 660, 792, 880, 1056]
COLORS = [
    (239, 71, 111),
    (247, 140, 107),
    (255, 209, 102),
    (6, 214, 160),
    (17, 138, 178),
    (7, 59, 76),
    (114, 9, 183),
    (181, 23, 158),
    (247, 37, 133),
    (76, 201, 240),
    (67, 97, 238),
]
KEY_ROWS = ["1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
FPS = 30
QUIT_HOLD = 2.0  # seconds


def consonant(a: int, b: int) -> bool:
    """Octaves, fifths, fourths, thirds and sixths: ratios of 1, 3 and 5 only."""
    a, b = a // math.gcd(a, b), b // math.gcd(a, b)
    return all(n // (n & -n) <= 5 for n in (a, b))  # ignoring factors of 2


CLASH = np.array([[not consonant(a, b) for b in SCALE] for a in SCALE])

# The bass plays root, fifth, octave, fifth under C, A and G. These are in
# quarters of a Hz, to stay whole: the roots are 66, 55 and 49.5 Hz.
BASS = [[root * n // 2 for n in (2, 3, 4, 3)] for root in (264, 220, 198)]
BARS = [0, 0, 1, 1]  # preferred chord of each bar
# A second or seventh is tolerable two octaves or more away.
BASS_CLASH = np.array(
    [[[4 * hz / b < 4 and not consonant(b, 4 * hz) for hz in SCALE] for b in chord]
     for chord in BASS]
)


def pluck(hz: float, partials: list, decay: float) -> np.ndarray:
    """One eighth note's worth of a decaying tone, normalised to peak 1."""
    t = np.arange(EIGHTH) / RATE
    wave = sum(a * np.sin(2 * np.pi * hz * k * t) for k, a in enumerate(partials, 1))
    wave *= np.exp(-t / decay) * np.clip(t / 0.004, 0, 1)
    wave *= np.clip((t[-1] - t) / 0.02, 0, 1)
    return (wave / abs(wave).max()).astype(np.float32)


class Synth:
    """The UI thread calls touch and lift; the audio thread calls render."""

    SUSTAIN = 0.7  # level a held note settles to after its strike
    ATTACK, RELEASE, CHOKE = range(3)
    TIMES = [0.015, 0.35, 0.008]  # time constants in seconds

    LINGER = 8 * RATE  # how long the backing goes on without a touch

    def __init__(self, backing: bool = True):
        self.fingers = {}  # pointer id -> (column, index of the note it plays)
        self.events = deque()  # (note, True to strike or False to release)
        self.wake = threading.Event()  # set when there are new events
        self.silent = True
        self.target_y = self.y = 0.5

        # Loops of every note, mellow and bright; Y fades between them.
        t = np.arange(RATE) / RATE
        self.loops = np.empty((2, len(SCALE), RATE), np.float32)
        for loop, partials in zip(
            self.loops, ([1, 0.2, 0.05], [1, 0.6, 0.35, 0.25, 0.12, 0.08])
        ):
            for i, hz in enumerate(SCALE):
                wave = sum(
                    amp * np.sin(2 * np.pi * hz * k * t)
                    for k, amp in enumerate(partials, 1)
                )
                loop[i] = wave / wave.std() * (SCALE[0] / hz) ** 0.3
        angle = np.linspace(0.3, 0.7, len(SCALE)) * np.pi / 2
        self.pan = np.stack([np.cos(angle), np.sin(angle)]).astype(np.float32)

        n = np.arange(1, BLOCK + 1)
        self.curves = np.exp([-n / (tau * RATE) for tau in self.TIMES], dtype=np.float32)
        self.ramp = (n / BLOCK).astype(np.float32)
        self.pos = 0
        self.level = np.zeros(len(SCALE), np.float32)
        self.target = np.zeros(len(SCALE), np.float32)
        self.held = np.zeros(len(SCALE), bool)
        self.stage = np.full(len(SCALE), self.RELEASE)

        self.backing = backing
        self.bass = [[pluck(f / 4, [1, 0.7, 0.4, 0.2], 0.16) for f in c] for c in BASS]
        thump = pluck(99, [1, 0.3], 0.05)
        rest = np.zeros(EIGHTH, np.float32)
        self.drums = [thump, rest, 0.2 * pluck(1584, [1, 0, 0.3], 0.018), rest]
        self.beat = None  # samples since the backing came in
        self.chord = self.step = 0  # what the bass plays now
        self.quiet = 0  # samples since the last touch
        self.bass_gain = self.backing_gain = 0.0

    def touch(self, pid, column: int, y: float) -> None:
        """Put a finger on a column, or move it there."""
        self.target_y = y
        if pid in self.fingers:
            if self.fingers[pid][0] == column:
                return
            self.lift(pid)
        # Play the nearest note that suits all held ones, keeping pitch in
        # order from left to right. A neighbour's own note always qualifies.
        others = self.fingers.values()
        held = {note for _, note in others}
        low = max((n for c, n in others if c <= column), default=0)
        high = min((n for c, n in others if c >= column), default=len(SCALE) - 1)
        note = min(
            (n for n in range(low, high + 1) if not any(CLASH[n, h] for h in held)),
            # Between equals, suit the bass and prefer one not sounding yet.
            key=lambda n: (abs(n - column), CLASH[n, self.root()], n in held),
        )
        self.fingers[pid] = column, note
        self.events.append((note, True))
        self.wake.set()

    def lift(self, pid) -> None:
        _, note = self.fingers.pop(pid, (None, None))
        if note is not None and all(n != note for _, n in self.fingers.values()):
            self.events.append((note, False))

    def root(self) -> int:
        """The bass chord's root as an index into SCALE."""
        return (0, 4, 3)[self.chord]

    def render_backing(self, struck: list) -> np.ndarray:
        """Bass and beat; struck lists the notes that start in this block."""
        self.quiet = 0 if struck or self.held.any() else self.quiet + BLOCK
        if struck and self.beat is None:
            self.beat = 0  # the first touch is beat one
        if self.beat is None:
            return np.zeros(BLOCK, np.float32)

        eighth, pos = divmod(self.beat, EIGHTH)
        if pos == 0:  # a new step: keep to the chord unless it would clash
            self.step = eighth % 4
            sounding = self.level > 0.03
            sounding[struck] = True
            first = BARS[eighth // 8 % len(BARS)]
            self.chord = min(
                (first, 0, 1, 2),
                key=lambda c: (BASS_CLASH[c][self.step] & sounding).any(),
            )
            self.bass_gain = 1.0
        hush = BASS_CLASH[self.chord][self.step][struck].any()
        bass_goal = 0.0 if hush or self.bass_gain < 1 else 1.0
        bass_gain = self.bass_gain + (bass_goal - self.bass_gain) * self.ramp
        self.bass_gain = bass_gain[-1]
        goal = float(self.quiet < self.LINGER)
        change = np.clip(goal - self.backing_gain, -BLOCK / RATE / 2, 1)
        gain = self.backing_gain + change * self.ramp
        self.backing_gain += change
        self.beat += BLOCK
        if self.backing_gain <= 0:
            self.beat = None
        part = slice(pos, pos + BLOCK)
        bass = self.bass[self.chord][self.step][part] * bass_gain
        return gain * (bass + 0.8 * self.drums[eighth % 4][part])

    def render(self) -> np.ndarray:
        """The next BLOCK frames of stereo audio."""
        struck = []
        while self.events:
            note, strike = self.events.popleft()
            self.held[note] = strike
            if strike:
                struck.append(note)
                self.target[note] = 1
                self.stage[note] = self.ATTACK
                # Whatever still rings and would clash has to go at once.
                self.target[CLASH[note]] = 0
                self.stage[CLASH[note]] = self.CHOKE

        if self.silent:
            self.y = self.target_y
        ringing = self.target.any() or self.level.max() > 1e-4
        self.silent = not ringing and self.beat is None and not struck
        if self.silent:
            self.level[:] = 0
            return np.zeros((BLOCK, 2), np.float32)

        curve = self.curves[self.stage]
        env = self.target[:, None] + (self.level - self.target)[:, None] * curve
        self.level = env[:, -1].copy()
        # Held notes settle; released ones fade, after one block at least.
        self.target += (self.SUSTAIN - self.target) * (BLOCK / RATE / 0.5)
        let_go = ~self.held & (self.stage == self.ATTACK)
        self.stage[let_go] = self.RELEASE
        self.target[~self.held] = 0

        start = self.y
        self.y += (self.target_y - start) * 0.15
        y = start + (self.y - start) * self.ramp
        dark, bright = self.loops[:, :, self.pos : self.pos + BLOCK]
        self.pos = (self.pos + BLOCK) % RATE
        notes = env * (dark + y * (bright - dark))
        # Many notes together get no louder than a single struck one.
        crowd = np.sqrt(np.maximum(1, (env * env).sum(axis=0)))
        mix = self.pan @ (notes / crowd)
        if self.backing:
            mix += 0.65 * self.render_backing(struck)
        return np.tanh(0.16 * 10 ** (0.6 * (y - 1)) * mix).T  # Y spans 12 dB


class PulseSpec(ctypes.Structure):
    _fields_ = [("format", ctypes.c_int), ("rate", ctypes.c_uint32),
                ("channels", ctypes.c_uint8)]


def open_output(latency: float):
    """Return a function that plays a block, waiting while the buffer is full."""
    if sys.platform == "win32":
        import sounddevice as sd

        wasapi = next(a for a in sd.query_hostapis() if a["name"] == "Windows WASAPI")
        stream = sd.OutputStream(
            samplerate=RATE, blocksize=BLOCK, channels=2, dtype="float32",
            latency=latency, device=wasapi["default_output_device"],
            extra_settings=sd.WasapiSettings(auto_convert=True),
        )
        stream.start()
        return lambda block: stream.write(np.ascontiguousarray(block))

    # PulseAudio, or PipeWire in its place. SDL would do, but pygame cannot
    # open the default device with a callback.
    pulse = ctypes.CDLL("libpulse-simple.so.0")
    pulse.pa_simple_new.restype = ctypes.c_void_p
    pulse.pa_simple_write.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p
    ]
    spec = PulseSpec(5, RATE, 2)  # 5: little-endian float32
    size = int(latency * RATE) * 8
    default = 2**32 - 1
    # maxlength, tlength, prebuf, minreq, fragsize
    buffer = (ctypes.c_uint32 * 5)(default, size, default, BLOCK * 8, default)
    playback = 1
    link = pulse.pa_simple_new(None, b"Rainbow Piano", playback, None, b"notes",
                               ctypes.byref(spec), None, buffer, None)
    if not link:
        raise OSError("no PulseAudio server")

    def write(block):
        data = block.tobytes()
        if pulse.pa_simple_write(link, data, len(data), None) < 0:
            raise OSError("lost the PulseAudio server")

    return write


def play(synth: Synth, write, latency: float) -> None:
    while True:
        synth.wake.clear()
        if synth.silent and not synth.events:
            synth.wake.wait()  # let the buffer run dry, to use no CPU
        try:
            write(synth.render())
        except Exception:  # device gone, perhaps after a suspend: try again
            time.sleep(1)
            try:
                write = open_output(latency)
            except Exception:
                pass


def run_ui(synth: Synth, window: bool) -> None:
    # Plain windows update just the parts that change, without the GPU.
    os.environ.setdefault("SDL_FRAMEBUFFER_ACCELERATION", "0")
    import pygame

    # Not pygame.init(): its joystick support keeps an idle program busy.
    pygame.display.init()
    pygame.display.set_allow_screensaver(True)
    pygame.display.set_caption("Rainbow Piano")
    if window:
        pygame.display.set_mode((1024, 600), pygame.RESIZABLE)
    else:
        pygame.display.set_mode((0, 0), pygame.FULLSCREEN)

    last = len(SCALE) - 1
    places = {}  # pointer id -> (x, y), both 0 to 1
    ripples = []
    quitting = {}  # pointer id -> since when it holds Esc or the corner
    drawn = {}  # column -> its state on screen
    keys = {pygame.KSCAN_SPACE: (0.5, 0.9)}
    for i, row in enumerate(KEY_ROWS):
        for j, char in enumerate(row):
            spot = (j + 0.5) / len(row), 0.15 + 0.2 * i
            keys[getattr(pygame, f"KSCAN_{char}")] = spot

    def touch(pid, x, y):
        column = max(0, min(last, int(x * len(SCALE))))
        if pid not in places or synth.fingers[pid][0] != column:
            ripples.append([x, y, 16.0, COLORS[column]])
        width, height = pygame.display.get_window_size()
        in_corner = (1 - x) * width < 0.08 * height and y < 0.08 and not window
        if not in_corner:
            quitting.pop(pid, None)
        elif pid not in places:  # sliding into the corner does not count
            quitting[pid] = time.perf_counter()
        synth.touch(pid, column, max(0.0, min(1.0, 1 - y)))
        places[pid] = x, y

    def lift(pid):
        synth.lift(pid)
        places.pop(pid, None)
        quitting.pop(pid, None)

    def lift_all():
        quitting.clear()
        for pid in list(places):
            lift(pid)

    def draw(quit_progress):
        """Redraw only the columns that change: a full screen is slow."""
        screen = pygame.display.get_surface()
        width, height = screen.get_size()
        unit = min(width, height) / 768
        circles = []  # x, y, radius, color, line width
        for pid, (x, y) in places.items():
            color = COLORS[synth.fingers[pid][0]]
            circles.append((x * width, y * height, 46 * unit, color, 0))
            circles.append((x * width, y * height, 18 * unit, (255, 255, 255), 0))
        for ripple in ripples:
            ripple[2] += 5.5
            x, y, radius, color = ripple
            circles.append((x * width, y * height, radius * unit, color, 3))
        ripples[:] = [r for r in ripples if r[2] < 140]

        edges = [round(i * width / len(SCALE)) for i in range(len(SCALE) + 1)]
        playing = {column for column, _ in synth.fingers.values()}
        areas = []
        for i, base in enumerate(COLORS):
            left, right = edges[i : i + 2]
            crossed = any(x + r >= left and x - r <= right for x, _, r, _, _ in circles)
            state = (i in playing, crossed, quit_progress * (i >= last - 1))
            if crossed or drawn.get(i) != state:
                area = (left, 0, right - left, height)
                shade = [int(c * (0.55 if i in playing else 0.28)) for c in base]
                screen.fill(shade, area)
                areas.append(area)
            drawn[i] = state
        for x, y, radius, color, line in circles:
            pygame.draw.circle(screen, color, (x, y), radius, line)
        if not window:  # a faint cross for grown-ups, filling as it is held
            size = 0.04 * height
            x, y = width - size, size
            arm = size * (0.3 + 0.5 * quit_progress)
            for d in (-arm, arm):
                pygame.draw.line(screen, [110 + 145 * quit_progress] * 3,
                                 (x - arm, y - d), (x + arm, y + d), 3)
        pygame.display.update(areas)

    changed = True
    next_frame = 0.0
    while True:
        ev = pygame.event.poll()
        if ev.type == pygame.NOEVENT:
            # pygame.event.wait() would look every millisecond, for ever.
            time.sleep(0.02 if synth.silent else 0.004)
        else:
            changed = True

        if ev.type == pygame.QUIT:
            break
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            quitting["esc"] = time.perf_counter()
        elif ev.type == pygame.KEYUP and ev.key == pygame.K_ESCAPE:
            quitting.pop("esc", None)
        elif ev.type == pygame.KEYDOWN and ev.scancode in keys:
            touch(("key", ev.scancode), *keys[ev.scancode])
        elif ev.type == pygame.KEYUP:
            lift(("key", ev.scancode))
        elif ev.type == pygame.FINGERDOWN:
            lift(ev.finger_id)  # in case its release got lost
            touch(ev.finger_id, ev.x, ev.y)
        elif ev.type == pygame.FINGERMOTION and ev.finger_id in places:
            touch(ev.finger_id, ev.x, ev.y)
        elif ev.type == pygame.FINGERUP:
            lift(ev.finger_id)
        # Touches also arrive as mouse events, with ev.touch set.
        elif ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
            down = ev.type == pygame.MOUSEBUTTONDOWN and ev.button <= 3
            if not ev.touch and (down or "mouse" in places):
                width, height = pygame.display.get_window_size()
                touch("mouse", ev.pos[0] / width, ev.pos[1] / height)
        elif ev.type == pygame.MOUSEBUTTONUP and not any(pygame.mouse.get_pressed()):
            lift("mouse")
        elif ev.type == pygame.WINDOWFOCUSLOST:
            lift_all()  # the releases may never reach us
        elif ev.type in (pygame.WINDOWSIZECHANGED, pygame.WINDOWEXPOSED):
            if ev.type == pygame.WINDOWSIZECHANGED:
                lift_all()  # the screen turned under the fingers
            drawn.clear()

        now = time.perf_counter()
        held = now - min(quitting.values(), default=now)
        if held >= QUIT_HOLD:
            break
        if (changed or ripples or quitting) and now >= next_frame:
            draw(held / QUIT_HOLD)
            changed = False
            next_frame = now + 1 / FPS

    lift_all()
    pygame.quit()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--window", action="store_true",
                   help="a normal window, closed by its X, instead of fullscreen")
    p.add_argument("--no-backing", action="store_true", help="no bass and beat")
    p.add_argument("--latency", type=float, default=20 if sys.platform == "win32" else 40,
                   metavar="MS", help="sound buffer, default %(default)s;"
                                      " raise it if the sound crackles")
    args = p.parse_args()

    latency = args.latency / 1000
    try:
        write = open_output(latency)
    except Exception as error:
        sys.exit(f"Cannot open the sound output: {error}")
    sys.setswitchinterval(0.001)  # let the audio thread in quickly
    synth = Synth(not args.no_backing)
    threading.Thread(target=play, args=(synth, write, latency), daemon=True).start()
    run_ui(synth, args.window)
    time.sleep(0.5)  # let the last notes fade


if __name__ == "__main__":
    main()
