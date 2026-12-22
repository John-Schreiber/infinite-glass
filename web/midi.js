// MIDI output, to play the music on your own synth instead of audio.js.
//
// Translator is a close port of the one in midi.py: change them together
// (tests/test_parity.py compares the two). It also runs in Node.

"use strict";

(() => {
  // part: channel (counting from 0), General MIDI program, semitones to add
  const CHANNELS = {
    arp: [0, 0, 0], // grand piano
    bass: [1, 33, -12], // written an octave up, for the Surge patch
    pad: [2, 19, 0], // church organ
    organ: [3, 16, 0], // drawbar organ
    brass: [4, 61, 0],
    strings: [5, 48, 0],
    choir: [6, 52, 0],
    synthbass: [7, 38, 0],
    synth: [8, 81, 0], // saw lead
  };
  const DRUMS = 9;
  const DRUM_NOTES = { claves: 75, wood: 77, tom: 45, shaker: 70, kick: 36, hat: 42, clap: 39 };
  const HIGH_WOOD = 76;
  const TUNED = [10, 11, 12, 13, 14, 15]; // one channel per held choir note, so each can bend
  const BEND_RANGE = 2; // semitones, the usual default
  const SETTLE = 0.22; // seconds
  const GLIDE_EVERY = 0.02;

  const clamp = (x, low, high) => Math.max(low, Math.min(high, x));
  const noteOn = (channel, note, velocity) => [0x90 | channel, note, velocity];
  const noteOff = (channel, note) => [0x80 | channel, note, 64];
  const controller = (channel, number, value) => [0xb0 | channel, number, value];
  const program = (channel, number) => [0xc0 | channel, number];

  function bend(channel, cents) {
    const pitch = 8192 + clamp(Math.round((8192 * cents) / (100 * BEND_RANGE)), -8192, 8191);
    return [0xe0 | channel, pitch & 127, pitch >> 7];
  }

  /** Turns the composer's events into MIDI messages. Knows nothing of time. */
  class Translator {
    constructor(control, tuning = false) {
      this.control = control;
      this.tuning = tuning;
      this.master = 1;
      this.sent = new Map(); // "channel controller": value
      this.forget();
    }

    forget() {
      this.sounding = new Map(); // channel * 128 + note: how often
      this.free = [...TUNED];
      this.tuned = new Map(); // note: { channel, cents, target }
    }

    setup() {
      const programs = Object.values(CHANNELS).map(([channel, number]) => program(channel, number));
      if (!this.tuning) return programs;
      const ranges = TUNED.flatMap((channel) =>
        [[101, 0], [100, 0], [6, BEND_RANGE], [38, 0]].map(([number, value]) => controller(channel, number, value)));
      return [...ranges, ...programs, ...TUNED.map((channel) => program(channel, CHANNELS.choir[1]))];
    }

    /** Faders as channel volume, and slow swells as expression. */
    volumes(swells) {
      const out = [];
      const tension = this.control.tension ?? 0.5;
      const modWheel = 127 * tension;
      const brightness = 127 * (1 - tension * 0.75);
      for (const part in CHANNELS) {
        const [channel] = CHANNELS[part];
        // General MIDI: loudness goes with the square of the value
        const volume = 100 * Math.sqrt(this.control.gain(part) * this.master);
        const swell = 127 * Math.sqrt(swells[part] ?? 1);
        for (const to of part === "choir" && this.tuning ? [channel, ...TUNED] : [channel]) {
          for (const [number, exact] of [[7, volume], [11, swell], [1, modWheel], [74, brightness]]) {
            const value = clamp(Math.round(exact), 0, 127);
            const key = `${to} ${number}`;
            if (this.sent.get(key) === value) continue;
            this.sent.set(key, value);
            out.push(controller(to, number, value));
          }
        }
      }
      return out;
    }

    messages({ kind, part, note: written, velocity, cents, held: isHeld = true }) {
      if (part in DRUM_NOTES) {
        const note = part === "wood" && written >= 72 ? HIGH_WOOD : DRUM_NOTES[part];
        if (kind === "off") return this.off(DRUMS, note);
        // The drums share a channel, so their faders act on velocity
        const heard = Math.min(127, Math.round(velocity * Math.sqrt(this.control.gain(part) * this.master)));
        return heard ? this.on(DRUMS, note, heard) : [];
      }

      const [channel, , shift] = CHANNELS[part];
      const note = clamp(written + shift, 0, 127);
      const canTune = part === "choir" && isHeld && cents !== null && this.tuning;
      if (!canTune) {
        if (kind === "on") return this.on(channel, note, velocity);
        if (kind === "off") {
          const held = this.tuned.get(note);
          if (part === "choir" && held) {
            this.tuned.delete(note);
            this.free.push(held.channel);
            return this.off(held.channel, note);
          }
          return this.off(channel, note);
        }
        return [];
      }
      if (kind === "on") {
        if (!this.free.length) return this.on(channel, note, velocity);
        const own = this.free.shift();
        this.tuned.set(note, { channel: own, cents: 0, target: cents });
        return [bend(own, 0), ...this.on(own, note, velocity)];
      }
      const held = this.tuned.get(note);
      if (!held) return [];
      if (kind === "tune") {
        held.target = cents;
        return [];
      }
      this.tuned.delete(note);
      this.free.push(held.channel);
      return this.off(held.channel, note);
    }

    /** Bend held notes a little closer to pure tuning. */
    glide() {
      const out = [];
      const step = 1 - Math.exp(-GLIDE_EVERY / SETTLE);
      for (const held of this.tuned.values()) {
        if (Math.abs(held.target - held.cents) <= 0.1) continue;
        held.cents += (held.target - held.cents) * step;
        out.push(bend(held.channel, held.cents));
      }
      return out;
    }

    on(channel, note, velocity) {
      // Two notes may land on one key, so count them: the last off ends it
      const key = channel * 128 + note;
      this.sounding.set(key, (this.sounding.get(key) ?? 0) + 1);
      return [noteOn(channel, note, velocity)];
    }

    off(channel, note) {
      const key = channel * 128 + note;
      const count = this.sounding.get(key) ?? 0;
      if (count > 1) {
        this.sounding.set(key, count - 1);
        return [];
      }
      return this.sounding.delete(key) ? [noteOff(channel, note)] : [];
    }

    /** End everything that sounds, without forgetting it. */
    silence() {
      return [...this.sounding.keys()].map((key) => noteOff(key >> 7, key & 127));
    }

    /** Start it again, after a pause. */
    restore(velocity = 60) {
      const keys = [...this.sounding.keys()].filter((key) => key >> 7 !== DRUMS);
      return keys.map((key) => noteOn(key >> 7, key & 127, velocity));
    }
  }

  /**
   * Plays on a MIDI port; the engine uses it in place of audio.js's Rig.
   *
   * Messages handed to the browser can't be taken back, so events wait here and
   * leave only shortly before they are due, stamped with their exact time. No
   * message is ever stamped earlier than the one before it, so note-offs sent
   * last also arrive last.
   */
  class MidiOut {
    constructor(port, control, tuning) {
      this.port = port;
      this.translator = new Translator(control, tuning);
      this.queue = []; // { time, event }, { time, swells } or { time }: silence
      this.swells = {};
      this.levels = {}; // for the meters
      this.paused = true;
      this.glideAt = 0;
      this.until = 0; // audio time up to which messages have left
      this.offset = 0; // from audio time to the browser's clock, in seconds
      this.readings = 0;
      this.stamp = 0; // of the latest message, in milliseconds
      this.send(this.translator.setup(), performance.now());
    }

    send(messages, stamp) {
      for (const message of messages) {
        this.stamp = Math.max(stamp, this.stamp + 0.1);
        try {
          this.port.send(message, this.stamp);
        } catch {
          return; // it was unplugged; the page is told about that separately
        }
      }
    }

    play(event, time) {
      this.queue.push({ time, event });
    }

    swell(swells, time) {
      this.queue.push({ time, swells });
    }

    silence(time) {
      this.queue.push({ time });
    }

    setMaster(gain) {
      this.translator.master = Math.max(0, Math.min(1, gain));
    }

    resume() {
      this.paused = false;
      this.readings = 0; // the clocks have moved apart meanwhile
      this.restoring = true;
    }

    pause() {
      this.paused = true;
      this.send(this.translator.silence(), performance.now());
    }

    /** For good: the device is being changed or the page is closing. */
    stop() {
      this.paused = true;
      this.queue = [];
      const all = Array.from({ length: 16 }, (_, channel) => controller(channel, 123, 0));
      const end = [...this.translator.silence(), ...all];
      // Once right now, in case the browser drops what is still waiting, and
      // once after that
      for (const message of end) {
        try {
          this.port.send(message);
        } catch {
          return;
        }
      }
      this.send(end, performance.now());
    }

    /** Follow the audio clock, smoothing its small jumps. */
    readClock(ctx) {
      const rough = performance.now() / 1000 - ctx.currentTime + (ctx.outputLatency || 0);
      const { contextTime, performanceTime } = ctx.getOutputTimestamp?.() ?? {};
      const fine = performanceTime / 1000 - contextTime;
      // Just after a pause the browser may still report the time before it
      const reading = Math.abs(fine - rough) < 0.1 ? fine : rough;
      if (Math.abs(reading - this.offset) > 0.1) this.readings = 0;
      this.readings += 1;
      this.offset += (reading - this.offset) * Math.max(1 / this.readings, 0.02);
    }

    /** Send what is due soon. Background tabs may be woken only once a second. */
    flush(ctx) {
      if (this.paused) return;
      this.readClock(ctx);
      const toStamp = (time) => (time + this.offset) * 1000;
      const now = performance.now() / 1000 - this.offset;
      const until = now + (document.hidden ? 1.2 : 0.15);
      const { translator, queue } = this;
      if (this.restoring) this.send(translator.restore(), toStamp(this.until));
      this.restoring = false;
      this.glideAt = Math.max(this.glideAt, now);
      this.send(translator.volumes(this.swells), toStamp(now));

      for (;;) {
        const time = Math.min(queue[0]?.time ?? Infinity, this.glideAt);
        if (time > until) break;
        if (time === this.glideAt) {
          this.send(translator.glide(), toStamp(time));
          this.glideAt += GLIDE_EVERY;
          continue;
        }
        const { event, swells } = queue.shift();
        if (swells) {
          this.swells = swells;
          this.send(translator.volumes(swells), toStamp(time));
        } else if (!event) {
          this.send(translator.silence(), toStamp(time));
          translator.forget();
        } else if (time > now - 0.1 || event.kind !== "on" || event.held) {
          this.send(translator.messages(event), toStamp(time));
        } // else: a short note that a stall made late, better left out
      }
      this.until = Math.max(this.until, until);
    }

    /** Called with the events of each step when they are heard. */
    show(events) {
      for (const { kind, part, velocity } of events) {
        if (kind === "on") this.levels[part] = (velocity / 127) * this.translator.control.gain(part) * 0.2;
      }
    }

    /** A meter reading that falls each time it is read. */
    peak(part) {
      this.levels[part] = (this.levels[part] ?? 0) * 0.9;
      return this.levels[part];
    }
  }

  globalThis.GlassMidi = { Translator, MidiOut };
  if (typeof module !== "undefined") module.exports = globalThis.GlassMidi;
})();
