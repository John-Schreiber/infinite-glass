// The page: controls, keyboard, and a display of what is being heard.

"use strict";

(() => {
  const { PARTS, CHOICES, LEVEL_RANGE, Control, transformTriad, chordName } = Glass;
  const $ = (id) => document.getElementById(id);
  const clamp = (x, low, high) => Math.max(low, Math.min(high, x));

  const LABELS = {
    source: { glass: "Glass loop", ecc: "Elliptic curve", "thue-morse": "Thue–Morse", golden: "Golden ratio", lorenz: "Lorenz" },
    freedom: { strict: "Strict", varied: "Varied", free: "Free" },
    style: { glass: "Glass", additive: "Additive", adams: "Adams" },
    beat: { wood: "Woodblocks", moroder: "Moroder", none: "None" },
    lead: { piano: "Piano", pulse: "Piano pulse", organ: "Organ" },
  };
  const NOTES = {
    glass: "The original eight chords. They swell in the middle and calm down on the way home.",
    ecc: "A walk along an elliptic curve that never lands on the same point twice.",
    "thue-morse": "Sums of digits: patterns inside patterns that never settle into a loop.",
    golden: "Steps of the golden ratio: evenly spread changes that never repeat.",
    lorenz: "A simple weather model: calm stretches, then sudden swings.",
    strict: "The same eight chord moves every time, always ending on the home chord.",
    varied: "The eight moves, with detours to nearby keys and back.",
    free: "The source picks every chord, so the music can drift into any key.",
  };
  const STYLE_NOTES = {
    glass: "Broken chords in groups of three, four, five and six notes.",
    additive: "One pattern that grows or shrinks by a note each time.",
    adams: "Loops of different lengths slide past each other while a choir swells. Parts join over 25 seconds.",
  };
  const PART_NAMES = {
    arp: "Piano", bass: "Bass", pad: "Organ pad", claves: "Claves", wood: "Woodblock",
    tom: "Tom", shaker: "Shaker", organ: "Organ lead", brass: "Brass", strings: "Strings",
    choir: "Choir", synthbass: "Synth bass", kick: "Kick", hat: "Hi-hat", clap: "Clap", synth: "Arpeggio",
  };
  const BPM_RANGE = [40, 240];
  const SEED_RANGE = [0, 9999];
  const MIX_KEY = "infinite-glass-mix";

  const control = new Control();
  let seed = 0;
  readHash();
  loadMix();
  const engine = new GlassAudio.Engine(control, seed, hear);

  // What is sounding now; until then, the opening chord
  let heard = { ...engine.composer, step: -1, upcoming: engine.composer.upcoming(), events: [] };

  // Settings in the address, the mix in local storage ------------------------

  /** A whole number within a range, or null. */
  function whole(text, [low, high]) {
    return /^\d{1,4}$/.test(text ?? "") && text >= low && text <= high ? Number(text) : null;
  }

  function readHash() {
    const hash = new URLSearchParams(location.hash.slice(1));
    for (const key in CHOICES) if (CHOICES[key].includes(hash.get(key))) control[key] = hash.get(key);
    control.bpm = whole(hash.get("bpm"), BPM_RANGE);
    seed = whole(hash.get("seed"), SEED_RANGE) ?? 0;
  }

  function writeHash() {
    const hash = new URLSearchParams(Object.keys(CHOICES).map((key) => [key, control[key]]));
    if (control.bpm) hash.set("bpm", control.bpm);
    hash.set("seed", seed);
    history.replaceState(null, "", `#${hash}`);
  }

  function loadMix() {
    try {
      const { levels, muted } = JSON.parse(localStorage.getItem(MIX_KEY));
      for (const part of PARTS) {
        if (Number.isFinite(levels[part])) control.setLevel(part, levels[part]);
        if (muted.includes(part)) control.muted.add(part);
      }
    } catch {
      // Nothing saved, storage is blocked, or it isn't ours: keep the defaults
    }
  }

  function saveMix() {
    try {
      localStorage.setItem(MIX_KEY, JSON.stringify({ levels: control.levels, muted: [...control.muted] }));
    } catch {
      // Storage is blocked: the mix lasts until the page closes
    }
  }

  // Controls -----------------------------------------------------------------

  function element(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  }

  function buildChoices() {
    const groups = Object.keys(CHOICES).map((key) => {
      const options = CHOICES[key].map((value) =>
        element("label", { className: "choice" },
          element("input", { type: "radio", name: key, value, onchange: () => set({ [key]: value }) }),
          element("span", {}, LABELS[key][value])));
      const legend = element("legend", {}, key[0].toUpperCase() + key.slice(1), element("small", { id: `${key}-wait` }));
      return element("fieldset", {}, legend,
        element("div", { className: "row" }, ...options),
        element("p", { className: "note", id: `${key}-note` }));
    });
    $("settings").prepend(...groups);
  }

  function set(changes) {
    Object.assign(control, changes);
    writeHash();
    showSettings();
  }

  function showSettings() {
    for (const key in CHOICES) document.querySelector(`[name=${key}][value=${control[key]}]`).checked = true;
    $("source-note").textContent = NOTES[control.source];
    $("freedom-note").textContent = NOTES[control.freedom];
    $("style-note").textContent = STYLE_NOTES[control.style];
    $("bpm").value = control.bpm ?? "";
    $("bpm-auto").ariaPressed = String(!control.bpm);
    $("seed").value = seed;
    $("seed-note").textContent = control.source === "glass"
      ? "The Glass loop has only one piece. Other sources have ten thousand."
      : "Each number from 0 to 9999 is a different piece.";
    showHeard();
  }

  function startPiece(number) {
    seed = number;
    engine.restart(seed);
    set({});
  }

  function togglePlay() {
    try {
      if (engine.playing) engine.pause();
      else engine.play();
      engine.ctx.onstatechange = () => {
        // iPhones say this when a call or another app takes the sound away
        if (engine.playing && engine.ctx.state === "interrupted") engine.pause();
        showPlaying();
      };
    } catch (error) {
      $("status").textContent = `This browser can't play the music (${error.message}).`;
    }
    showPlaying();
  }

  function showPlaying() {
    $("play").textContent = engine.playing ? "Pause" : "Play";
    wake();
  }

  function queueMove(op) {
    control.queueOp(op);
    showHeard();
  }

  function setLoad(value) {
    if (value === null) control.release("load");
    else control.override("load", value);
    $("load-auto").ariaPressed = String(value === null);
    showHeard();
  }

  // Mixer --------------------------------------------------------------------

  let picked = PARTS[0];
  const strips = {};

  function buildMixer() {
    for (const part of PARTS) {
      const name = PART_NAMES[part];
      const [min, max] = LEVEL_RANGE;
      const strip = {
        fader: element("input", {
          type: "range", id: `level-${part}`, min, max, step: 1,
          oninput: () => setLevel(part, strip.fader.valueAsNumber),
        }),
        db: element("output"),
        mute: element("button", { type: "button", ariaLabel: `Mute ${name}`, onclick: () => toggle("muted", part) }, "M"),
        solo: element("button", { type: "button", ariaLabel: `Solo ${name}`, onclick: () => toggle("solo", part) }, "S"),
        meter: element("i"),
        shown: 0,
      };
      strip.db.htmlFor.add(strip.fader.id);
      strip.row = element("div", { className: "strip" },
        element("label", { htmlFor: strip.fader.id }, name),
        strip.fader, strip.db, strip.mute, strip.solo,
        element("div", { className: "meter" }, strip.meter));
      for (const type of ["focusin", "pointerdown"]) strip.row.addEventListener(type, () => pick(part));
      strips[part] = strip;
      $("strips").append(strip.row);
    }
  }

  function pick(part) {
    picked = part;
    for (const p of PARTS) strips[p].row.classList.toggle("picked", p === part);
  }

  function setLevel(part, db) {
    control.setLevel(part, db);
    applyMix();
  }

  /** Switch a part in or out of the "muted" or "solo" set. */
  function toggle(list, part) {
    if (!control[list].delete(part)) control[list].add(part);
    applyMix();
  }

  function resetMix() {
    control.resetLevels();
    control.muted.clear();
    control.solo.clear();
    applyMix();
  }

  function applyMix() {
    engine.rig?.mix(control);
    saveMix();
    showMix();
  }

  function showMix() {
    for (const part of PARTS) {
      const strip = strips[part];
      const db = Math.round(control.levels[part]);
      const text = `${db > 0 ? "+" : db < 0 ? "−" : ""}${Math.abs(db)} dB`;
      strip.fader.value = db;
      strip.fader.ariaValueText = text;
      strip.db.textContent = text;
      strip.mute.ariaPressed = String(control.muted.has(part));
      strip.solo.ariaPressed = String(control.solo.has(part));
      strip.row.classList.toggle("silent", control.gain(part) === 0);
    }
  }

  // Keyboard -----------------------------------------------------------------

  const KEYS = {
    " ": togglePlay,
    ArrowUp: () => setLevel(picked, control.levels[picked] + 1),
    ArrowDown: () => setLevel(picked, control.levels[picked] - 1),
    m: () => toggle("muted", picked),
    s: () => toggle("solo", picked),
    r: resetMix,
    h: () => {
      control.toggleEcc();
      set({});
    },
  };

  function onKey(event) {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const { target, key } = event;
    if (target.type === "number") return;
    // Focused controls keep the keys they already use
    if (key === " " && target.matches("button, input")) return;
    if (key.startsWith("Arrow") && target.matches("input")) return;
    if (event.repeat && !key.startsWith("Arrow")) return;
    const part = /^[1-9]$/.test(key) && PARTS[key - 1];
    const action = part ? () => pick(part) : KEYS[key] ?? KEYS[key.toLowerCase()];
    if (!action) return;
    event.preventDefault();
    action();
  }

  // Display ------------------------------------------------------------------

  const past = []; // chord names, oldest first
  const loads = [];
  // Where the chord is on the map: its root's column and row, and its kind.
  // One column is a fifth, one row a major third.
  const home = { a: 0, b: 0, major: false };
  let place = home;
  let trail = [home];
  const struck = new Map(); // pitch class: when it was last played

  /** Called with each step as it reaches the speakers. */
  function hear(step) {
    if (heard.composer && step.composer !== heard.composer) { // a new piece
      place = home;
      trail = [home];
      past.length = 0;
      heard = { chord: [0, "min"], chordStep: -99 };
    }
    if (step.chordStep !== heard.chordStep) {
      place = flip(place, step.lastOp);
      trail = [...trail.slice(-23), place];
      past.push(chordName(heard.chord));
      if (past.length > 8) past.shift();
    }
    for (const { kind, part, note } of step.events) {
      if (kind === "on" && ["arp", "organ", "strings"].includes(part)) struck.set(note % 12, performance.now());
    }
    if (step.step % 4 === 0) {
      loads.push(step.load);
      if (loads.length > 300) loads.shift();
    }
    heard = step;
  }

  const pretty = (name) => name.replace("#", "♯").replace("b", "♭");

  function setText(node, text) {
    if (node.textContent !== text) node.textContent = text;
  }

  function showList(list, names) {
    if (list.textContent !== names.join("")) list.replaceChildren(...names.map((name) => element("li", {}, name)));
  }

  /** The coming chords, with moves queued since this step was scheduled. */
  function upcoming() {
    const { composer } = engine;
    return heard.chordStep === composer.chordStep ? composer.upcoming() : heard.upcoming;
  }

  function showHeard() {
    const { chord, lengths, group, inGroup, load } = heard;
    document.documentElement.style.setProperty("--chord", `var(--${chord[1] === "maj" ? "major" : "minor"})`);
    setText($("chord"), pretty(chordName(chord)));
    showList($("past"), past.map(pretty));
    const next = upcoming().map(pretty);
    showList($("next"), next.length ? next : ["not decided yet"]);

    let from = engine.composer.chord;
    for (const op of control.ops) from = transformTriad(from, op);
    for (const button of $("moves").children) {
      const to = pretty(chordName(transformTriad(from, button.value)));
      setText(button.lastChild, to);
      button.ariaLabel = `${button.value} move, to ${to}`;
      button.disabled = control.ops.length >= 8;
    }

    const cells = $("cells");
    if (cells.dataset.lengths !== lengths.join("+")) {
      cells.dataset.lengths = lengths.join("+");
      cells.ariaLabel = `Rhythm cells: ${lengths.join(" + ")}`;
      cells.replaceChildren(...lengths.map((length) => {
        const cell = element("div", {}, ...Array.from({ length }, () => element("i")));
        cell.style.flex = length;
        return cell;
      }));
    }
    for (const old of [...cells.querySelectorAll(".now")]) old.classList.remove("now");
    cells.children[group]?.classList.add("now");
    cells.children[group]?.children[inGroup]?.classList.add("now");

    setText($("load-now"), load.toFixed(2));
    if (control.held("load") === null) $("load").value = load * 100;
    $("load-line").setAttribute("points", loads.map((y, i) => `${300 - loads.length + i},${39 - 38 * y}`).join(" "));

    $("bpm").placeholder = Math.round(heard.bpm);
    for (const key of ["source", "style", "beat", "lead"]) {
      const waiting = heard.step >= 0 && heard[key] !== control[key];
      setText($(`${key}-wait`), waiting ? (key === "source" ? "from the next chord" : "from the next cycle") : "");
    }
  }

  function showMeters() {
    let moving = false;
    for (const part of PARTS) {
      const strip = strips[part];
      const peak = engine.rig && engine.ctx.state === "running" ? engine.rig.peak(part) : 0;
      const level = clamp(1 + Math.log10(peak + 1e-9) / 2.5, 0, 1); // 50 dB
      strip.shown = Math.max(level, strip.shown - 0.03);
      strip.meter.style.transform = `scaleX(${strip.shown.toFixed(3)})`;
      moving ||= strip.shown > 0;
    }
    return moving;
  }

  // The map of notes (a tonnetz). Triangles pointing up are major chords, those
  // pointing down minor ones. P, L and R flip a triangle over one of its edges.

  const ROW = Math.sqrt(3) / 2;
  const NAMES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];

  function flip({ a, b, major }, op) {
    const [da, db] = { P: [0, 0], L: [0, major ? 1 : -1], R: major ? [-1, 1] : [1, -1] }[op];
    return { a: a + da, b: b + db, major: !major };
  }

  const point = (a, b) => ({ x: a + b / 2, y: -b * ROW });
  const corners = ({ a, b, major }) => [point(a, b), point(a + 1, b), major ? point(a, b + 1) : point(a + 1, b - 1)];

  function centre(triangle) {
    const [p, q, r] = corners(triangle);
    return { x: (p.x + q.x + r.x) / 3, y: (p.y + q.y + r.y) / 3 };
  }

  const canvas = $("tonnetz");
  const pen = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const camera = centre(home);
  let colours;

  function readColours() {
    const style = getComputedStyle(document.documentElement);
    colours = Object.fromEntries(["paper", "ink", "soft", "line", "major", "minor"].map((name) => [name, style.getPropertyValue(`--${name}`)]));
    colours.font = style.getPropertyValue("--display");
  }

  function resizeCanvas() {
    canvas.width = canvas.clientWidth * devicePixelRatio;
    canvas.height = canvas.clientHeight * devicePixelRatio;
    wake();
  }

  /** Draw the map around the current chord; true while it is still moving. */
  function drawMap() {
    const [width, height] = [canvas.clientWidth, canvas.clientHeight];
    const size = clamp(height / 2.9, 90, 150);
    const goal = centre(place);
    const ease = still.matches ? 1 : 0.09;
    camera.x += ease * (goal.x - camera.x);
    camera.y += ease * (goal.y - camera.y);
    const moving = Math.hypot(goal.x - camera.x, goal.y - camera.y) > 0.002;

    const toScreen = ({ x, y }) => [width / 2 + (x - camera.x) * size, height / 2 + (y - camera.y) * size];
    const path = (points) => {
      pen.beginPath();
      for (const p of points) pen.lineTo(...toScreen(p));
    };
    pen.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    pen.clearRect(0, 0, width, height);
    pen.lineJoin = "round";

    // Chords gone by stay as panes of glass that slowly fade
    trail.forEach((triangle, i) => {
      const age = trail.length - 1 - i;
      pen.globalAlpha = age ? 0.3 * (1 - age / 24) : 0.92;
      pen.fillStyle = triangle.major ? colours.major : colours.minor;
      path(corners(triangle));
      pen.fill();
    });

    const rows = Math.ceil(height / size / ROW / 2) + 1;
    const columns = Math.ceil(width / size / 2) + 1;
    const middle = Math.round(-camera.y / ROW);
    const nodes = [];
    for (let b = middle - rows; b <= middle + rows; b++) {
      const start = Math.round(camera.x - b / 2);
      for (let a = start - columns; a <= start + columns; a++) nodes.push([a, b]);
    }
    pen.globalAlpha = 1;
    pen.strokeStyle = colours.line;
    pen.lineWidth = 1;
    for (const [a, b] of nodes) {
      path([point(a + 1, b), point(a, b), point(a, b + 1), point(a + 1, b)]);
      pen.stroke();
    }

    // A dotted line leads through the chords to come
    const route = [place];
    let chord = heard.chord;
    for (const name of upcoming()) {
      const op = ["P", "L", "R"].find((o) => chordName(transformTriad(chord, o)) === name);
      chord = transformTriad(chord, op);
      route.push(flip(route.at(-1), op));
    }
    pen.strokeStyle = colours.ink;
    pen.lineWidth = 2;
    pen.setLineDash([2, 6]);
    path(route.map(centre));
    pen.stroke();
    pen.setLineDash([]);

    // Notes: a disc lights up when the note is played
    const inChord = new Set(corners(place).map((p) => toScreen(p).map(Math.round).join()));
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    const latest = Math.max(...struck.values());
    for (const [a, b] of nodes) {
      const pitch = (((7 * a + 4 * b) % 12) + 12) % 12;
      const [x, y] = toScreen(point(a, b));
      const near = inChord.has([x, y].map(Math.round).join());
      const since = performance.now() - (struck.get(pitch) ?? -Infinity);
      const glow = still.matches ? Number(struck.get(pitch) === latest) : Math.exp(-since / 180);
      pen.beginPath();
      pen.arc(x, y, near ? 19 + 5 * glow : 14, 0, 7);
      pen.fillStyle = colours.paper;
      pen.fill();
      if (near) {
        pen.globalAlpha = glow;
        pen.fillStyle = colours.ink;
        pen.fill();
        pen.globalAlpha = 1;
        pen.strokeStyle = colours.ink;
        pen.lineWidth = 1.5;
        pen.stroke();
      }
      pen.font = `${near ? 17 : 13}px ${colours.font}`;
      pen.fillStyle = near ? (glow > 0.5 ? colours.paper : colours.ink) : colours.soft;
      pen.fillText(NAMES[pitch], x, y + 1);
    }
    return moving;
  }

  let frame = 0;
  let drawn = null;

  function draw() {
    frame = 0;
    engine.report();
    if (heard !== drawn) showHeard();
    drawn = heard;
    const moving = [showMeters(), drawMap()].some(Boolean);
    if (engine.playing || moving) wake();
  }

  /** Keep drawing until the music has stopped and everything is at rest. */
  function wake() {
    frame ||= requestAnimationFrame(draw);
  }

  // Start --------------------------------------------------------------------

  buildChoices();
  buildMixer();
  for (const op of ["P", "L", "R"]) {
    $("moves").append(element("button", { type: "button", value: op, onclick: () => queueMove(op) }, element("b", {}, op), element("span")));
  }
  pick(picked);
  showSettings();
  showMix();
  readColours();
  new ResizeObserver(resizeCanvas).observe(canvas);

  $("play").onclick = togglePlay;
  $("load").oninput = () => setLoad($("load").valueAsNumber / 100);
  $("load-auto").onclick = () => setLoad(null);
  $("bpm").onchange = () => {
    const bpm = $("bpm").valueAsNumber;
    set({ bpm: bpm ? Math.round(clamp(bpm, ...BPM_RANGE)) : null });
  };
  $("bpm-auto").onclick = () => set({ bpm: null });
  $("seed").onchange = () => startPiece(Math.round(clamp($("seed").valueAsNumber || 0, ...SEED_RANGE)));
  $("new").onclick = () => startPiece(Math.floor(Math.random() * (SEED_RANGE[1] + 1)));
  $("reset").onclick = resetMix;
  document.addEventListener("keydown", onKey);
  // After a click, give the keys back to the shortcuts. Keyboard users keep focus.
  document.addEventListener("click", ({ detail, target }) => {
    if (detail && target.type !== "number") document.activeElement.blur();
  });
  dark.addEventListener("change", () => {
    readColours();
    wake();
  });
  window.addEventListener("hashchange", () => {
    const old = seed;
    readHash();
    if (seed !== old) engine.restart(seed);
    set({});
  });
})();
