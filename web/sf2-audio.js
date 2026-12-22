// Plays the composer's events using the subsetted Surge XT SF2 SoundFont:
// 16 real Surge patches (~2.4 MB) with seamless loops, stereo ensemble chorus,
// hall reverb modeled after pedalboard.Reverb, just-intonation pitch glides,
// and velocity-responsive filtering.

"use strict";

import { parseSF2 } from "./sf2-parser.js";

(() => {
  const { PARTS, Composer } = Glass;

  const SF2_URL = "./soundfonts/infinite-glass-surge.sf2";
  const SETTLE = 0.22; // seconds for held voices to glide towards pure intervals
  const FADE = 0.02; // time constant for play, pause and fader moves
  const TICK_INTERVAL = 0.1; // seconds of audio time between schedule() calls
  const MAX_VOICES = 64;

  // Shared parsed SF2 cache across Engine instances (e.g. synth switching)
  let cachedSF2 = null;
  let loadingSF2 = null;

  // Tiny silent WAV used on older iOS so audio plays with the Silent switch on.
  const SILENT_WAV =
    "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

  let silentAudio = null;
  const isIOS = () =>
    /iP(hone|ad|od)/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

  function setPlaybackSession(active) {
    if (navigator.audioSession) {
      try {
        navigator.audioSession.type = active ? "playback" : "auto";
      } catch {}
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

  // Pan positions, reverb sends, and gentle ensemble balance trims (dB) matched
  // to glass/surge_host.py. SF2 samples already carry Surge's LUFS calibration;
  // these small trims tuck transients into the shared room so all 16 parts blend.
  const VOICES = {
    arp: { pan: -0.08, wet: 0.36, velocity: 65, touch: 1.45, velFilter: 1.0, trim: -2.0 },
    bass: { pan: 0.0, wet: 0.14, velocity: 78, touch: 1.35, velFilter: 0.75, trim: -1.5 },
    pad: { pan: 0.08, wet: 0.55, velocity: 52, touch: 1.15, chorus: 0.32, trim: -1.0 },
    claves: { pan: 0.22, wet: 0.34, velocity: 88, touch: 1.45, trim: -3.5 },
    wood: { pan: -0.25, wet: 0.3, velocity: 60, touch: 1.45, trim: -2.5 },
    tom: { pan: 0.1, wet: 0.3, velocity: 70, touch: 1.4, trim: -2.0 },
    shaker: { pan: 0.28, wet: 0.2, velocity: 32, touch: 1.45, trim: -3.5 },
    organ: { pan: 0.06, wet: 0.22, velocity: 95, touch: 0.6, chorus: 0.16, trim: -1.5 },
    brass: { pan: 0.2, wet: 0.44, velocity: 75, touch: 1.25, velFilter: 0.85, chorus: 0.28, trim: -1.5 },
    strings: { pan: -0.2, wet: 0.48, velocity: 80, touch: 1.3, chorus: 0.42, trim: -1.0 },
    choir: { pan: -0.06, wet: 0.62, velocity: 80, touch: 1.15, chorus: 0.36, trim: -0.5 },
    synthbass: { pan: 0.0, wet: 0.08, velocity: 95, touch: 1.25, velFilter: 0.9, trim: -2.0 },
    kick: { pan: 0.0, wet: 0.1, velocity: 100, touch: 1.15, trim: -2.5 },
    hat: { pan: 0.16, wet: 0.14, velocity: 80, touch: 1.35, trim: -4.0 },
    clap: { pan: -0.1, wet: 0.32, velocity: 90, touch: 1.35, trim: -3.5 },
    synth: { pan: 0.12, wet: 0.26, velocity: 85, touch: 1.35, velFilter: 0.85, trim: -2.5 },
  };

  const MELODIC_DRIFT = new Set(["arp", "pad", "organ", "brass", "strings", "choir"]);
  const ONE_SHOT_PARTS = new Set(["claves", "wood", "tom", "shaker", "kick", "hat", "clap"]);

  /** Warm stereo hall impulse modeled after pedalboard.Reverb(room_size=0.55, damping=0.5). */
  function hallImpulse(ctx, seconds = 1.7) {
    const length = Math.round(seconds * ctx.sampleRate);
    const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
    const preDelay = Math.round(0.014 * ctx.sampleRate);
    const early = [
      [0.017, 0.32, 0.22],
      [0.029, 0.2, 0.3],
      [0.043, 0.24, 0.18],
      [0.061, 0.14, 0.21],
    ];
    for (let ch = 0; ch < 2; ch++) {
      const data = buffer.getChannelData(ch);
      for (const [sec, lGain, rGain] of early) {
        const idx = Math.round(sec * ctx.sampleRate);
        if (idx < length) data[idx] += ch === 0 ? lGain : rGain;
      }
      let lp = 0;
      for (let i = preDelay; i < length; i++) {
        const t = (i - preDelay) / (length - preDelay);
        const damp = 0.58 - 0.42 * t;
        lp += damp * (Math.random() * 2 - 1 - lp);
        const env = 10 ** (-3.0 * t) * (1 - t) * Math.min(1, t * 22);
        data[i] += lp * env * 0.65;
      }
    }
    return buffer;
  }

  /** Gentle stereo chorus / ensemble to restore Surge XT's stereo width. */
  function makeStereoChorus(ctx, wetLevel = 0.28) {
    const input = ctx.createGain();
    const output = ctx.createGain();
    const dry = ctx.createGain();
    dry.gain.value = 1 - wetLevel * 0.25;
    input.connect(dry);
    dry.connect(output);

    const delays = [
      { base: 0.011, depth: 0.0028, rate: 0.47, pan: -0.75 },
      { base: 0.019, depth: 0.0034, rate: 0.31, pan: 0.75 },
    ];
    const lfos = [];
    for (const d of delays) {
      const delay = ctx.createDelay(0.05);
      delay.delayTime.value = d.base;
      const lfo = ctx.createOscillator();
      lfo.type = "sine";
      lfo.frequency.value = d.rate;
      const mod = ctx.createGain();
      mod.gain.value = d.depth;
      lfo.connect(mod);
      mod.connect(delay.delayTime);
      lfo.start();
      lfos.push(lfo);

      const panner = ctx.createStereoPanner();
      panner.pan.value = d.pan;
      const gain = ctx.createGain();
      gain.gain.value = wetLevel * 0.55;

      input.connect(delay);
      delay.connect(panner);
      panner.connect(gain);
      gain.connect(output);
    }
    return { input, output, stop: () => { for (const lfo of lfos) { try { lfo.stop(); } catch {} } } };
  }

  function decodeSF2Buffers(ctx, sf2) {
    return sf2.samples.map((s) => {
      const buf = ctx.createBuffer(1, s.pcm.length, s.sampleRate);
      const out = buf.getChannelData(0);
      for (let i = 0; i < s.pcm.length; i++) out[i] = s.pcm[i] / 32768;
      return buf;
    });
  }

  function findZone(preset, note, velocity = 100) {
    if (!preset) return null;
    for (const z of preset.zones) {
      if (note >= z.loKey && note <= z.hiKey && velocity >= (z.loVel ?? 0) && velocity <= (z.hiVel ?? 127)) {
        return z;
      }
    }
    return null;
  }

  /** One sounding SF2 sample voice. */
  class SampleVoice {
    constructor(rig, part, note, velocity, time, isHeld = false) {
      this.ctx = rig.ctx;
      this.rig = rig;
      this.part = part;
      this.isHeld = isHeld;
      this.drift = 0;
      this.struck = false;
      const spec = VOICES[part];
      const preset = rig.sf2.presets[part];
      const zone = findZone(preset, note, velocity);
      if (!zone) {
        this.struck = true;
        return;
      }
      const sample = rig.sf2.samples[zone.sampleID];
      const buffer = rig.buffers[zone.sampleID];
      if (!sample || !buffer) {
        this.struck = true;
        return;
      }

      const src = rig.ctx.createBufferSource();
      src.buffer = buffer;

      const root = zone.rootKey ?? sample.originalPitch ?? note;
      const scale = zone.scaleTuning ?? 100;
      const baseCents = (note - root) * scale + (zone.coarseTune || 0) * 100 + (zone.fineTune || 0) + (sample.pitchCorrection || 0);
      this.baseRate = 2 ** (baseCents / 1200);
      src.playbackRate.setValueAtTime(this.baseRate, time);

      const isLoop = (zone.sampleModes === 1 || zone.sampleModes === 3) && sample.loopEndRel > sample.loopStartRel;
      if (isLoop) {
        src.loop = true;
        src.loopStart = sample.loopStartRel / sample.sampleRate;
        src.loopEnd = sample.loopEndRel / sample.sampleRate;
      }

      const env = rig.ctx.createGain();
      const attGain = 10 ** (-zone.attenuationDb / 20);
      const velScale = Math.max(0.05, Math.min(1.55, (velocity / spec.velocity) ** (spec.touch ?? 1.3)));
      const peak = attGain * velScale;

      const attack = Math.max(0.001, zone.attackS);
      this.attacked = time + attack;
      this.release = Math.max(0.015, zone.releaseS);
      env.gain.setValueAtTime(0, time);
      env.gain.linearRampToValueAtTime(peak, this.attacked);

      let head = src;
      if (spec.velFilter) {
        const bright = Math.max(0.25, Math.min(1.5, velocity / 96));
        const cutoff = Math.min(18000, 1400 + 13500 * bright ** (1.3 * spec.velFilter));
        // Skip per-note filter allocation when near full brightness.
        if (cutoff < 15000) {
          const filter = rig.ctx.createBiquadFilter();
          filter.type = "lowpass";
          filter.frequency.setValueAtTime(cutoff, time);
          filter.Q.value = 0.6;
          head.connect(filter);
          head = filter;
          this.filter = filter;
        }
      }

      head.connect(env);
      env.connect(rig.strips[part].input);

      this.src = src;
      this.env = env;

      src.start(time);
      this.rig.sounding += 1;
      src.onended = () => this.cleanup();
      if (ONE_SHOT_PARTS.has(part)) this.struck = true;
    }

    cleanup() {
      if (this.cleaned) return;
      this.cleaned = true;
      try {
        this.src?.disconnect();
        this.filter?.disconnect();
        this.env?.disconnect();
      } catch {}
      this.rig.sounding = Math.max(0, this.rig.sounding - 1);
    }

    off(time) {
      if (this.struck || this.cleaned || !this.env || !this.src) return;
      const at = Math.max(time, this.attacked);
      const stopAt = at + Math.max(0.06, 6 * this.release);
      this.env.gain.cancelScheduledValues(at);
      this.env.gain.setTargetAtTime(0, at, this.release);
      try {
        this.src.stop(stopAt);
      } catch {}
      this.struck = true;
    }

    tune(cents, time, immediate = false) {
      if (!this.src || this.cleaned) return;
      if (this.src.detune) {
        if (immediate) this.src.detune.setValueAtTime(cents, time);
        else this.src.detune.setTargetAtTime(cents, time, SETTLE);
      } else {
        const rate = this.baseRate * 2 ** (cents / 1200);
        if (immediate) this.src.playbackRate.setValueAtTime(rate, time);
        else this.src.playbackRate.setTargetAtTime(rate, time, SETTLE);
      }
    }
  }

  /** All 16 SF2 instruments and the mixer, matching Rig in web/audio.js. */
  class Rig {
    constructor(ctx, sf2) {
      this.ctx = ctx;
      this.sf2 = sf2;
      this.buffers = decodeSF2Buffers(ctx, sf2);
      this.held = new Map();
      this.sounding = 0;
      this.scratch = new Float32Array(128);
      this.tension = 0.5;

      // preBus -> glue -> warmth -> drive -> mood filter -> safety clip -> master -> fade -> out
      this.fade = ctx.createGain();
      this.fade.gain.value = 1;
      this.fade.connect(ctx.destination);

      this.master = ctx.createGain();
      this.master.gain.value = 1;
      this.master.connect(this.fade);

      this.masterMeter = ctx.createAnalyser();
      this.masterMeter.fftSize = this.scratch.length;
      this.fade.connect(this.masterMeter);

      // Raw Web Audio WaveShaperNode maps input [-1, +1] across the entire curve array.
      const curve = Float32Array.from({ length: 8193 }, (_, i) => {
        const x = i / 4096 - 1;
        const over = Math.abs(x) - 0.85;
        return over <= 0 ? x : Math.sign(x) * (0.85 + 0.15 * Math.tanh(over / 0.15));
      });
      const clip = ctx.createWaveShaper();
      clip.curve = curve;
      clip.oversample = "2x";
      clip.connect(this.master);

      this.mood = ctx.createBiquadFilter();
      this.mood.type = "lowpass";
      this.mood.frequency.value = 20000;
      this.mood.Q.value = 0.7;
      this.mood.connect(clip);

      this.drive = ctx.createGain();
      this.drive.gain.value = 1;
      this.drive.connect(this.mood);

      const warmth = ctx.createBiquadFilter();
      warmth.type = "highshelf";
      warmth.frequency.value = 7500;
      warmth.gain.value = -2.5;
      warmth.connect(this.drive);

      const glue = ctx.createDynamicsCompressor();
      glue.threshold.value = -12;
      glue.knee.value = 18;
      glue.ratio.value = 2.0;
      glue.attack.value = 0.025;
      glue.release.value = 0.24;
      glue.connect(warmth);

      // Gain-stage all 16 strips before glue and reverb so polyphonic sums never overload.
      const preBus = ctx.createGain();
      preBus.gain.value = 0.55;
      preBus.connect(glue);

      // Shared stereo chorus bus (1 instance instead of 5 per-strip choruses).
      this.chorus = makeStereoChorus(ctx, 0.34);
      this.chorus.output.connect(preBus);

      const reverbBus = ctx.createGain();
      reverbBus.gain.value = 0.55;
      const reverb = ctx.createConvolver();
      reverb.buffer = hallImpulse(ctx, 1.7);
      const reverbTone = ctx.createBiquadFilter();
      reverbTone.type = "lowpass";
      reverbTone.frequency.value = 5000;
      reverbTone.Q.value = 0.5;
      this.reverbReturn = ctx.createGain();
      this.reverbReturn.gain.value = 0.78;
      reverbBus.connect(reverb);
      reverb.connect(reverbTone);
      reverbTone.connect(this.reverbReturn);
      this.reverbReturn.connect(glue);

      this.strips = Object.fromEntries(PARTS.map((part) => [part, this.strip(part, preBus, this.chorus.input, reverbBus)]));
    }

    dispose() {
      this.chorus?.stop();
    }

    strip(part, mix, chorusBus, reverb) {
      const ctx = this.ctx;
      const spec = VOICES[part];
      const input = ctx.createGain();
      input.gain.value = 10 ** ((spec.trim || 0) / 20);
      const swell = ctx.createGain();
      swell.gain.value = 1;
      const fader = ctx.createGain();
      fader.gain.value = 1;
      const panner = ctx.createStereoPanner();
      panner.pan.value = spec.pan;
      const meter = ctx.createAnalyser();
      meter.fftSize = this.scratch.length;

      input.connect(swell);
      swell.connect(fader);
      fader.connect(panner);
      panner.connect(mix);

      if (spec.chorus) {
        const chorusSend = ctx.createGain();
        chorusSend.gain.value = spec.chorus;
        fader.connect(chorusSend);
        chorusSend.connect(chorusBus);
      }

      const send = ctx.createGain();
      send.gain.value = spec.wet;
      // Feed the reverb from the pre-pan fader so all 16 parts share one centered hall.
      fader.connect(send);
      send.connect(reverb);

      fader.connect(meter);
      return { input, swell, fader, meter, swellTo: 1 };
    }

    setTension(value) {
      this.tension = Math.max(0, Math.min(1, value));
      const t = this.tension;
      const now = this.ctx.currentTime;
      if (t <= 0.5) {
        const spa = (0.5 - t) * 2;
        this.reverbReturn.gain.setTargetAtTime(0.78 * (1 + spa * 0.8), now, 0.05);
        const cutoff = 20000 * (4500 / 20000) ** (spa ** 1.2);
        this.mood.frequency.setTargetAtTime(cutoff, now, 0.05);
        this.mood.Q.setTargetAtTime(0.5 + 0.2 * (1 - spa), now, 0.05);
        this.drive.gain.setTargetAtTime(1, now, 0.05);
      } else {
        const edge = (t - 0.5) * 2;
        this.reverbReturn.gain.setTargetAtTime(0.78 * (1 + edge * 0.4), now, 0.05);
        const cutoff = 20000 * (3400 / 20000) ** (edge ** 1.2);
        this.mood.frequency.setTargetAtTime(cutoff, now, 0.05);
        this.mood.Q.setTargetAtTime(0.7 + edge * 1.1, now, 0.05);
        this.drive.gain.setTargetAtTime(1 + edge * 0.8, now, 0.05);
      }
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
              const idx = bucket.indexOf(victim);
              bucket.splice(idx, 1);
              if (!bucket.length) this.held.delete(oldKey);
              break;
            }
          }
        }
        const voice = new SampleVoice(this, part, note, velocity, time, Boolean(held));
        if (voice.struck) return;
        const drift = this.tension > 0.5 && MELODIC_DRIFT.has(part)
          ? (Math.random() * 2 - 1) * (this.tension - 0.5) * 44
          : 0;
        voice.drift = drift;
        const target = (cents ?? 0) + drift;
        if (target) voice.tune(target, time, true);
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

    swell(gains, time) {
      for (const part of PARTS) {
        const strip = this.strips[part];
        const gain = gains[part] ?? 1;
        if (Math.abs(gain - strip.swellTo) < 0.002) continue;
        strip.swell.gain.setTargetAtTime(gain, time, 0.06);
        strip.swellTo = gain;
      }
    }

    mix(control) {
      for (const part of PARTS) {
        this.strips[part].fader.gain.setTargetAtTime(control.gain(part), this.ctx.currentTime, FADE);
      }
    }

    setMaster(gain) {
      this.master.gain.setTargetAtTime(Math.max(0, Math.min(1, gain)), this.ctx.currentTime, FADE);
    }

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

  /** Engine compatible with web/app.js, backed by the Surge XT SF2 Rig. */
  class Engine {
    constructor(control, seed, onStep) {
      this.control = control;
      this.composer = new Composer(control, seed);
      this.onStep = onStep;
      this.midi = null;
      this.playing = false;
      this.ahead = [];
      this.next = 0;
      this.master = 1;
      this.sf2 = null;
      this.loading = null;
    }

    async loadSF2() {
      if (cachedSF2) return cachedSF2;
      if (!loadingSF2) {
        loadingSF2 = fetch(SF2_URL)
          .then((res) => {
            if (!res.ok) throw new Error(`HTTP ${res.status} loading ${SF2_URL}`);
            return res.arrayBuffer();
          })
          .then((buf) => {
            const parsed = parseSF2(buf);
            cachedSF2 = parsed;
            console.info("[sf2] loaded", {
              sizeMB: (parsed.byteLength / (1024 * 1024)).toFixed(2),
              presets: Object.keys(parsed.presets).length,
              samples: parsed.samples.length,
              info: parsed.info,
            });
            return parsed;
          })
          .catch((err) => {
            loadingSF2 = null;
            throw err;
          });
      }
      return loadingSF2;
    }

    initAudio(sf2) {
      if (this.rig) return;
      this.rig = new Rig(this.ctx, sf2);
      this.rig.fade.gain.setValueAtTime(0, this.ctx.currentTime);
      this.rig.setMaster(this.master);
      this.rig.mix(this.control);
      this.rig.setTension(this.control.tension ?? 0.5);
      this.next = this.ctx.currentTime + 0.04;
      this.onVisibility = () => {
        if (this.playing) this.schedule();
      };
      document.addEventListener("visibilitychange", this.onVisibility);
      this.retriggerHeld();
      this.tick();
    }

    retriggerHeld() {
      if (!this.player) return;
      for (const [part, notes] of this.composer.holding) {
        for (const [note, cents] of notes) {
          this.player.play({ kind: "on", part, note, velocity: 60, cents, held: true }, this.next);
        }
      }
    }

    async play() {
      setPlaybackSession(true);
      this.playing = true;
      // Create and resume AudioContext synchronously inside the user gesture for iOS Safari.
      if (!this.ctx) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        this.ctx = new AudioCtx({ latencyHint: "playback" });
      }
      clearTimeout(this.suspending);
      const resuming = this.ctx.state === "suspended" ? this.ctx.resume().catch(() => {}) : Promise.resolve();
      const token = (this.playToken = (this.playToken || 0) + 1);

      let sf2;
      try {
        sf2 = cachedSF2 ?? await this.loadSF2();
      } catch (err) {
        if (this.playToken === token) this.playing = false;
        throw err;
      }
      await resuming;
      if (!this.playing || this.playToken !== token || this.disposed) return;

      if (!this.rig) {
        this.initAudio(sf2);
      } else if (!this.timer) {
        this.tick();
      }
      this.fadeTo(this.midi ? 0 : 1);
      this.midi?.resume();
    }

    fadeTo(gain) {
      this.rig?.fade.gain.setTargetAtTime(gain, this.ctx.currentTime, FADE);
    }

    pause() {
      this.playing = false;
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
      this.rig?.mix(this.control);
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
      return this.playing && this.player ? this.player.peak(part) : 0;
    }

    restart(seed) {
      this.composer = new Composer(this.control, seed);
      this.player?.silence(this.next);
    }

    tick() {
      if (!this.playing || this.disposed || !this.ctx) {
        this.timer = null;
        return;
      }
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
      const { composer, player, ctx } = this;
      if (!player || !ctx) return;
      const until = ctx.currentTime + (document.hidden ? 3 : 0.25);
      if (this.next < ctx.currentTime) {
        this.next = ctx.currentTime + 0.05;
      }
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
      }
      this.midi?.flush(ctx);
      this.report();
    }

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

  globalThis.GlassSF2 = { VOICES, Rig, Engine };
})();
