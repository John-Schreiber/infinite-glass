"""Surge XT hosted in-process: find it, load patches into it, render audio.

Needs numpy and pedalboard.
"""

from __future__ import annotations

import base64
import math
import os
import re
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_RATE = 48000
SILENCE = 1e-5  # peak level (-100 dB) below which a patch counts as silent


@dataclass(frozen=True)
class VoiceSpec:
    patch: str  # relative to the SurgeXTData folder, without .fxp
    level: float  # loudness of one typical note, in dB (LUFS scale)
    pan: float  # -1 left .. 1 right
    note: int  # a typical note and velocity for this part, used to
    velocity: int  # measure the patch's loudness at startup
    accent: float = 0.0  # dB by which soft notes drop, for patches that ignore velocity
    mpe: bool = False  # bend each note on its own channel; see bend_message()
    transpose: int = 0  # semitones added to every note


PARTY3 = "patches_3rdparty"
VOICES = {
    "arp": VoiceSpec(f"{PARTY3}/Dan Maurer/Keys/FM Acoustic Piano 1", -20, -0.1, 67, 65),
    "bass": VoiceSpec("patches_factory/Basses/Fingered", -21, 0.0, 55, 78),
    "pad": VoiceSpec("patches_factory/Keys/Organ 1", -29, 0.1, 43, 52),
    "claves": VoiceSpec(f"{PARTY3}/Altenberg/Keys/Clave", -26, 0.35, 84, 88),
    "wood": VoiceSpec(f"{PARTY3}/Altenberg/Percussion/Tuned Wood", -27, -0.4, 67, 60),
    "tom": VoiceSpec(f"{PARTY3}/Emu/Drums/T8 Tom", -24, 0.15, 48, 70),
    "shaker": VoiceSpec(f"{PARTY3}/Emu/Drums/Egg Shaker", -33, 0.5, 60, 32),
    "organ": VoiceSpec(f"{PARTY3}/Giana Brotherz/Organs/Wanna B3", -17, 0.1, 70, 95, -9),
    "brass": VoiceSpec(f"{PARTY3}/Malfunction/Brass/Swell", -28, 0.3, 62, 75),
    "strings": VoiceSpec(f"{PARTY3}/Luna/Leads/JP8K Supersaw", -26, -0.3, 66, 80, -24),
    "choir": VoiceSpec("patches_factory/Polysynths/PPG Choir", -25, -0.1, 62, 80, -18, True),
    "kick": VoiceSpec("patches_factory/Percussion/Kick 909ish", -19, 0.0, 48, 100, -18),
    "hat": VoiceSpec(f"{PARTY3}/Giana Brotherz/Drums/Closed Hi-Hat", -32, 0.25, 72, 80, -30),
    "clap": VoiceSpec(f"{PARTY3}/Emu/Drums/T8 Clap", -28, -0.15, 60, 90),
    "synthbass": VoiceSpec(f"{PARTY3}/Luna/Basses/Chonky Analog Bass 2", -21, 0.0, 45, 95, -24),
    "synth": VoiceSpec("patches_factory/Plucks/Agropop", -26, 0.2, 76, 85, -24),
}

# A VST3 host wraps the plugin's state in XML, using JUCE's own base64: a
# different alphabet, and least significant bit first.
STD64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
JUCE64 = ".ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+"
REVERSE8 = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))
REVERSE6 = [int(f"{i:06b}"[::-1], 2) for i in range(64)]
TO_JUCE = {ord(STD64[i]): JUCE64[REVERSE6[i]] for i in range(64)}
FROM_JUCE = {ord(JUCE64[REVERSE6[i]]): STD64[i] for i in range(64)}
BEND_RANGE = 2  # semitones each way for mpe voices; small, so bends are precise
COMPONENT = re.compile(rb"(<IComponent>)(.*?)(</IComponent>)", re.S)


def juce_encode(data: bytes) -> str:
    text = base64.b64encode(data.translate(REVERSE8)).decode().rstrip("=")
    return f"{len(data)}.{text.translate(TO_JUCE)}"


def juce_decode(text: str) -> bytes:
    size, body = text.split(".", 1)
    body = body.translate(FROM_JUCE)
    raw = base64.b64decode(body + "=" * (-len(body) % 4))
    return raw.translate(REVERSE8)[: int(size)]


def read_fxp(path: Path) -> bytes:
    """Surge's own state blob: the .fxp contents after its 60-byte header."""
    data = path.read_bytes()
    if data[:4] != b"CcnK" or data[16:20] != b"cjs3" or data[60:64] != b"sub3":
        raise ValueError(f"Not a Surge patch: {path}")
    return data[60 : 60 + struct.unpack(">i", data[56:60])[0]]


def with_patch(raw_state: bytes, patch: bytes) -> bytes:
    """Swap a Surge patch into the VST3 state that the host hands out."""
    xml, count = COMPONENT.subn(
        lambda m: m[1] + juce_encode(patch).encode() + m[3],
        raw_state[8:].rstrip(b"\0"),
    )
    if count != 1:
        raise RuntimeError("Unexpected VST3 state layout; cannot load Surge patches")
    return raw_state[:4] + struct.pack("<I", len(xml)) + xml + b"\0"


def with_accent(patch: bytes, db: float) -> bytes:
    """Make a Surge patch respond to velocity."""
    # The same number of characters, as the header holds the text's length
    old, new = b'_vca_velsense type="2" value="0.000000"', f"{db:.6f}"[:8].encode()
    return patch.replace(old, old.replace(b"0.000000", new))


def with_mpe(patch: bytes) -> bytes:
    """Switch on MPE in a Surge patch: each MIDI channel then bends by itself.

    Surge keeps this in a block that only a DAW's saved state has, so add one.
    """
    size = struct.unpack_from("<I", patch, 4)[0]
    xml, rest = patch[32 : 32 + size], patch[32 + size :]
    xml = re.sub(rb"<dawExtraState\b(?:[^>]*/>|.*?</dawExtraState>)", b"", xml, flags=re.S)
    # Vibrato would blur the tuning, so nothing but the bends may move the pitch.
    xml = re.sub(rb"(<[ab]_pitch [^>]*>)(?:<modrouting [^>]*>)+(?=</[ab]_pitch>)", rb"\1", xml)
    head, end, tail = xml.rpartition(b"</patch>")
    if not end:
        raise RuntimeError("Unexpected Surge patch layout; cannot enable MPE")
    xml = (head + b'<dawExtraState populated="1"><mpeEnabled v="1" />'
           b'<mpePitchBendRange v="%d" /></dawExtraState>' % BEND_RANGE + end + tail)
    return patch[:4] + struct.pack("<I", len(xml)) + patch[8:32] + xml + rest


def bend_message(channel: int, cents: float) -> bytes:
    """Pitch bend for one MPE channel (0-based, 1 to 15) of an mpe voice."""
    value = round(8192 + 8192 * cents / (100 * BEND_RANGE))
    value = max(0, min(16383, value))
    return bytes((0xE0 | channel, value & 127, value >> 7))


def patch_name(blob: bytes) -> str:
    m = re.search(rb'<meta name="([^"]*)"', blob)
    return m[1].decode("utf-8", "replace") if m else ""


def find_surge(explicit: str | None = None) -> tuple[Path, Path]:
    """Locate Surge XT.vst3 and its SurgeXTData patch folder."""
    common = Path(os.environ.get("CommonProgramFiles", r"C:\Program Files\Common Files"))
    options = [Path(explicit)] if explicit else [
        ROOT / "surge/xt/Surge Synth Team/Surge XT.vst3",
        common / "VST3/Surge Synth Team/Surge XT.vst3",
        common / "VST3/Surge XT.vst3",
    ]
    vst = next((p for p in options if p.exists()), None)
    if vst is None:
        looked = "\n  ".join(map(str, options))
        raise SystemExit(f"Surge XT.vst3 not found. Looked in:\n  {looked}\n"
                         "See 'Install Surge XT' in README.md.")
    program_data = Path(os.environ.get("ProgramData", r"C:\ProgramData"))
    for data in (vst.parent / "SurgeXTData", program_data / "Surge XT"):
        if (data / "patches_factory").is_dir():
            return vst, data
    raise SystemExit(f"Found {vst}, but no Surge patch folder to go with it.")


def loudness(audio: np.ndarray) -> float:
    """Loudest 100 ms in dB, weighted for hearing like LUFS (ITU-R BS.1770)."""
    n = audio.shape[1]
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(n))
    shelf = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z**2) / (
        1 - 1.69065929318241 * z + 0.73248077421585 * z**2
    )
    highpass = (1 - 2 * z + z**2) / (1 - 1.99004745483398 * z + 0.99007225036621 * z**2)
    heard = np.fft.irfft(np.fft.rfft(audio) * shelf * highpass, n)
    window = SAMPLE_RATE // 10
    total = np.concatenate(([0.0], np.cumsum((heard**2).sum(axis=0))))
    power = float((total[window:] - total[:-window]).max()) / window
    return -0.691 + 10 * math.log10(max(power, 1e-12))


def plugin_file(vst: Path) -> Path:
    """On Windows a .vst3 may be a folder; the loadable file is inside it."""
    inner = vst / "Contents" / "x86_64-win" / vst.name
    return inner if inner.is_file() else vst


def load_surge(vst: Path):
    """Load Surge without pedalboard's parameter table.

    Building it tries about 1000 values for each of Surge's hundreds of
    parameters, which takes far longer than everything else, and we never use
    it. Subclassing VST3Plugin does not help: pedalboard's C++ constructor
    calls the hook on the base class, so it has to be replaced there.
    """
    from pedalboard import VST3Plugin

    # Surge lists its whole patch and wavetable library at each start, which
    # takes a second. We load patches ourselves, so show it a folder without one.
    os.environ["SURGE_DATA_HOME"] = str(ROOT)
    VST3Plugin.__set_initial_parameter_values__ = lambda self, values: None
    VST3Plugin._get_parameters = lambda self: {}
    return VST3Plugin(str(plugin_file(vst)))


class SurgeVoice:
    """One Surge XT instance playing one patch."""

    def __init__(self, vst: Path, data: Path, spec: VoiceSpec):
        blob = read_fxp(data / f"{spec.patch}.fxp")
        if spec.accent:
            blob = with_accent(blob, spec.accent)
        if spec.mpe:
            blob = with_mpe(blob)
        self.gain = 1.0  # extra linear gain; may change at any time
        self.spec = spec
        self.peak = 0.0  # of the last block, after all gains
        self.mix = None  # gains at the end of the last block
        self.held: set[tuple[int, int]] = set()  # (channel, note)
        self.quiet = 0  # frames of silence since the last sound or event
        self.plugin = load_surge(vst)
        self.plugin.raw_state = with_patch(self.plugin.raw_state, blob)
        self.run([], SAMPLE_RATE // 10)  # let Surge finish loading the patch

        match = COMPONENT.search(self.plugin.raw_state)
        state = juce_decode(match[2].decode()) if match else b""
        if (loaded := patch_name(state)) != patch_name(blob):
            raise RuntimeError(f"Surge did not load {spec.patch!r} (has {loaded!r})")
        if spec.mpe and b'<mpeEnabled v="1"' not in state:
            raise RuntimeError(f"Surge did not enable MPE for {spec.patch!r}")

        # Patches differ a lot in loudness, so measure one note and level it.
        measured = self.test_note(spec.velocity)
        if measured < -90:
            raise RuntimeError(f"Surge patch {spec.patch!r} is silent")
        angle = (spec.pan + 1) * math.pi / 4
        pan = np.array([[math.cos(angle)], [math.sin(angle)]], np.float32)
        gain = 10 ** (min(spec.level - measured, 40.0) / 20)
        self.base = pan * math.sqrt(2) * gain

    def test_note(self, velocity: int) -> float:
        """Loudness of this part's typical note, played where nobody hears it."""
        on = bytes((0x90, self.spec.note, velocity))
        off = bytes((0x80, self.spec.note, 0))
        measured = loudness(self.run([(0, on), (SAMPLE_RATE // 2, off)], SAMPLE_RATE))
        for _ in range(8):  # let it die away, for up to 2 s
            if np.abs(self.run([], SAMPLE_RATE // 4)).max() < SILENCE:
                break
        return measured

    def velocity_range(self) -> float:
        """How many dB louder a hard note is than a soft one."""
        return self.test_note(115) - self.test_note(45)

    def render(self, events: list[tuple[int, bytes]], frames: int) -> np.ndarray:
        target = self.base * self.gain
        start = target if self.mix is None else self.mix
        self.mix = target
        for _, msg in events:
            self.track(msg)
        if not events and not self.held and self.quiet >= SAMPLE_RATE:
            self.peak = 0.0
            return np.zeros((2, frames), np.float32)  # idle: save the CPU

        audio = self.run(events, frames)
        loud = float(np.abs(audio).max(initial=0.0)) >= SILENCE
        self.quiet = 0 if loud or events or self.held else self.quiet + frames
        if not np.array_equal(start, target):  # slide to new gains, without clicks
            ramp = np.arange(1, frames + 1, dtype=np.float32) / max(frames, 1)
            audio = audio * (start + (target - start) * ramp)
        else:
            audio = audio * target
        self.peak = float(np.abs(audio).max(initial=0.0))
        return audio

    def track(self, msg: bytes) -> None:
        """Keep count of which notes are down."""
        kind, channel = msg[0] & 0xF0, msg[0] & 0x0F
        if kind == 0x90 and msg[2]:
            self.held.add((channel, msg[1]))
        elif kind in (0x80, 0x90):
            self.held.discard((channel, msg[1]))
        elif kind == 0xB0 and msg[1] in (120, 123):  # all sound / notes off
            self.held = {key for key in self.held if key[0] != channel}

    def run(self, events: list[tuple[int, bytes]], frames: int) -> np.ndarray:
        """Surge's own output, before any gain."""
        if self.spec.transpose:
            events = [
                (at, bytes((m[0], max(0, min(127, m[1] + self.spec.transpose)), m[2])))
                if m[0] & 0xF0 in (0x80, 0x90) else (at, m)
                for at, m in events
            ]
        # The quarter sample guards against rounding down to frames - 1.
        audio = self.plugin(
            [(msg, offset / SAMPLE_RATE) for offset, msg in events],
            duration=(frames + 0.25) / SAMPLE_RATE,
            sample_rate=SAMPLE_RATE,
            num_channels=2,
            buffer_size=512,
            reset=False,
        )
        return audio[:, :frames]
