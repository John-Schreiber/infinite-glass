"""Defaults and presets, with a stand-in for the Surge patches."""

import json
from pathlib import Path

import pytest

from glass.control import CHOICES, Control
from glass.settings import Presets, Settings

ROOT = Path(__file__).resolve().parent.parent


class FakePatches:
    def __init__(self):
        self.chosen = {}

    def current(self, part):
        return self.chosen.get(part, "built-in")

    def play(self, part, name):
        if name == "broken":
            raise RuntimeError("silent")
        if name in (None, "built-in"):
            self.chosen.pop(part, None)
        else:
            self.chosen[part] = name


@pytest.fixture
def presets(tmp_path):
    file = tmp_path / "settings.json"
    file.write_text(json.dumps({
        "defaults": {"lead": "organ", "patches": {"arp": "a"}},
        "presets": {
            "disco": {"beat": "moroder", "bpm": 126, "patches": {"bass": "b"}},
            "odd": {"style": "adams", "patches": {"arp": "broken", "pad": "p"}},
        },
    }))
    return Presets(Settings(file), Control(mix_file=None), FakePatches())


def test_the_file_we_ship_is_valid():
    settings = Settings(ROOT / "settings.json")
    assert settings.presets
    for name in (None, *settings.presets):
        options = settings.resolve(name)
        assert all(options[key] in CHOICES[key] for key in CHOICES)


def test_presets_fill_in_from_the_defaults(presets):
    presets.use("disco")
    control = presets.control
    assert (control.beat, control.lead, control.bpm) == ("moroder", "organ", 126)
    assert presets.patches.chosen == {"arp": "a", "bass": "b"}
    presets.use(None)  # nothing of the preset is left behind
    assert (control.beat, control.lead, control.bpm) == ("wood", "organ", None)
    assert presets.patches.chosen == {"arp": "a"}


def test_one_broken_patch_does_not_stop_the_rest(presets):
    with pytest.raises(ValueError, match="arp: silent"):
        presets.use("odd")
    assert presets.control.style == "adams" and presets.patches.chosen["pad"] == "p"


def test_save_and_use_again(presets):
    presets.use("disco")
    presets.control.levels = {**presets.control.levels, "bass": -3.0}
    presets.patches.play("arp", None)  # built in, though the defaults say "a"
    presets.save(" mine ")
    expected = presets.now(), dict(presets.patches.chosen)
    presets.use(None)
    presets.use("mine")
    assert (presets.now(), presets.patches.chosen) == expected
    assert Settings(presets.settings.file).presets.keys() == {"disco", "odd", "mine"}


def test_save_defaults(presets):
    presets.use("disco")
    presets.save_defaults()
    again = Settings(presets.settings.file)
    assert again.resolve()["beat"] == "moroder" and "disco" in again.presets


def test_saving_keeps_edits_made_by_hand(presets):
    file = presets.settings.file
    data = json.loads(file.read_text())
    data["presets"]["by hand"] = {"beat": "none"}
    file.write_text(json.dumps(data))
    presets.save("mine")
    assert "by hand" in Settings(file).presets


@pytest.mark.parametrize("text", [
    "{", "[]", '{"patches": {}}', '{"defaults": []}', '{"defaults": {"style": "x"}}',
    '{"presets": {"a": {"bpm": 5}}}', '{"presets": {"a": {"playing": true}, "b": 1}}',
    '{"presets": {"a": {"patches": {"tuba": "x"}}}}', '{"presets": []}',
    '{"defaults": {"patches": {"arp": 5}}}', '{"defaults": {"bpm": null}}',
])  # fmt: skip
def test_mistakes_are_reported_and_never_overwritten(presets, text):
    presets.settings.file.write_text(text)
    with pytest.raises(ValueError):
        Settings(presets.settings.file)
    with pytest.raises(ValueError):
        presets.save("mine")
    assert presets.settings.file.read_text() == text


def test_names(presets):
    for name in ("", "  ", "x" * 41, "a\nb"):
        with pytest.raises(ValueError):
            presets.save(name)
    with pytest.raises(ValueError, match="disco"):
        presets.use("nothing")


def test_without_patches_as_with_midi(presets):
    midi = Presets(presets.settings, presets.control, None)
    midi.use("odd")
    midi.save("mine")
    midi.save_defaults()
    assert presets.settings.defaults["patches"] == {"arp": "a"}
    assert "patches" not in presets.settings.presets["mine"]
