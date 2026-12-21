# Infinite Glass

Generative minimalist music in the style of Philip Glass and John Adams. Runs in
the browser with no installs and no Python needed.

It started while reading about Philip Glass and noticing two unrelated Riemanns
show up in the same week: *neo-Riemannian* chord moves (Hugo Riemann) and the
*Generalized Riemann Hypothesis* / zeta zeros (Bernhard Riemann). So now zeta
zeros, elliptic curves, and a few other sequences drive the chords.

**[Open in your browser →](https://john-schreiber.github.io/infinite-glass/)**

It also installs as an offline **PWA**:
- **iOS Safari:** Share → Add to Home Screen
- **Chrome / Edge:** Install button in the address bar
- **Firefox:** works offline in a regular tab

## Controls

- **Style:** `glass` (broken chords in cells of 3–6), `additive` (growing and
  shrinking figure over 11-step bass and 7-step woodblock loops), or `adams`
  (sliding loops of 7, 8, 11, and 12 steps with a blooming choir).
- **Beat:** `wood` (claves, woodblocks, tom, shaker), `moroder` (kick, hat,
  clap, synth bass, arpeggio), or `none`.
- **Lead:** `piano`, `pulse` (repeated eighth-note chord), or `organ` (adds
  strings, low brass, and choir as intensity rises).
- **Source:** `glass` (the original 8-chord loop), `ecc` (elliptic curve walk),
  `zeta` (Riemann zeta zeros), `thue-morse` (self-similar digit sums), `golden`
  (golden ratio steps), or `lorenz` (Lorenz attractor).
- **Freedom:** `strict` (fixed 8-chord loop), `varied` (variable chord lengths
  and nearby-key detours), or `free` (source picks every chord move).
- **Intensity:** rhythm density, extra chord notes, dynamics, and which backing
  parts play. **Auto** follows the source.
- **Tension:** sweeps from **Ambient / Spa** (`0`) through **Even** (`0.5`) to
  **Koyaanisqatsi** (`1`), adjusting reverb, low-pass cutoff, saturation, slight
  detune drift, and chord detours. **Auto** follows the piece.
- **`J` in the mixer:** toggles just-intonation tuning per instrument relative
  to the current chord root (`pad`, `brass`, and `choir` glide smoothly across
  chord changes).
- **Output:** defaults to the subsetted **Surge XT SF2** SoundFont (~2.4 MB,
  all 16 parts rendered from Surge XT with seamless loops, stereo chorus, and
  hall reverb). Switch to the procedural **Tone.js synth** or any **Web MIDI**
  device in the **Output** dropdown.
- **Guide:** opens `docs/music-theory.md` and this README inside the player
  without stopping the music.
- **URL hash:** holds your settings and piece seed, so copying the address
  shares the exact piece.

Keyboard shortcuts: `Space` play/pause, `1`–`9` pick a part, `↑`/`↓` volume,
`M` mute, `S` solo, `R` reset mix, `H` toggle Glass loop vs. free elliptic curve.

On iOS, playback sets `navigator.audioSession.type = "playback"` (with a tiny
silent-audio fallback on older iOS) so audio still plays when the Silent switch
is on.

## Local web dev

Only Node.js is needed for the browser version:

```powershell
cd web
npm install
npm run dev     # local dev server
npm test        # node --test suite
npm run build   # production build + PWA service worker in web/dist
```

## Optional: play Surge XT over Web MIDI

You can drive Surge XT on desktop directly from the browser (no DAW needed).
The music logic stays in JS; Python is only an optional host for Surge patches.

1. Start a virtual MIDI port (**loopMIDI** on Windows or **IAC Driver** on macOS).
2. Run:
   ```powershell
   uv run surge_midi_bridge.py
   ```
3. In the browser app, pick that port under **Output** and press **Play**.

Keys in the bridge TUI: `p` swap Surge patch (`PatchPicker`), `j`/`k` select
part, `↑`/`↓` level, `m` mute, `s` solo, `r` reset, `q` quit. Pass `--plain`
for headless mode.

MIDI mapping used by both the browser and `surge_midi_bridge.py`:

| Channel | Part | Channel | Part |
|---|---|---|---|
| 1 | arp | 6 | strings |
| 2 | bass | 7 | choir |
| 3 | pad | 8 | synthbass |
| 4 | organ | 9 | synth |
| 5 | brass | 10 | drums (GM notes) |

CCs sent: **CC 1** (Mod Wheel, follows Tension), **CC 7** (Volume), **CC 11**
(Expression), **CC 74** (Brightness / Filter Cutoff, follows Tension), and
**CC 123** (All Notes Off). Optional choir tuning spreads held choir notes
across channels 11–16 (2-semitone pitch bend range).

## Legacy Python version

The older standalone Python app (`uv run infinite_glass.py`) and children's
synth (`uv run synth.py`) are still in the repo, though new music-generation
work happens in `web/` so the algorithms only live in one place.

If you do run `infinite_glass.py`, it also accepts `--midi`, `--save-midi`,
`--preset`, `--list-presets`, `--patch`, `--source computer`, and `--udp`
(schema in [glass/control.schema.json](glass/control.schema.json)):

| Metric | Message |
|---|---|
| CPU use | `{"load": 0.63}` |
| 95th percentile latency, in seconds | `{"load": {"value": 0.42, "min": 0.05, "max": 2.0, "scale": "log"}}` |
| Active requests | `{"load": {"value": 37, "min": 0, "max": 200}}` |
| A server error | `{"hit": {"part": "tom", "strength": 1.0}}` |
| A deployment | `{"op": "R", "from": "deploys"}` |
| An alert starts | `{"set": {"freedom": "free", "beat": "moroder"}}` |

```powershell
uv run --no-project pytest
```

## Files

- `web/` — browser app, Surge XT SF2 player (default), Tone.js synth option, Vite + PWA build, `test.mjs`
- `scripts/build_sf2.py` — renders the 16 Surge XT patches into `web/public/soundfonts/infinite-glass-surge.sf2`
- `docs/music-theory.md` — harmony, rhythm, and number-theory notes
- `surge_midi_bridge.py` — optional Web MIDI → Surge XT bridge with patch picker
- `settings.json` / `web/presets.js` — shared presets
- `glass/`, `infinite_glass.py` — legacy desktop host, patch loader, and TUI
- `synth.py` — separate touch/mouse/keyboard instrument for small kids

## Licence

MIT
