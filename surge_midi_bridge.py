# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["numpy", "pedalboard", "sounddevice", "textual", "mido", "python-rtmidi"]
# ///
"""Play Surge XT directly from the Infinite Glass browser version over Web MIDI.

Reuses glass.surge_host, glass.patches.Patches, and glass.gui's PatchPicker so
all music generation stays in the browser (web/composer.js) while you keep
Surge XT patch browsing, hot-swapping, and mixer controls in the terminal.

Usage:
    uv run surge_midi_bridge.py              # TUI, auto-picks loopMIDI / IAC / first port
    uv run surge_midi_bridge.py --plain      # headless, no TUI
    uv run surge_midi_bridge.py --list       # list available MIDI input ports
    uv run surge_midi_bridge.py --port NAME  # match a specific MIDI input port
"""

from __future__ import annotations

import argparse
import queue
import threading
import time

import mido
import numpy as np
import sounddevice as sd

from glass.control import PARTS, Control
from glass.patches import Patches
from glass.settings import Settings
from glass.surge_host import SAMPLE_RATE, SurgeVoice

# Matches web/midi.js channel layout (0-indexed MIDI channels 0..15).
CHANNEL_TO_PART = {
    0: "arp",
    1: "bass",
    2: "pad",
    3: "organ",
    4: "brass",
    5: "strings",
    6: "choir",
    7: "synthbass",
    8: "synth",
}
DRUM_CHANNEL = 9
DRUM_NOTES = {
    75: "claves",
    76: "wood",
    77: "wood",
    45: "tom",
    70: "shaker",
    36: "kick",
    42: "hat",
    39: "clap",
}
TUNED_CHOIR_CHANNELS = range(10, 16)
VIRTUAL_HINTS = ("loopmidi", "iac", "infinite", "midi")


def pick_port(names: list[str], explicit: str | None) -> str:
    if not names:
        raise SystemExit(
            "No MIDI input ports found. Start loopMIDI (Windows) or enable IAC Driver (macOS) and try again."
        )
    if explicit:
        needle = explicit.lower()
        for name in names:
            if needle in name.lower():
                return name
        raise SystemExit(f"No MIDI input matching {explicit!r}. Available: {', '.join(names)}")
    for hint in VIRTUAL_HINTS:
        for name in names:
            if hint in name.lower():
                return name
    return names[0]


class SurgeBridge:
    """Hosts Surge XT voices, accepts Web MIDI, and swaps patches safely."""

    def __init__(self, port_name: str, patches: Patches, control: Control, block: int = 256):
        self.port_name = port_name
        self.patches = patches
        self.control = control
        self.block = block
        self.voices: dict[str, SurgeVoice] = {part: patches.load(part) for part in PARTS}
        self.swaps: queue.SimpleQueue[tuple[str, SurgeVoice]] = queue.SimpleQueue()
        self.inbox: queue.SimpleQueue[tuple[str, bytes]] = queue.SimpleQueue()
        self.peaks: dict[str, float] = {part: 0.0 for part in PARTS}
        self.last_midi: str = "waiting for notes…"
        self.error: str | None = None
        self.midi_port = None
        self.stream = None
        patches.engine = self

    def swap(self, part: str, voice: SurgeVoice) -> None:
        self.swaps.put((part, voice))

    def _on_midi(self, msg: mido.Message) -> None:
        raw = bytes(msg.bytes())
        if len(raw) < 2:
            return
        status = raw[0] & 0xF0
        ch = raw[0] & 0x0F
        if ch == DRUM_CHANNEL:
            if status in (0x80, 0x90):
                part = DRUM_NOTES.get(raw[1])
                if part:
                    self.inbox.put((part, bytes([status, raw[1], raw[2]])))
                    if status == 0x90 and raw[2] > 0:
                        self.last_midi = f"{part} {raw[1]}"
        elif ch in CHANNEL_TO_PART:
            part = CHANNEL_TO_PART[ch]
            if status in (0x80, 0x90, 0xE0) or (status == 0xB0 and raw[1] in (1, 7, 11, 74, 123)):
                self.inbox.put((part, bytes([status, *raw[1:]])))
                if status == 0x90 and raw[2] > 0:
                    self.last_midi = f"{part} {raw[1]}"
        elif ch in TUNED_CHOIR_CHANNELS and status in (0x80, 0x90, 0xE0, 0xB0):
            self.inbox.put(("choir", raw))
            if status == 0x90 and raw[2] > 0:
                self.last_midi = f"choir (ch {ch + 1}) {raw[1]}"

    def _audio_cb(self, outdata: np.ndarray, frames: int, _time_info, _status) -> None:
        while True:
            try:
                part, voice = self.swaps.get_nowait()
            except queue.Empty:
                break
            self.voices[part] = voice

        batches: dict[str, list[tuple[int, bytes]]] = {}
        while True:
            try:
                part, raw = self.inbox.get_nowait()
            except queue.Empty:
                break
            batches.setdefault(part, []).append((0, raw))

        mix = np.zeros((2, frames), dtype=np.float32)
        for part, voice in self.voices.items():
            gain = float(self.control.gain(part))
            audio = voice.render(batches.get(part, []), frames) * gain
            peak = float(np.max(np.abs(audio))) if audio.size else 0.0
            self.peaks[part] = max(peak, self.peaks[part] * 0.85)
            mix += audio
        np.tanh(mix, out=mix)
        outdata[:] = mix.T

    def start(self) -> None:
        self.midi_port = mido.open_input(self.port_name, callback=self._on_midi)
        self.stream = sd.OutputStream(
            samplerate=SAMPLE_RATE,
            blocksize=self.block,
            channels=2,
            dtype="float32",
            callback=self._audio_cb,
        )
        self.stream.start()

    def stop(self) -> None:
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        if self.midi_port:
            self.midi_port.close()
            self.midi_port = None


def run_tui(bridge: SurgeBridge) -> None:
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import VerticalScroll
    from textual.widgets import Footer, Header, Static

    from glass.gui import Fader, Meter, PatchPicker, clean

    class BridgeApp(App):
        CSS = """
        #info { padding: 0 1; color: $text-muted; height: 1; }
        .row { layout: horizontal; height: 1; padding: 0 1; }
        .row.picked { background: $boost; }
        .name { width: 12; }
        .flags { width: 4; color: $warning; }
        .patch { width: 32; color: $text-muted; margin-left: 1; }
        Fader { width: 18; }
        Meter { width: 1fr; margin-left: 1; }
        """
        BINDINGS = [
            Binding("up", "level(1)", "Louder"),
            Binding("down", "level(-1)", "Quieter"),
            Binding("k", "move(-1)", "Prev part"),
            Binding("j", "move(1)", "Next part"),
            Binding("m", "mute", "Mute"),
            Binding("s", "solo", "Solo"),
            Binding("r", "reset_mix", "Reset"),
            Binding("p", "pick_patch", "Patch"),
            Binding("q", "quit", "Quit"),
        ]

        def __init__(self):
            super().__init__()
            self.picked = 0
            self.rows: dict[str, tuple[Static, Static, Fader, Meter, Static]] = {}

        def compose(self) -> ComposeResult:
            yield Header(show_clock=False)
            yield Static(f"MIDI In: {bridge.port_name}  |  waiting…", id="info")
            with VerticalScroll():
                for i, part in enumerate(PARTS):
                    with Static(classes="row picked" if i == 0 else "row", id=f"row-{part}"):
                        name = Static(part, classes="name")
                        flags = Static("", classes="flags")
                        fader = Fader()
                        meter = Meter()
                        patch = Static(clean(bridge.patches.current(part).split("/")[-1], 30), classes="patch")
                        self.rows[part] = (name, flags, fader, meter, patch)
                        yield name
                        yield flags
                        yield fader
                        yield meter
                        yield patch
            yield Footer()

        def on_mount(self) -> None:
            self.title = "Infinite Glass — Surge MIDI Bridge"
            self.set_interval(1 / 15, self.refresh_ui)

        def current_part(self) -> str:
            return PARTS[self.picked]

        def refresh_ui(self) -> None:
            self.query_one("#info", Static).update(
                f"MIDI In: {bridge.port_name}  |  Last: {bridge.last_midi}"
            )
            for i, part in enumerate(PARTS):
                row = self.query_one(f"#row-{part}")
                row.set_class(i == self.picked, "picked")
                _, flags, fader, meter, patch = self.rows[part]
                muted = "M" if part in bridge.control.muted else " "
                solo = "S" if part in bridge.control.solo else " "
                flags.update(f"{muted}{solo}")
                fader.db = bridge.control.levels[part]
                meter.feed(bridge.peaks.get(part, 0.0))
                patch.update(clean(bridge.patches.current(part).split("/")[-1], 30))

        def action_move(self, delta: int) -> None:
            self.picked = (self.picked + delta) % len(PARTS)

        def action_level(self, delta: int) -> None:
            part = self.current_part()
            bridge.control.set_level(part, bridge.control.levels[part] + delta)

        def action_mute(self) -> None:
            part = self.current_part()
            if part in bridge.control.muted:
                bridge.control.muted.remove(part)
            else:
                bridge.control.muted.add(part)

        def action_solo(self) -> None:
            part = self.current_part()
            if part in bridge.control.solo:
                bridge.control.solo.remove(part)
            else:
                bridge.control.solo.add(part)

        def action_reset_mix(self) -> None:
            bridge.control.reset_levels()
            bridge.control.muted.clear()
            bridge.control.solo.clear()

        def action_pick_patch(self) -> None:
            part = self.current_part()
            self.push_screen(PatchPicker(bridge.patches, part))

    BridgeApp().run()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--list", action="store_true", help="List MIDI input ports and exit")
    p.add_argument("--port", help="Substring matching the MIDI input port to open")
    p.add_argument("--surge", help="Path to Surge XT.vst3 if not in a standard location")
    p.add_argument("--block", type=int, default=256, help="Audio buffer size in frames (default: 256)")
    p.add_argument("--plain", action="store_true", help="Run headless without the TUI")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    inputs = mido.get_input_names()
    if args.list:
        for name in inputs:
            print(name)
        if not inputs:
            print("(no MIDI input ports)")
        return

    port_name = pick_port(inputs, args.port)
    settings = Settings()
    patches = Patches(surge=args.surge, settings=settings)
    for part, patch in settings.defaults.get("patches", {}).items():
        if part in PARTS:
            patches.set(part, patch)

    control = Control()
    print(f"Loading Surge XT voices from {patches.vst} ...")
    bridge = SurgeBridge(port_name, patches, control, block=args.block)
    bridge.start()
    try:
        if args.plain:
            print(f"Listening on MIDI input: {port_name}. Press Ctrl+C to quit.")
            while True:
                time.sleep(0.25)
        else:
            run_tui(bridge)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()
