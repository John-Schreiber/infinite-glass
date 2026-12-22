// Plays the composer's events with Tone.js: one small synth patch per part,
// a mixer, a shared reverb, a tension filter, and a limiter. Everything is
// generated; there are no samples to download.

"use strict";

import * as Tone from "tone";

(() => {
  const { PARTS, Composer } = Glass;

  const SETTLE = 0.22; // seconds for held voices to glide towards pure intervals
  const FADE = 0.02; // time constant for play, pause and fader moves
  const TICK_INTERVAL = 0.05; // seconds of audio time between schedule() calls
  const MAX_VOICES = 64;
  const WARN_GAP_MS = 150; // log if a 50 ms tick takes longer than this
  const WARN_DRIFT_MS = 100; // log if wall and audio clocks diverge by this much
  const WARN_SCHEDULE_MS = 20; // log if schedule() blocks the main thread this long
  const WARN_VOICES = 60; // log if active sounding voices exceed this
  const WARN_PEAK = 0.96; // log if master output nears clipping (post soft-clip)
  const WARN_COOLDOWN_MS = 1500; // minimum ms between repeated warnings of a kind
  // Tiny silent WAV used on older iOS (before navigator.audioSession) so audio
  // plays even when the hardware Ring/Silent switch is on.
  const SILENT_WAV =
    "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

  let silentAudio = null;
  const isIOS = () =>
    /iP(hone|ad|od)/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

  /** Ask iOS to treat this page as media playback rather than ambient sound. */
  function setPlaybackSession(active) {
    if (navigator.audioSession) {
      try {
        navigator.audioSession.type = active ? "playback" : "auto";
      } catch {
        // Ignore if the browser disallows changing audioSession.type
      }
      return;
    }
    if (!isIOS()) return;
    if (active) {
      if (!silentAudio) {
        silentAudio = new Audio(SILENT_WAV);
        silentAudio.loop = true;
        silentAudio.playsInline = true;
        silentAudio.setAttribute("x-webkit-airplay", "deny");
      }
      silentAudio.play().catch(() => {});
    } else {
      silentAudio?.pause();
    }
  }

  // For each part: pan, amount of reverb, a typical note and velocity, and the
  // gain in dB that brings that note to the same loudness as in surge_host.py.
  // Touch is how strongly velocity changes the volume.
  const VOICES = {
    arp: { pan: -0.05, wet: 0.3, note: 67, velocity: 65, trim: -13.9 },
    bass: { pan: 0, wet: 0.08, note: 55, velocity: 78, trim: -15.2 },
    pad: { pan: 0.05, wet: 0.5, note: 43, velocity: 52, trim: -26.1 },
    claves: { pan: 0.18, wet: 0.3, note: 84, velocity: 88, trim: -6.3 },
    wood: { pan: -0.2, wet: 0.25, note: 67, velocity: 60, trim: -9.2 },
    tom: { pan: 0.08, wet: 0.25, note: 48, velocity: 70, trim: -13.2 },
    shaker: { pan: 0.25, wet: 0.15, note: 60, velocity: 32, trim: -11.5 },
    organ: { pan: 0.05, wet: 0.1, note: 70, velocity: 95, touch: 0.5, trim: -11 },
    brass: { pan: 0.15, wet: 0.35, note: 62, velocity: 75, trim: -27.3 },
    strings: { pan: -0.15, wet: 0.35, note: 66, velocity: 80, trim: -22.9 },
    choir: { pan: -0.05, wet: 0.6, note: 62, velocity: 80, trim: -22 },
    synthbass: { pan: 0, wet: 0.02, note: 45, velocity: 95, trim: -16.1 },
    kick: { pan: 0, wet: 0.03, note: 48, velocity: 100, trim: -5.5 },
    hat: { pan: 0.12, wet: 0.05, note: 72, velocity: 80, trim: -11.2 },
    clap: { pan: -0.08, wet: 0.25, note: 60, velocity: 90, trim: 4.3 },
    synth: { pan: 0.1, wet: 0.15, note: 76, velocity: 85, trim: -9.7 },
  };

  const MELODIC_DRIFT = new Set(["arp", "pad", "organ", "brass", "strings", "choir"]);
  const hertz = (note) => 440 * 2 ** ((note - 69) / 12);

  /** One sounding note built from Tone.js nodes ending in an envelope Gain. */
  class Voice {
    constructor(rig, part, time, velocity, isHeld = false) {
      this.ctx = rig.ctx;
      this.rig = rig;
      this.time = time;
      this.isHeld = isHeld;
      this.drift = 0;
      const { velocity: typical, touch = 1.5 } = VOICES[part];
      this.peak = (velocity / typical) ** touch;
      this.sources = [];
      this.nodes = [];
      this.env = this.gain(0, rig.strips[part].input);
    }

    /** Connect a Tone node or AudioNode into a destination. */
    attach(node, to) {
      node.connect(to);
      this.nodes.push(node);
      return node;
    }

    /** Play a wave ("sine", ... or an array of harmonic partials) into a node or parameter. */
    osc(wave, frequency, gain = 1, to = this.env, detune = 0) {
      const options = typeof wave === "string"
        ? { frequency: frequency * 2 ** (detune / 1200), type: wave }
        : { frequency: frequency * 2 ** (detune / 1200), type: "custom", partials: wave };
      const osc = new Tone.Oscillator(options);
      osc.connect(this.gain(gain, to));
      osc.start(this.time);
      this.sources.push(osc);
      this.nodes.push(osc);
      return osc;
    }

    noise(gain = 1, to = this.env) {
      const source = this.ctx.createBufferSource();
      source.buffer = this.rig.noise;
      source.loop = true;
      const g = this.gain(gain, to);
      Tone.connect(source, g);
      source.start(this.time, Math.random());
      this.sources.push(source);
      this.nodes.push(source);
      return source;
    }

    gain(gain, to = this.env) {
      return this.attach(new Tone.Gain(gain), to);
    }

    filter(type, frequency, Q = 0, to = this.env) {
      return this.attach(new Tone.Filter({ type, frequency, Q }), to);
    }

    /** Move a parameter from one value towards another. */
    sweep(param, from, to, seconds) {
      param.setValueAtTime(from, this.time);
      param.setTargetAtTime(to, this.time, seconds);
    }

    /** A note that lasts until off(): all times in seconds. */
    sustain({ attack, decay = 1, level = 1, release }) {
      this.attacked = this.time + attack;
      this.release = release;
      this.env.gain.setValueAtTime(0, this.time);
      this.env.gain.linearRampToValueAtTime(this.peak, this.attacked);
      if (level < 1) this.env.gain.setTargetAtTime(this.peak * level, this.attacked, decay);
    }

    /** A note that dies away by itself. */
    strike(decay, attack = 0.001) {
      this.sustain({ attack, release: decay });
      this.off(this.time);
    }

    off(time) {
      if (this.cleaned) return;
      const at = Math.max(time, this.attacked);
      const stopAt = at + 8 * this.release;
      this.env.gain.setTargetAtTime(0, at, this.release);
      let remaining = this.sources.length;
      const finish = () => {
        if (this.cleaned) return;
        this.cleaned = true;
        for (const node of this.nodes) {
          if (typeof node.dispose === "function") node.dispose();
          else if (typeof node.disconnect === "function") {
            try { node.disconnect(); } catch {}
          }
        }
        this.rig.sounding = Math.max(0, this.rig.sounding - 1);
      };
      if (!remaining) {
        finish();
      } else {
        for (const source of this.sources) {
          source.onended = () => {
            remaining -= 1;
            if (remaining <= 0) finish();
          };
          try { source.stop(stopAt); } catch {
            remaining -= 1;
            if (remaining <= 0) finish();
          }
        }
      }
      this.struck = true;
    }

    tune(cents, time, immediate = false) {
      for (const source of this.sources) {
        if (!source.detune) continue;
        if (immediate) source.detune.setValueAtTime(cents, time);
        else source.detune.setTargetAtTime(cents, time, SETTLE);
      }
    }
  }

  const PATCHES = {
    /** Two-operator FM piano, plus a short knock of the hammer. */
    arp(v, note) {
      const f = hertz(note);
      const carrier = v.osc("sine", f);
      const index = v.gain(0, carrier.frequency);
      v.sweep(index.gain, f * Math.min(4, 2.2 * v.peak), f * 0.35, 0.18);
      v.osc("sine", f, 1, index);
      const hammer = v.gain(0);
      v.sweep(hammer.gain, 0.25, 0, 0.012);
      v.osc("sine", f * 7.03, 1, hammer);
      v.sustain({ attack: 0.002, decay: 250 / f, level: 0, release: 0.09 });
    },

    /** Round plucked bass. Its notes are written an octave up. */
    bass(v, note) {
      const f = hertz(note - 12);
      const tone = v.filter("lowpass", 400, 1);
      v.sweep(tone.frequency, 350 + 900 * v.peak, 280, 0.12);
      v.osc("triangle", f, 1, tone);
      v.osc("sawtooth", f, 0.35, tone);
      v.sustain({ attack: 0.006, decay: 0.5, level: 0.35, release: 0.06 });
    },

    /** Quiet organ bed. */
    pad(v, note) {
      const tone = v.filter("lowpass", 1400);
      v.osc(v.rig.waves.drawbars, hertz(note), 1, tone, -3);
      v.osc(v.rig.waves.drawbars, hertz(note), 0.6, tone, 4);
      v.sustain({ attack: 0.12, release: 0.22 });
    },

    claves(v, note) {
      v.osc("sine", hertz(note) * 1.19);
      v.osc("sine", hertz(note) * 3.1, 0.25);
      v.strike(0.022);
    },

    /** Two partials of a hollow block, tuned to the chord. */
    wood(v, note) {
      v.osc("sine", hertz(note));
      v.osc("sine", hertz(note) * 2.42, 0.45);
      v.noise(0.5, v.filter("bandpass", hertz(note) * 2, 3));
      v.strike(0.032);
    },

    tom(v, note) {
      const f = hertz(note) * 0.75;
      v.sweep(v.osc("sine", f).frequency, f * 1.9, f, 0.05);
      v.noise(0.15, v.filter("lowpass", 900));
      v.strike(0.13, 0.002);
    },

    shaker(v) {
      v.noise(1, v.filter("bandpass", 6500, 0.8));
      v.strike(0.022, 0.012);
    },

    /** Round, dark drawbar organ: sines only, no vibrato. */
    organ(v, note) {
      v.osc(v.rig.waves.hammond, hertz(note) / 2); // from its 16' drawbar up
      v.sustain({ attack: 0.004, release: 0.012 });
    },

    /** Three detuned horns whose filter opens slowly. */
    brass(v, note) {
      const tone = v.filter("lowpass", 350, 1);
      tone.frequency.setValueAtTime(350, v.time);
      tone.frequency.linearRampToValueAtTime(700 + 1300 * v.peak, v.time + 0.3);
      for (const detune of [-7, 0, 6]) v.osc("sawtooth", hertz(note), 1, tone, detune);
      v.sustain({ attack: 0.035, release: 0.07 });
    },

    /** Bowed strings; the tremolo is in their channel strip. */
    strings(v, note) {
      const tone = v.filter("lowpass", 1500 + 1500 * v.peak);
      for (const detune of [-6, 5]) v.osc("sawtooth", hertz(note), 1, tone, detune);
      v.sustain({ attack: 0.018, release: 0.05 });
    },

    /** Three singers to a note, side by side. */
    choir(v, note) {
      for (const [detune, pan] of [[-6, -0.35], [0, 0], [5, 0.35]]) {
        const place = v.attach(new Tone.Panner(pan), v.env);
        v.osc(v.rig.waves.sung, hertz(note), 1, place, detune);
      }
      v.sustain({ attack: 0.02, release: 0.1 });
    },

    synthbass(v, note) {
      const f = hertz(note);
      const tone = v.filter("lowpass", 300, 7);
      v.sweep(tone.frequency, 500 + 1500 * v.peak, 220, 0.06);
      v.osc("sawtooth", f, 1, tone);
      v.osc("square", f, 0.5, tone, 8);
      v.sustain({ attack: 0.002, decay: 0.15, level: 0.5, release: 0.015 });
    },

    /** Tight analog pluck; harder notes are brighter. */
    synth(v, note) {
      const f = hertz(note);
      const tone = v.filter("lowpass", 1000, 4);
      v.sweep(tone.frequency, Math.min(12000, f + 5000 * v.peak), f, 0.03);
      v.osc("sawtooth", f, 1, tone);
      v.osc("square", f, 0.5, tone, 7);
      v.strike(0.03);
    },

    /** Drops from a click to about 49 Hz for its written C3. */
    kick(v, note) {
      const f = hertz(note) * 0.375;
      v.sweep(v.osc("sine", f).frequency, f * 5, f, 0.025);
      v.strike(0.1);
    },

    hat(v) {
      v.noise(1, v.filter("highpass", 8000));
      v.strike(0.02);
    },

    /** A few hands, not quite together. */
    clap(v) {
      const hands = v.gain(0);
      for (const late of [0, 0.011, 0.023]) {
        hands.gain.setValueAtTime(1, v.time + late);
        hands.gain.setTargetAtTime(late < 0.02 ? 0.1 : 0.4, v.time + late, 0.003);
      }
      v.noise(1, v.filter("bandpass", 1400, 1.2, hands));
      v.strike(0.06);
    },
  };

  /** A room, as a burst of noise that fades and darkens. */
  function impulse(ctx, seconds = 2.6) {
    const length = Math.round(seconds * ctx.sampleRate);
    const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
    for (const channel of [0, 1]) {
      const data = buffer.getChannelData(channel);
      let smooth = 0;
      for (let i = Math.round(0.012 * ctx.sampleRate); i < length; i++) {
        const t = i / length;
        smooth += (0.6 - 0.5 * t) * (Math.random() * 2 - 1 - smooth);
        data[i] = smooth * 10 ** (-3 * t) * (1 - t);
      }
    }
    return buffer;
  }

  function noiseBuffer(ctx) {
    const buffer = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    return buffer;
  }

  /** All instruments and the mixer, built with Tone.js. */
  class Rig {
    constructor(ctx) {
      this.ctx = ctx;
      this.noise = noiseBuffer(ctx);
      this.waves = {
        drawbars: [1, 0.6, 0.35, 0.3, 0, 0.12, 0, 0.1],
        // Measured from the Surge patch. Its weak second harmonic and strong
        // third are what keep it from sounding like brass.
        sung: [
          0.66, 0.29, 1, 0.477, 0.433, 0.396, 0.352, 0.218, 0.21, 0.155, 0.176, 0.16,
          0.137, 0.133, 0.1, 0.095, 0.087, 0.083, 0.074, 0.072, 0.074, 0.069, 0.059, 0.059,
        ],
        hammond: [0.45, 1, 0.1, 0.4, 0, 0.06], // 16', 8', 5⅓', 4', 2⅔'
      };
      this.held = new Map(); // voices waiting for their "off"
      this.sounding = 0;
      this.scratch = new Float32Array(128);
      this.lfos = [];
      this.tension = 0.5;

      // mix -> limiter -> mood filter -> safety clip -> master -> fade -> speakers
      this.fade = new Tone.Gain(1).toDestination();
      this.master = new Tone.Gain(1).connect(this.fade);
      this.masterMeter = ctx.createAnalyser();
      this.masterMeter.fftSize = this.scratch.length;
      this.fade.connect(this.masterMeter);
      const curve = Float32Array.from({ length: 8193 }, (_, i) => {
        const x = i / 1024 - 4;
        const over = Math.abs(x) - 0.8;
        return over <= 0 ? x : Math.sign(x) * (0.8 + 0.2 * Math.tanh(over / 0.2));
      });
      const clip = new Tone.WaveShaper(curve).connect(this.master);
      this.mood = new Tone.Filter({ type: "lowpass", frequency: 20000, Q: 0.7 }).connect(clip);
      this.drive = new Tone.Gain(1).connect(this.mood);
      const limiter = new Tone.Limiter(-5);
      const trim = new Tone.Gain(0.25).connect(this.drive);
      limiter.connect(trim);

      const reverb = new Tone.Convolver(impulse(ctx));
      this.reverbReturn = new Tone.Gain(1).connect(limiter);
      reverb.connect(this.reverbReturn);

      this.strips = Object.fromEntries(PARTS.map((part) => [part, this.strip(part, limiter, reverb)]));
    }

    /** Shape reverb, tone, grit and pitch drift (0 Ambient/Spa .. 0.5 Even .. 1 Koyaanisqatsi). */
    setTension(value) {
      this.tension = Math.max(0, Math.min(1, value));
      const t = this.tension;
      const now = this.ctx.currentTime;
      if (t <= 0.5) {
        // 0.0 (Ambient / Spa) -> 0.5 (original balanced sound)
        const spa = (0.5 - t) * 2; // 1 at Spa, 0 at Even
        this.reverbReturn.gain.setTargetAtTime(1 + spa * 0.9, now, 0.05);
        const cutoff = 20000 * (4200 / 20000) ** (spa ** 1.2);
        this.mood.frequency.setTargetAtTime(cutoff, now, 0.05);
        this.mood.Q.setTargetAtTime(0.5 + 0.2 * (1 - spa), now, 0.05);
        this.drive.gain.setTargetAtTime(1, now, 0.05);
      } else {
        // 0.5 (Even) -> 1.0 (Koyaanisqatsi: dark, gritty, brooding, cavernous)
        const edge = (t - 0.5) * 2; // 0 at Even, 1 at max tension
        this.reverbReturn.gain.setTargetAtTime(1 + edge * 0.45, now, 0.05);
        const cutoff = 20000 * (3200 / 20000) ** (edge ** 1.2);
        this.mood.frequency.setTargetAtTime(cutoff, now, 0.05);
        this.mood.Q.setTargetAtTime(0.7 + edge * 1.2, now, 0.05);
        this.drive.gain.setTargetAtTime(1 + edge * 0.9, now, 0.05);
      }
    }

    /** input -> insert effect -> swell -> fader -> pan -> mix and reverb */
    strip(part, mix, reverb) {
      const { pan, wet, trim } = VOICES[part];
      const input = new Tone.Gain(10 ** (trim / 20));
      const swell = new Tone.Gain(1);
      const fader = new Tone.Gain(1);
      const panner = new Tone.Panner({ pan, channelCount: 2 });
      const meter = this.ctx.createAnalyser();
      meter.fftSize = this.scratch.length;
      if (part === "strings") this.tremolo(input, swell);
      else if (part === "choir") this.soften(input, swell);
      else input.connect(swell);
      swell.connect(fader);
      fader.connect(panner);
      panner.connect(mix);
      const send = new Tone.Gain(wet);
      panner.connect(send);
      send.connect(reverb);
      fader.connect(meter);
      return { input, swell, fader, meter, swellTo: 1 };
    }

    tremolo(from, to) {
      const bow = new Tone.Gain(0.75);
      const lfo = new Tone.LFO({ type: "triangle", frequency: 13, min: 0.5, max: 1 }).start();
      this.lfos.push(lfo);
      lfo.connect(bow.gain);
      from.connect(bow);
      bow.connect(to);
    }

    dispose() {
      for (const lfo of this.lfos) {
        try { lfo.stop(); lfo.dispose(); } catch {}
      }
      this.lfos.length = 0;
    }

    /** Takes the edge off the high voices. */
    soften(from, to) {
      // Tone.js expects linear Q >= 0; -5.3 dB ≈ 0.54.
      const first = new Tone.Filter({ type: "lowpass", frequency: 4300, Q: 0.54 });
      const second = new Tone.Filter({ type: "lowpass", frequency: 4300, Q: 2.3 });
      from.connect(first);
      first.connect(second);
      second.connect(to);
    }

    play({ kind, part, note, velocity, cents, held }, time) {
      const key = `${part} ${note}`;
      const voices = this.held.get(key) ?? [];
      if (kind === "on") {
        if (this.sounding >= MAX_VOICES) {
          for (const [oldKey, bucket] of this.held) {
            const victim = bucket.find((v) => !v.isHeld);
            if (victim) {
              victim.off(time);
              bucket.splice(bucket.indexOf(victim), 1);
              if (!bucket.length) this.held.delete(oldKey);
              break;
            }
          }
        }
        const voice = new Voice(this, part, time, velocity, Boolean(held));
        PATCHES[part](voice, note);
        this.sounding += 1;
        const drift = this.tension > 0.5 && MELODIC_DRIFT.has(part)
          ? (Math.random() * 2 - 1) * (this.tension - 0.5) * 48
          : 0;
        voice.drift = drift;
        const target = (cents ?? 0) + drift;
        if (target) voice.tune(target, time, true);
        if (voice.struck) return; // struck: it ends by itself
        this.held.set(key, [...voices, voice]);
      } else if (kind === "tune") {
        const targetCents = cents ?? 0;
        for (const voice of voices) {
          if (voice.isHeld) voice.tune(targetCents + voice.drift, time, false);
        }
      } else if (voices.length) {
        voices.shift().off(time);
        if (!voices.length) this.held.delete(key);
      }
    }

    silence(time) {
      for (const voices of this.held.values()) for (const voice of voices) voice.off(time);
      this.held.clear();
    }

    /** The composer's slow volume changes; parts it leaves out return to 1. */
    swell(gains, time) {
      for (const part of PARTS) {
        const strip = this.strips[part];
        const gain = gains[part] ?? 1;
        if (Math.abs(gain - strip.swellTo) < 0.002) continue;
        strip.swell.gain.setTargetAtTime(gain, time, 0.06);
        strip.swellTo = gain;
      }
    }

    /** Mixer levels, right now. */
    mix(control) {
      for (const part of PARTS) {
        this.strips[part].fader.gain.setTargetAtTime(control.gain(part), this.ctx.currentTime, FADE);
      }
    }

    /** Master output gain (0..1 linear). */
    setMaster(gain) {
      this.master.gain.setTargetAtTime(Math.max(0, Math.min(1, gain)), this.ctx.currentTime, FADE);
    }

    /** What a part is putting out at this moment, as a peak from 0. */
    peak(part) {
      const data = this.scratch;
      this.strips[part].meter.getFloatTimeDomainData(data);
      let peak = 0;
      for (let i = 0; i < data.length; i++) {
        const v = Math.abs(data[i]);
        if (v > peak) peak = v;
      }
      return peak;
    }

    /** Current master output peak after the safety clip and fade. */
    masterPeak() {
      const data = this.scratch;
      this.masterMeter.getFloatTimeDomainData(data);
      let peak = 0;
      for (let i = 0; i < data.length; i++) {
        const v = Math.abs(data[i]);
        if (v > peak) peak = v;
      }
      return peak;
    }
  }

  /** Runs a composer against the audio clock, on the Rig or on a MidiOut. */
  class Engine {
    constructor(control, seed, onStep) {
      this.control = control;
      this.composer = new Composer(control, seed);
      this.onStep = onStep; // called with each step when it is heard
      this.midi = null; // a MidiOut, or null for the built-in sounds
      this.playing = false;
      this.ahead = []; // steps that are scheduled but not yet heard
      this.next = 0; // when the next step begins
      this.master = 1; // linear master volume (0..1)
      this.lastTickPerf = null;
      this.lastTickAudio = null;
      this.lastWarnAt = new Map();
    }

    warn(kind, message, data = {}, cooldownMs = WARN_COOLDOWN_MS) {
      const now = performance.now();
      const prev = this.lastWarnAt.get(kind) ?? -Infinity;
      if (now - prev < cooldownMs) return;
      this.lastWarnAt.set(kind, now);
      console.warn(`[audio] ${message}`, data);
    }

    stats() {
      const ctx = this.ctx;
      return {
        state: ctx?.state,
        hidden: document.hidden,
        sounding: this.rig?.sounding ?? 0,
        held: this.rig?.held.size ?? 0,
        ahead: this.ahead.length,
        outputLatencyMs: ctx?.outputLatency != null ? Number((ctx.outputLatency * 1000).toFixed(1)) : undefined,
      };
    }

    play() {
      setPlaybackSession(true);
      if (!this.ctx) {
        Tone.setContext(new Tone.Context({ latencyHint: "playback" }));
      }
      const starting = Tone.start();
      if (!this.ctx) {
        this.ctx = Tone.getContext().rawContext;
        this.rig = new Rig(this.ctx);
        this.rig.fade.gain.setValueAtTime(0, this.ctx.currentTime);
        this.rig.setMaster(this.master);
        this.rig.mix(this.control);
        this.rig.setTension(this.control.tension ?? 0.5);
        this.next = this.ctx.currentTime + 0.04;
        console.info("[audio] started", {
          sampleRate: this.ctx.sampleRate,
          state: this.ctx.state,
          baseLatencyMs: this.ctx.baseLatency != null ? Number((this.ctx.baseLatency * 1000).toFixed(1)) : undefined,
          outputLatencyMs: this.ctx.outputLatency != null ? Number((this.ctx.outputLatency * 1000).toFixed(1)) : undefined,
        });
        this.ctx.addEventListener("statechange", () => {
          if (this.playing && this.ctx.state !== "running") {
            this.warn("state", `AudioContext became "${this.ctx.state}" while playing`, this.stats(), 500);
          }
        });
        this.onVisibility = () => {
          if (this.playing) this.schedule();
        };
        document.addEventListener("visibilitychange", this.onVisibility);
        this.retriggerHeld();
        this.playing = true;
        this.tick();
      } else if (!this.timer) {
        this.playing = true;
        this.tick();
      }
      clearTimeout(this.suspending);
      this.lastTickPerf = null;
      this.lastTickAudio = null;
      this.playing = true;
      this.fadeTo(this.midi ? 0 : 1);
      this.midi?.resume();
      return starting;
    }

    retriggerHeld() {
      if (!this.player) return;
      for (const [part, notes] of this.composer.holding) {
        for (const [note, cents] of notes) {
          this.player.play({ kind: "on", part, note, velocity: 60, cents, held: true }, this.next);
        }
      }
    }

    fadeTo(gain) {
      this.rig?.fade.gain.setTargetAtTime(gain, this.ctx.currentTime, FADE);
    }

    /** Fade out, then stop the clock, so that play() carries on from here. */
    pause() {
      this.playing = false;
      this.lastTickPerf = null;
      this.lastTickAudio = null;
      this.midi?.pause();
      setPlaybackSession(false);
      if (this.ctx) {
        this.fadeTo(0);
        this.suspending = setTimeout(() => {
          if (!this.playing && !this.disposed) this.ctx?.suspend();
        }, this.midi ? 0 : 8 * FADE * 1000);
      }
    }

    dispose() {
      this.disposed = true;
      this.playing = false;
      clearTimeout(this.suspending);
      if (this.timer) {
        this.timer.onended = null;
        try { this.timer.stop(); this.timer.disconnect(); } catch {}
        this.timer = null;
      }
      if (this.onVisibility) {
        document.removeEventListener("visibilitychange", this.onVisibility);
        this.onVisibility = null;
      }
      this.rig?.dispose();
      this.midi?.stop();
      this.ctx?.close().catch(() => {});
      this.ctx = null;
      this.rig = null;
    }

    /** Move to a MidiOut, or to the built-in sounds with null. */
    useMidi(midi) {
      this.midi?.stop();
      this.midi = midi;
      this.midi?.setMaster(this.master);
      if (!this.rig) return;
      if (midi) this.rig.silence(this.ctx.currentTime);
      this.fadeTo(this.playing && !midi ? 1 : 0);
      if (this.playing) midi?.resume();
      this.retriggerHeld();
    }

    get player() {
      return this.midi ?? this.rig;
    }

    mix() {
      this.rig?.mix(this.control); // a MidiOut looks at the control by itself
    }

    setMaster(gain) {
      this.master = Math.max(0, Math.min(1, gain));
      this.rig?.setMaster(this.master);
      this.midi?.setMaster(this.master);
    }

    setTension(value) {
      this.rig?.setTension(value);
    }

    peak(part) {
      return this.playing ? this.player.peak(part) : 0;
    }

    /** Begin another piece where this one is. */
    restart(seed) {
      this.composer = new Composer(this.control, seed);
      this.player?.silence(this.next);
    }

    /**
     * Call schedule() every 50 ms of audio time. The end of a silent sound
     * serves as the timer, because browsers slow setTimeout down in
     * background tabs. It also stops by itself while the context is suspended.
     */
    tick() {
      if (!this.playing || this.disposed || !this.ctx) {
        this.timer = null;
        return;
      }
      const nowPerf = performance.now();
      const nowAudio = this.ctx.currentTime;
      if (this.playing && this.lastTickPerf !== null && this.lastTickAudio !== null) {
        const wallGapMs = nowPerf - this.lastTickPerf;
        const audioGapMs = (nowAudio - this.lastTickAudio) * 1000;
        const driftMs = Math.abs(wallGapMs - audioGapMs);
        if (wallGapMs > WARN_GAP_MS || audioGapMs > WARN_GAP_MS || driftMs > WARN_DRIFT_MS) {
          this.warn("tick-gap", "tick delay or clock drift", {
            wallGapMs: Number(wallGapMs.toFixed(1)),
            audioGapMs: Number(audioGapMs.toFixed(1)),
            driftMs: Number(driftMs.toFixed(1)),
            ...this.stats(),
          });
        }
      }
      this.lastTickPerf = nowPerf;
      this.lastTickAudio = nowAudio;

      this.schedule();
      const timer = this.ctx.createConstantSource();
      timer.offset.value = 0;
      timer.connect(this.ctx.destination);
      timer.onended = () => {
        timer.disconnect();
        if (this.timer === timer) this.timer = null;
        this.tick();
      };
      this.timer = timer;
      timer.start();
      timer.stop(this.ctx.currentTime + TICK_INTERVAL);
    }

    schedule() {
      if (!this.playing || this.disposed) return;
      const t0 = performance.now();
      const { composer, player, ctx } = this;
      if (!player || !ctx) return;
      const until = ctx.currentTime + (document.hidden ? 3 : 0.25);
      // After a long stall, carry on late instead of rushing to catch up
      if (this.next < ctx.currentTime) {
        const lateMs = (ctx.currentTime - this.next) * 1000;
        this.warn("late", "scheduler fell behind audio clock (dropout likely)", {
          lateMs: Number(lateMs.toFixed(1)),
          ...this.stats(),
        });
        this.next = ctx.currentTime + 0.05;
      }
      let steps = 0;
      while (this.next < until) {
        const { step, group, inGroup } = composer;
        const events = composer.nextStep();
        const length = 30 / composer.bpm;
        for (const event of events) player.play(event, this.next + event.at * length);
        player.swell(composer.gains(), this.next);
        const { chord, chordStep, lastOp, load, lengths, style, beat, lead, source, bpm } = composer;
        this.ahead.push({
          time: this.next, composer, step, group, inGroup, events,
          chord, chordStep, lastOp, load, lengths, style, beat, lead, bpm,
          source: source.name, upcoming: composer.upcoming(),
        });
        this.next += length;
        steps += 1;
      }
      this.midi?.flush(ctx);
      this.report();
      const tookMs = performance.now() - t0;
      if (tookMs > WARN_SCHEDULE_MS) {
        this.warn("slow-schedule", "schedule() blocked the main thread", {
          tookMs: Number(tookMs.toFixed(1)),
          steps,
          ...this.stats(),
        });
      }
      if (!this.midi && this.rig && this.rig.sounding > WARN_VOICES) {
        this.warn("voices", "high active voice count", {
          ...this.stats(),
        }, 2500);
      }
      if (!this.midi && this.rig && this.playing) {
        const peak = this.rig.masterPeak();
        if (peak >= WARN_PEAK) {
          this.warn("clip", "hot master output (near clipping)", {
            peak: Number(peak.toFixed(3)),
            ...this.stats(),
          }, 2000);
        }
      }
    }

    /** Pass on the steps that have reached the speakers. */
    report() {
      if (!this.ctx) return;
      const heard = this.ctx.currentTime - (this.ctx.outputLatency || 0);
      while (this.ahead.length && this.ahead[0].time <= heard) {
        const step = this.ahead.shift();
        this.midi?.show(step.events);
        this.onStep(step);
      }
    }
  }

  globalThis.GlassAudio = { VOICES, Rig, Engine };
})();
