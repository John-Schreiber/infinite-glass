"""Patch names and choices. Uses the installed Surge library, not its sound."""

import json

import pytest

pytest.importorskip("pedalboard")
from glass.patches import Patches
from glass.settings import Settings
from glass.surge_host import VOICES


@pytest.fixture
def patches(tmp_path):
    try:
        return Patches(settings=Settings(tmp_path / "settings.json"))
    except SystemExit:
        pytest.skip("Surge XT is not installed")


def test_names(patches):
    assert patches.find("organ 1") == "patches_factory/Keys/Organ 1"
    assert patches.find("patches_factory\\Keys\\Organ 1.fxp") == "patches_factory/Keys/Organ 1"
    for wrong in ("no such patch", "", "rgan 1", 5):
        with pytest.raises(ValueError):
            patches.find(wrong)
    for spec in VOICES.values():
        assert patches.find(spec.patch) == spec.patch


def test_choices(patches):
    patches.set("arp", "Organ 1")
    assert patches.current("arp") == "patches_factory/Keys/Organ 1"
    patches.set("arp", None)
    assert patches.current("arp") == VOICES["arp"].patch and not patches.chosen
    with pytest.raises(ValueError):
        patches.set("tuba", "Organ 1")


def test_a_patch_that_fails_changes_nothing(patches, monkeypatch):
    def broken(part):
        raise RuntimeError("silent")

    monkeypatch.setattr(patches, "load", broken)
    with pytest.raises(RuntimeError):
        patches.choose("arp", "Organ 1")
    assert not patches.chosen and not patches.settings.file.exists()


def test_choices_are_saved_as_defaults(patches, monkeypatch):
    monkeypatch.setattr(patches, "load", lambda part: None)
    swapped = []
    patches.engine = type("Engine", (), {"swap": lambda self, *a: swapped.append(a)})()
    patches.choose("arp", "Organ 1")
    saved = json.loads(patches.settings.file.read_text())["defaults"]["patches"]
    assert saved == {"arp": "patches_factory/Keys/Organ 1"}
    patches.play("pad", "PPG Choir")  # as a preset does: nothing saved
    patches.choose("arp", None)
    assert json.loads(patches.settings.file.read_text())["defaults"]["patches"] == {}
    assert not patches.play("arp", None) and len(swapped) == 3
