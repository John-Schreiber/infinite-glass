// Turns a source's numbers into notes, one eighth note at a time, forever.
//
// A close port of sources.py, composer.py and the settings half of control.py:
// change them together (tests/test_parity.py compares the two). No audio here,
// so it also runs in Node.

"use strict";

(() => {
  const { PI, abs, cos, exp, floor, log, max, min, sin, sqrt, trunc } = Math;

  /** Remainder with the sign of the divisor, as in Python. */
  const mod = (a, b) => {
    const r = a % b;
    return r !== 0 && r < 0 !== b < 0 ? r + b : r;
  };
  const clamp = (x, low, high) => max(low, min(high, x));
  const sum = (numbers) => numbers.reduce((a, b) => a + b, 0);
  const rounded = (x) => floor(x + 0.5);

  // Control ------------------------------------------------------------------

  const PARTS = [
    "arp", "bass", "pad", "claves", "wood", "tom", "shaker",
    "organ", "brass", "strings", "choir", "synthbass", "kick", "hat", "clap", "synth",
  ];
  const CHOICES = {
    source: ["glass", "ecc", "zeta", "thue-morse", "golden", "lorenz"],
    freedom: ["strict", "varied", "free"],
    style: ["glass", "additive", "adams"],
    beat: ["wood", "moroder", "none"],
    lead: ["piano", "pulse", "organ"],
  };
  const LEVEL_RANGE = [-40, 24]; // dB
  const now = () => performance.now() / 1000;

  /** Everything that can be changed while the music plays. */
  class Control {
    constructor(settings = {}) {
      this.source = "glass";
      this.freedom = "strict";
      this.style = "glass";
      this.beat = "wood";
      this.lead = "piano";
      this.bpm = null; // null: the style's own tempo
      this.tension = 0.5;
      Object.assign(this, settings);
      this.resetLevels();
      this.muted = new Set();
      this.solo = new Set();
      this.tuned = new Set(); // parts using pure-interval glide relative to chord root
      this.temporary = new Map(); // load, contour or hold: [value, expiry]
      this.ops = [];
      this.hits = [];
    }

    /** Override load, contour or hold, for ttl seconds. */
    override(field, value, ttl = Infinity) {
      this.temporary.set(field, [value, now() + ttl]);
    }

    release(field) {
      this.temporary.delete(field);
    }

    held(field) {
      const [value, expiry] = this.temporary.get(field) ?? [null, 0];
      return now() < expiry ? value : null;
    }

    queueOp(op) {
      if (this.ops.length < 8) this.ops.push(op);
    }

    takeOp() {
      return this.ops.shift() ?? null;
    }

    /** Play claves, wood, tom or shaker once; strength is 0 to 1. */
    hit(part, strength = 0.8) {
      if (this.hits.length < 32) this.hits.push([part, strength]);
    }

    takeHits() {
      return this.hits.splice(0);
    }

    /** Linear volume from the mixer: level, mute and solo. */
    gain(part) {
      if (this.muted.has(part) || (this.solo.size && !this.solo.has(part))) return 0;
      return 10 ** (this.levels[part] / 20);
    }

    setLevel(part, db) {
      this.levels[part] = clamp(db, ...LEVEL_RANGE);
    }

    resetLevels() {
      this.levels = Object.fromEntries(PARTS.map((part) => [part, 0]));
    }

    /** The H key: glass with strict, or ecc with free. */
    toggleEcc() {
      const ecc = this.source !== "ecc";
      [this.source, this.freedom] = ecc ? ["ecc", "free"] : ["glass", "strict"];
    }
  }

  // Sources ------------------------------------------------------------------
  // Each one answers the same question whenever a chord ends: what next?
  // read() gives { load, op, contour, cycles }.

  class Source {
    wanders = true; // may ask for the same move twice, which would undo it

    /** Called every beat. */
    advance() {}

    /** A load that keeps moving during a chord, if the source has one. */
    liveLoad() {
      return null;
    }
  }

  // The original progression. It is a palindrome, and each move undoes itself,
  // so it always ends on the chord where it began.
  const GLASS_OPS = ["L", "R", "P", "L", "L", "P", "R", "L"];
  const GLASS_CYCLES = 4; // rhythmic cycles per chord

  /** The eight original moves; load swells mid-way and is calm back home. */
  class Glass extends Source {
    name = "glass";
    wanders = false;
    position = 0;

    read() {
      const op = GLASS_OPS[this.position];
      this.position = (this.position + 1) % GLASS_OPS.length;
      const swell = sin((PI * this.position) / GLASS_OPS.length) ** 2;
      return { load: 0.25 + 0.5 * swell, op, contour: 0, cycles: GLASS_CYCLES };
    }
  }

  function digitSum(n, base) {
    let total = 0;
    for (; n; n = floor(n / base)) total += n % base;
    return total;
  }

  /** Digit sums of a chord counter: patterns inside patterns, no repeats. */
  class ThueMorse extends Source {
    name = "thue-morse";

    constructor(seed) {
      super();
      this.n = abs(seed);
    }

    read() {
      const n = this.n++;
      // Division, as n >> k would cut n to 32 bits
      const [fast, middle, slow] = [1, 2, 8].map((d) => digitSum(floor(n / d), 2) % 2);
      return {
        load: 0.05 + 0.2 * fast + 0.3 * middle + 0.4 * slow,
        op: "LRP"[digitSum(n, 3) % 3],
        contour: fast + 2 * middle,
        cycles: 2 + (digitSum(floor(n / 2), 3) % 3),
      };
    }
  }

  const PHI = (sqrt(5) - 1) / 2;
  const ROOT2 = sqrt(2) - 1;

  /** Steps of the golden ratio and sqrt(2) around a circle. */
  class Golden extends Source {
    name = "golden";

    constructor(seed) {
      super();
      this.chord = abs(seed);
      this.beat = 32 * abs(seed);
    }

    advance() {
      this.beat += 1;
    }

    liveLoad() {
      const turn = ((this.beat * ROOT2) / 32) % 1; // about 77 beats each
      return 0.5 - 0.42 * cos(2 * PI * turn);
    }

    read() {
      this.chord += 1;
      const turn = (this.chord * PHI) % 1;
      return {
        load: this.liveLoad(),
        op: "LRP"[trunc(turn * 3)],
        contour: trunc(turn * 12) % 4,
        cycles: 2 + trunc(((this.chord * ROOT2) % 1) * 3),
      };
    }
  }

  /** The Lorenz attractor: calm stretches, sudden swings. */
  class Lorenz extends Source {
    name = "lorenz";

    constructor(seed) {
      super();
      this.p = [1 + (((seed % 20000) + 20000) % 20000) / 100, 1, 20]; // a far start blows up
    }

    advance() {
      // One Runge-Kutta step; about 60 beats to circle one wing
      const h = 0.012;
      const slope = ([x, y, z]) => [10 * (y - x), x * (28 - z) - y, x * y - (8 / 3) * z];
      const moved = (k, dt) => this.p.map((v, i) => v + dt * k[i]);
      const k1 = slope(this.p);
      const k2 = slope(moved(k1, h / 2));
      const k3 = slope(moved(k2, h / 2));
      const k4 = slope(moved(k3, h));
      this.p = moved(k1.map((k, i) => (k + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6), h);
    }

    liveLoad() {
      return clamp(this.p[2] / 48, 0.05, 0.95);
    }

    read() {
      const [x, y] = this.p;
      return {
        load: this.liveLoad(),
        op: abs(x) < 4 ? "P" : x > 0 ? "L" : "R",
        contour: trunc(abs(y)) % 4,
        cycles: 2 + (trunc(abs(x)) % 3),
      };
    }
  }

  // Complex numbers as [real, imaginary]
  const times = ([a, b], [c, d]) => [a * c - b * d, a * d + b * c];
  const over = ([a, b], [c, d]) => {
    const size = c * c + d * d;
    return [(a * c + b * d) / size, (b * c - a * d) / size];
  };

  /** Arithmetic-geometric mean, which gives the curve's periods. */
  function agm(a, b) {
    while (abs(a - b) > 1e-15 * a) [a, b] = [(a + b) / 2, sqrt(a * b)];
    return a;
  }

  /**
   * Endless walk Q = n1*G1 + n2*G2 + n3*G3 on y^2 + y = x^3 - 7x + 6, which
   * never repeats. Each point is stored as its elliptic logarithm: an angle,
   * plus a bit for the component it is on. sources.py explains the maths.
   */
  class Ecc extends Source {
    name = "ecc";

    constructor(seed) {
      super();
      const r = 2 * sqrt(7 / 3);
      const phi = Math.acos(-(25 / 4) / 2 / sqrt((7 / 3) ** 3)) / 3;
      const roots = [0, 1, 2].map((k) => r * cos(phi - (2 * PI * k) / 3));
      const [e1, e2, e3] = roots.sort((a, b) => b - a);
      this.omega = PI / agm(sqrt(e1 - e3), sqrt(e1 - e2));
      const omega2 = PI / agm(sqrt(e1 - e3), sqrt(e2 - e3)); // times i
      this.q = exp((-2 * PI * omega2) / this.omega);
      this.e2 = e2;
      this.logs = [[1, 0], [2, 0], [0, 2]].map(([x, y]) => this.log(x, y));
      this.beat = 0;
      this.n = [seed, floor(seed / 2), -floor(seed / 3)];
    }

    /** Curve point for an angle; egg = 1 selects the closed component. */
    xy(theta, egg) {
      const size = egg ? sqrt(this.q) : 1;
      const u = [size * cos(2 * PI * theta), size * sin(2 * PI * theta)];
      let s = 1 / 12; // of this sum only the real part is needed,
      let d = 0; // and of this one only the imaginary part
      for (let n = -12; n <= 12; n++) {
        const qn = this.q ** abs(n);
        const w = n >= 0 ? [qn * u[0], qn * u[1]] : over([qn, 0], u);
        const gap = [1 - w[0], -w[1]];
        const square = times(gap, gap);
        s += over(w, square)[0];
        d += (n >= 0 ? 1 : -1) * over(times(w, [1 + w[0], w[1]]), times(square, gap))[1];
        if (n > 0) s -= (2 * qn) / (1 - qn) ** 2;
      }
      const c = (2 * PI) / this.omega; // times i, hence the minus sign
      return [-(c ** 2) * s, (c ** 3 * d - 1) / 2];
    }

    /** Elliptic logarithm, by bisection: x is monotone on (0, 1/2). */
    log(x, y) {
      const egg = Number(x <= this.e2);
      let [low, high] = [1e-6, 0.5];
      for (let i = 0; i < 80; i++) {
        const mid = (low + high) / 2;
        // x falls with theta on the unbounded part and rises on the egg
        if (this.xy(mid, egg)[0] > x !== Boolean(egg)) low = mid;
        else high = mid;
      }
      const theta = (low + high) / 2;
      return [this.xy(theta, egg)[1] > -0.5 === y > -0.5 ? theta : 1 - theta, egg];
    }

    /** One beat: add every generator whose polyrhythm lands here. */
    advance() {
      [3, 4, 5].forEach((period, i) => {
        if (this.beat % period === 0) this.n[i] += 1;
      });
      this.beat += 1;
    }

    read() {
      const theta = mod(sum(this.n.map((n, i) => n * this.logs[i][0])), 1);
      const egg = mod(sum(this.n.map((n, i) => n * this.logs[i][1])), 2);
      if (min(theta, 1 - theta) < 1e-9 && !egg) {
        return { load: 0.95, op: "L", contour: 0, cycles: 3 }; // the point at infinity
      }
      const [x, y] = this.xy(theta, egg);
      const sector = theta * 3;
      return {
        load: clamp(abs(x) / (abs(x) + 2), 0.05, 0.95),
        op: "LRP"[trunc(sector) % 3],
        contour: trunc((sector % 1) * 4) % 4,
        cycles: 2 + egg + Number(y > -0.5),
      };
    }
  }

  // Power series of the Riemann-Siegel correction terms
  const EVEN = [
      0.3826834323650898, 1.7489618723100817, 2.118025207685496, -0.8707216670511481,
      -3.4733112243465167, -1.6626947308999325, 1.216731288919232, 1.3014304161007977,
      0.03051102182736167, -0.3755803051545095, -0.1085784416564066, 0.051832902999549624,
  ];
  const ODD = [
      -0.053650205256750697, 0.11027818741081483, 1.2317200154315227, 1.2634964862799458,
      -1.695108997559503, -2.9998711967650102, -0.1081994495989921, 1.9407662946212714,
      0.7838423561500687, -0.5054829667900366, -0.38450723496057976, 0.03747264646531532,
  ];

  /**
   * One chord per non-trivial zero of the Riemann zeta function, found as sign
   * changes of Hardy's function Z(t). sources.py explains it.
   */
  class Zeta extends Source {
    name = "zeta";

    constructor(seed) {
      super();
      this.t = 13 + 10 * mod(seed, 10000);
    }

    hardy(t) {
      const turns = t / (2 * PI);
      const root = sqrt(turns);
      const count = trunc(root);
      const z = root - count - 0.5;
      const theta = (t / 2) * (log(turns) - 1) - PI / 8 + 1 / (48 * t) + 7 / (5760 * t ** 3);
      let total = 0;
      for (let n = 1; n <= count; n++) total += cos(theta - t * log(n)) / sqrt(n);
      const even = EVEN.reduceRight((value, a) => value * z * z + a, 0);
      const odd = ODD.reduceRight((value, a) => value * z * z + a, 0);
      return 2 * total + ((count % 2 ? 1 : -1) * (even + (odd * z) / root)) / sqrt(root);
    }

    /** Move to the next zero: [gap, 1 being average; peak on the way]. */
    nextZero() {
      const start = this.t;
      const gap = (2 * PI) / log(start / (2 * PI));
      let low = start + gap / 24 / 4;
      const positive = this.hardy(low) > 0;
      let peak = 0;
      let high;
      for (;;) {
        high = low + gap / 24;
        const value = this.hardy(high);
        if (value > 0 !== positive) break;
        low = high;
        peak = max(peak, abs(value));
      }
      for (let i = 0; i < 40; i++) {
        const middle = (low + high) / 2;
        if (this.hardy(middle) > 0 === positive) low = middle;
        else high = middle;
      }
      this.t = (low + high) / 2;
      return [(this.t - start) / gap, peak];
    }

    read() {
      const [gap, peak] = this.nextZero();
      const [two, three] = [2, 3].map((p) => ((this.t * log(p)) / (2 * PI)) % 1);
      return {
        load: clamp(peak / (peak + 2), 0.05, 0.95),
        op: "LRP"[trunc(two * 3)],
        contour: trunc(three * 4),
        cycles: 2 + Number(gap > 0.8) + Number(gap > 1.15),
      };
    }
  }

  const SOURCES = { glass: Glass, ecc: Ecc, zeta: Zeta, "thue-morse": ThueMorse, golden: Golden, lorenz: Lorenz };

  // Composer -----------------------------------------------------------------

  const TEMPO = { glass: 122, additive: 122, adams: 152 };

  const CONTOURS = [
    [0, 2, 1, 3, 2, 1],
    [0, 1, 2, 3, 1, 2],
    [0, 1, 2, 3, 2, 1],
    [3, 1, 2, 0, 1, 2],
  ];
  // Additive style: play the first 3 notes of a shape, then 4, then 5...
  const SHAPES = [
    [0, 2, 1, 2, 3, 2, 1, 2],
    [0, 1, 2, 3, 2, 1, 2, 1],
    [0, 1, 2, 1, 3, 1, 2, 1],
    [3, 2, 1, 2, 0, 1, 2, 1],
  ];
  // Bass on an 11-step loop, woodblock on a 7-step loop. Step: interval, length
  const BASS_11 = { 0: [0, 3], 3: [7, 3], 6: [0, 2], 8: [7, 3] };
  const WOOD_7 = [0, 2, 5];

  // Adams style: loops of 7, 11 and 8 steps of [interval, velocity] over a
  // 12-step bass. "3" and "6" follow the chord.
  const STRINGS_7 = [[0, 88], [7, 62], [2, 74], [7, 58], ["3", 84], [7, 60], [2, 70]];
  const WINDS_11 = [
    [0, 78], [2, 60], ["3", 82], [0, 64], [7, 86], ["3", 62],
    [2, 72], [0, 58], ["6", 76], [0, 60], [2, 68],
  ];
  const CHOIR_8 = [[0, 96], null, [0, 86], ["3", 92], null, [7, 90], null, null];
  // The step at which each part starts to fade in
  const ENTRY = { strings: 0, arp: 32, organ: 32, bass: 64, choir: 96, brass: 96 };
  const JUST = { 0: 0, 2: 3.91, 3: 15.64, 4: -13.69, 7: 1.96, 9: -15.64, 10: 17.6 }; // cents from equal temperament

  // Moroder beat: octave-jumping sixteenths in the bass, and a climbing synth
  // arpeggio: notes of the voicing (4 and up: an octave higher) that drift
  // against the sixteen of the beat
  const BASSLINE = [0, 0, 12, 0, 7, 0, 12, 7];
  const SEQUENCE = [0, 1, 2, 4, 2, 1];
  const BUSY_SEQUENCE = [0, 2, 4, 5, 6, 5, 4, 2, 1, 2, 4, 2];
  const [KICK, HAT, CLAP] = [48, 72, 60];
  const HIT_NOTES = { claves: 84, tom: 48, shaker: 60 };

  /** Move one note of the triad, keeping the other two. */
  function transformTriad([root, quality], op) {
    const major = quality === "maj";
    const other = major ? "min" : "maj";
    if (op === "P") return [root, other];
    if (op === "L") return [(root + (major ? 4 : 8)) % 12, other];
    if (op === "R") return [(root + (major ? 9 : 3)) % 12, other];
    throw new Error(`Unknown transform: ${op}`);
  }

  function chordName([root, quality]) {
    return "C C# D Eb E F F# G Ab A Bb B".split(" ")[root] + (quality === "maj" ? "" : "m");
  }

  /** Three chord tones near the previous ones, plus the lowest an octave up. */
  function closestVoicing([root, quality], prev, center) {
    const pcs = [0, quality === "maj" ? 4 : 3, 7].map((interval) => (root + interval) % 12);
    let target = center + 3;
    // Follow the old voicing, but lean towards the wanted register
    if (prev) target = (0.6 * sum(prev.slice(0, 3))) / 3 + 0.4 * target;
    const pool = [];
    for (let n = center - 12; n < center + 19; n++) if (pcs.includes(n % 12)) pool.push(n);
    let best = null;
    let distance = Infinity;
    for (let i = 0; i < pool.length - 2; i++) {
      const triad = pool.slice(i, i + 3);
      const away = abs(sum(triad) / 3 - target);
      if (away < distance) [best, distance] = [triad, away];
    }
    return [...best, best[0] + 12];
  }

  /** Root in C2-B2 with its fifth, adding the third as load rises. */
  function baseHarmony([pc, quality], load) {
    const root = 36 + pc;
    const notes = [root, root + 7];
    if (load >= 0.45) notes.push(root + 12 + (quality === "maj" ? 4 : 3));
    return notes;
  }

  function lengthsForLoad(load) {
    if (load < 0.35) return [3, 3, 4];
    if (load < 0.7) return [3, 3, 4, 4, 5, 4];
    return [3, 4, 5, 5, 6, 4];
  }

  /** The same pitch class, within the octave that starts at low. */
  const place = (pitch, low) => low + mod(pitch - low, 12);

  /** Compress velocities so that nothing jumps out. */
  const softCeiling = (velocity) => clamp(rounded(58 + 0.45 * (velocity - 58)), 48, 98);

  const toVelocity = (velocity) => clamp(trunc(velocity), 1, 127);
  const untuned = (notes) => new Map(notes.map((note) => [note, null]));

  class Composer {
    constructor(control = new Control(), seed = 0) {
      this.control = control;
      this.seed = seed;
      this.source = new SOURCES[control.source](seed);
      this.chord = [0, "min"]; // root pitch class, "maj" or "min"
      this.load = this.target = 0.25;
      this.voicing = closestVoicing(this.chord, null, 59);
      this.contour = this.ownContour = 0;
      this.cyclesLeft = control.freedom === "free" ? 2 : GLASS_CYCLES;
      this.lastOp = "";
      this.route = []; // moves left before we are home again
      this.visiting = false;
      this.step = this.group = this.inGroup = this.bassHits = this.chordCount = 0;
      this.size = 3; // notes per cell in the additive style
      this.lengths = [];
      this.style = this.beat = this.lead = "";
      this.styleStep = 0; // when the current style began
      this.chordStep = -99; // when the chord last changed
      this.bassChord = this.chord; // in the Adams style, a beat late
      this.bpm = control.bpm || TEMPO[control.style];
      this.holding = new Map(); // part: Map of note to cents
      this.offs = new Map(); // step: events
      this.out = [];
    }

    // The loop ---------------------------------------------------------------

    /**
     * The events of one eighth note: { at, kind, part, note, velocity, cents, held }.
     * `at` is the position inside it, 0 to 1. `kind` is "off", "on" or "tune".
     * Held choir notes glide to `cents`; null means untuned. `held` marks notes
     * that last until the harmony moves on, which composer.py doesn't tell.
     */
    nextStep() {
      this.out = [];
      if (this.step % 2 === 0) { // sources walk in quarter notes
        this.source.advance();
        const target = this.control.held("load") ?? this.source.liveLoad() ?? this.target;
        this.load += 0.12 * (target - this.load);
      }
      if (this.inGroup === 0 && this.group === 0) {
        this.cycleStart();
        this.bpm = this.control.bpm || TEMPO[this.style];
      }

      if (this.style === "glass") this.playGlass();
      else if (this.style === "additive") this.playAdditive();
      else this.playAdams();
      if (this.beat === "wood") this.playWood();
      else if (this.beat === "moroder") this.playMoroder();
      for (const [part, strength] of this.control.takeHits()) {
        const note = HIT_NOTES[part] ?? 72 + ((this.chord[0] + 7) % 12);
        this.hit(part, note, strength * 127);
      }

      this.inGroup += 1;
      if (this.inGroup >= this.lengths[this.group]) {
        this.inGroup = 0;
        this.group = (this.group + 1) % this.lengths.length;
      }
      this.out.push(...(this.offs.get(this.step) ?? []));
      this.offs.delete(this.step);
      this.step += 1;
      // Alphabetical, so that "off" comes before "on"
      return this.out.sort((a, b) => a.at - b.at || (a.kind > b.kind) - (a.kind < b.kind));
    }

    /** Pure-interval offset (cents) relative to the current chord root, or null. */
    justCents(part, note) {
      if (!this.control.tuned?.has(part)) return null;
      const interval = (((note - this.chord[0]) % 12) + 12) % 12;
      return JUST[interval] ?? 0;
    }

    /** Return a Map of notes to pure-interval cents (if tuned) or null. */
    tunedMap(part, notes) {
      if (!this.control.tuned?.has(part)) return untuned(notes);
      return new Map(notes.map((note) => [note, this.justCents(part, note)]));
    }

    emit(at, kind, part, note, velocity, cents, held = true) {
      this.out.push({ at, kind, part, note, velocity, cents, held });
    }

    hit(part, note, velocity, length = 1, at = 0) {
      const cents = this.justCents(part, note);
      this.emit(at, "on", part, note, toVelocity(velocity), cents, false);
      const end = this.step + at + length;
      const step = trunc(end);
      if (!this.offs.has(step)) this.offs.set(step, []);
      this.offs.get(step).push({ at: end % 1, kind: "off", part, note, velocity: 0, cents });
    }

    /** Sustain exactly these notes; those already sounding ring on. */
    hold(part, notes, velocity = 0, strike = false) {
      if (!this.holding.has(part)) this.holding.set(part, new Map());
      const held = this.holding.get(part);
      for (const [note, cents] of [...held]) {
        if (strike || !notes.has(note)) {
          this.emit(0, "off", part, note, 0, cents);
          held.delete(note);
        }
      }
      for (const [note, cents] of notes) {
        if (!held.has(note)) {
          this.emit(0, "on", part, note, toVelocity(velocity), cents);
        } else {
          const prev = held.get(note);
          const changed = (cents === null) !== (prev === null)
            || (cents !== null && prev !== null && abs(cents - prev) >= 1);
          if (!changed) continue;
          this.emit(0, "tune", part, note, 0, cents ?? 0);
        }
        held.set(note, cents);
      }
    }

    // Harmony ----------------------------------------------------------------

    cycleStart() {
      const control = this.control;
      if (control.style !== this.style) {
        for (const part of this.holding.keys()) this.hold(part, new Map());
        this.style = control.style;
        this.styleStep = this.step;
        this.bassChord = this.chord;
      }
      this.beat = control.beat;
      this.lead = control.lead;

      let op = control.takeOp();
      if (op === null && this.cyclesLeft <= 0) op = this.nextOp();
      if (op !== null) {
        this.lastOp = op;
        this.chord = transformTriad(this.chord, op);
        this.chordStep = this.step;
        this.chordCount += 1;
        this.voicing = closestVoicing(this.chord, this.voicing, rounded(56 + this.load * 12));
      }
      this.cyclesLeft -= 1;
      this.contour = control.held("contour") ?? this.ownContour;

      if (this.style === "glass") {
        this.lengths = lengthsForLoad(this.load);
      } else if (this.style === "adams") {
        this.lengths = [3, 3, 2, 3, 3, 2, 3, 3, 2, 3, 3, 2];
      } else { // one note longer or shorter each time, heading where load points
        if (this.step > 0) {
          const want = clamp(2 + rounded(7 * this.load), 3, 8);
          const grow = this.size < want || (this.size === want && want < 8);
          this.size += grow ? 1 : -1;
        }
        this.lengths = Array(4).fill(this.size);
      }

      if (this.style !== "adams") {
        this.hold("pad", this.tunedMap("pad", baseHarmony(this.chord, this.load)), 42 + this.load * 22);
        this.ensemble();
      }
    }

    /** Brass, then choir, gather behind the organ as the load rises. */
    ensemble() {
      const { load, voicing } = this;
      const dark = this.dark();
      const swell = this.lead === "organ" && load >= (dark ? 0.4 : 0.5);
      const brass = voicing.slice(0, 3).map((note) => (dark ? note - 12 : note));
      this.hold("brass", this.tunedMap("brass", swell ? brass : []), 40 + load * 45);
      this.hold("choir", this.tunedMap("choir", dark && load >= 0.6 ? voicing : []), 45 + load * 50);
    }

    /** The organ without a dance beat gets the heavy Koyaanisqatsi build. */
    dark() {
      return this.lead === "organ" && this.beat !== "moroder";
    }

    /** The chord has run its course: ask the source what comes next. */
    nextOp() {
      const control = this.control;
      if (control.source !== this.source.name) this.source = new SOURCES[control.source](this.seed);
      const reading = this.source.read();
      this.target = reading.load;
      this.ownContour = reading.contour;
      const strict = control.freedom === "strict";
      this.cyclesLeft = control.held("hold") || (strict ? GLASS_CYCLES : reading.cycles);

      if (control.freedom === "free") {
        this.route = [];
        let op = reading.op;
        // At higher tension, occasionally twist an R move into P for a darker turn
        if (this.source.wanders && control.tension > 0.7 && op === "R" && this.chordCount % 2 === 0) op = "P";
        // Repeating a move would undo it
        if (this.source.wanders && op === this.lastOp) op = { L: "P", R: "L", P: "R" }[op];
        return op;
      }
      if (!this.route.length) { // home again: plan the next trip
        const tension = control.tension ?? 0.5;
        let visit = { R: ["R", "L"], L: ["L", "R"] }[reading.op];
        if (!visit && !strict && tension > 0.75) visit = ["P", "L"];
        if (tension < 0.25) visit = undefined;
        this.visiting = visit !== undefined && !strict && !this.visiting;
        // Sometimes a full trip in a nearby key, and back
        this.route = this.visiting ? [...visit, ...GLASS_OPS, visit[1], visit[0]] : [...GLASS_OPS];
      }
      return this.route.shift();
    }

    // Styles -----------------------------------------------------------------

    /** Strings rock through the chord under the organ. */
    playChurn() {
      if (!this.dark() || this.load < 0.3) return;
      const note = this.voicing[[0, 2, 1, 2][this.step % 4]];
      this.hit("strings", note, 35 + this.load * 50, 0.8);
    }

    playLead(note, velocity, length = 1) {
      this.hit(this.lead === "organ" ? "organ" : "arp", note, velocity, length);
    }

    /** The piano repeats the chord on every eighth, from count notes up. */
    playPulse(count = 3) {
      let velocity = this.accent();
      if (this.style === "adams") velocity = softCeiling(velocity);
      velocity -= 8 * (count - 1); // several notes at once are louder
      for (const note of this.voicing.slice(0, count)) this.hit("arp", note, velocity, 0.5);
    }

    accent() {
      return this.inGroup === 0 ? 82 + this.load * 32 : 48 + this.load * 26;
    }

    playGlass() {
      this.playChurn();
      if (this.step % 6 === 0 && this.beat !== "moroder") {
        // Root and fifth, crossing the additive cells. Written an octave up,
        // as the bass voice sounds an octave lower.
        const note = 48 + this.chord[0] + 7 * (this.bassHits % 2);
        this.bassHits += 1;
        this.hit("bass", note, 66 + this.load * 26, 6);
      }
      if (this.lead === "pulse") return this.playPulse();
      const contour = CONTOURS[this.contour];
      this.playLead(this.voicing[contour[this.inGroup % contour.length]], this.accent());
    }

    playAdditive() {
      this.playChurn();
      const bass = BASS_11[this.step % 11];
      if (bass && this.beat !== "moroder") {
        this.hit("bass", 48 + this.chord[0] + bass[0], 66 + this.load * 26, bass[1]);
      }
      if (this.lead === "pulse") return this.playPulse();
      this.playLead(this.voicing[SHAPES[this.contour][this.inGroup]], this.accent());
    }

    playAdams() {
      const age = this.step - this.styleStep;
      const sinceChord = this.step - this.chordStep;
      if (sinceChord === 2) this.bassChord = this.chord;
      const [root, quality] = this.chord;
      const [third, sixth] = quality === "maj" ? [4, 9] : [3, 10];

      /** This step's note and velocity in a loop, or null. */
      const cell = (pattern, low) => {
        const hit = pattern[this.step % pattern.length];
        if (!hit) return null;
        const interval = hit[0] === "3" ? third : hit[0] === "6" ? sixth : hit[0];
        return [place(root + interval, low), softCeiling(hit[1])];
      };

      this.hit("strings", ...cell(STRINGS_7, 60), 0.72);
      const bloom = age >= ENTRY.choir ? this.bloom() : 0;
      if (age >= ENTRY.arp) {
        // The pulse opens from one repeated note, like the choir
        if (this.lead === "pulse") this.playPulse(1 + (bloom >= 0.2) + (bloom >= 0.4) + (bloom >= 0.78));
        else this.playLead(...cell(WINDS_11, 67), 0.72);
      }

      // Old bass notes ring for a beat after the chord above them moves
      if (this.beat === "moroder" || age < ENTRY.bass) {
        this.hold("bass", new Map());
      } else if (sinceChord === 2 || (sinceChord > 2 && this.step % 6 === 0)) {
        const fifth = sinceChord > 2 && this.step % 12 === 6 ? 7 : 0;
        this.hold("bass", this.tunedMap("bass", [48 + this.bassChord[0] + fifth]), 72, true);
      }

      if (age < ENTRY.choir) return;
      const stab = cell(CHOIR_8, 60);
      if (stab && this.load >= 0.35 && this.load <= 0.75) {
        this.hit("choir", ...stab, 0.48);
        this.hit("brass", stab[0] - 12, stab[1] * 0.4, 0.48);
      }
      const base = place(root, 55);
      const voices = [ // from a single note to a wide choir
        [0.0, base, 0],
        [0.2, base + 7, 7],
        [0.4, base + third, third],
        [0.6, place(this.bassChord[0], 43), 0],
        [0.78, base + 12, 0],
        [0.9, base + 19, 7],
      ];
      const tuneChoir = this.control.tuned?.has("choir");
      const sung = voices
        .filter(([at]) => bloom >= at)
        .map(([, note, interval]) => [note, tuneChoir ? (JUST[interval] ?? 0) * bloom : null]);
      this.hold("choir", new Map(sung), 70);
    }

    /** A slow wave of about 40 seconds that ignores chords and never loops. */
    bloom() {
      const turn = (2 * PI * (this.step - this.styleStep - ENTRY.choir)) / 211;
      return clamp(0.5 - 0.35 * cos(turn) - 0.2 * cos(turn / sqrt(2)), 0, 1);
    }

    /** Slow volume changes per part; a part not listed stays at 1. */
    gains() {
      if (this.style !== "adams") return {};
      const age = this.step - this.styleStep;
      const bloom = this.bloom();
      const gains = {};
      for (const part in ENTRY) gains[part] = clamp((age - ENTRY[part]) / 32, 0, 1);
      gains.strings = max(0.15, gains.strings) * (0.55 + 0.45 * bloom);
      gains.choir *= 0.25 + 0.75 * bloom;
      return gains;
    }

    // Beats ------------------------------------------------------------------

    playWood() {
      const { load, step } = this;
      const root = this.chord[0];
      const additive = this.style === "additive";
      if (this.inGroup === 0) { // every seam between additive cells
        if (this.group === 0) this.hit("claves", 84, 74 + load * 30);
        else if (!additive) this.hit("wood", 72 + ((root + 7) % 12), 52 + load * 28);
      }
      // A steady pulse that crosses the bass
      if (additive ? WOOD_7.includes(step % 7) : step % 4 === 0) this.hit("wood", 60 + root, 44 + load * 26);
      if (step % 12 === 0 && load >= 0.55) this.hit("tom", 48, 50 + load * 32, 2);
      if (load >= 0.35 && this.inGroup > 0 && step % 2 === 1) this.hit("shaker", 60, 24 + (load - 0.35) * 48);
    }

    playMoroder() {
      const { load, step } = this;
      for (const half of [0, 1]) { // sixteenths
        const interval = BASSLINE[(2 * step + half) % BASSLINE.length];
        const velocity = (half ? 62 : 80) + load * 24;
        this.hit("synthbass", 36 + this.chord[0] + interval, velocity, 0.4, half / 2);
      }
      const sequence = load >= 0.5 ? BUSY_SEQUENCE : SEQUENCE;
      for (const half of [0, 1]) {
        const sixteenth = 2 * step + half;
        const index = sequence[sixteenth % sequence.length];
        const note = this.voicing[index % 4] + 12 + 12 * trunc(index / 4);
        const accent = [24, 0, 8, 0][sixteenth % 4];
        this.hit("synth", note, 48 + accent + load * 36, 0.3, half / 2);
      }
      if (step % 2 === 0) this.hit("kick", KICK, 92 + load * 20);
      else this.hit("hat", HAT, 60 + load * 30, 0.4);
      if (load >= 0.6) this.hit("hat", HAT, 34 + load * 20, 0.4, 0.5);
      if (load >= 0.3 && step % 4 === 2) this.hit("clap", CLAP, 60 + load * 30);
    }

    // For people -------------------------------------------------------------

    /** The next chords, as far as they are known in advance. */
    upcoming(count = 3) {
      const ops = [...this.control.ops];
      if (this.control.freedom !== "free") ops.push(...this.route);
      if (this.control.freedom === "strict") ops.push(...GLASS_OPS);
      let chord = this.chord;
      return ops.slice(0, count).map((op) => chordName((chord = transformTriad(chord, op))));
    }
  }

  globalThis.Glass = { PARTS, CHOICES, LEVEL_RANGE, SOURCES, Control, Composer, transformTriad, chordName };
  if (typeof module !== "undefined") module.exports = globalThis.Glass;
})();
