"""Everything that can be changed while the music plays.

One Control object holds the settings. The keyboard, the GUI, stdin and UDP all
write to it; the composer and the engine read it. Messages follow
control.schema.json.
"""

from __future__ import annotations

import json
import math
import socket
import sys
import threading
import time
from collections import deque
from pathlib import Path

PARTS = (
    "arp", "bass", "pad", "claves", "wood", "tom", "shaker",
    "organ", "brass", "strings", "choir", "synthbass", "kick", "hat", "clap", "synth",
)  # fmt: skip
CHOICES = {
    "source": ("glass", "ecc", "zeta", "thue-morse", "golden", "lorenz", "computer"),
    "freedom": ("strict", "varied", "free"),
    "style": ("glass", "additive", "adams"),
    "beat": ("wood", "moroder", "none"),
    "lead": ("piano", "pulse", "organ"),
}
HIT_PARTS = ("claves", "wood", "tom", "shaker")
MESSAGE = ("v", "from", "seq", "ttl", "load", "op", "contour", "hold", "hit", "set", "get")
MAX_PACKET = 1400
DEFAULT_TTL = 30
MIX_FILE = Path(__file__).resolve().parent.parent / "mix.json"


def number(value, low: float, high: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} must be a number")
    if not low <= value <= high:  # also catches NaN
        raise ValueError(f"{what} must be between {low:g} and {high:g}")
    return value


def whole(value, low: int, high: float, what: str) -> int:
    if number(value, low, high, what) != int(value):
        raise ValueError(f"{what} must be a whole number")
    return int(value)


def one_of(value, options, what: str) -> str:
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"{what} must be one of {', '.join(options)}")
    return value


def fields(value, allowed, what: str) -> dict:
    if not isinstance(value, dict) or not value:
        raise ValueError(f"{what} must be an object with at least one field")
    for key in value:
        if key not in allowed:
            raise ValueError(f"unknown field {key[:40]!r} in {what}")
    return value


def scaled(raw: dict) -> float:
    """Turn {"value", "min", "max", "scale"} into 0..1."""
    fields(raw, ("value", "min", "max", "scale"), "load")
    if not {"value", "min", "max"} <= raw.keys():
        raise ValueError("load needs value, min and max")
    value, low, high = (
        float(number(raw[k], -1e300, 1e300, k)) for k in ("value", "min", "max")
    )
    if low == high:
        raise ValueError("min and max must differ")
    if one_of(raw.get("scale", "linear"), ("linear", "log"), "scale") == "log":
        if low <= 0 or high <= 0:
            raise ValueError("log needs min and max above 0")
        low, high = math.log(low), math.log(high)
        value = math.log(value) if value > 0 else min(low, high)
    value = max(min(low, high), min(max(low, high), value))
    return (value - low) / (high - low)


def parse_settings(new) -> dict:
    fields(new, (*CHOICES, "bpm", "playing", "levels", "muted"), "set")
    for key in CHOICES.keys() & new.keys():
        one_of(new[key], CHOICES[key], key)
    if "bpm" in new:
        number(new["bpm"], 20, 400, "bpm")
    if not isinstance(new.get("playing", True), bool):
        raise ValueError("playing must be true or false")
    levels = new.get("levels", {})
    if not isinstance(levels, dict):
        raise ValueError("levels must be an object")
    for part, db in levels.items():
        number(db, -40, 24, f"level of {one_of(part, PARTS, 'part')}")
    muted = new.get("muted", [])
    if not isinstance(muted, list):
        raise ValueError("muted must be a list")
    if len({one_of(part, PARTS, "part") for part in muted}) != len(muted):
        raise ValueError("muted lists a part twice")
    return new


def parse(data) -> dict:
    """Check a whole message before any of it is used."""
    msg = dict(fields(data, MESSAGE, "message"))
    if "v" in msg:
        number(msg["v"], 1, 1, "v")
    if "from" in msg:
        if not (isinstance(msg["from"], str) and 1 <= len(msg["from"]) <= 64):
            raise ValueError("from must be 1 to 64 characters")
    if "seq" in msg:
        msg["seq"] = whole(msg["seq"], 0, sys.float_info.max, "seq")
    if "ttl" in msg and number(msg["ttl"], 0, 3600, "ttl") == 0:
        raise ValueError("ttl must be above 0")
    if "load" in msg:
        load = msg["load"]
        msg["load"] = (
            scaled(load) if isinstance(load, dict) else number(load, 0, 1, "load")
        )
    if "op" in msg:
        one_of(msg["op"], ("P", "L", "R"), "op")
    if "contour" in msg:
        msg["contour"] = whole(msg["contour"], 0, 3, "contour")
    if "hold" in msg:
        msg["hold"] = whole(msg["hold"], 1, 8, "hold")
    if "hit" in msg:
        hit = fields(msg["hit"], ("part", "strength"), "hit")
        part = one_of(hit.get("part"), HIT_PARTS, "part")
        msg["hit"] = part, number(hit.get("strength", 0.8), 0, 1, "strength")
    if "set" in msg:
        parse_settings(msg["set"])
    if "get" in msg:
        one_of(msg["get"], ("state",), "get")
    return msg


def no_constants(name: str):
    raise ValueError(f"{name} is not allowed in JSON")


class Control:
    def __init__(self, mix_file: Path | None = MIX_FILE, **settings) -> None:
        self.lock = threading.RLock()
        self.source, self.freedom = "glass", "strict"
        self.style, self.beat, self.lead = "glass", "wood", "piano"
        self.bpm: float | None = None  # None: the style's own tempo
        self.playing = True
        self.levels = dict.fromkeys(PARTS, 0.0)  # dB
        self.muted: set[str] = set()
        self.solo: set[str] = set()
        self.mix_file = mix_file
        self._load_mix()
        for key, value in settings.items():
            setattr(self, key, value)

        self.temporary: dict[str, tuple[float, float]] = {}  # field: value, expiry
        self.ops: deque[str] = deque(maxlen=8)
        self.hits: deque[tuple[str, float]] = deque(maxlen=32)
        self.seen: dict[str, int] = {}  # sender: newest seq
        self.dropped = 0
        self.last_error = ""
        self.last_sender = ""
        self.last_time = -math.inf
        self.describe_state = dict  # replaced by the composer's state()

    # Read by the composer --------------------------------------------------

    def held(self, field: str) -> float | None:
        """A load, contour or hold someone sent, until its ttl runs out."""
        value, expiry = self.temporary.get(field, (None, 0.0))
        return value if time.monotonic() < expiry else None

    def take_op(self) -> str | None:
        with self.lock:
            return self.ops.popleft() if self.ops else None

    def take_hits(self) -> list[tuple[str, float]]:
        with self.lock:
            hits = list(self.hits)
            self.hits.clear()
            return hits

    # Levels ----------------------------------------------------------------

    def gain(self, part: str) -> float:
        """Linear volume from the mixer: level, mute and solo."""
        if part in self.muted or (self.solo and part not in self.solo):
            return 0.0
        return 10 ** (self.levels[part] / 20)

    def set_level(self, part: str, db: float) -> None:
        self.levels[part] = max(-40.0, min(24.0, db))
        self._save_mix()

    def reset_levels(self) -> None:
        self.levels = dict.fromkeys(PARTS, 0.0)
        self._save_mix()

    def _load_mix(self) -> None:
        if not self.mix_file:
            return
        try:
            saved = json.loads(self.mix_file.read_text())
            self.levels = {p: number(saved.get(p, 0.0), -40, 24, p) for p in PARTS}
        except FileNotFoundError:
            pass
        except (ValueError, AttributeError):
            print(f"Ignoring unreadable {self.mix_file.name}", file=sys.stderr)

    def _save_mix(self) -> None:
        if not self.mix_file:
            return
        with self.lock:
            try:
                self.mix_file.write_text(json.dumps(self.levels, indent=2) + "\n")
            except OSError as error:  # the music matters more
                self.last_error = f"cannot save {self.mix_file.name}: {error}"

    def toggle_ecc(self) -> str:
        """The H key: glass with strict, or ecc with free."""
        ecc = self.source != "ecc"
        self.source, self.freedom = ("ecc", "free") if ecc else ("glass", "strict")
        return self.source

    # Messages --------------------------------------------------------------

    def apply(self, data, sender: str = "") -> dict | None:
        """Use one message, or raise ValueError and change nothing.

        Returns the state if the message asked for it.
        """
        msg = parse(data)
        with self.lock:
            sender = msg.get("from", sender)
            if "seq" in msg:
                if msg["seq"] <= self.seen.get(sender, -1):
                    raise ValueError("late or repeated seq")
                if sender not in self.seen and len(self.seen) >= 1000:
                    del self.seen[next(iter(self.seen))]  # forget the oldest
                self.seen[sender] = msg["seq"]
            expiry = time.monotonic() + msg.get("ttl", DEFAULT_TTL)
            for field in ("load", "contour", "hold"):
                if field in msg:
                    self.temporary[field] = msg[field], expiry
            if "op" in msg and len(self.ops) < self.ops.maxlen:
                self.ops.append(msg["op"])
            if "hit" in msg:
                self.hits.append(msg["hit"])
            new = msg.get("set", {})
            for key in (*CHOICES, "bpm", "playing"):
                if key in new:
                    setattr(self, key, new[key])
            if "muted" in new:
                self.muted = set(new["muted"])
            if new.get("levels"):
                self.levels = {**self.levels, **new["levels"]}
                self._save_mix()
            self.last_sender, self.last_time = sender, time.monotonic()
        return self.describe_state() if "get" in msg else None

    def ingest(self, text: str | bytes, sender="", stdin=False) -> dict | None:
        """One JSON message. Bad ones are counted and otherwise ignored."""
        try:
            if isinstance(text, bytes):
                if len(text) > MAX_PACKET:
                    raise ValueError(f"packet over {MAX_PACKET} bytes")
                text = text.decode()
            data = json.loads(text, parse_constant=no_constants)
            if stdin:  # older shorthand: a bare number, and loads are clamped
                data = data if isinstance(data, dict) else {"load": data}
                load = data.get("load")
                if isinstance(load, (int, float)) and not isinstance(load, bool):
                    data["load"] = max(0.0, min(1.0, load))
            return self.apply(data, sender)
        except (ValueError, RecursionError) as error:
            with self.lock:
                self.dropped += 1
                self.last_error = str(error)[:120]
            return None

    def start_stdin(self) -> None:
        if sys.stdin is None or sys.stdin.isatty():
            return

        def run() -> None:
            for line in sys.stdin:
                if line.strip():
                    reply = self.ingest(line, "stdin", stdin=True)
                    if reply:
                        print(json.dumps(reply), flush=True)

        threading.Thread(target=run, daemon=True).start()

    def start_udp(self, host: str = "127.0.0.1", port: int = 9123) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((host, port))

        def run() -> None:
            while True:
                try:
                    packet, address = sock.recvfrom(65535)
                    reply = self.ingest(packet, f"{address[0]}:{address[1]}")
                    if reply:
                        sock.sendto(json.dumps(reply).encode(), address)
                except OSError:  # Windows reports an unread reply here
                    if sock.fileno() == -1:
                        return

        threading.Thread(target=run, daemon=True).start()
        return sock
