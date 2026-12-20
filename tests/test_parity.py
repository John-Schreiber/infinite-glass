"""The browser version must play exactly what the Python version plays."""

import json
import shutil
import subprocess
from itertools import product
from pathlib import Path

import pytest

from glass.composer import Composer
from glass.control import CHOICES, Control

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="needs Node.js")
SOURCES = [s for s in CHOICES["source"] if s != "computer"]  # browsers lack it
KEYS = ("source", "freedom", "style", "beat", "lead")
COMBOS = [
    dict(zip(KEYS, combo))
    for combo in product(SOURCES, *(CHOICES[key] for key in KEYS[1:]))
]

# What happens at which step of the long runs, in every part of 600 steps
SCRIPT = {
    50: [["op", "P"], ["op", "L"], ["hit", "wood", 0.9]],
    130: [["override", "load", 0.9]],
    260: [["override", "contour", 3], ["override", "hold", 1], ["hit", "tom", 0.5]],
    330: [["op", "R"], ["set", {"bpm": 97.5}]],
    420: [["release", "load"], ["release", "contour"], ["release", "hold"]],
    500: [["override", "load", 0.0], ["hit", "claves", 1], ["hit", "shaker", 0]],
    580: [["release", "load"], ["set", {"bpm": None}]],
}


def long_run(i: int) -> dict:
    """Start on one combination and move to another every 600 steps."""
    combos = [COMBOS[(i * 53 + k * 101) % len(COMBOS)] for k in range(5)]
    script = {600 * k + at: acts for k in range(5) for at, acts in SCRIPT.items()}
    script |= {600 * k + 37: [["set", combos[k]]] for k in range(1, 5)}
    seed = (0, 7, -5, 1234)[i % 4]
    return {"settings": combos[0], "seed": seed, "steps": 3000, "script": script}


RUNS = [long_run(i) for i in range(12)] + [
    {"settings": combo, "seed": i % 9, "steps": 250, "script": {}}
    for i, combo in enumerate(COMBOS)
]
RUNS.append(  # a counter too big for JavaScript's 32-bit operators
    {
        "settings": {"source": "thue-morse", "freedom": "free"},
        "seed": 10**10, "steps": 3000, "script": {},
    }  # fmt: skip
)


def act(control: Control, kind: str, *args) -> None:
    if kind == "set":
        for key, value in args[0].items():
            setattr(control, key, value)
    elif kind == "op":
        control.apply({"op": args[0]})
    elif kind == "hit":
        control.apply({"hit": {"part": args[0], "strength": args[1]}})
    elif kind == "mute":
        control.muted = set(args[0])
    elif kind == "level":
        control.set_level(*args)
    elif kind == "override":
        control.apply({args[0]: args[1], "ttl": 3600})
    else:
        del control.temporary[args[0]]


def close(ours, theirs) -> bool:
    if ours is None or theirs is None:
        return ours is theirs
    return abs(ours - theirs) < 1e-6


def dump(runs: list, *args: str) -> list[str]:
    """What the browser's code makes of each run, as JSON."""
    script = str(Path(__file__).with_name("dump.js"))
    result = subprocess.run(
        [NODE, script, *args], input=json.dumps(runs), capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    played = result.stdout.splitlines()
    assert len(played) == len(runs)
    return played


@needs_node
def test_same_music():
    played = dump(RUNS)

    for run, line in zip(RUNS, played):
        composer = Composer(Control(mix_file=None, **run["settings"]), run["seed"])
        steps = json.loads(line)
        assert len(steps) == run["steps"]
        for step, (events, lengths, upcoming, *numbers, gains) in enumerate(steps):
            for action in run["script"].get(step, ()):
                act(composer.control, *action)
            ours = composer.next_step()
            where = run["settings"], run["seed"], step
            assert [list(e[:5]) for e in ours] == [e[:5] for e in events], where
            assert all(close(e.cents, e2[5]) for e, e2 in zip(ours, events)), where
            assert (list(composer.lengths), composer.upcoming(9)) == (lengths, upcoming), where
            state = composer.load, composer.bpm, composer.bloom()
            assert all(map(close, state, numbers)), where
            own = composer.gains()
            assert own.keys() == gains.keys(), where
            assert all(close(own[part], gains[part]) for part in own), where


MIDI_SCRIPT = {
    400: [["mute", ["arp", "wood"]], ["level", "choir", -7], ["level", "kick", 5]],
    700: [["mute", []], ["level", "kick", -39]],
}
MIDI_RUNS = [
    {
        "settings": COMBOS[i * 17 % len(COMBOS)],
        "seed": i, "steps": 1200, "script": MIDI_SCRIPT, "tuning": i % 2 == 0,
    }  # fmt: skip
    for i in range(30)
]


@needs_node
def test_same_midi():
    pytest.importorskip("mido")
    from glass.midi import Translator

    for run, line in zip(MIDI_RUNS, dump(MIDI_RUNS, "midi")):
        composer = Composer(Control(mix_file=None, **run["settings"]), run["seed"])
        translator = Translator(composer.control, run["tuning"])
        ours = translator.setup()
        for step in range(run["steps"]):
            for action in run["script"].get(step, ()):
                act(composer.control, *action)
            events = composer.next_step()
            ours += translator.volumes(composer.gains())
            for e in events:
                ours += translator.messages(e)
            ours += translator.glide()
        ours += translator.silence() + translator.restore()
        assert [m.bytes() for m in ours] == json.loads(line), run["settings"]


def test_same_presets():
    """web/presets.js holds a copy of settings.json, in the same order."""
    project = Path(__file__).parents[1]
    settings = (project / "settings.json").read_text(encoding="utf-8")
    page = (project / "web/presets.js").read_text(encoding="utf-8")
    assert page.partition("globalThis.GlassPresets = ")[2].rstrip(";\n") == settings.rstrip()
