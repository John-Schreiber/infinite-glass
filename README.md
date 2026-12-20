# Infinite Glass

Endless music in the style of Philip Glass and John Adams. Nothing is recorded:
a small set of rules writes every note as it plays.

| Run | What it is |
|---|---|
| `uv run infinite_glass.py` | Desktop version, played by Surge XT, with a GUI in the terminal |
| [Play it in your browser](https://john-schreiber.github.io/infinite-glass/) | Browser version, with its own simpler sounds. Nothing to install |
| `uv run synth.py` | A separate touch, mouse and keyboard instrument for small children |

## Browser version

It is [online](https://john-schreiber.github.io/infinite-glass/) and works as an
installable offline **PWA** (iOS Safari **Share → Add to Home Screen**, Chrome/Edge
**Install**, or offline in a Firefox tab). Audio uses **Tone.js** and builds with
**Vite**:

```powershell
cd web
npm install
npm run dev     # local dev server
npm run build   # production bundle + service worker in web/dist
```

It writes the same notes as the desktop version, with built-in Tone.js synths
instead of Surge patches. It has no `computer` source and no UDP, because a web
page can't use either. The address holds the settings and the piece number, so a
link shares a piece.

- **Intensity** controls rhythm complexity, voicing density, and arrangement.
- **Tension** sweeps from **Ambient / Spa** (`0`) through **Even** (`0.5`, original
  sound) to **Koyaanisqatsi** (`1`), shaping reverb, tone, grit, detune drift,
  and harmonic detours — and sending **CC 1** (Mod Wheel) and **CC 74**
  (Brightness / Filter Cutoff) over Web MIDI.
- **`J` in the mixer** toggles per-instrument just-intonation glide relative to
  the current chord root (on held `pad`, `brass`, and `choir`, and per-note on
  the other melodic parts).
- On **iOS**, playback sets `navigator.audioSession.type = "playback"` (with a
  silent-audio fallback on older iOS) so sound plays even with the Silent switch on.

### Play Surge XT from the browser (Web MIDI bridge)

To keep all music generation in the browser while playing full Surge XT patches
on desktop (no DAW required), start a virtual MIDI port (**loopMIDI** on Windows
or **IAC Driver** on macOS) and run:

```powershell
uv run surge_midi_bridge.py
```

Then pick that same MIDI port under **Output** in the web app and press **Play**.
The bridge reuses `glass.patches` and the terminal `PatchPicker` (`p` to swap
patches, `j`/`k` to pick a part, `↑`/`↓` level, `m`/`s` mute/solo, `r` reset,
`--plain` for headless mode).

## Desktop version

The first run downloads the Python packages. Each start loads 16 Surge
instruments, which takes about two seconds. Surge runs inside the program, so you
don't need to open it, set up MIDI or use a DAW.

### Choices

You can change all of these while it plays.

| Option | Value | What you get |
|---|---|---|
| `--style` | `glass` (default) | Broken chords in cells of 3 to 6 notes |
| | `additive` | One short figure that gains or loses a note each time, over a bass loop of 11 steps and a woodblock loop of 7 |
| | `adams` | Loops of 7, 8, 11 and 12 steps that drift apart. Strings start, then piano, bass and a choir that swells from one note to a wide chord |
| `--beat` | `wood` (default) | Claves, woodblocks, tom and shaker |
| | `moroder` | Disco kick, hat and clap, a sixteenth-note synth bass, and a synth arpeggio on top |
| | `none` | No percussion |
| `--lead` | `piano` (default) | Piano for the fast notes |
| | `pulse` | Piano repeating the chord on every eighth. In `adams` it starts as one note and opens out with the choir |
| | `organ` | A dark, churning organ. Strings, low brass and then choir gather behind it as it gets intense; with `moroder`, only brass |
| `--source` | see below | Where the numbers come from |
| `--freedom` | `strict` (default) | The source sets intensity and arpeggio shape; chords follow the original progression |
| | `varied` | It also sets how long chords last, and visits G minor or F minor now and then |
| | `free` | It chooses every chord |

| Source | Repeats? | Character |
|---|---|---|
| `glass` (default) | Yes | The original slow swell |
| `ecc` | Never | A walk on an elliptic curve; restless |
| `zeta` | Never | The zeros of the Riemann zeta function; one chord each, uneven but never crowded |
| `thue-morse` | Never | Patterns inside patterns; ordered |
| `golden` | Never | Steps of the golden ratio; even, gentle drift |
| `lorenz` | Not in practice | Calm stretches, sudden swings |
| `computer` | Live | Follows your CPU use |

### Presets

`uv run infinite_glass.py --list-presets` shows the ready-made combinations:

```powershell
uv run infinite_glass.py --preset "Pruit Igoe"
uv run infinite_glass.py --preset Harmonium
uv run infinite_glass.py --preset "Glass meets Moroder"
```

In the GUI, press E to switch between them or to save what you hear as a new one.

Presets live in `settings.json`, next to `defaults`, which is how the program
starts:

```json
{
  "defaults": {"style": "glass", "patches": {"bass": "Waveshaper Bass"}},
  "presets": {
    "My disco": {"beat": "moroder", "bpm": 126, "levels": {"hat": -3}}
  }
}
```

Both can hold `source`, `freedom`, `style`, `beat`, `lead`, `bpm`, `patches` and
`levels`. A preset takes whatever it leaves out from `defaults`, except volumes,
which stay as you set them. Options on the command line override both.

### Other options

| Option | Effect |
|---|---|
| `--preset NAME`, `--list-presets` | Start with a [preset](#presets), or list them |
| `--harmony glass`, `--harmony ecc` | Shortcuts for `glass` with `strict`, and `ecc` with `free` |
| `--bpm 122` | Tempo. Without it, 152 for `adams` and 122 for the others |
| `--seed 7` | Start the source elsewhere, for a different piece |
| `--udp [HOST:PORT]` | Accept [control messages](#control-it-from-another-program) |
| `--midi [NAME]` | Play on [your own synth](#play-your-own-synth) instead of Surge XT |
| `--save-midi FILE` | Write a `.mid` file instead of playing: three minutes, or `--seconds` |
| `--plain` | Text instead of the GUI |
| `--seconds 60` | Play as text and stop after this long |
| `--dry-run` | Print the chords without sound or Surge |
| `--patch PART=PATCH` | Play a part with [another sound](#change-the-sounds), this time only |
| `--list-patches [WORD]` | List Surge's patches, or those containing a word |
| `--surge PATH` | Use a particular `Surge XT.vst3` |

### Keys

| Key | Does |
|---|---|
| 1 to 9, 0 | Pick a part; 0 is the tenth |
| `[` and `]` | Previous or next part |
| Up or +, Down or - | Change its volume by 1 dB |
| M, S | Mute or solo it |
| R | Reset every volume |
| H | Switch between `glass` with `strict` and `ecc` with `free` |
| Space | Pause |
| O, F, Y, B, L | Choose source, freedom, style, beat or lead |
| E | Presets: use one, or save the present sound |
| P | Change the sound of the picked part |
| `,` and `.`, A | Tempo down or up by 2; automatic tempo |
| ? | Help: every key, and what the terms mean |
| Q or Ctrl+C | Quit |

Volumes are saved in `mix.json`. Everything also works with the mouse. The text
version has the keys for parts, volume, H and Space, and stops with Ctrl+C.

### Change the sounds

Any part can use any of Surge's 3,000 patches. In the GUI, pick a part and press P.
The new sound starts with the next rhythmic cycle and is saved as that part's
default in `settings.json`. Parts that aren't listed there keep their built-in
sound.

The end of a name is enough if only one patch matches. Patches you save in Surge
work too, if they are in `Documents/Surge XT/Patches`. The program matches each
patch's volume to the part, but not every patch suits every part: slow pads can't
keep up with fast notes, and some patches play one note at a time or run a rhythm
of their own.

### Play your own synth

`--midi` sends the music to a MIDI output. Surge XT isn't needed. Give part of the
output's name if there are several; a wrong name lists them all.

```powershell
uv run infinite_glass.py --midi "GS Wavetable"
uv run infinite_glass.py --preset Harmonium --save-midi harmonium.mid --seconds 300
```

The browser version does the same: choose "MIDI device…" under Output. That needs
Chrome, Edge or Firefox.

To play synth software on the same Windows PC, you need a virtual MIDI cable such
as loopMIDI between the two.

| Channel | Part | Channel | Part |
|---|---|---|---|
| 1 | arp | 6 | strings |
| 2 | bass | 7 | choir |
| 3 | pad | 8 | synthbass |
| 4 | organ | 9 | synth |
| 5 | brass | 10 | all percussion, as General MIDI drum notes |

It chooses General MIDI sounds at the start. Faders are sent as channel volume
(CC 7) and slow swells as expression (CC 11). With `--midi-tuning`, held choir
notes use channels 11 to 16, one each, and bend to pure intervals. Your synth has
to play those channels with a bend range of 2 semitones. Patches don't apply.

## Control it from another program

`--udp` listens on `127.0.0.1:9123`, so only this computer can reach it. `--udp
0.0.0.0:9123` opens it to your network. There is no password, so do that only
on a network you trust.

Send one JSON object per packet, up to 1,400 bytes.
[glass/control.schema.json](glass/control.schema.json) is the formal definition. You can also
pipe the same messages in, one per line; that uses the text version.

| Field | Value | Takes effect |
|---|---|---|
| `load` | Intensity from 0 to 1, or a raw value with its range | At once, gliding over a few beats |
| `op` | `"P"`, `"L"` or `"R"`, a chord move; up to 8 wait in line | Next rhythmic cycle |
| `contour` | 0 to 3, the arpeggio shape | Next rhythmic cycle |
| `hold` | 1 to 8 rhythmic cycles per chord | Next chord |
| `hit` | `{"part": "tom", "strength": 0.8}`; also `claves`, `wood`, `shaker` | Next eighth note |
| `set` | Any of `source`, `freedom`, `style`, `beat`, `lead`, `bpm`, `playing`, `levels`, `muted` | `playing`, `levels` and `muted` at once, the rest within a chord |
| `get` | `"state"` sends back one reply | At once |
| `ttl` | Seconds that `load`, `contour` and `hold` last; default 30 | |
| `from`, `seq` | Your program's name and a rising number; late packets are dropped | |

- A message beats the source until its `ttl` runs out. Then the source takes over,
  so the music carries on if your program stops.
- UDP can lose packets. Send the current value every 5 to 10 seconds.
- If several programs send the same field, the newest wins.
- A message with any mistake is dropped whole. The GUI shows how many and why.

### Example: following a server

| Metric | Message |
|---|---|
| CPU use | `{"load": 0.63}` |
| 95th percentile latency, in seconds | `{"load": {"value": 0.42, "min": 0.05, "max": 2.0, "scale": "log"}}` |
| Active requests | `{"load": {"value": 37, "min": 0, "max": 200}}` |
| A server error | `{"hit": {"part": "tom", "strength": 1.0}}` |
| A deployment | `{"op": "R", "from": "deploys"}` |
| An alert starts | `{"set": {"freedom": "free", "beat": "moroder"}}` |

With a range, `min` becomes 0 and `max` becomes 1. Put the larger number in `min`
to invert it. `log` suits latency and traffic.

```python
import json, socket, time

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
while True:
    load = {"value": read_p95(), "min": 0.05, "max": 2.0, "scale": "log"}
    message = {"from": "otel", "seq": time.time_ns(), "load": load}
    sock.sendto(json.dumps(message).encode(), ("127.0.0.1", 9123))
    time.sleep(5)
```

## synth.py: an instrument for small children

A full-screen instrument with its own small synth. Whatever is pressed, only
notes that fit together sound at the same time. A soft bass and beat join in on
the first touch and fade about 8 seconds after the last.

```powershell
uv run synth.py
```

On Debian it needs two packages and no `uv`:

```sh
sudo apt install python3-numpy python3-pygame
python3 synth.py
```

- **Play** with fingers, the mouse, or the letter, number and space keys. Left to
  right is low to high; higher up is louder and brighter.
- **Quit** by holding Esc, or the faint cross in the top right corner, for two
  seconds.
- `--window` opens a normal window that closes with its X. `--no-backing` leaves
  out the bass and beat. If the sound crackles, raise `--latency` (in ms).

## Install Surge XT

The desktop version looks for `Surge XT.vst3` in
`surge/xt/Surge Synth Team/`, then in `C:\Program Files\Common Files\VST3\`. To
set it up again, unzip `surge-xt-win64-1.3.4-portable-install.zip` from the
[Surge XT releases](https://github.com/surge-synthesizer/releases-xt/releases)
into `surge/xt`.

The built-in sounds, levels and pan positions are in `VOICES` in
[glass/surge_host.py](glass/surge_host.py).

## How it works

[The music theory](docs/music-theory.md) explains every musical choice, from the
chord moves to the tuning, with links to hear each one. In short:

Every chord change is one of three moves. Each keeps two notes and moves the
third by a step, and each undoes itself:

| Move | From major | From minor |
|---|---|---|
| P (parallel) | C to Cm | Cm to C |
| L (leading tone) | C to Em | Cm to Ab |
| R (relative) | C to Am | Cm to Eb |

The original progression is L R P L L P R L, from Cm back to Cm. Intensity, or
*load*, sets loudness, register, cell length and how much percussion plays.

`ecc` walks on y² + y = x³ − 7x + 6, a curve of rank 3, by adding one of three
independent points every 3, 4 and 5 beats. It can never return to a point it has
visited. Points are stored as angles (elliptic logarithms), because exact
fractions would grow without limit.

In `adams`, held choir notes start in normal piano tuning and glide to pure
intervals within about a second, while the strings and piano stay put.

| File | Contents |
|---|---|
| [glass/sources.py](glass/sources.py) | The seven sources |
| [glass/composer.py](glass/composer.py) | Chords, rhythm, styles and beats; notes out, no sound |
| [glass/control.py](glass/control.py) | Settings, volumes, stdin and UDP |
| [glass/surge_host.py](glass/surge_host.py) | Runs Surge XT; patches and levels |
| [glass/settings.py](glass/settings.py) | Defaults and presets |
| [glass/patches.py](glass/patches.py) | Which patch plays each part |
| [glass/engine.py](glass/engine.py) | Timing, mixing and audio output |
| [glass/midi.py](glass/midi.py) | MIDI output |
| [glass/gui.py](glass/gui.py) | The GUI |
| [docs/music-theory.md](docs/music-theory.md) | The music theory behind it |
| [web/](web/) | Browser version; `composer.js` is a port of the first two |

Run the tests with:

```powershell
uv run --no-project --with pytest --with pytest-xdist --with jsonschema --with psutil --with textual --with mido --with numpy --with pedalboard pytest -q -n 6
```

## Troubleshooting

- **`Surge XT.vst3 not found`**: see Install Surge XT, or pass `--surge`.
- **`Surge did not load ...` or `... is silent`**: that patch doesn't work.
  Choose another.
- **Crackling**: raise `latency=0.4` in `glass/engine.py`.
- **Wrong speakers**: the program uses the Windows default output device.

## Licence

[MIT](LICENSE). Surge XT is a separate program with its own licence (GPL-3.0), and
is not included here.
