"""Every combination runs without stuck notes, and nothing repeats that shouldn't."""

from collections import Counter
from itertools import product

import pytest

from glass.composer import GLASS_OPS, Composer, chord_name, transform_triad
from glass.control import CHOICES, Control
from glass.sources import SOURCES

NO_CPU = [s for s in CHOICES["source"] if s != "computer"]


def play(composer: Composer, steps: int, sounding: Counter) -> None:
    for _ in range(steps):
        last = 0.0
        for e in composer.next_step():
            assert 0 <= e.at < 1 and e.at >= last and 0 <= e.note <= 127
            last = e.at
            key = e.part, e.note, e.cents is not None
            if e.kind == "on":
                assert 1 <= e.velocity <= 127
                sounding[key] += 1
            elif e.kind == "off":
                sounding[key] -= 1
                assert sounding[key] >= 0, e
            else:
                assert sounding[key] == 1, e
        assert 0 <= composer.load <= 1


def assert_nothing_stuck(composer: Composer, sounding: Counter) -> None:
    """Whatever still sounds is either held on purpose or due to stop."""
    expected = Counter()
    for part, notes in composer.holding.items():
        expected.update((part, note, cents is not None) for note, cents in notes.items())
    for events in composer.offs.values():
        expected.update((e.part, e.note, e.cents is not None) for e in events)
    assert +sounding == expected
    assert sum(expected.values()) < 25


@pytest.mark.parametrize("source,freedom", list(product(CHOICES["source"], CHOICES["freedom"])))
def test_long_run(source, freedom):
    composer, sounding = Composer(Control(None, source=source, freedom=freedom)), Counter()
    play(composer, 150_000, sounding)
    assert_nothing_stuck(composer, sounding)


@pytest.mark.parametrize(
    "style,beat,lead",
    list(product(*(CHOICES[k] for k in ("style", "beat", "lead")))),
)
def test_styles(style, beat, lead):
    control = Control(None, source="golden", freedom="free", style=style, beat=beat, lead=lead)
    composer, sounding = Composer(control), Counter()
    play(composer, 20_000, sounding)
    assert_nothing_stuck(composer, sounding)


def test_switching_everything_while_playing():
    control = Control(None)
    composer, sounding = Composer(control), Counter()
    combos = list(product(NO_CPU, *(CHOICES[k] for k in ("freedom", "style", "beat", "lead"))))
    for i in range(len(combos)):
        values = combos[i * 37 % len(combos)]
        for key, value in zip(("source", "freedom", "style", "beat", "lead"), values):
            setattr(control, key, value)
        play(composer, 331, sounding)
        assert_nothing_stuck(composer, sounding)


@pytest.mark.parametrize("name", ["ecc", "zeta", "thue-morse", "golden", "lorenz"])
def test_source_never_repeats(name):
    source, readings = SOURCES[name](), []
    for _ in range(6000):
        for _ in range(40):
            source.advance()
        r = source.read()
        readings.append((r.op, r.contour, r.cycles, round(r.load, 2)))
    tail = readings[1000:]
    for period in range(1, len(tail) // 2):
        assert tail[period:] != tail[:-period], f"{name} repeats every {period} chords"
    assert {r[0] for r in readings} == {"P", "L", "R"}


def test_zeta_finds_every_zero():
    source, zeros = SOURCES["zeta"](), []
    for _ in range(1000):
        source.read()
        zeros.append(source.t)
    # From the published tables, by number. A skipped zero would shift them.
    for number, t in ((1, 14.134725), (2, 21.022040), (3, 25.010858), (10, 49.773832),
                      (100, 236.524230), (1000, 1419.422481)):  # fmt: skip
        assert abs(zeros[number - 1] - t) < 0.1 / t


def chords(steps=60_000, **settings):
    composer = Composer(Control(None, **settings))
    names = [chord_name(composer.chord)]
    for _ in range(steps):
        before = composer.chord_step
        composer.next_step()
        if composer.chord_step != before:
            names.append(chord_name(composer.chord))
    return names


def test_strict_keeps_the_progression():
    for source in NO_CPU:
        names = chords(source=source)
        trip = ["Cm", "Ab", "Fm", "F", "Am", "F", "Fm", "Ab"]
        assert names == (trip * len(names))[: len(names)]


def test_varied_visits_nearby_keys_and_returns():
    names = chords(source="thue-morse", freedom="varied")
    assert "Gm" in names and "Cm" in names
    # A Cm trip has 8 moves and a visit 12; between them we are always home
    i, trips = 0, Counter()
    while i + 12 < len(names):
        size = 8 if names[i + 1 : i + 4] == ["Ab", "Fm", "F"] else 12
        assert names[i + size] == "Cm"
        trips[size] += 1
        i += size
    assert trips[8] >= trips[12] > 0


def test_each_move_keeps_two_notes():
    def notes(chord):
        root, quality = chord
        return {root, (root + (4 if quality == "maj" else 3)) % 12, (root + 7) % 12}

    for root, quality, op in product(range(12), ("maj", "min"), "PLR"):
        chord = root, quality
        moved = transform_triad(*chord, op)
        assert len(notes(chord) & notes(moved)) == 2
        assert transform_triad(*moved, op) == chord
    assert tuple(reversed(GLASS_OPS)) == GLASS_OPS


def test_adams_blooms_and_settles():
    composer = Composer(Control(None, style="adams"))
    widths, cents = set(), set()
    for _ in range(3000):
        composer.next_step()
        held = composer.holding["choir"]
        widths.add(len(held))
        cents.update(round(c) for c in held.values())
    assert {1, 2, 3, 4, 5, 6} <= widths
    assert min(cents) <= -13 and max(cents) >= 14


def test_additive_cells_change_by_one_note():
    composer, sizes = Composer(Control(None, source="lorenz", style="additive")), []
    for _ in range(20_000):
        composer.next_step()
        if not sizes or sizes[-1] != composer.size:
            sizes.append(composer.size)
    assert all(abs(a - b) == 1 for a, b in zip(sizes, sizes[1:]))
    assert min(sizes) >= 3 and max(sizes) <= 8 and len(set(sizes)) >= 5


@pytest.mark.parametrize("style", CHOICES["style"])
def test_piano_pulse(style):
    composer = Composer(Control(None, style=style, lead="pulse", source="golden"))
    sizes = set()
    for step in range(3000):
        struck = [e for e in composer.next_step() if e.part == "arp" and e.kind == "on"]
        assert all(e.note in composer.voicing and e.at == 0 for e in struck)
        assert struck or (style == "adams" and step < 32)  # it never misses a beat
        sizes.add(len(struck))
    assert sizes == ({0, 1, 2, 3, 4} if style == "adams" else {3})


def test_moroder_arpeggio_runs_in_sixteenths_on_chord_notes():
    composer = Composer(Control(None, beat="moroder", source="golden", freedom="free"))
    for _ in range(5000):
        struck = [e for e in composer.next_step() if e.part == "synth" and e.kind == "on"]
        assert [e.at for e in struck] == [0, 0.5]
        chord = {n % 12 for n in composer.voicing}
        assert all(e.note % 12 in chord and 64 <= e.note <= 104 for e in struck)


def test_ensemble_gathers_behind_the_organ():
    def parts_by_load(beat):
        seen = {"quiet": set(), "loud": set()}
        composer = Composer(Control(None, lead="organ", beat=beat, source="golden"))
        for _ in range(6000):
            struck = {e.part for e in composer.next_step() if e.kind == "on"}
            if composer.load < 0.25:
                seen["quiet"] |= struck
            elif composer.load > 0.7:
                seen["loud"] |= struck
        return seen

    group = {"strings", "brass", "choir"}
    dark = parts_by_load("none")
    assert not dark["quiet"] & group and dark["loud"] >= group
    assert parts_by_load("moroder")["loud"] & group <= {"brass"}


@pytest.mark.parametrize("name", NO_CPU)
@pytest.mark.parametrize("seed", [-7, 19_999, 10**10])
def test_any_seed_works(name, seed):
    play(Composer(Control(None, source=name, freedom="free"), seed), 3000, Counter())
