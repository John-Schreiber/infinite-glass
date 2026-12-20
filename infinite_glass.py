# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["numpy", "pedalboard", "sounddevice", "textual", "psutil", "mido", "python-rtmidi"]
# ///
"""Endless music in the style of Philip Glass and John Adams, played by Surge XT.

See README.md, or run with --help.
"""

from __future__ import annotations

import argparse
import math
import sys
import time

from glass.composer import Composer
from glass.control import CHOICES, PARTS, Control
from glass.settings import Presets, Settings


def address(text: str) -> tuple[str, int]:
    host, _, port = text.rpartition(":")
    if not host or not port.isdecimal() or not 0 < int(port) < 65536:
        raise argparse.ArgumentTypeError("use HOST:PORT, such as 127.0.0.1:9123")
    return host, int(port)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    for name, text in (
        ("source", "where the numbers come from"),
        ("freedom", "how much the source may change"),
        ("style", "how the chords are played"),
        ("beat", "percussion"),
        ("lead", "what plays the fast notes"),
    ):
        p.add_argument(f"--{name}", choices=CHOICES[name], help=text)
    p.add_argument("--preset", metavar="NAME",
                   help="start with a preset from settings.json")
    p.add_argument("--list-presets", action="store_true", help="list the presets")
    p.add_argument("--harmony", choices=("glass", "ecc"),
                   help="shortcut: glass with strict, or ecc with free")
    p.add_argument("--bpm", type=float,
                   help="quarter notes per minute (default: 122, or 152 for adams)")
    p.add_argument("--seed", type=int, default=0,
                   help="start the source elsewhere, for a different piece")
    p.add_argument("--no-percussion", action="store_true", help="same as --beat none")
    p.add_argument("--udp", nargs="?", type=address, const=("127.0.0.1", 9123),
                   metavar="HOST:PORT", help="accept control messages "
                   "(default address: 127.0.0.1:9123)")
    p.add_argument("--midi", nargs="?", const="", metavar="NAME",
                   help="play on this MIDI output instead of Surge XT")
    p.add_argument("--midi-tuning", action="store_true",
                   help="let held choir notes bend to pure intervals (channels 11-16)")
    p.add_argument("--save-midi", metavar="FILE",
                   help="write a .mid file instead of playing (--seconds, default: 180)")
    p.add_argument("--plain", action="store_true", help="text instead of the GUI")
    p.add_argument("--seconds", type=float,
                   help="stop after this long; implies --plain (--dry-run: 120)")
    p.add_argument("--dry-run", action="store_true",
                   help="print the chords without sound or Surge XT")
    p.add_argument("--patch", action="append", default=[], metavar="PART=PATCH",
                   help="play a part with another Surge patch, this time only")
    p.add_argument("--list-patches", nargs="?", const="", metavar="WORD",
                   help="list the Surge patches, or those containing WORD")
    p.add_argument("--surge", metavar="PATH", help="path to Surge XT.vst3")
    args = p.parse_args()
    if args.bpm is not None and not 20 <= args.bpm <= 400:
        p.error("--bpm must be between 20 and 400")
    if args.seconds is not None and not args.seconds > 0:
        p.error("--seconds must be positive")
    return args


def chosen_settings(args: argparse.Namespace, options: dict) -> dict:
    """The preset or defaults, with the command line on top."""
    chosen = {name: options[name] for name in (*CHOICES, "bpm")}
    if args.bpm:
        chosen["bpm"] = args.bpm
    if args.harmony:
        chosen["source"] = args.harmony
        chosen["freedom"] = "free" if args.harmony == "ecc" else "strict"
    if args.no_percussion:
        chosen["beat"] = "none"
    for name in CHOICES:
        if getattr(args, name):
            chosen[name] = getattr(args, name)
    return chosen


def dry_run(composer: Composer, seconds: float) -> None:
    now, shown = 0.0, None
    while now < seconds:
        composer.next_step()
        state = composer.chord, composer.lengths
        if state != shown:
            shown = state
            print(f"{now:7.1f}s  {composer.describe()}")
        now += 30 / composer.bpm


def load_voices(patches) -> dict:
    # Surge has to be loaded on the main thread, so this comes before the GUI
    voices, began = {}, time.perf_counter()
    for i, part in enumerate(PARTS, 1):
        print(f"\rLoading Surge XT: {i}/{len(PARTS)} {part:<10}", end="", flush=True)
        try:
            voices[part] = patches.load(part)
        except (RuntimeError, ValueError, OSError) as error:
            raise SystemExit(f"\n{part}: {error}")
    print(f"\rLoaded {len(voices)} instruments in {time.perf_counter() - began:.0f} s")
    return voices


def surge_engine(args, options: dict, settings: Settings, composer: Composer, show):
    from glass.engine import Engine
    from glass.patches import Patches

    patches = Patches(args.surge, settings)
    try:
        for part, name in options["patches"].items():
            patches.set(part, name)
        for choice in args.patch:
            part, _, name = choice.partition("=")
            patches.set(part, name)
    except ValueError as error:
        raise SystemExit(f"{part}: {error}")
    engine = Engine(composer, load_voices(patches), show)
    engine.patches, patches.engine = patches, engine
    return engine


def midi_engine(args, composer: Composer, show):
    from glass import midi

    try:
        port = midi.open_port(args.midi)
    except (ValueError, OSError) as error:
        raise SystemExit(str(error))
    print(f"Playing on {port.name}")
    engine = midi.MidiEngine(composer, port, args.midi_tuning, show)
    engine.patches = None  # the synth decides how the parts sound
    return engine


class Keys:
    """Keyboard control for --plain, on Windows."""

    def __init__(self, control: Control):
        self.control = control
        self.part = 0
        self.works = sys.platform == "win32" and sys.stdin and sys.stdin.isatty()
        if self.works:
            print("1-9, 0 or [ ] pick a part, Up/Down volume, M mute, S solo, R reset,\n"
                  "H glass/ecc, Space pause, Ctrl+C stop.")

    def poll(self) -> None:
        if not self.works:
            return
        import msvcrt

        while msvcrt.kbhit():
            key = msvcrt.getwch()
            if key == "\x03":
                raise KeyboardInterrupt
            if key in "\x00\xe0":
                key = {"H": "+", "P": "-"}.get(msvcrt.getwch(), "")
            if key:
                self.press(key.lower())

    def press(self, key: str) -> None:
        control = self.control
        if key in "1234567890":
            self.part = (int(key) - 1) % 10
        elif key in "[]":
            self.part = (self.part + (1 if key == "]" else -1)) % len(PARTS)
        part = PARTS[self.part]
        if key in "+=-":
            control.set_level(part, control.levels[part] + (-1 if key == "-" else 1))
        elif key == "m":
            control.muted = control.muted ^ {part}
        elif key == "s":
            control.solo = control.solo ^ {part}
        elif key == "r":
            control.reset_levels()
            print("  volume: all parts back to default")
            return
        elif key == "h":
            print(f"  harmony: {control.toggle_ecc()} from the next chord")
            return
        elif key == " ":
            control.playing = not control.playing
            print("  playing" if control.playing else "  paused")
            return
        elif key not in "1234567890[]":
            return
        marks = " muted" * (part in control.muted) + " solo" * (part in control.solo)
        print(f"  {part} {control.levels[part]:+.0f} dB{marks}")


def main() -> None:
    args = parse_args()
    if args.list_patches is not None:
        from glass.patches import Patches

        word = args.list_patches.lower()
        print(*(n for n in Patches(args.surge).names if word in n.lower()), sep="\n")
        return
    try:
        settings = Settings()
        if args.list_presets:
            for name, options in settings.presets.items():
                choices = ", ".join(str(options[k]) for k in (*CHOICES, "bpm") if k in options)
                print(f"{name}: {choices}")
            return
        options = settings.resolve(args.preset)
    except ValueError as error:
        raise SystemExit(str(error))
    control = Control(**({"mix_file": None} if args.dry_run or args.save_midi else {}),
                      **chosen_settings(args, options))
    if "levels" in options:
        control.levels.update(options["levels"])
    composer = Composer(control, args.seed)
    if args.dry_run:
        return dry_run(composer, args.seconds or 120)
    if args.save_midi:
        from glass import midi

        try:
            midi.save(composer, args.save_midi, args.seconds or 180, args.midi_tuning)
        except OSError as error:
            raise SystemExit(f"Cannot write {args.save_midi}: {error}")
        return print(f"Wrote {args.save_midi}")

    udp = None
    if args.udp:
        try:
            control.start_udp(*args.udp)
        except OSError as error:
            raise SystemExit(f"Cannot listen on {args.udp[0]}:{args.udp[1]}: {error}")
        udp = f"{args.udp[0]}:{args.udp[1]}"

    interactive = sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()
    plain = args.plain or args.seconds is not None or not interactive
    show = (lambda line: print(line, flush=True)) if plain else None
    if args.midi is None:
        engine = surge_engine(args, options, settings, composer, show)
    else:
        engine = midi_engine(args, composer, show)
    engine.presets = Presets(settings, control, engine.patches)
    engine.presets.current = args.preset or ""
    control.start_stdin()
    if plain:
        if udp:
            print(f"Listening for UDP on {udp}")
        keys = Keys(control)
        engine.start(args.seconds or math.inf)
        try:
            while engine.thread.is_alive():
                keys.poll()
                time.sleep(0.03)
        except KeyboardInterrupt:
            print("Stopped.")
    else:
        from glass import gui

        engine.start()
        gui.run(engine, udp)
    engine.stop()
    if engine.error:
        raise SystemExit(f"Audio stopped: {engine.error}")


if __name__ == "__main__":
    main()
