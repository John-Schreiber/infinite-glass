import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
await import("./composer.js");
await import("./midi.js");
const { PARTS, CHOICES, Control, Composer } = globalThis.Glass;
const { Translator } = globalThis.GlassMidi;

test("composer runs cleanly across all sources, freedoms, styles, beats, and leads", () => {
  for (const source of CHOICES.source) {
    for (const freedom of CHOICES.freedom) {
      const control = new Control({ source, freedom });
      const composer = new Composer(control, 42);
      for (let i = 0; i < 64; i++) {
        const events = composer.nextStep();
        assert.ok(Array.isArray(events));
      }
    }
  }
  for (const style of CHOICES.style) {
    for (const beat of CHOICES.beat) {
      for (const lead of CHOICES.lead) {
        const control = new Control({ style, beat, lead });
        const composer = new Composer(control, 7);
        for (let i = 0; i < 32; i++) composer.nextStep();
      }
    }
  }
});

test("composer applies per-instrument just-tuning glide offsets only when enabled", () => {
  const controlOff = new Control({ style: "glass", lead: "organ" });
  const offComposer = new Composer(controlOff, 0);
  const offEvents = [];
  for (let i = 0; i < 32; i++) offEvents.push(...offComposer.nextStep());
  const padOff = offEvents.filter((e) => e.part === "pad" && e.kind === "on");
  assert.ok(padOff.length > 0);
  assert.ok(padOff.every((e) => e.cents === null));

  const controlOn = new Control({ style: "glass", lead: "organ" });
  controlOn.tuned.add("pad");
  controlOn.tuned.add("organ");
  const onComposer = new Composer(controlOn, 0);
  const onEvents = [];
  for (let i = 0; i < 32; i++) onEvents.push(...onComposer.nextStep());
  const padOn = onEvents.filter((e) => e.part === "pad" && e.kind === "on");
  const organOn = onEvents.filter((e) => e.part === "organ" && e.kind === "on");
  assert.ok(padOn.length > 0);
  assert.ok(padOn.every((e) => typeof e.cents === "number"));
  assert.ok(organOn.length > 0);
  assert.ok(organOn.every((e) => typeof e.cents === "number"));
});

test("composer respects Tension neutral default and extremes", () => {
  const neutral = new Control();
  assert.equal(neutral.tension, 0.5);

  const spa = new Control({ source: "ecc", freedom: "varied", tension: 0 });
  const spaComposer = new Composer(spa, 1);
  for (let i = 0; i < 200; i++) spaComposer.nextStep();
  assert.equal(spaComposer.visiting, false);

  const maxTension = new Control({ source: "ecc", freedom: "free", tension: 1 });
  const maxComposer = new Composer(maxTension, 1);
  for (let i = 0; i < 64; i++) maxComposer.nextStep();
  assert.ok(Number.isFinite(maxComposer.load));
});

test("midi Translator emits deduplicated CC 1 and CC 74 tied to Tension", () => {
  const control = new Control({ tension: 0 });
  const tr = new Translator(control, false);
  const setup = tr.setup();
  assert.ok(setup.length > 0);
  for (const msg of setup) {
    assert.ok(msg.every((b) => b >= 0 && b <= 255));
  }

  const spaVol = tr.volumes({});
  const cc1Spa = spaVol.find(([, cc]) => cc === 1);
  const cc74Spa = spaVol.find(([, cc]) => cc === 74);
  assert.equal(cc1Spa[2], 0);
  assert.equal(cc74Spa[2], 127);

  // Repeating with no changes must emit zero redundant CC messages.
  assert.equal(tr.volumes({}).length, 0);

  control.tension = 1;
  const maxVol = tr.volumes({});
  const cc1Max = maxVol.find(([, cc]) => cc === 1);
  const cc74Max = maxVol.find(([, cc]) => cc === 74);
  assert.equal(cc1Max[2], 127);
  assert.equal(cc74Max[2], 32);

  // All 16 parts are valid in Control.
  assert.equal(PARTS.length, 16);
});

test("audio.js guards against Tone.js regressions and keeps iOS playback session", () => {
  const src = fs.readFileSync(path.join(__dirname, "audio.js"), "utf8");
  assert.match(src, /import \* as Tone from "tone"/);
  assert.doesNotMatch(src, /globalThis\.Tone/);
  assert.doesNotMatch(src, /Q:\s*-\d/);
  assert.match(src, /navigator\.audioSession\.type\s*=\s*active \? "playback" : "auto"/);
  assert.ok(
    src.indexOf("Tone.start()") < src.indexOf("this.tick()"),
    "Tone.start() must be called before this.tick() in Engine.play()",
  );
});

test("app.js initializes GLIDE_PARTS before calling loadMix()", () => {
  const src = fs.readFileSync(path.join(__dirname, "app.js"), "utf8");
  const decl = src.indexOf("const GLIDE_PARTS =");
  const call = src.indexOf("loadMix();");
  assert.ok(decl > -1 && call > -1);
  assert.ok(decl < call, "GLIDE_PARTS must be declared before loadMix() runs");
});

test("subsetted Surge XT SF2 parses cleanly with all 16 parts under 3 MB", async () => {
  const { parseSF2 } = await import("./sf2-parser.js");
  const sf2Path = path.join(__dirname, "public", "soundfonts", "infinite-glass-surge.sf2");
  const buf = fs.readFileSync(sf2Path);
  assert.ok(buf.byteLength > 500_000 && buf.byteLength < 3 * 1024 * 1024, `unexpected SF2 size: ${buf.byteLength}`);
  const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  const parsed = parseSF2(ab);
  assert.equal(parsed.info.version, "2.1");
  assert.equal(Object.keys(parsed.presets).length, 16);
  for (const part of PARTS) {
    assert.ok(parsed.presets[part], `missing SF2 preset for ${part}`);
    assert.ok(parsed.presets[part].zones.length > 0, `no zones for ${part}`);
  }
});

test("dist/ contains valid built PWA artifacts with no file:// links", () => {
  const dist = path.join(__dirname, "dist");
  if (!fs.existsSync(dist)) return; // skipped if run before build
  const html = fs.readFileSync(path.join(dist, "index.html"), "utf8");
  assert.doesNotMatch(html, /file:\/\//i);
  assert.ok(fs.existsSync(path.join(dist, "sw.js")));
  assert.ok(fs.existsSync(path.join(dist, "soundfonts", "infinite-glass-surge.sf2")));
  const manifest = JSON.parse(fs.readFileSync(path.join(dist, "manifest.webmanifest"), "utf8"));
  assert.equal(manifest.name, "Infinite Glass");
  for (const icon of ["icon-180.png", "icon-192.png", "icon-512.png", "icon-512-maskable.png"]) {
    assert.ok(fs.existsSync(path.join(dist, "icons", icon)), `missing ${icon}`);
  }
});
