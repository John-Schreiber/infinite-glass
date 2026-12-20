"""The engine with stand-in voices: timing, pauses and held-note tuning."""

import numpy as np
import pytest

pytest.importorskip("pedalboard")
from glass.composer import Composer
from glass.control import PARTS, Control
from glass.engine import SAMPLE_RATE, Engine


class FakeVoice:
    """Records its MIDI and puts out a constant signal."""

    def __init__(self):
        self.gain, self.peak, self.log, self.clock = 1.0, 0.1, [], 0
        self.quiet = 0

    def render(self, events, frames):
        offsets = [at for at, _ in events]
        assert offsets == sorted(offsets) and all(0 <= at < frames for at in offsets)
        self.log += [(self.clock + at, msg) for at, msg in events]
        self.clock += frames
        self.quiet = 0 if events else self.quiet + frames
        return np.full((2, frames), 0.01, np.float32)


def playing(seconds, frames=2048, **settings):
    engine = Engine(Composer(Control(None, **settings)), {p: FakeVoice() for p in PARTS})
    while engine.elapsed < seconds:
        engine.render(frames)
    return engine


def note_ons(voice):
    return [at for at, msg in voice.log if msg[0] & 0xF0 == 0x90]


def test_timing_is_exact_and_ignores_block_size():
    for frames in (480, 2048):
        starts = note_ons(playing(20, frames, bpm=100).voices["arp"])
        assert starts == [round(i * SAMPLE_RATE * 0.3) for i in range(len(starts))]


def test_tempo_change_does_not_jump():
    engine = playing(5, bpm=60)
    engine.control.bpm = 240
    while engine.elapsed < 10:
        engine.render()
    gaps = set(np.diff(note_ons(engine.voices["arp"])))
    assert gaps <= {24000, 6000}


def test_pause_fades_and_resumes_where_it_was():
    engine = playing(3)
    engine.control.playing = False
    fade = engine.render()
    assert abs(fade[0, 0]) > abs(fade[0, -1]) == 0
    clock = engine.clock
    for _ in range(50):
        assert not engine.render().any()
    assert engine.clock == clock
    engine.control.playing = True
    assert engine.render()[0, 0] == 0 and engine.clock > clock


def test_held_choir_notes_glide_on_their_own_channels():
    engine = playing(120, style="adams", source="golden", freedom="free")
    bends, sounding = {}, {}
    for _, (status, low, high) in engine.voices["choir"].log:
        kind, channel = status & 0xF0, status & 0x0F
        if kind == 0xE0:
            cents = ((high << 7 | low) - 8192) / 8192 * 200
            # A new note starts level; after that only small steps
            assert cents == 0 or abs(cents - bends[channel]) < 2
            bends[channel] = cents
        elif channel and kind == 0x90:
            assert channel not in sounding and bends[channel] == 0
            sounding[channel] = low
        elif channel:
            assert sounding.pop(channel) == low
    assert len(sounding) <= 6
    assert max(map(abs, bends.values())) > 5


def sounding(voice):
    """Notes still on, as (channel, note)."""
    on = set()
    for _, msg in voice.log:
        key = msg[0] & 0x0F, msg[1]
        if msg[0] & 0xF0 == 0x90:
            on.add(key)
        elif msg[0] & 0xF0 == 0x80:
            on.discard(key)
    return on


@pytest.mark.parametrize("part,settings", [
    ("arp", {}), ("pad", {}), ("bass", {"style": "adams"}),
    ("choir", {"style": "adams", "source": "golden"}),
])
def test_swapping_a_voice_on_the_next_cycle(part, settings):
    engine = playing(45, **settings)
    for _ in range(12):
        old, new = engine.voices[part], FakeVoice()
        before = sounding(old)
        assert before or part in ("arp", "bass")
        engine.swap(part, new)
        began = engine.elapsed
        while engine.voices[part] is old:
            engine.render()
            assert engine.elapsed - began < 10
        assert not sounding(old), "the old voice was left with a stuck note"
        for _ in range(150):
            engine.render()
        held = engine.composer.holding[part]
        if held:
            assert {note for _, note in sounding(new)} >= set(held)
        assert len(sounding(new)) <= len(held) + 2
        assert old not in [tail[0] for tail in engine.tails] and old in engine.retired
