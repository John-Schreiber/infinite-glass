"""Sample-accurate scheduling and mixing, on a thread of its own."""

from __future__ import annotations

import heapq
import math
import sys
import threading
from collections import defaultdict
from typing import NamedTuple

import numpy as np

from .composer import Composer, Event
from .surge_host import SAMPLE_RATE, bend_message

BLOCK = 2048
TUNED_CHANNELS = range(1, 15)  # MPE: one channel per held note, so each can bend
PLAIN_CHANNEL = 0
SETTLE = 0.22  # seconds for a held note to glide most of the way
BEND_EVERY = 512  # samples between steps of a glide


class Swap(NamedTuple):
    part: str
    voice: object
    ringing: set[tuple[int, bool]]  # notes held across the change, and if tuned


class Tuner:
    """Gives each held note its own channel and glides its pitch."""

    def __init__(self) -> None:
        self.free = list(TUNED_CHANNELS)
        self.notes: dict[tuple[str, int], list] = {}  # channel, cents now, target

    def messages(self, e: Event) -> list[bytes]:
        key = e.part, e.note
        if e.kind == "on":
            # Oldest free channel first, so a fading note is not bent
            channel = self.free.pop(0)
            self.notes[key] = [channel, 0.0, e.cents]
            return [bend_message(channel, 0.0), bytes((0x90 | channel, e.note, e.velocity))]
        if e.kind == "tune":
            self.notes[key][2] = e.cents
            return []
        channel = self.notes.pop(key)[0]
        self.free.append(channel)
        return [bytes((0x80 | channel, e.note, 0))]

    def glide(self, part: str) -> list[bytes]:
        """The next small step for every note of a part that is still moving."""
        step = 1 - math.exp(-BEND_EVERY / SAMPLE_RATE / SETTLE)
        moved = []
        for (owner, _), note in self.notes.items():
            channel, cents, target = note
            if owner == part and abs(target - cents) > 0.05:
                note[1] = cents + (target - cents) * step
                moved.append(bend_message(channel, note[1]))
        return moved


class Engine:
    def __init__(self, composer: Composer, voices: dict, on_change=None):
        from pedalboard import Reverb

        self.composer = composer
        self.control = composer.control
        self.voices = voices
        self.on_change = on_change
        self.reverb = Reverb(room_size=0.55, damping=0.5, wet_level=0.14, dry_level=0.9)
        self.peaks = dict.fromkeys(voices, 0.0)
        self.error = ""
        self.clock = 0  # samples rendered so far
        self.next_at = 0.0  # when the next eighth note starts, in samples
        self.queue: list[tuple[int, int, Event]] = []
        self.order = 0  # keeps simultaneous events in the order they were made
        self.tuner = Tuner()
        self.sounding: dict[tuple[str, int, bool], int] = {}  # held or not: velocity
        self.waiting: dict = {}  # part: new voice for the next rhythmic cycle
        self.tails: list = []  # replaced voices that still ring
        self.retired: list = []  # silent ones; freed on the main thread
        self.level = 1.0  # fades to 0 for a pause
        self.shown = None
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None

    @property
    def elapsed(self) -> float:
        return self.clock / SAMPLE_RATE

    def swap(self, part: str, voice) -> None:
        """Let another voice play a part from the next rhythmic cycle on."""
        self.retired.clear()  # this runs on the main thread, where Surge must end
        self.waiting[part] = voice

    def _push(self, at: int, item) -> None:
        heapq.heappush(self.queue, (at, self.order, item))
        self.order += 1

    def _compose(self, end: int) -> None:
        composer = self.composer
        while round(self.next_at) < end:
            cycle_start = composer.group == composer.in_group == 0
            events = composer.next_step()
            if cycle_start and self.waiting:
                for part in list(self.waiting):
                    # A short choir note may share its pitch with a held one
                    struck = {(e.note, e.cents is not None)
                              for e in events if e.part == part and e.kind == "on"}
                    held = composer.holding[part].items()
                    ringing = {(note, cents is not None) for note, cents in held} - struck
                    self._push(round(self.next_at), Swap(part, self.waiting.pop(part), ringing))
            length = SAMPLE_RATE * 30.0 / composer.bpm
            for e in events:
                if e.part in self.voices:
                    self._push(round(self.next_at + e.at * length), e)
            self.next_at += length
            state = composer.chord, composer.lengths
            if self.on_change and state != self.shown:
                self.shown = state
                self.on_change(composer.describe())

    def _exchange(self, swap: Swap, offset: int, messages) -> None:
        """Release everything on the old voice, and move held notes to the new."""
        ends, starts = [], []
        for (part, note, tuned), velocity in list(self.sounding.items()):
            if part != swap.part:
                continue
            channel, cents = PLAIN_CHANNEL, 0.0
            if tuned:
                channel, cents, _ = self.tuner.notes[part, note]
            ends.append((offset, bytes((0x80 | channel, note, 0))))
            if (note, tuned) in swap.ringing:
                if tuned:
                    starts.append((offset, bend_message(channel, cents)))
                starts.append((offset, bytes((0x90 | channel, note, velocity))))
        self.tails.append([self.voices[swap.part], messages.pop(swap.part, []) + ends])
        messages[swap.part] = starts
        self.voices[swap.part] = swap.voice

    def _messages(self, end: int) -> dict[str, list[tuple[int, bytes]]]:
        """Everything due before end, as MIDI with sample offsets."""
        messages = defaultdict(list)
        for tick in range(self.clock, end, BEND_EVERY):
            for part in {part for part, _ in self.tuner.notes}:
                offset = tick - self.clock
                messages[part] += [(offset, m) for m in self.tuner.glide(part)]
            while self.queue and self.queue[0][0] < min(tick + BEND_EVERY, end):
                at, _, e = heapq.heappop(self.queue)
                if isinstance(e, Swap):
                    self._exchange(e, at - self.clock, messages)
                    continue
                key = e.part, e.note, e.cents is not None
                if e.kind == "on":
                    self.sounding[key] = e.velocity
                elif e.kind == "off":
                    self.sounding.pop(key, None)
                if e.cents is None:
                    status = (0x90 if e.kind == "on" else 0x80) | PLAIN_CHANNEL
                    made = [bytes((status, e.note, e.velocity))]
                else:
                    made = self.tuner.messages(e)
                messages[e.part] += [(at - self.clock, m) for m in made]
        return messages

    def render(self, frames: int = BLOCK) -> np.ndarray:
        goal = 1.0 if self.control.playing else 0.0
        if goal == self.level == 0.0:  # paused: the music waits where it was
            self.peaks = dict.fromkeys(self.voices, 0.0)
            return np.zeros((2, frames), np.float32)

        end = self.clock + frames
        self._compose(end)
        messages = self._messages(end)
        swells = self.composer.gains()
        mix = np.zeros((2, frames), np.float32)
        for part, voice in self.voices.items():
            voice.gain = self.control.gain(part) * swells.get(part, 1.0)
            mix += voice.render(messages.get(part, []), frames)
        for tail in list(self.tails):
            voice, last = tail
            mix += voice.render(last, frames)
            tail[1] = []
            if voice.quiet >= SAMPLE_RATE:
                self.tails.remove(tail)
                self.retired.append(voice)
        # Falling slowly, so that a meter that looks rarely still sees short hits
        self.peaks = {
            part: max(voice.peak, 0.8 * self.peaks[part])
            for part, voice in self.voices.items()
        }
        self.clock = end
        mix = self.reverb(mix, SAMPLE_RATE, reset=False)
        mix = np.tanh(mix)  # soft limiter
        if goal != 1.0 or self.level != 1.0:
            mix = mix * np.linspace(self.level, goal, frames, dtype=np.float32)
            self.level = goal
        return mix.astype(np.float32)

    # Playing live ----------------------------------------------------------

    def _play(self, seconds: float) -> None:
        import sounddevice as sd

        try:
            with sd.OutputStream(
                samplerate=SAMPLE_RATE, channels=2, dtype="float32", latency=0.4
            ) as stream:
                while not self.stopping.is_set() and self.elapsed < seconds:
                    stream.write(np.ascontiguousarray(self.render().T))
        except Exception as error:  # show it in the GUI instead of losing it
            self.error = f"{type(error).__name__}: {error}"

    def start(self, seconds: float = math.inf) -> None:
        sys.setswitchinterval(0.0005)  # so a busy GUI hands over to audio sooner
        self.thread = threading.Thread(target=self._play, args=(seconds,), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=2)
