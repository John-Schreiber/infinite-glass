#!/usr/bin/env python3
"""Render the 16 Surge XT patches used by Infinite Glass into a compact SF2 file.

Run with:
    uv run --offline --with numpy --with pedalboard scripts/build_sf2.py
"""

from __future__ import annotations

import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from glass.control import PARTS
from glass.surge_host import SAMPLE_RATE, VOICES, SurgeVoice, find_surge

OUT_SF2 = ROOT / "web/public/soundfonts/infinite-glass-surge.sf2"
SF2_PAD = 46  # trailing zero samples required by the SF2 2.01 spec


@dataclass(frozen=True)
class SamplePlan:
    bank: int
    program: int
    notes: tuple[int, ...]
    key_ranges: tuple[tuple[int, int], ...]
    sample_rate: int
    hold_s: float  # note-on duration while rendering
    tail_s: float  # tail after note-off (for one-shots/plucks)
    loop: bool = False
    loop_start_s: float = 0.0
    loop_len_s: float = 0.0
    fade_s: float = 0.08  # crossfade length for seamless loops
    attack_s: float = 0.005
    release_s: float = 0.08
    velocity: int = 80
    stereo: bool = False


# Exact note ranges measured from web/composer.js across all styles/beats/leads.
# Percussion uses single exact notes; melodic parts use spaced keyzones inside
# their played range to stay within ~1-3 MB while minimizing pitch-shift artifacts.
# High-frequency one-shots keep 48 kHz for crisp transients; melodic parts use
# 22.05-24 kHz with seamless crossfaded loops on sustained patches.
PLANS: dict[str, SamplePlan] = {
    "arp": SamplePlan(
        0, 0,
        notes=(61, 66, 71, 76),
        key_ranges=((0, 63), (64, 68), (69, 73), (74, 127)),
        sample_rate=24000, hold_s=1.25, tail_s=0.35,
        attack_s=0.002, release_s=0.18, velocity=78,
    ),
    "bass": SamplePlan(
        0, 1,
        notes=(50, 56, 62),
        key_ranges=((0, 53), (54, 59), (60, 127)),
        sample_rate=24000, hold_s=0.85, tail_s=0.25,
        attack_s=0.004, release_s=0.12, velocity=82,
    ),
    "pad": SamplePlan(
        0, 2,
        notes=(40, 48, 56),
        key_ranges=((0, 44), (45, 52), (53, 127)),
        sample_rate=24000, hold_s=2.4, tail_s=0.1,
        loop=True, loop_start_s=0.65, loop_len_s=1.25, fade_s=0.15,
        attack_s=0.08, release_s=0.32, velocity=56,
    ),
    "claves": SamplePlan(
        0, 3,
        notes=(84,), key_ranges=((0, 127),),
        sample_rate=48000, hold_s=0.05, tail_s=0.22,
        attack_s=0.001, release_s=0.05, velocity=88,
    ),
    "wood": SamplePlan(
        0, 4,
        notes=(63, 71, 79),
        key_ranges=((0, 67), (68, 75), (76, 127)),
        sample_rate=24000, hold_s=0.05, tail_s=0.28,
        attack_s=0.001, release_s=0.05, velocity=68,
    ),
    "tom": SamplePlan(
        0, 5,
        notes=(48,), key_ranges=((0, 127),),
        sample_rate=24000, hold_s=0.06, tail_s=0.55,
        attack_s=0.001, release_s=0.08, velocity=76,
    ),
    "shaker": SamplePlan(
        0, 6,
        notes=(60,), key_ranges=((0, 127),),
        sample_rate=48000, hold_s=0.05, tail_s=0.22,
        attack_s=0.002, release_s=0.05, velocity=42,
    ),
    "organ": SamplePlan(
        0, 7,
        notes=(62, 68, 74, 79),
        key_ranges=((0, 65), (66, 71), (72, 76), (77, 127)),
        sample_rate=24000, hold_s=1.9, tail_s=0.1,
        loop=True, loop_start_s=0.45, loop_len_s=1.1, fade_s=0.12,
        attack_s=0.004, release_s=0.06, velocity=95,
    ),
    "brass": SamplePlan(
        0, 8,
        notes=(51, 59, 67, 73),
        key_ranges=((0, 55), (56, 63), (64, 70), (71, 127)),
        sample_rate=24000, hold_s=2.4, tail_s=0.1,
        loop=True, loop_start_s=0.75, loop_len_s=1.2, fade_s=0.15,
        attack_s=0.025, release_s=0.18, velocity=78,
    ),
    "strings": SamplePlan(
        0, 9,
        notes=(62, 67, 72),
        key_ranges=((0, 64), (65, 69), (70, 127)),
        sample_rate=24000, hold_s=2.4, tail_s=0.1,
        loop=True, loop_start_s=0.7, loop_len_s=1.25, fade_s=0.15,
        attack_s=0.015, release_s=0.12, velocity=80,
    ),
    "choir": SamplePlan(
        0, 10,
        notes=(47, 55, 63, 71, 77),
        key_ranges=((0, 51), (52, 59), (60, 67), (68, 74), (75, 127)),
        sample_rate=24000, hold_s=2.5, tail_s=0.1,
        loop=True, loop_start_s=0.8, loop_len_s=1.25, fade_s=0.16,
        attack_s=0.02, release_s=0.22, velocity=82,
    ),
    "synthbass": SamplePlan(
        0, 11,
        notes=(39, 45, 51, 57),
        key_ranges=((0, 42), (43, 48), (49, 54), (55, 127)),
        sample_rate=24000, hold_s=0.45, tail_s=0.12,
        attack_s=0.002, release_s=0.04, velocity=95,
    ),
    "kick": SamplePlan(
        0, 12,
        notes=(48,), key_ranges=((0, 127),),
        sample_rate=24000, hold_s=0.08, tail_s=0.45,
        attack_s=0.001, release_s=0.08, velocity=102,
    ),
    "hat": SamplePlan(
        0, 13,
        notes=(72,), key_ranges=((0, 127),),
        sample_rate=48000, hold_s=0.05, tail_s=0.16,
        attack_s=0.001, release_s=0.04, velocity=80,
    ),
    "clap": SamplePlan(
        0, 14,
        notes=(60,), key_ranges=((0, 127),),
        sample_rate=48000, hold_s=0.05, tail_s=0.35,
        attack_s=0.001, release_s=0.08, velocity=90,
    ),
    "synth": SamplePlan(
        0, 15,
        notes=(74, 80, 86, 92, 98),
        key_ranges=((0, 77), (78, 83), (84, 89), (90, 95), (96, 127)),
        sample_rate=24000, hold_s=0.22, tail_s=0.22,
        attack_s=0.001, release_s=0.06, velocity=85,
    ),
}


def resample_linear_anti_aliased(x: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    """Downsample with a steep 127-tap windowed-sinc lowpass to prevent aliasing fizz."""
    if src_sr == dst_sr:
        return x.astype(np.float32, copy=False)
    ratio = dst_sr / src_sr
    if ratio < 1.0:
        taps = 127
        fc = 0.38 * ratio  # clean headroom below Nyquist to avoid linear-interp buzz
        n = np.arange(taps) - (taps - 1) / 2
        h = np.sinc(2 * fc * n) * np.blackman(taps)
        h /= h.sum()
        x = np.convolve(x, h, mode="same")
    if src_sr == dst_sr * 2:
        # Exact 2:1 integer decimation after anti-alias lowpass
        return x[::2].astype(np.float32, copy=False)
    out_len = max(1, int(round(len(x) * ratio)))
    pos = np.linspace(0, len(x) - 1, out_len, dtype=np.float64)
    return np.interp(pos, np.arange(len(x)), x).astype(np.float32)


def trim_silence(x: np.ndarray, sr: int, thresh: float = 1e-3, max_keep_tail_s: float = 0.05) -> np.ndarray:
    """Trim leading and trailing silence while preserving attack and smoothly fading the tail."""
    above = np.flatnonzero(np.abs(x) > thresh)
    if len(above) == 0:
        return x[: max(1, sr // 10)]
    start = max(0, int(above[0]) - int(0.002 * sr))
    end = min(len(x), int(above[-1]) + int(max_keep_tail_s * sr))
    out = x[start:end].copy()
    # Gentle fade-in (1 ms) and fade-out (12 ms) so non-looped samples never click
    fi = min(len(out) // 4, int(0.001 * sr))
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    fo = min(len(out) // 3, int(0.012 * sr))
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    return out


def make_seamless_loop(x: np.ndarray, sr: int, start_s: float, len_s: float, fade_s: float) -> tuple[np.ndarray, int, int]:
    """Phase-aligned equal-power crossfade for click-free loops.

    Searches a short window near loop_start to align phase with loop_end so
    both amplitude and slope match smoothly across the wrap boundary.
    """
    start = max(int(0.05 * sr), int(start_s * sr))
    loop_len = max(int(0.25 * sr), int(len_s * sr))
    fade = min(int(fade_s * sr), loop_len // 3)
    search = int(0.025 * sr)
    if start + loop_len + fade + search > len(x):
        start = max(0, len(x) - loop_len - fade - search)
    if start + loop_len + fade > len(x):
        fade = max(16, (len(x) - start) // 4)
        loop_len = len(x) - start - fade
        search = 0

    # Find best phase-aligned offset inside [loop_len - search, loop_len + search]
    best_len = loop_len
    if search > 16:
        ref = x[start : start + fade]
        best_score = float("inf")
        step = 1
        for d in range(-search, search + 1, step):
            cand_start = start + loop_len + d
            if cand_start < start + fade or cand_start + fade > len(x):
                continue
            cand = x[cand_start : cand_start + fade]
            err = float(np.mean((ref - cand) ** 2))
            if err < best_score:
                best_score = err
                best_len = loop_len + d

    loop_len = best_len
    head = x[start : start + fade]
    tail = x[start + loop_len : start + loop_len + fade]
    # Equal-power crossfade placed at [start : start + fade]
    t = np.linspace(0.0, math.pi * 0.5, fade, dtype=np.float32)
    blended = head * np.sin(t) + tail * np.cos(t)

    out = x[: start + loop_len].copy()
    out[start : start + fade] = blended

    # Tiny endpoint polish over 8 samples so wrap jump is strictly minimal
    end_idx = start + loop_len
    target = float(out[start])
    diff = target - float(out[end_idx - 1])
    if abs(diff) > 1e-4:
        k = min(8, loop_len // 4)
        out[end_idx - k : end_idx] += np.linspace(0.0, diff, k, dtype=np.float32)

    return out, start, end_idx


def to_timecents(seconds: float) -> int:
    """Convert seconds to SF2 timecents (1200 * log2(s))."""
    s = max(0.0005, seconds)
    return max(-12000, min(8000, int(round(1200 * math.log2(s)))))


def render_part_samples(voice: SurgeVoice, plan: SamplePlan) -> list[dict]:
    """Render all planned keyzones for one SurgeVoice, level-matched to VOICES."""
    results = []
    # Match Surge XT's exact LUFS loudness calibration (minus panning)
    level_gain = float(np.hypot(voice.base[0, 0], voice.base[1, 0]) / math.sqrt(2.0))
    hold_frames = int(plan.hold_s * SAMPLE_RATE)
    tail_frames = int(plan.tail_s * SAMPLE_RATE)
    total_frames = hold_frames + tail_frames

    for note, (lo, hi) in zip(plan.notes, plan.key_ranges):
        actual_note = max(0, min(127, note + voice.spec.transpose))
        on = bytes((0x90, actual_note, plan.velocity))
        off = bytes((0x80, actual_note, 0))
        audio = voice.run([(0, on), (hold_frames, off)], total_frames)
        # Drain any remaining reverb/release tail silently so next note starts clean
        for _ in range(10):
            if float(np.abs(voice.run([], SAMPLE_RATE // 4)).max()) < 1e-4:
                break

        # Sum stereo to mono and apply Surge XT's level-matching gain
        mono = 0.5 * (audio[0] + audio[1]) * level_gain
        mono = resample_linear_anti_aliased(mono, SAMPLE_RATE, plan.sample_rate)

        loop_start = 0
        loop_end = 0
        if plan.loop:
            mono, loop_start, loop_end = make_seamless_loop(
                mono, plan.sample_rate, plan.loop_start_s, plan.loop_len_s, plan.fade_s
            )
            # Repeat a small slice after loop_end for SF2 interpolation safety
            extra = mono[loop_start : min(loop_start + 64, loop_end)]
            mono = np.concatenate([mono, extra])
        else:
            mono = trim_silence(mono, plan.sample_rate, thresh=1e-4, max_keep_tail_s=0.04)

        peak = float(np.abs(mono).max())
        if peak < 1e-6:
            print(f"  WARN: note {note} is nearly silent!")
            attenuation_cb = 0
            pcm = np.zeros(len(mono), dtype=np.int16)
        else:
            # Normalize to -0.5 dBFS for max 16-bit SNR, then attenuate in SF2
            # so playback reproduces Surge XT's exact LUFS loudness balance.
            target_peak = 0.944  # ~ -0.5 dBFS
            scale = target_peak / peak
            mono_norm = np.clip(mono * scale, -1.0, 1.0)
            pcm = (mono_norm * 32767.0).astype(np.int16)
            att_db = max(0.0, 20.0 * math.log10(scale))
            attenuation_cb = min(1440, int(round(att_db * 10)))

        results.append({
            "note": note,
            "lo": lo,
            "hi": hi,
            "sr": plan.sample_rate,
            "pcm": pcm,
            "loop": plan.loop,
            "loop_start": loop_start,
            "loop_end": loop_end,
            "attenuation_cb": attenuation_cb,
            "attack_s": plan.attack_s,
            "release_s": plan.release_s,
            "peak_raw": peak,
        })
    return results


def pad_name(name: str, length: int = 20) -> bytes:
    b = name.encode("ascii", "replace")[: length - 1]
    return b + b"\x00" * (length - len(b))


def riff_chunk(fourcc: bytes, data: bytes) -> bytes:
    pad = b"\x00" if len(data) & 1 else b""
    return fourcc + struct.pack("<I", len(data)) + data + pad


def riff_list(list_type: bytes, chunks: list[bytes]) -> bytes:
    body = list_type + b"".join(chunks)
    return riff_chunk(b"LIST", body)


def write_sf2(path: Path, presets: list[dict]) -> None:
    """Write a SoundFont 2.01 file from rendered preset dictionaries."""
    # Build smpl data and shdr records
    smpl_parts: list[bytes] = []
    shdr_records: list[bytes] = []
    cursor = 0  # in samples

    # Build inst/ibag/igen and phdr/pbag/pgen
    phdr_records: list[bytes] = []
    pbag_records: list[bytes] = []
    pgen_records: list[bytes] = []
    inst_records: list[bytes] = []
    ibag_records: list[bytes] = []
    igen_records: list[bytes] = []

    sample_idx = 0
    for preset_idx, p in enumerate(presets):
        p_bag_start = len(pbag_records)
        p_gen_start = len(pgen_records)
        phdr_records.append(struct.pack(
            "<20sHHHIII",
            pad_name(p["name"], 20),
            p["program"],
            p["bank"],
            p_bag_start,
            0, 0, 0,
        ))
        pbag_records.append(struct.pack("<HH", p_gen_start, 0))
        # Generator 41 = instrument ID
        pgen_records.append(struct.pack("<HH", 41, preset_idx))

        i_bag_start = len(ibag_records)
        inst_records.append(struct.pack("<20sH", pad_name(p["name"], 20), i_bag_start))

        for s in p["samples"]:
            pcm: np.ndarray = s["pcm"]
            n = len(pcm)
            start = cursor
            end = cursor + n
            loop_start = start + s["loop_start"] if s["loop"] else start
            loop_end = start + s["loop_end"] if s["loop"] else end

            smpl_parts.append(pcm.tobytes())
            smpl_parts.append(b"\x00\x00" * SF2_PAD)
            cursor = end + SF2_PAD

            sname = f"{p['name'][:12]}_{s['note']}"
            shdr_records.append(struct.pack(
                "<20sIIIIIbBHH",
                pad_name(sname, 20),
                start,
                end,
                loop_start,
                loop_end,
                s["sr"],
                s["note"],  # originalPitch
                0,          # pitchCorrection
                0,          # sampleLink
                1,          # monoSample
            ))

            i_gen_start = len(igen_records)
            ibag_records.append(struct.pack("<HH", i_gen_start, 0))

            # SF2 generator order matters: keyRange (43) first, sampleID (53) last!
            key_range = (s["lo"] & 0xFF) | ((s["hi"] & 0xFF) << 8)
            igen_records.append(struct.pack("<HH", 43, key_range))
            # initialAttenuation (48) in centibels
            igen_records.append(struct.pack("<Hh", 48, s["attenuation_cb"]))
            # attackVolEnv (34) and releaseVolEnv (38) in timecents
            igen_records.append(struct.pack("<Hh", 34, to_timecents(s["attack_s"])))
            igen_records.append(struct.pack("<Hh", 38, to_timecents(s["release_s"])))
            # sampleModes (54): 1 = continuous loop, 0 = no loop
            if s["loop"]:
                igen_records.append(struct.pack("<HH", 54, 1))
            # overridingRootKey (58)
            igen_records.append(struct.pack("<HH", 58, s["note"]))
            # sampleID (53) MUST be last generator in instrument zone
            igen_records.append(struct.pack("<HH", 53, sample_idx))

            sample_idx += 1

    # Sentinel records required by SF2 spec
    phdr_records.append(struct.pack("<20sHHHIII", pad_name("EOP", 20), 0, 0, len(pbag_records), 0, 0, 0))
    pbag_records.append(struct.pack("<HH", len(pgen_records), 0))
    pmod_records = [struct.pack("<HHHhH", 0, 0, 0, 0, 0)]
    pgen_records.append(struct.pack("<HH", 0, 0))

    inst_records.append(struct.pack("<20sH", pad_name("EOI", 20), len(ibag_records)))
    ibag_records.append(struct.pack("<HH", len(igen_records), 0))
    imod_records = [struct.pack("<HHHhH", 0, 0, 0, 0, 0)]
    igen_records.append(struct.pack("<HH", 0, 0))

    shdr_records.append(struct.pack("<20sIIIIIbBHH", pad_name("EOS", 20), 0, 0, 0, 0, 0, 0, 0, 0, 0))

    info_list = riff_list(b"INFO", [
        riff_chunk(b"ifil", struct.pack("<HH", 2, 1)),
        riff_chunk(b"isng", b"EMU8000\x00"),
        riff_chunk(b"INAM", b"Infinite Glass Surge XT Subset\x00"),
        riff_chunk(b"ISFT", b"build_sf2.py\x00"),
        riff_chunk(b"ICMT", b"16 Surge XT patches sampled for Infinite Glass web player\x00"),
    ])

    sdta_list = riff_list(b"sdta", [
        riff_chunk(b"smpl", b"".join(smpl_parts)),
    ])

    pdta_list = riff_list(b"pdta", [
        riff_chunk(b"phdr", b"".join(phdr_records)),
        riff_chunk(b"pbag", b"".join(pbag_records)),
        riff_chunk(b"pmod", b"".join(pmod_records)),
        riff_chunk(b"pgen", b"".join(pgen_records)),
        riff_chunk(b"inst", b"".join(inst_records)),
        riff_chunk(b"ibag", b"".join(ibag_records)),
        riff_chunk(b"imod", b"".join(imod_records)),
        riff_chunk(b"igen", b"".join(igen_records)),
        riff_chunk(b"shdr", b"".join(shdr_records)),
    ])

    body = b"sfbk" + info_list + sdta_list + pdta_list
    data = riff_chunk(b"RIFF", body)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def main() -> None:
    vst, data = find_surge()
    print(f"Using Surge XT: {vst}")
    print(f"Using patch data: {data}")

    presets = []
    total_samples = 0
    for part in PARTS:
        spec = VOICES[part]
        plan = PLANS[part]
        print(f"[{plan.program:2d}] {part:<10s} <- {spec.patch} ({len(plan.notes)} zones @ {plan.sample_rate} Hz{' loop' if plan.loop else ''})")
        voice = SurgeVoice(vst, data, spec)
        samples = render_part_samples(voice, plan)
        part_bytes = sum(len(s["pcm"]) * 2 for s in samples)
        total_samples += len(samples)
        print(f"     -> {part_bytes / 1024:.1f} KB")
        presets.append({
            "name": part,
            "bank": plan.bank,
            "program": plan.program,
            "samples": samples,
        })

    write_sf2(OUT_SF2, presets)
    size_mb = OUT_SF2.stat().st_size / (1024 * 1024)
    print(f"\nWrote {OUT_SF2} ({size_mb:.2f} MB, {len(presets)} presets, {total_samples} samples)")


if __name__ == "__main__":
    main()
