"""MIDI output, to play the music on any synth instead of Surge XT.

Each part has its own channel, with the drums on channel 10 as in General MIDI.
web/midi.js uses the same channels, programs and drum notes.
"""

from __future__ import annotations

import heapq
import math
import sys
import threading
import time

import mido

from .composer import Composer, Event

# part: channel (counting from 0), General MIDI program, semitones to add
PARTS = {
    "arp": (0, 0, 0),  # grand piano
    "bass": (1, 33, -12),  # written an octave up, for the Surge patch
    "pad": (2, 19, 0),  # church organ
    "organ": (3, 16, 0),  # drawbar organ
    "brass": (4, 61, 0),
    "strings": (5, 48, 0),
    "choir": (6, 52, 0),
    "synthbass": (7, 38, 0),
    "synth": (8, 81, 0),  # saw lead
}
DRUMS = 9
DRUM_NOTES = {"claves": 75, "wood": 77, "tom": 45, "shaker": 70, "kick": 36, "hat": 42, "clap": 39}
HIGH_WOOD = 76
TUNED = range(10, 16)  # one channel per held choir note, so each can bend
BEND_RANGE = 2  # semitones, the usual default
SETTLE, GLIDE_EVERY = 0.22, 0.02  # seconds
AHEAD = 0.1  # how far ahead notes are worked out

Message = mido.Message


class Translator:
    """Turns the composer's events into MIDI messages. Knows nothing of time."""

    def __init__(self, control, tuning: bool = False):
        self.control = control
        self.tuning = tuning
        self.sounding: dict[tuple[int, int], int] = {}  # (channel, note): how often
        self.free = list(TUNED)
        self.tuned: dict[int, list] = {}  # note: channel, cents now, target
        self.sent: dict[tuple[int, int], int] = {}  # (channel, controller): value

    def setup(self) -> list[Message]:
        programs = [(channel, program) for channel, program, _ in PARTS.values()]
        out = []
        if self.tuning:
            programs += [(channel, PARTS["choir"][1]) for channel in TUNED]
            for channel in TUNED:
                for number, value in ((101, 0), (100, 0), (6, BEND_RANGE), (38, 0)):
                    out.append(Message("control_change", channel=channel,
                                       control=number, value=value))
        return out + [Message("program_change", channel=c, program=p) for c, p in programs]

    def volumes(self, swells: dict[str, float]) -> list[Message]:
        """Faders as channel volume, and slow swells as expression."""
        out = []
        for part, (channel, _, _) in PARTS.items():
            channels = [channel, *TUNED] if part == "choir" and self.tuning else [channel]
            # General MIDI: loudness goes with the square of the value
            volume = 100 * math.sqrt(self.control.gain(part))
            swell = 127 * math.sqrt(swells.get(part, 1.0))
            for key in channels:
                for number, value in ((7, volume), (11, swell)):
                    value = max(0, min(127, round(value)))
                    if self.sent.get((key, number)) != value:
                        self.sent[key, number] = value
                        out.append(Message("control_change", channel=key,
                                           control=number, value=value))
        return out

    def messages(self, e: Event) -> list[Message]:
        if e.part in DRUM_NOTES:
            note = DRUM_NOTES[e.part]
            if e.part == "wood" and e.note >= 72:
                note = HIGH_WOOD
            if e.kind == "off":
                return self._off(DRUMS, note)
            # The drums share a channel, so their faders act on velocity
            velocity = round(e.velocity * math.sqrt(self.control.gain(e.part)))
            return self._on(DRUMS, note, min(127, velocity)) if velocity else []

        channel, _, shift = PARTS[e.part]
        note = max(0, min(127, e.note + shift))
        if e.cents is None or not self.tuning:
            if e.kind == "on":
                return self._on(channel, note, e.velocity)
            return self._off(channel, note) if e.kind == "off" else []
        if e.kind == "on":
            channel = self.free.pop(0)
            self.tuned[note] = [channel, 0.0, e.cents]
            return [self._bend(channel, 0.0), *self._on(channel, note, e.velocity)]
        if e.kind == "tune":
            self.tuned[note][2] = e.cents
            return []
        channel = self.tuned.pop(note)[0]
        self.free.append(channel)
        return self._off(channel, note)

    def glide(self) -> list[Message]:
        """Bend held notes a little closer to pure tuning."""
        out, step = [], 1 - math.exp(-GLIDE_EVERY / SETTLE)
        for held in self.tuned.values():
            channel, cents, target = held
            if abs(target - cents) > 0.1:
                held[1] = cents + (target - cents) * step
                out.append(self._bend(channel, held[1]))
        return out

    def _on(self, channel: int, note: int, velocity: int) -> list[Message]:
        # Two notes may land on one key, so count them: the last off ends it
        self.sounding[channel, note] = self.sounding.get((channel, note), 0) + 1
        return [Message("note_on", channel=channel, note=note, velocity=velocity)]

    def _off(self, channel: int, note: int) -> list[Message]:
        count = self.sounding.get((channel, note), 0)
        if count > 1:
            self.sounding[channel, note] = count - 1
            return []
        self.sounding.pop((channel, note), None)
        return [Message("note_off", channel=channel, note=note)] if count else []

    @staticmethod
    def _bend(channel: int, cents: float) -> Message:
        pitch = max(-8192, min(8191, round(8192 * cents / (100 * BEND_RANGE))))
        return Message("pitchwheel", channel=channel, pitch=pitch)

    def silence(self) -> list[Message]:
        """End everything that sounds, without forgetting it."""
        return [Message("note_off", channel=c, note=n) for c, n in self.sounding]

    def restore(self, velocity: int = 60) -> list[Message]:
        """Start it again, after a pause."""
        return [Message("note_on", channel=c, note=n, velocity=velocity)
                for c, n in self.sounding if c != DRUMS]


class MidiEngine:
    """Plays the composer on a MIDI port. Looks like engine.Engine to the GUI."""

    def __init__(self, composer: Composer, port, tuning: bool = False, on_change=None):
        self.composer = composer
        self.control = composer.control
        self.port = port
        self.on_change = on_change
        self.translator = Translator(self.control, tuning)
        self.voices = dict.fromkeys((*PARTS, *DRUM_NOTES))
        self.peaks = dict.fromkeys(self.voices, 0.0)
        self.elapsed = 0.0
        self.error = ""
        self.shown = None
        self.queue: list[tuple[float, int, Event]] = []
        self.order = 0
        self.next_at = 0.0
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None

    def _compose(self, until: float) -> None:
        while self.next_at < until:
            events = self.composer.next_step()
            length = 30 / self.composer.bpm
            for e in events:
                heapq.heappush(self.queue, (self.next_at + e.at * length, self.order, e))
                self.order += 1
            self.next_at += length
            state = self.composer.chord, self.composer.lengths
            if self.on_change and state != self.shown:
                self.shown = state
                self.on_change(self.composer.describe())

    def due(self, now: float) -> list[Message]:
        """Everything that should have been sent by now, in seconds of music."""
        self._compose(now + AHEAD)
        out = self.translator.volumes(self.composer.gains())
        while self.queue and self.queue[0][0] <= now:
            _, _, e = heapq.heappop(self.queue)
            out += self.translator.messages(e)
            if e.kind == "on":
                level = e.velocity / 127 * self.control.gain(e.part)
                self.peaks[e.part] = max(self.peaks[e.part], level)
        self.elapsed = now
        return out

    def _send(self, messages: list[Message]) -> None:
        for message in messages:
            self.port.send(message)

    def _play(self, seconds: float) -> None:
        began, next_glide, playing = time.perf_counter(), 0.0, True
        try:
            self._send(self.translator.setup())
            while not self.stopping.is_set() and self.elapsed < seconds:
                if self.control.playing != playing:
                    playing = self.control.playing
                    # Music time stands still during a pause
                    began = time.perf_counter() - self.elapsed
                    tr = self.translator
                    self._send(tr.restore() if playing else tr.silence())
                if not playing:
                    time.sleep(0.02)
                    continue
                now = time.perf_counter() - began
                self._send(self.due(now))
                if now >= next_glide:
                    next_glide = now + GLIDE_EVERY
                    self._send(self.translator.glide())
                    for part in self.peaks:
                        self.peaks[part] *= 0.9
                wake = min(next_glide, self.queue[0][0] if self.queue else math.inf)
                time.sleep(max(0.0, min(wake - (time.perf_counter() - began), 0.02)))
        except Exception as error:  # show it in the GUI instead of losing it
            self.error = f"{type(error).__name__}: {error}"
        try:
            self._send(self.translator.silence())
            for channel in range(16):
                self._send([Message("control_change", channel=channel, control=123)])
        except Exception:
            pass  # the device has gone

    def start(self, seconds: float = math.inf) -> None:
        sys.setswitchinterval(0.0005)  # so a busy GUI hands over sooner
        self.thread = threading.Thread(target=self._play, args=(seconds,), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=2)


def open_port(name: str):
    """The output whose name contains name; the only one, if name is empty."""
    names = mido.get_output_names()
    matches = [n for n in names if name.lower() in n.lower()]
    if len(matches) == 1 or (matches and name.lower() in [m.lower() for m in matches]):
        return mido.open_output(matches[0])
    listed = "\n  ".join(names) or "(none)"
    raise ValueError(f"choose one MIDI output with --midi NAME:\n  {listed}")


def save(composer: Composer, path: str, seconds: float, tuning: bool = False) -> None:
    """Write the music to a .mid file, one track per channel."""
    tempo, ticks = 500_000, 960  # 120 bpm, so that a second is 1920 ticks
    engine = MidiEngine(composer, None, tuning)
    tracks: dict[int, list] = {}
    last: dict[int, int] = {}

    def add(messages, at):
        tick = round(at * 1_000_000 / tempo * ticks)
        for m in messages:
            track = tracks.setdefault(m.channel, [])
            track.append(m.copy(time=tick - last.get(m.channel, 0)))
            last[m.channel] = tick

    add(engine.translator.setup(), 0.0)
    now, next_glide = 0.0, 0.0
    while now < seconds:
        add(engine.due(now), now)
        if now >= next_glide:
            add(engine.translator.glide(), now)
            next_glide += GLIDE_EVERY
        now = min(next_glide, engine.queue[0][0] if engine.queue else math.inf)
    add(engine.translator.silence(), seconds)

    file = mido.MidiFile(ticks_per_beat=ticks)
    meta = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=tempo)])
    file.tracks.append(meta)
    names = {channel: part for part, (channel, _, _) in PARTS.items()} | {DRUMS: "drums"}
    for channel, messages in sorted(tracks.items()):
        name = names.get(channel, f"choir {channel - 9}")
        file.tracks.append(mido.MidiTrack([mido.MetaMessage("track_name", name=name), *messages]))
    file.save(path)
