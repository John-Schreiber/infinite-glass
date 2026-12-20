"""MIDI output: channels, notes in pairs, tuning and the .mid file."""

from collections import Counter
from itertools import product

import pytest

mido = pytest.importorskip("mido")
from glass.composer import Composer
from glass.control import CHOICES, PARTS, Control
from glass.midi import DRUM_NOTES, DRUMS, MidiEngine, save
from glass.midi import PARTS as CHANNELS


def perform(seconds, tuning=False, each=lambda engine, now: None, **settings):
    engine = MidiEngine(Composer(Control(None, **settings)), None, tuning)
    out, now = list(engine.translator.setup()), 0.0
    while now < seconds:
        each(engine, now)
        out += engine.due(now) + engine.translator.glide()
        now += 0.01
    return engine, out


def check_pairs(messages):
    """Every key goes down before it comes up; returns what is still down."""
    down = Counter()
    for m in messages:
        if m.type == "note_on":
            assert m.velocity > 0
            down[m.channel, m.note] += 1
        elif m.type == "note_off":
            assert down.pop((m.channel, m.note), 0)
    return down


def test_every_part_has_a_place():
    assert CHANNELS.keys() | DRUM_NOTES.keys() == set(PARTS)
    channels = [channel for channel, _, _ in CHANNELS.values()]
    assert len(set(channels)) == len(channels) and DRUMS not in channels


@pytest.mark.parametrize("style,beat", list(product(CHOICES["style"], CHOICES["beat"])))
@pytest.mark.parametrize("tuning", [False, True])
def test_no_stuck_notes(style, beat, tuning):
    engine, out = perform(90, tuning, style=style, beat=beat, lead="organ",
                          source="golden", freedom="free")
    down = check_pairs(out)
    assert down.keys() == engine.translator.sounding.keys() and len(down) < 25
    check_pairs([m for m in out if m.type == "note_on"] and out + engine.translator.silence())


def test_held_choir_notes_bend_apart():
    _, out = perform(240, True, style="adams", source="golden", freedom="free")
    bends = {m.pitch for m in out if m.type == "pitchwheel"}
    assert min(bends) < -400 and max(bends) > 400  # 10 cents is about 410
    _, plain = perform(80, False, style="adams")
    assert not [m for m in plain if m.type == "pitchwheel"]


def test_faders_mute_and_swell():
    def mute(engine, now):
        if now > 5:
            engine.control.muted = {"arp", "wood"}

    _, out = perform(10, each=mute)
    volumes = [m.value for m in out if m.type == "control_change"
               and m.control == 7 and m.channel == CHANNELS["arp"][0]]
    assert volumes == [100, 0]


def test_file(tmp_path):
    path = tmp_path / "piece.mid"
    save(Composer(Control(None, style="adams", beat="moroder")), str(path), 60)
    file = mido.MidiFile(path)
    assert 59 < file.length < 61
    for track in file.tracks:
        assert not check_pairs([m for m in track if not m.is_meta])
    kicks = [m for m in file if m.type == "note_on" and m.note == 36 and m.channel == DRUMS]
    assert len(kicks) == pytest.approx(60 * 152 / 60, abs=2)


def test_live_timing():
    """Real clock: notes leave when they should."""
    import time

    sent = []

    class Port:
        def send(self, message):
            sent.append((time.perf_counter(), message))

    engine = MidiEngine(Composer(Control(None, bpm=150)), Port())
    engine.start(3)
    engine.thread.join()
    assert not engine.error
    times = [at for at, m in sent if m.type == "note_on" and m.channel == 0]
    late = [at - times[0] - i * 0.2 for i, at in enumerate(times)]
    assert len(times) in (15, 16)
    assert max(late) - min(late) < 0.025, late
