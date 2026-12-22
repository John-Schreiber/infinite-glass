# The music theory of Infinite Glass

How Infinite Glass chooses chords, spreads notes across registers, places
accents, and runs indefinitely without sounding random.

It started while reading about Philip Glass and noticing two unrelated Riemanns
in the same week: *neo-Riemannian* chord moves (Hugo Riemann) and the
*Generalized Riemann Hypothesis* / zeta zeros (Bernhard Riemann).

If you know the difference between a major and a minor chord, you have enough
background for the rest of this page. There's a [glossary](#glossary) at the
end. Any ▶ link loads those settings directly into the player.

1. [The idea in one page](#1-the-idea-in-one-page)
2. [Harmony: three moves](#2-harmony-three-moves)
3. [The original progression](#3-the-original-progression)
4. [Freedom: how far from home](#4-freedom-how-far-from-home)
5. [Voicing: how chords are spread out](#5-voicing-how-chords-are-spread-out)
6. [Load: one number for intensity](#6-load-one-number-for-intensity)
7. [Rhythm in the glass style](#7-rhythm-in-the-glass-style)
8. [Rhythm in the additive style](#8-rhythm-in-the-additive-style)
9. [The adams style](#9-the-adams-style)
10. [Beats](#10-beats)
11. [Leads and the ensemble](#11-leads-and-the-ensemble)
12. [Tuning](#12-tuning)
13. [Sources: where the numbers come from](#13-sources-where-the-numbers-come-from)
14. [The presets explained](#14-the-presets-explained)
15. [synth.py: music that can't go wrong](#15-synthpy-music-that-cant-go-wrong)
16. [Where the ideas come from](#16-where-the-ideas-come-from)

## 1. The idea in one page

Minimalist music holds almost everything steady so your ear leans in and notices
the one thing that moves. Infinite Glass works the same way, splitting the music
into three layers that run side by side:

| Layer | What stays steady | What moves |
|---|---|---|
| Harmony | Two of the chord's three notes | The remaining third note, shifting every 5 to 25 seconds |
| Rhythm | An unbroken stream of eighth notes | Where the accents land |
| Intensity | The same core instruments and figures | Loudness, register, and ensemble density |

Steering all three layers is a *source* — a mathematical sequence (like steps of
the golden ratio, or zeros of the zeta function) that answers a handful of
simple questions whenever a chord finishes: how intense should things get next,
which chord neighbor should we step to, which arpeggio contour should we trace,
and how long should we linger?

Crucially, the source never picks raw notes out of a hat. It only chooses among
musical moves that already belong together — which is why even a chaotic weather
equation turns into smooth, coherent music.

## 2. Harmony: three moves

Every chord in the engine is a simple major or minor triad, and every chord
change is one of just three moves. Each move keeps two notes right where they
are and nudges the single remaining note by a step. Music theorists call this
world [neo-Riemannian theory](https://en.wikipedia.org/wiki/Neo-Riemannian_theory):

| Move | From C major | From C minor | How far the single note moves |
|---|---|---|---|
| **P**, parallel | C → Cm (E → E♭) | Cm → C (E♭ → E) | A semitone |
| **L**, leading-tone exchange | C → Em (C → B) | Cm → A♭ (G → A♭) | A semitone |
| **R**, relative | C → Am (G → A) | Cm → E♭ (C → B♭) | A whole tone |

Listen to them one by one and you can feel each move's distinct personality:

- **P** holds the root and fifth fast and flips the third between major and
  minor. You haven't left the room — someone just dimmed or brightened the
  light.
- **L** slides one note by a half step and unexpectedly lands you on a brand-new
  root. It has a weightless, floating quality.
- **R** steps between relative major and minor — the two chords that share a
  classical key signature. It feels warm, familiar, and unhurried.

Two neat symmetries shape everything built on top of these moves:

- **Every move flips the mode.** Major always steps to minor, and minor always
  steps to major, so brightness and shadow trade places with every chord.
- **Every move is its own undo button.** Do **P** twice, **L** twice, or **R**
  twice, and you're right back where you started.

Notice what is missing: there are no dominant seventh chords and no V–I
cadences. Classical harmony builds up gravitational tension that demands to
resolve home. Here, every chord is simply next-door neighbors with the last one
— the music never *has* to conclude, so it can wander happily as long as you let
it play.

### The map

If you lay out fifths horizontally and stack major and minor thirds along the
diagonals, every little triangle on the grid forms a triad — and each P, L, or R
move simply flips a triangle across one of its three edges. Theorists call this
lattice the *Tonnetz* ("tone-network"), and the browser version draws it live as
the music plays:

```text
     A ─────── E ─────── B
    ╱ ╲  Am   ╱ ╲  Em   ╱ ╲
   ╱   ╲     ╱   ╲     ╱   ╲
  ╱  F  ╲   ╱  C  ╲   ╱  G  ╲
 ╱       ╲ ╱       ╲ ╱       ╲
F ─────── C ─────── G ─────── D
 ╲       ╱ ╲       ╱ ╲       ╱
  ╲  Fm ╱   ╲  Cm ╱   ╲  Gm ╱
   ╲   ╱     ╲   ╱     ╲   ╱
    ╲ ╱  A♭   ╲ ╱  E♭   ╲ ╱
     A♭ ────── E♭ ────── B♭
```

Triangles pointing up are major; triangles pointing down are minor. Starting
from C major in the middle, **P** flips across the horizontal C–G edge down into
Cm, **L** flips across E–G into Em, and **R** flips across C–E into Am.

In equal temperament, twelve fifths bring you full circle back to your starting
pitch, so this flat sheet really wraps around like a donut (a torus) containing
exactly 24 triangles — one for every major and minor triad.

### Cycles

Alternating a pair or trio of moves walks cleanly around a closed ring on the
map:

| Moves | Chords before repeating | Path starting from C |
|---|---|---|
| P L P L … | 6 | C Cm A♭ A♭m E Em |
| P R P R … | 8 | C Cm E♭ E♭m F♯ F♯m A Am |
| L R L R … | all 24 | C Em G Bm D F♯m A C♯m E … |
| P L R P L R | 6, all sharing one common note | C Cm A♭ Fm F Am |

Look closely at that bottom row: those six triangles form a neat hexagon wrapped
around the single central vertex **C**. That little hexagon is the secret behind
Infinite Glass's home progression.

(In the UI, chords print with simple ASCII accidentals — `C#` for D♭, `Ab` for
G♯, and so on. On an equal-tempered Tonnetz, enharmonic twins share the exact
same triangle.)

▶ [Try the moves yourself](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=none&lead=piano):
clicking the **P**, **L**, and **R** buttons queues up whichever flip you'd like
at the next rhythmic cycle, and the progression smoothly picks up from wherever
you steer it.

## 3. The original progression

Whenever you choose the `glass` source — or set freedom to `strict` with any
source — the harmony traces this eight-chord arch:

```text
Cm ─L→ Ab ─R→ Fm ─P→ F ─L→ Am ─L→ F ─P→ Fm ─R→ Ab ─L→ Cm
 home                     turning point                home
```

Read the letters across: **L R P L L P R L**. It's a palindrome! Because each
individual move undoes itself, the second half simply walks backward along its
own footprints, guaranteeing a gentle return to C minor.

Better still, **every single chord in the loop contains the note C.** C is the
root of Cm, the major third of A♭, the fifth of both Fm and F, and the minor
third of Am. On the Tonnetz, the music walks five-sixths of the way around the
C hexagon, pauses at Am, turns around, and strolls home — stopping just shy of
C major, the one C-chord left unvisited.

That shared pivot pitch is why the loop feels less like traveling somewhere else
and more like watching afternoon light shift across the same room. C stays
anchored at both the bottom and top of the piano voicing while its harmonic
meaning keeps changing underneath:

| Chord | Piano notes | What moved |
|---|---|---|
| Cm | C4 E♭4 G4 C5 | |
| Ab | C4 E♭4 A♭4 C5 | G steps up to A♭ |
| Fm | C4 F4 A♭4 C5 | E♭ steps up to F |
| F | C4 F4 A4 C5 | A♭ steps up to A |
| Am | C4 E4 A4 C5 | F slips down to E |

On the way back home, each tiny step reverses in turn. Listen to the upper inner
voice and you'll catch a quiet three-note ascent — G, A♭, A — before it sighs
back down, the closest thing this music has to a sung melody.

With the `glass` source, intensity traces that exact same arch: hushed around Cm
at home, cresting near the Am turning point. Higher intensity also stretches out
the rhythmic cycles, so chords linger longer at the peak (roughly 25 seconds
near Am versus 10 seconds near Cm). At default settings, one full arch takes
about two and a half minutes.

▶ [Hear the home loop](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=wood&lead=piano)

## 4. Freedom: how far from home

**`strict`** locks harmony to the eight-move C minor arch above, giving each
chord four rhythmic cycles. Even here, though, a non-repeating source keeps
reshaping the intensity and arpeggio contours over that repeating bass and chord
cycle — essentially a modern, endless passacaglia.

**`varied`** lets the music pack an overnight bag. Whenever the progression
arrives home at Cm, the source can ask for a side trip into a neighboring minor
key (G minor or F minor), play the entire eight-move arch centered there, and
retrace its steps back to Cm:

```text
To G minor:  Cm Eb │ Gm Eb Cm C Em C Cm Eb Gm │ Eb Cm
To F minor:  Cm Ab │ Fm C# Bbm Bb Dm Bb Bbm C# Fm │ Ab Cm
```

It never chains two excursions back-to-back, so you always touch home base in
between. During a side trip, the shared anchor pitch shifts with the new key —
from C to G (in G minor) or to F (in F minor) — and the source also varies how
many rhythmic cycles each chord holds. **Tension** modulates those detours:
below `0.25`, detours are suppressed so the music stays anchored at home; above
`0.75`, a third excursion to **E minor** (`Cm → C → Em`, anchor pitch E) joins
the menu.

**`free`** cuts the tether altogether: the source picks every single P, L, or R
move, and any of the 24 triads can appear. Above **Tension** `0.70`, wandering
sources occasionally twist an `R` move into `P` for a darker turn. One guardrail
keeps the journey flowing: the engine won't play the exact same move twice in a
row, because flipping back across the edge you just crossed only rocks nervously
between two chords. Whenever a source (or Tension substitution) asks for an
immediate repeat, the engine substitutes the previous move in the `L R P` cycle
instead.

(The `glass` source gets a pass on that rule, since the double `L` at its Am
turning point is the deliberate hinge of the whole palindrome — so `glass` +
`free` still plays the classic loop.)

▶ Compare the same `golden` source across
[strict](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=strict&style=glass&beat=wood&lead=piano),
[varied](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=varied&style=glass&beat=wood&lead=piano), and
[free](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=free&style=glass&beat=wood&lead=piano)

## 5. Voicing: how chords are spread out

A chord symbol like `Ab` tells you *which* pitch classes to play, not *which
octave* to put them in. If a pianist jumped every chord to root position, even a
gentle move like Cm to A♭ would leap clumsily by a sixth. Good voice leading
keeps the hands near where they already rest.

Whenever a chord changes, the composer finds three adjacent chord tones whose
average pitch sits closest to a moving target, then doubles the lowest of those
three notes an octave higher to make a four-note grip:

- **60% of the target** comes from the center of gravity of the chord you just
  left.
- **40% of the target** comes from the register requested by current intensity,
  which climbs by up to an octave as the music swells.

That 60/40 blend gives you the best of both worlds: voices glide smoothly from
chord to chord, yet the whole keyboard slowly lifts higher during big climaxes.
With `source=glass` (`strict`), no voice ever moves by more than a whole step.
With other sources (or in `free`), load can reach `0.95` and the target register
climbs by up to an octave — 80–90% of transitions stay just as stepwise, and
occasional register shifts stay within five semitones.

Around that agile lead part, the rest of the band keeps clear territorial
lanes:

| Part | Notes played | Register |
|---|---|---|
| Organ pad | Root and fifth (the third slips in once load reaches 0.45) | Root anchored between C2 and B2 |
| Bass | Root and fifth | Same deep octave as the pad's root |
| Piano or organ lead | Four-note close voicing with octave doubling | Roughly E3–B3 at low load, climbing upward toward Middle C+ |
| Synth arpeggio | Those same four notes, boosted one or two octaves up | Sparkling on top |

Leaving the third out of the low organ pad during quiet passages is a small
orchestration trick with a big payoff: low-register thirds turn muddy fast, and
an open fifth leaves the pad harmonically neutral so the brighter upper voices
define major and minor cleanly.

## 6. Load: one number for intensity

Inside the engine, intensity is a single number called *load*, running from `0`
(hushed and spacious) to `1` (full tilt). Load never snaps abruptly: on every
quarter note it glides 12% of the remaining distance toward its target — taking
roughly four seconds at 122 BPM to settle into a new mood.

Think of load like a conductor raising both hands. Rather than simply turning up
a master volume knob, crossing gradual thresholds invites new players and wider
rhythms into the room one by one:

| Load | What wakes up or changes |
|---|---|
| Continuously | Note velocity, accent bite, and upper register climb together |
| 0.30 | Backbeat claps (`moroder`); churning strings behind the dark organ |
| 0.35 | Longer rhythmic cycles unlock; shaker joins; choir stabs begin (`adams`) |
| 0.40 | Low brass enters behind the dark organ |
| 0.45 | The low pad adds its chordal third |
| 0.50 | Wider 12-step synth arpeggio (`moroder`); brass joins organ + `moroder` |
| 0.55 | Low tom begins punctuating every 12 eighths |
| 0.60 | Full held choir joins the dark organ; extra offbeat hi-hats (`moroder`) |
| 0.70 | The longest 27-eighth rhythmic cycles unlock |
| 0.75 | Short choir stabs step aside (`adams`) to clear space for the soaring texture |

Because those entries are staggered across the dial, a gradual swell feels
genuinely orchestral — instruments leaning in as the wave rises, then dropping
away as things quiet down.

One thing load deliberately *never* touches is tempo: the pulse stays rock
steady from whisper to roar.

▶ [Drag the Intensity slider](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=none&lead=organ)
(turn off **Auto** by dragging) to hear the dark organ ensemble gather layer by
layer.

## 7. Rhythm in the glass style

### Additive cells

Most Western music organizes time by *dividing*: a four-beat bar splits in half,
then quarters, then eighths. Minimalist additive rhythm builds from the bottom
up instead, snapping together uneven little bricks of 3, 4, 5, or 6 eighth
notes. The eighth notes tick along completely evenly; only a crisp accent at the
front of each brick tells your ear where a new group starts.

| Load | Cell grouping | Total eighths per cycle |
|---|---|---|
| Below 0.35 | 3+3+4 | 10 |
| 0.35 to 0.70 | 3+3+4+4+5+4 | 23 |
| From 0.70 | 3+4+5+5+6+4 | 27 |

Playing through the list of cells once completes one *rhythmic cycle*. Chords
and live setting changes always wait politely for a cycle boundary, so a phrase
is never chopped off mid-breath.

```text
Eighths   1 2 3 4 5 6 7 8 9 10
Cells     X . . X . . X . . .      3+3+4
```

Notice those totals — 10, 23, and 27 eighth notes. None of them divides cleanly
by four! Your hand can tap the quick eighth-note pulse easily, yet if your foot
tries to keep a steady four-four beat underneath, the accents playfully slip
ahead and behind it.

### Arpeggio shapes

Within each cell, the lead instrument ripples through the four voiced chord
tones — numbered `0` (lowest) up to `3` (highest) — following one of four
contours:

| Contour | Note order | Musical feel |
|---|---|---|
| 0 | 0 2 1 3 2 1 | Gently rocking back and forth (the classic Glass contour) |
| 1 | 0 1 2 3 1 2 | Sweeps straight up, then tucks back inside |
| 2 | 0 1 2 3 2 1 | A clean up-and-down wave |
| 3 | 3 1 2 0 1 2 | Tumbles downward from the top note |

Every new cell restarts the contour from its first digit. That means a tight
3-note cell only gets to peek at the first three notes of the pattern, whereas a
spacious 6-note cell plays the entire arc — so higher intensity naturally opens
up the top of the chord at the exact moment the rhythm expands.

### Three against two

Down below, neither the bass nor the low woodblock pays any mind to those
uneven cells. Instead, the bass plucks every 6 eighth notes (alternating root
and fifth) while the low woodblock taps every 4:

```text
Eighths   1 2 3 4 5 6 7 8 9 10 11 12
Bass      R . . . . . 5 . . .  .  .     2 hits
Wood      X . . . X . . . X .  .  .     3 hits
```

Every 12 eighths they lock into a classic 3-against-2 cross-rhythm — while a
23-eighth or 27-eighth melodic cycle floats completely independent on top. Three
gears, one shared clock.

## 8. Rhythm in the additive style

Switch **Style** to `additive` and you hear the pure, hypnotic process Philip
Glass explored in *Two Pages* (1968): a single melodic figure that grows or
shrinks by one note at a time, repeating each length four times so your ear can
savor the shift:

```text
0 2 1          played four times
0 2 1 2        four times
0 2 1 2 3      four times
0 2 1 2 3 2    four times …
```

The figure ranges between 3 and 8 notes long. Current load sets a target length,
and after each cycle of four repetitions the pattern adds or drops a single note
to step toward that goal. Once it arrives, rather than freezing in place, it
gently breathes back and forth by a single note with an adjacent length so the
meter never settles into a static groove.

| Contour | The full 8-note figure |
|---|---|
| 0 | 0 2 1 2 3 2 1 2 |
| 1 | 0 1 2 3 2 1 2 1 |
| 2 | 0 1 2 1 3 1 2 1 |
| 3 | 3 2 1 2 0 1 2 1 |

Underneath that expanding and contracting melody, two prime-length ostinatos
spin independently:

```text
Bass, 11 eighths        R . . 5 . . R . 5 . .
Woodblock, 7 eighths    X . X . . X .
```

Because 7 and 11 share no common factors, the bass and woodblock line up at
their starting beat only once every `7 × 11 = 77` eighth notes (about 19 seconds
at 122 BPM) — by which time the figure above them has changed size again. The
three layers almost never land in the exact same alignment twice.

▶ [Hear the additive style](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=strict&style=additive&beat=wood&lead=piano)

## 9. The adams style

If `glass` feels like turning a cut-glass prism in your fingers, `adams` feels
like watching clouds move across a wide valley. The eighth-note pulse runs
quicker (152 BPM by default), yet the harmonic rhythm slows way down — holding
each chord for a lush 25 seconds in `strict` while interlocking loops drift past
one another and a sustained choir swells open and shut.

### Loops out of phase

| Part | Loop length | Scale degrees played |
|---|---|---|
| Strings | 7 eighths | 1 5 2 5 3 5 2 |
| Piano or organ | 11 eighths | 1 2 3 1 5 3 2 1 6 1 2 |
| Choir and brass stabs | 8 eighths | 1 · 1 3 · 5 · · |
| Bass | 12 eighths | 1 · · · · · 5 · · · · · |

Here the numbers stand for scale degrees (`1` is the chord root). Because their
loop lengths are `7`, `11`, `8`, and `12`, the full pattern wouldn't realign
until `1,848` eighth notes have passed — well over six minutes, across dozens of
chord changes.

Notice degrees `2` and `6` tucked into those string and piano patterns! Instead
of bare three-note triads, `adams` colors every chord with warm added tones that
give John Adams's music its sunlit, open ring:

| Underlying triad | Notes heard in the loops | Harmonic color |
|---|---|---|
| C major | C D E G A | C6/9 (the bright major pentatonic collection) |
| C minor | C D E♭ G B♭ | Cm9 |

(Over a minor triad, degree `6` automatically becomes the mellow minor seventh
B♭ rather than A, avoiding harsh half-step rubs against the triad.)

### Entries

True to pieces like *Harmonium* and *Shaker Loops*, the ensemble doesn't start
all at once. Strings open alone; the piano slips in around 6 seconds, the deep
bass at 13 seconds, and the choir and brass begin fading in at 19 seconds. All
six parts finish their initial fade-ins right around the 25-second mark, and the
choir's slow *bloom* wave reaches its full six-voice crest around 40 seconds.

### The bloom

Independent of load and chord changes, the sustained choir rides its own slow
ocean swell called *bloom* (`0` to `1`). As bloom rises, voices fan outward one
by one from a unison pitch to a towering six-voice chord:

| Bloom | Voice added | How it opens up |
|---|---|---|
| 0 | Root | A single focused unison thread |
| 0.20 | Fifth | Open, spacious, still mode-neutral |
| 0.40 | Third | Warmth arrives — major or minor reveals itself |
| 0.60 | Low root | Deep foundation an octave down |
| 0.78 | High root | Bright shimmer an octave up |
| 0.90 | High fifth | Full cathedral width |

Under the hood, bloom adds together two slow sine waves lasting 42 and 59
seconds. Their periods stand in the irrational ratio `√2`, so the combined breath
never repeats identically — and because bloom ignores chord boundaries, a
harmonic shift might catch the choir at a hushed unison, mid-swell, or wide open
at the crest.

If you switch **Lead** to `pulse`, the pulsing piano fans open from one repeated
note to four along that very same bloom curve.

### The late bass

Here is a subtle detail your ears feel right away even before you consciously
spot it: whenever a chord changes in `adams`, the bass waits one full quarter
note before stepping to the new root. For that single suspended beat, the *old*
bass note underpins the *new* upper harmony:

| Chord move | What that one-beat overlap creates |
|---|---|
| P (either direction) | Smooth continuity — the root hasn't changed anyway |
| L from minor, or R from major | A warm inverted triad (for instance, A♭ sounding briefly over C) |
| L from major | A glowing major-seventh chord (Em over C = Cmaj7) |
| R from minor | A velvety minor-seventh chord (E♭ over C = Cm7) |

Like a pianist holding the damper pedal a fraction of a second across a bar
line, that late bass softens every harmonic seam.

### The ceiling

Finally, `adams` gently compresses velocity dynamics — taming sharp peaks and
lifting soft inner notes — so individual accents blend into one shimmering
tapestry rather than poking out.

▶ [Hear the adams style](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=varied&style=adams&beat=none&lead=piano)

## 10. Beats

### wood

In the default `wood` percussion kit, claves and woodblocks aren't there to lay
down a rock backbeat — they act like architectural lighting, illuminating the
shape of the melodic cells:

- **Claves** click brightly on the very first beat of every rhythmic cycle.
- **The high woodblock** marks the start of each remaining cell inside the cycle
  (except in `additive`, where the growing figure speaks for itself).
- **The low woodblock** keeps a steady cross-pulse of 4 eighths (or the 7-eighth
  ostinato in `additive`).
- **The low tom** brings warm weight every 12 eighths once load reaches `0.55`.
- **The shaker** whispers across the offbeats from load `0.35` upward.

Listen closely to the woodblocks when a chord shifts and you'll hear they are
pitched: the low block is tuned to the current chord's root, and the high block
to its fifth!

In `adams`, where the melodic parts spin in long loops rather than short cells,
`wood` groups its accents into `3+3+2` four times per cycle — the classic
*tresillo* pulse woven throughout Afro-Cuban and Latin American music, giving
the floating loops an infectious forward lilt.

### moroder

Flip **Beat** to `moroder` and 1970s Munich disco walks right into the concert
hall. A four-on-the-floor kick anchors every quarter note, crisp hi-hats ride
the offbeats, claps snap on beats 2 and 4 (from load `0.30`), and a percolating
sixteenth-note synth bass takes over the low end:

```text
Sixteenths   1 2 3 4 5 6 7 8
Bass         R R 8 R 5 R 8 5      (8 is the root an octave up)
```

What makes this combination magic is the rhythmic friction: the kick and claps
lock down an unmistakable 4/4 dance floor, while the piano or organ on top keeps
spinning uneven minimalist cells of 3, 4, 5, and 6! Minimalism and Giorgio
Moroder's electronic disco turn out to be long-lost cousins — both built on
hypnotic pulse, motorik repetition, and slow timbral evolution.

High above, a bright synth arpeggio cycles through a 6-sixteenth pattern against
the 16 sixteenths of the bar, realigning only once every three bars while
keeping its accents tucked neatly onto the beat (and expanding into a wider
12-sixteenth cascade once load hits `0.50`).

▶ [Hear Glass meet Moroder](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=moroder&lead=organ)

### none

Strips away all percussion. With no claves or woodblocks pointing to cell
starts, only the lead player's phrasing outlines the meter — making the uneven
groupings deliciously ambiguous and turning the whole room calmer.

## 11. Leads and the ensemble

**`piano`** carries the classic rippling arpeggio patterns.

**`pulse`** trades broken arpeggios for steady eighth-note block chords. Without
up-and-down contour motion, harmony and accent carry the entire story. As extra
chord voices stack up, the engine automatically trims per-note velocity so a
thick four-note chord balances naturally against a single pulsing pitch.

**`organ`** hands the fast figures to a dark, reedy organ — and, unless you're
on the `moroder` dance beat, gradually summons a *Koyaanisqatsi*-style ensemble
behind it as load climbs:

| Load threshold | Joining part | What it plays |
|---|---|---|
| 0.30 | Strings | Churning `0 2 1 2` eighth-note rocking |
| 0.40 | Brass | Deep sustained chord an octave down for gravitas |
| 0.60 | Choir | Full four-voice sustained harmony |

There is real pipe-organ logic behind this: pressing an organ key harder doesn't
make the pipes louder, so organists build crescendos by pulling out stops and
coupling manuals. Here, rising load pulls out whole orchestral sections! (In
`adams`, that style's own phasing strings and blooming choir take the stage
instead. And when paired with `moroder`, only mid-register brass joins from load
`0.50`, leaving the sub-bass floor clear for the kick and sixteenth-note synth
bass.)

## 12. Tuning

A modern piano splits every octave into twelve identical half steps (*equal
temperament*). That clever compromise lets you play in any key without
retuning, though every interval inside the octave ends up slightly shaved or
stretched. Unaccompanied choirs and string quartets naturally gravitate toward
simple whole-number frequency ratios (*just intonation*), where overtones lock
together without acoustic beating and chords suddenly ring like crystal:

| Interval | Pure whole-number ratio | Equal temperament | Pure pitch | Adjustment |
|---|---|---|---|---|
| Minor third | 6:5 | 300 cents | 315.6 cents | +15.6 cents |
| Major third | 5:4 | 400 cents | 386.3 cents | −13.7 cents |
| Perfect fifth | 3:2 | 700 cents | 702.0 cents | +2.0 cents |

*(One cent is 1/100th of a semitone — tiny on paper, unmistakable once a chord
settles.)*

In `adams`, every held choir note enters right at standard piano pitch so the
attack never clashes, then smoothly bends toward its pure ratio — covering most
of the glide within a quarter second and settling completely inside a second.
Even better, the depth of that tuning adjustment scales with *bloom*: narrow
two-note openings stay close to equal temperament, while wide-open six-voice
crests lock into full acoustic purity. Chord roots stay planted right where they
are.

Meanwhile, the active piano and string loops remain in standard equal
temperament. That gentle, living rub between fixed keyboard tuning and
pure-tuned voices produces a warm chorus shimmer — just like real singers
leaning into a chord alongside an acoustic grand.

Because pure ratios are measured from the *current* chord's root, a held common
tone quietly readjusts when the harmony pivots underneath it: when Cm flips via
**L** to A♭, the sustained E♭ seamlessly glides from a pure minor third above C
(`+15.6` cents) to a pure fifth above A♭ (`+2.0` cents) without ever being
re-struck.

The browser synth performs this vocal glide automatically in `adams` (and each
melodic strip in the mixer also has a **`J`** button to turn on pure-interval
tuning per instrument). Over Web MIDI, turn on **Tune the choir** to spread held
choir notes across channels 11–16 so each voice can pitch-bend independently.

## 13. Sources: where the numbers come from

At every chord boundary, the active source steps forward and answers up to four
musical questions:

| Musical question | Which modes ask it |
|---|---|
| How intense (*load*) should the next span be? | Every freedom mode |
| Which arpeggio contour (`0`–`3`) comes next? | Every freedom mode (ignored by `adams` and `pulse`) |
| How many rhythmic cycles should this chord hold? | `varied` and `free` |
| Which Tonnetz move — **P**, **L**, or **R** — comes next? | `free` directly; `varied` uses it to decide when to take a key excursion |

| Source | Intensity character | Does it ever repeat? |
|---|---|---|
| `glass` | A single poised arch across every eight chords | Yes |
| `thue-morse` | Terraced steps across eight levels | Never |
| `golden` | A smooth, unhurried 77-beat wave | Never |
| `lorenz` | 60-beat spiral orbits interrupted by sudden flips | Not in practice |
| `ecc` | Restless, wide-ranging leaps | Never |
| `zeta` | Organic ebbs and peaks — uneven, never bunched up | Never |

*(Note that "Never" describes the mathematical generator itself: pair a
never-repeating source with `strict`, and your eight chords will still cycle
faithfully home while the dynamics and arpeggio patterns above them never play
the same way twice.)*

### Why math instead of plain random numbers?

Coin flips make surprisingly dull music. Pure randomness has no memory — it
clumps awkwardly, wanders aimlessly, and paradoxically starts sounding the same
gray average after five minutes. Deterministic mathematical sequences live in a
sweet spot halfway between a rigid loop and a roll of the dice: each has an
inner grain and personality your ear can half-sense, yet none ever collapses
into a predictable rut.

### thue-morse: patterns inside patterns

Count upward in binary (`0, 1, 10, 11, 100…`) and jot down `0` if a number has
an even number of `1` bits, or `1` if it has an odd number:

```text
0 1 1 0 1 0 0 1 1 0 0 1 0 1 1 0 …
```

Meet the **Thue–Morse sequence**. Look at its self-similar magic: the first 2
digits are followed by their inverse (`01` → `10`); the first 4 by *their*
inverse (`0110` → `1001`); the first 8 by theirs, forever. Better yet, it is
mathematically *cube-free* — no block of digits, of any size, ever repeats three
times in a row. You constantly hear familiar echoes, yet it refuses to get
stuck.

To sculpt smooth eight-level intensity terraces, the engine layers three
Thue–Morse streams ticking at different speeds. Chord moves use the natural
base-3 cousin of the same rule: sum a number's ternary digits modulo 3.

### golden: as even as possible

Walk around a circle taking steps of `0.6180339…` of a full turn — the
reciprocal of the golden ratio. You will never step on an earlier footprint,
and every new point lands cleanly inside one of the widest remaining gaps
(sunflowers pack seeds into their spiral heads using this exact angle!). Slice
that circle into three equal pie wedges for **L**, **R**, and **P**, and all
three moves appear in near-perfect balance without ever looping.

Meanwhile, load rides a gentle sine wave whose ~77-beat period (about 38 seconds
at 122 BPM) is scaled by `√2` so its crests drift freely across the chord
changes. When you want poised, unhurried company in the background, `golden` is
hard to beat.

### lorenz: weather

In 1963, meteorologist Edward Lorenz boiled atmospheric convection down to three
coupled differential equations — discovering the famous butterfly-shaped strange
attractor. A point spirals calmly around one wing of the butterfly for a while,
then unpredictably slingshots across to orbit the other wing:

- **Vertical height (`z`)** drives musical intensity, swelling and subsiding
  roughly once every 60 beats.
- **Which wing you're orbiting** picks the harmonic move: **L** on one lobe,
  **R** on the other, and **P** right at the moment the trajectory slices
  through the center between them.

Because harmony and motion come from the same 3D trajectory, you can *hear* the
butterfly! While it circles a single wing, it keeps asking for the same move —
which pairs with the no-immediate-repeat guardrail to rock gracefully through a
local neighborhood until a sudden crossover **P** flings the piece into fresh
harmonic territory.

### ecc: a walk on an elliptic curve

Points on an elliptic curve have a remarkable geometric superpower: draw a line
through two points on the curve, see where it intersects a third time, reflect
it, and you've defined an exact way to *add* points together to get another
point on the curve.

Infinite Glass walks along `y² + y = x³ − 7x + 6`, a famous curve of **rank 3**
— meaning it possesses three completely independent starting points whose
combinations never cancel out back to zero. The engine adds the first generator
every 3 beats, the second every 4 beats, and the third every 5 beats: a nested
`3:4:5` polyrhythm in pure algebra! Because those step counts only climb, the
harmonic walk is provably infinite and repetition-free. Position around the
loop picks the chord move and contour, while the `x`-coordinate drives
intensity.

If you computed those rational `(x, y)` coordinates as exact fractions, their
numerators and denominators would explode to thousands of digits before your
coffee cooled. Luckily, points on the curve map cleanly onto circular angles
(*elliptic logarithms*), turning messy rational point addition into crisp angle
addition — so the program tracks only an angle plus a one-bit flag for which of
the curve's two disconnected real branches the point sits on.

### zeta: the rhythm of the primes

Bernhard Riemann's[^riemann] zeta function drops to zero infinitely many times
along a single vertical critical line in the complex plane. The famed Riemann
hypothesis — open from 1859 until a computer-checked proof was announced in
November 2026 — states that every non-trivial zero lives right on that line.
Climb upward from the real axis and the first few zeros appear at heights:

```text
14.13   21.02   25.01   30.42   32.94   37.59   40.92 …
```

Glance at those spacings and you'll notice something uncanny: they aren't
metronomically even, yet they actively *repel* each other — two zeros almost
never crowd right on top of one another or leave a yawning desert in between. In
fact, their gaps obey the exact same random-matrix statistics physicists measure
in the quantum energy levels of heavy atomic nuclei! Musically, that level
repulsion feels wonderfully organic: lively variety without awkward stumbles.

As the piece plays, it walks straight up the critical line, dedicating one chord
to each successive zero:

- **The spacing** since the previous zero chooses how long the chord lingers:
  tight, medium, or wide gaps hold for 2, 3, or 4 cycles.
- **The peak height** `|ζ|` reaches in the arch between two zeros sets the
  chord's intensity. Wider gaps naturally give the function room to swell
  higher, so spacious chords tend to bloom into the boldest climaxes.
- **The prime waves of 2 and 3** pick the harmonic move and arpeggio shape.
  Remember why mathematicians care about zeta zeros in the first place: together
  they act like harmonics encoding where the prime numbers live. Treating `2`
  and `3` as waves oscillating up the critical line, the engine checks the phase
  of both waves at each zero's exact height.

Here's a neat mathematical Easter egg you can actually hear over a long listen:
because zeta zeros subtly shy away from the crests of individual prime waves,
the three chord moves don't turn up in a flat 33/33/33 split! Across the first
20,000 zeros, warm **R** moves appear **36%** of the time, while **L** and **P**
each take **32%**.

None of these zeros are pre-baked in a lookup table — the engine hunts them down
on the fly as you listen, and picking a higher seed drops the needle further up
the critical line.

### glass

`glass` plays the home eight-chord palindrome with a single intensity arch —
swelling in the middle and settling back home.

### How they compare

To give you a feel for how differently the five non-repeating sources behave in
the wild, here are measurements across 600 chords each in `free` mode (`glass`
style at 122 BPM):

| Source | Typical load range (middle 90%) | Average chord length | Chords until all 24 triads have appeared |
|---|---|---|---|
| `golden` | 0.15 to 0.85 | 12.6 s | 78 changes |
| `lorenz` | 0.21 to 0.69 | 13.7 s | 58 |
| `ecc` | 0.13 to 0.92 | 13.9 s | 88 |
| `zeta` | 0.19 to 0.75 | 14.9 s | 37 |
| `thue-morse` | 0.07 to 0.95 | 15.2 s | 45 |

*(Changing **Piece** shifts the exact numbers, though each source keeps its
characteristic personality — notice how quickly `zeta`'s level-repelling walk
visits all 24 triads on the map!)*

## 14. The presets explained

Every built-in preset tips its hat to a landmark piece whose structural *idea*
it borrows — never quoting a single bar of someone else's melody, just setting
similar musical gears in motion:

| Preset | Under-the-hood settings | What to listen for |
|---|---|---|
| **Pruit Igoe** | `glass`, `strict`, organ, no beat | Brooding dark organ; strings, low brass, and choir pile up once per arch around Am |
| **Harmonium** | `adams`, `golden`, `varied`, pulse | A single pulsing piano note slowly fans open into a wide chord with the choir glowing behind it |
| **Shaker Loops** | `adams`, `thue-morse`, `varied`, piano | Agile 7-step strings and 11-step piano rippling out of phase across slow harmonic shifts |
| **Two Pages** | `additive`, `lorenz`, `strict`, organ | A single organ figure gaining and shedding notes one by one over the fixed home loop |
| **Another Look** | `additive`, `golden`, `varied`, organ | That same additive growth tied to golden-ratio swells — the choir rises in roughly every 34 seconds as the figure stretches out |
| **Elliptic** | `glass`, `ecc`, `free`, piano | Bright piano cells roaming freely across all 24 triads with no home key |
| **Glass meets Moroder** | `glass`, `strict`, organ, disco beat | Asymmetric 3-to-6-note minimalist cells surfing over a rock-solid 4/4 disco floor |
| **Adams at the disco** | `adams`, `golden`, `varied`, pulse, disco beat | Cathedral-wide slow choir swells cruising over a sixteen-note synth bassline |
| **Morse Pulse** | `adams`, `thue-morse`, `varied`, pulse, no beat | A self-similar Thue–Morse chord walk driving a blooming Adams pulse with no percussion |

Try listening to **Two Pages** and **Another Look** back-to-back: they trace
Philip Glass's own evolution across the late 1960s and mid-1970s, moving from
stark rhythmic process over nearly frozen pitch into lush, full-blooded
harmonic motion married directly to additive rhythm.

## 15. synth.py: music that can't go wrong

The companion children's instrument (`synth.py`) tackles a completely different
design puzzle: if a two-year-old mashes five fingers onto the screen or keyboard
at once, how do you make sure it *always* sounds joyful rather than jarring?
Instead of neo-Riemannian triads, it relies on four interlocking acoustic tricks:

- **A pentatonic playground**: every note comes from C major pentatonic
  (`C D E G A`). With both half steps (`F` and `B`) removed, harsh minor-second
  and tritone collisions simply don't exist on the board.
- **Pure harmonic tuning**: pitches are tuned to clean whole-number ratios above
  C (`D = 9/8`, `E = 5/4`, `G = 3/2`, `A = 5/3`), giving chords a bell-like
  sweetness — with *one* classic catch: the interval from pure `D` (`9/8`) up to
  pure `A` (`5/3`) works out to `40:27` instead of a true `3:2` fifth, a
  notoriously sour "wolf" fifth!
- **The 5-limit consonance referee**: two simultaneous notes are allowed to ring
  together *only* if, after dividing out powers of `2` (octaves), both sides of
  their frequency ratio come strictly from `{1, 3, 5}`. A warm minor sixth
  (`8:5` → `1:5`) passes with flying colors; a whole-step rub (`9:8` → `9:1`) or
  that `40:27` (`5:27`) wolf fifth gets gently vetoed! Whenever a newly pressed
  finger would break the rule against a note already ringing, the synth quietly
  slips that new finger onto the nearest neighbor pitch that harmonizes cleanly.
- **A bass player who listens**: the automatic backing bass moves among `C`, `A`,
  and `G`, picking whichever root best supports the notes currently held up top
  — so the child genuinely leads the band and the harmony follows along.

## 16. Where the ideas come from

**The chord moves** trace back to German theorist Hugo Riemann in the late 19th
century. In the 1980s, David Lewin reimagined them as active musical
transformations rather than static chord labels, sparking the modern field of
*neo-Riemannian theory* shaped by Brian Hyer, Richard Cohn, and others. And the
triangular *Tonnetz* grid is older still: Leonhard Euler drew the first version
of it way back in 1739!

**The musical touchstones:**

| Piece | Year | What Infinite Glass borrows |
|---|---|---|
| Philip Glass, *Two Pages* | 1968 | Growing and shrinking a figure by one note at a time |
| Glass, *Music in Twelve Parts* | 1971–74 | Stacking independent rhythmic cycles of unequal length |
| Glass, *Another Look at Harmony* | from 1975 | Linking root-movement harmony directly to additive rhythm |
| Glass, *Koyaanisqatsi* ("Pruit Igoe") | 1982 | Dark churning organ joined tier by tier by low brass, strings, and choir |
| John Adams, *Shaker Loops* | 1978 | Out-of-phase string loops shimmering across slow harmonic changes |
| Adams, *Harmonium* | 1980–81 | A choir swelling outward into wide harmony from a single repeated pitch |
| Adams, *Nixon in China* | 1987 | Treating crisp choral stabs as part of the rhythm section |
| Donna Summer & Giorgio Moroder, "I Feel Love" | 1977 | Hypnotic sixteenth-note synth bass locked to a steady four-on-the-floor kick |

**If you'd like to read further:**

- Wikipedia's [Neo-Riemannian theory](https://en.wikipedia.org/wiki/Neo-Riemannian_theory)
  article is a clear, friendly doorway into **P**, **L**, **R**, and the Tonnetz.
- Richard Cohn, *Audacious Euphony* (2012) — a wonderful deep dive into how
  triads glide smoothly by half and whole steps without needing classical keys.
- David Lewin, *Generalized Musical Intervals and Transformations* (1987) — the
  foundational math-meets-music text (rewarding, though fairly demanding).
- Robert Fink, *Repeating Ourselves* (2005) — makes a fascinating case for the
  shared DNA of 1970s concert minimalism and electronic disco.
- Keith Potter, *Four Musical Minimalists* (2000) — an absorbing, detailed chronicle
  of Glass's early additive workshops and scores.

**Where to look in the code:** the musical rules and mathematical sources all
live in [web/composer.js](../web/composer.js), the default Surge XT SoundFont
engine in [web/sf2-audio.js](../web/sf2-audio.js) and
[web/sf2-parser.js](../web/sf2-parser.js), the optional Tone.js synth in
[web/audio.js](../web/audio.js), and MIDI translation in
[web/midi.js](../web/midi.js).

## Glossary

| Term | Plain-English meaning |
|---|---|
| Additive rhythm | Rhythm built by chaining short groups of unequal length (like `3+3+4`) rather than dividing an even bar |
| Arpeggio | The notes of a chord played one after another rather than all at once |
| Bloom | The slow, non-repeating dual wave that opens and closes the choir in `adams` |
| Cell | A short group of 3 to 8 eighth notes kicked off by a slight accent on its first note |
| Cent | One hundredth of a semitone — used to measure fine tuning nuances |
| Contour | The up-and-down path an arpeggio traces through the voiced notes of a chord |
| Equal temperament | Standard keyboard tuning, splitting the octave into twelve identical half steps |
| Eighth note | Half of a quarter-note beat; the basic rhythmic atom of the lead parts |
| Fifth | An interval of seven semitones (such as C up to G) — open, stable, and grounding |
| Inversion | Voicing a chord with its third or fifth on the bottom instead of its root |
| Just intonation | Tuning intervals to pure whole-number frequency ratios (`3:2`, `5:4`, `6:5`) so they ring without beating |
| Load | The engine's `0` to `1` intensity dial |
| Polyrhythm | Two or more independent pulses sharing the same clock, such as 3 beats against 2 |
| Register | Which height on the keyboard — low, middle, or high — a part occupies |
| Rhythmic cycle | One complete pass through the current sequence of additive cells |
| Root | The home pitch a triad is named after (C in C major or C minor) |
| Third | Three semitones above the root (minor) or four semitones (major) — the note that sets the chord's mood |
| Tonnetz | A lattice of fifths and thirds where major and minor triads appear as neighboring triangles |
| Triad | A three-note chord stacked from a root, third, and fifth |
| Voicing | The specific octaves and vertical spacing chosen for the notes of a chord |

[^riemann]: Bernhard, not Hugo. The **P**, **L**, and **R** chord moves are named after Hugo Riemann.
