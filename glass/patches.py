"""Which Surge patch plays each part: the built-in one, or your own choice."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .control import PARTS
from .surge_host import VOICES, SurgeVoice, find_surge

USER_PATCHES = Path.home() / "Documents/Surge XT/Patches"


class Patches:
    """Finds, loads and remembers patches. Load only on the main thread."""

    def __init__(self, surge: str | None = None, settings=None):
        self.vst, self.data = find_surge(surge)
        self.settings = settings  # where choose() saves
        self.engine = None  # set once it plays, so choose() can swap patches
        names = [
            path.relative_to(self.data).with_suffix("").as_posix()
            for folder in ("patches_factory", "patches_3rdparty")
            for path in (self.data / folder).rglob("*.fxp")
        ]
        # Your own patches go by their full path
        names += [p.with_suffix("").as_posix() for p in USER_PATCHES.rglob("*.fxp")]
        self.names = sorted(names, key=str.lower)
        self.chosen: dict[str, str] = {}  # part: patch, where not the built-in one

    def find(self, text: str) -> str:
        """A patch from its full name, or from any ending of it that is unique."""
        wanted = str(text).replace("\\", "/").removesuffix(".fxp").lower()
        matches = [n for n in self.names if n.lower() == wanted]
        matches = matches or [n for n in self.names if n.lower().endswith("/" + wanted)]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise ValueError(f"no patch called {text!r}; try --list-patches")
        raise ValueError(f"{text!r} could be:\n  " + "\n  ".join(matches))

    def set(self, part: str, name: str | None) -> None:
        """Choose a patch, or None for the built-in one, without loading it."""
        if part not in PARTS:
            raise ValueError(f"no part called {part!r}; use {', '.join(PARTS)}")
        name = name and self.find(name)
        if name in (None, VOICES[part].patch):
            self.chosen.pop(part, None)
        else:
            self.chosen[part] = name

    def current(self, part: str) -> str:
        return self.chosen.get(part, VOICES[part].patch)

    def load(self, part: str) -> SurgeVoice:
        spec = VOICES[part]
        if part not in self.chosen:
            return SurgeVoice(self.vst, self.data, spec)
        # The bass is written an octave up only because of its default patch
        spec = replace(spec, patch=self.chosen[part], accent=0,
                       transpose=-12 if part == "bass" else 0)
        voice = SurgeVoice(self.vst, self.data, spec)
        if voice.velocity_range() < 3:  # ignores velocity, so accents would be lost
            voice = SurgeVoice(self.vst, self.data, replace(spec, accent=-24))
        return voice

    def play(self, part: str, name: str | None) -> bool:
        """Switch a part from the next rhythmic cycle on, if it is a change.

        Raises ValueError or RuntimeError, and changes nothing, if it won't load.
        """
        before = dict(self.chosen)
        self.set(part, name)
        if self.chosen == before:
            return False
        try:
            voice = self.load(part)
        except Exception:
            self.chosen = before
            raise
        self.engine.swap(part, voice)
        return True

    def choose(self, part: str, name: str | None) -> None:
        """Like play(), and make it the default for this part.

        Raises OSError if it plays but could not be saved.
        """
        self.play(part, name)
        if not self.settings:
            return
        try:
            self.settings.read()
            patches = self.settings.defaults.setdefault("patches", {})
            if part in self.chosen:
                patches[part] = self.chosen[part]
            else:
                patches.pop(part, None)
            self.settings.write()
        except (OSError, ValueError) as error:
            raise OSError(f"playing, but not saved: {error}") from None
