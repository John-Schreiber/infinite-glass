"""settings.json: the defaults the program starts with, and named presets.

Both hold the same kind of object: any of the choices, a tempo, patches and
levels. What a preset leaves out comes from the defaults.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .control import CHOICES, PARTS, Control, fields, parse_settings

FILE = Path(__file__).resolve().parent.parent / "settings.json"
OPTIONS = (*CHOICES, "bpm", "levels", "patches")
BUILT_IN = {name: getattr(Control(mix_file=None), name) for name in (*CHOICES, "bpm")}


def check(options: dict, where: str) -> dict:
    """Raise ValueError unless this is a valid set of options."""
    try:
        if options == {}:
            return options
        fields(options, OPTIONS, "it")
        if rest := {k: v for k, v in options.items() if k != "patches"}:
            parse_settings(rest)
        patches = options.get("patches", {})
        if not isinstance(patches, dict):
            raise ValueError("patches must be an object")
        for part, name in patches.items():
            if part not in PARTS or not isinstance(name, str):
                raise ValueError(f"patches has no part {part!r}, or not a name for it")
    except ValueError as error:
        raise ValueError(f"{where}: {error}") from None
    return options


class Settings:
    """The file. Read again before each change, so edits made by hand survive."""

    def __init__(self, file: Path = FILE):
        self.file = file
        self.defaults: dict = {}
        self.presets: dict[str, dict] = {}
        self.read()

    def read(self) -> None:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except ValueError as error:
            raise ValueError(f"{self.file.name} is not valid JSON: {error}") from None
        if not isinstance(data, dict) or not data.keys() <= {"defaults", "presets"}:
            raise ValueError(f"{self.file.name} may only hold defaults and presets")
        defaults, presets = data.get("defaults", {}), data.get("presets", {})
        if not isinstance(presets, dict):
            raise ValueError("presets must be an object")
        check(defaults, "defaults")
        for name, options in presets.items():
            check(options, f"preset {name!r}")
        self.defaults, self.presets = defaults, presets

    def write(self) -> None:
        data = {"defaults": self.defaults, "presets": self.presets}
        new = self.file.with_suffix(".tmp")  # so a crash cannot leave half a file
        new.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(new, self.file)

    def resolve(self, preset: str | None = None) -> dict:
        """Every option for a preset, or for a plain start."""
        options = {}
        if preset is not None:
            if preset not in self.presets:
                known = ", ".join(self.presets) or "none yet"
                raise ValueError(f"no preset called {preset!r}; there are: {known}")
            options = self.presets[preset]
        patches = {**self.defaults.get("patches", {}), **options.get("patches", {})}
        return {**BUILT_IN, **self.defaults, **options, "patches": patches}


class Presets:
    """Uses and saves presets while the music plays. Main thread only."""

    def __init__(self, settings: Settings, control: Control, patches):
        self.settings = settings
        self.control = control
        self.patches = patches
        self.current = ""  # the preset used last

    @property
    def names(self) -> list[str]:
        return list(self.settings.presets)

    def use(self, name: str | None) -> None:
        """Switch to a preset, or to the defaults, from the next rhythmic cycle.

        Raises ValueError if there is no such preset, or if a patch won't load;
        in that case everything else in it is used.
        """
        self.settings.read()
        options = self.settings.resolve(name)
        for key in BUILT_IN:
            setattr(self.control, key, options[key])
        if "levels" in options:
            self.control.levels = {**dict.fromkeys(PARTS, 0.0), **options["levels"]}
        self.current = name or ""
        failed = []
        for part in PARTS if self.patches else ():  # none with MIDI output
            try:
                self.patches.play(part, options["patches"].get(part))
            except (ValueError, RuntimeError, OSError) as error:
                failed.append(f"{part}: {error}")
        if failed:
            raise ValueError("\n".join(failed))

    def now(self) -> dict:
        """The present sound as a set of options."""
        options = {key: getattr(self.control, key) for key in CHOICES}
        if self.control.bpm:
            options["bpm"] = self.control.bpm
        if any(self.control.levels.values()):
            options["levels"] = {p: db for p, db in self.control.levels.items() if db}
        if self.patches and self.patches.chosen:
            options["patches"] = dict(self.patches.chosen)
        return options

    def save(self, name: str) -> None:
        """Keep the present sound as a preset, replacing one of the same name."""
        name = name.strip()
        if not name or len(name) > 40 or not name.isprintable():
            raise ValueError("a preset needs a name of up to 40 characters")
        self.settings.read()
        options = self.now()
        # Parts on their built-in sound, where the defaults say otherwise
        for part in self.settings.defaults.get("patches", {}) if self.patches else ():
            if part not in self.patches.chosen:
                options.setdefault("patches", {})[part] = self.patches.current(part)
        self.settings.presets[name] = options
        self.settings.write()
        self.current = name

    def save_defaults(self) -> None:
        """Start with the present sound from now on."""
        self.settings.read()
        before = self.settings.defaults
        self.settings.defaults = self.now()
        if not self.patches and "patches" in before:
            self.settings.defaults["patches"] = before["patches"]
        self.settings.defaults.pop("levels", None)  # mix.json remembers those
        self.settings.write()
