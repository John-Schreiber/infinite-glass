# The music theory of Infinite Glass

This explains every musical decision the program makes: which chord comes next, how
the notes are spread out, where the accents fall, and why it can run for hours
without wandering off or going stale.

It assumes you know what major and minor chords are. Everything else is explained
on the way, and there is a [glossary](#glossary) at the end. The ▶ links open the
browser version with the right settings; press Start there.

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

Minimalist music keeps most things still so that you notice the one thing that
moves. The program does this in three layers that run independently:

| Layer | What repeats | What changes |
|---|---|---|
| Harmony | Two of the chord's three notes | The third note, every 5 to 25 seconds |
| Rhythm | A steady stream of eighth notes | Where the accents fall |
| Intensity | The same instruments and patterns | Loudness, register, density |

A *source* steers all three. It is a number sequence, such as the steps of the
golden ratio, that answers a few questions whenever a chord ends: how intense
should it get, which chord is next, which arpeggio shape, and how long to stay.

The source never picks notes. It picks among moves that all sound good, so even a
chaotic source gives smooth music.

## 2. Harmony: three moves

Every chord is a major or minor triad. Every chord change is one of three moves,
and each move changes a single note. The moves come from
[neo-Riemannian theory](https://en.wikipedia.org/wiki/Neo-Riemannian_theory):

| Move | From C major | From C minor | The moving note |
|---|---|---|---|
| **P**, parallel | C → Cm (E → E♭) | Cm → C (E♭ → E) | A semitone |
| **L**, leading-tone exchange | C → Em (C → B) | Cm → A♭ (G → A♭) | A semitone |
| **R**, relative | C → Am (G → A) | Cm → E♭ (C → B♭) | A whole tone |

Each has its own colour:

- **P** keeps the root and fifth and flips the mode. The light changes, the place
  doesn't.
- **L** moves one note by a semitone and lands on a new root. It floats.
- **R** goes to the chord that shares the key signature. It is the warmest and the
  least surprising.

Two properties matter for everything that follows:

- **Every move flips the mode.** Major always goes to minor and minor to major, so
  light and shade alternate.
- **Every move undoes itself.** P twice, L twice or R twice brings you back to the
  same chord.

There are no dominant chords and no cadences. Classical harmony creates tension
that asks for a resolution. Here each chord is simply next door to the last one, so
the music never needs to arrive and can go on.

### The map

Put notes a fifth apart on horizontal lines, and major and minor thirds on the
diagonals. Every triangle is then a triad, and each move flips a triangle over one
of its edges. This map is called the *Tonnetz*. The browser version draws it live.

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

Point-up triangles are major, point-down ones minor. From C major, P flips over the
edge C–G below it to Cm, L flips over E–G to Em, and R flips over C–E to Am.

The map continues in every direction and wraps around, because twelve fifths lead
back to the same note. There are only 24 triangles, one for each major and minor
triad.

### Cycles

Repeating a pair of moves travels around the map in a ring:

| Moves | Chords before it repeats | Path from C |
|---|---|---|
| P L P L … | 6 | C Cm A♭ A♭m E Em |
| P R P R … | 8 | C Cm E♭ E♭m F♯ F♯m A Am |
| L R L R … | all 24 | C Em G Bm D F♯m A C♯m E … |
| P L R P L R | 6, all containing one note | C Cm A♭ Fm F Am |

The last row is the hexagon of triangles around the note C on the map. It is the
basis of the original progression.

The program prints C# for D♭ and Ab for G♯, and so on. On this map they are the
same chord.

▶ [Try the moves](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=none&lead=piano):
the buttons P, L and R play the move you choose, starting with the next rhythmic
cycle. The progression then carries on from wherever your move led.

## 3. The original progression

With the source `glass`, or with the freedom `strict`, the chords are always these:

```text
Cm ─L→ Ab ─R→ Fm ─P→ F ─L→ Am ─L→ F ─P→ Fm ─R→ Ab ─L→ Cm
 home                     turning point                home
```

The moves read L R P L L P R L, which is the same backwards. Since each move undoes
itself, the second half retraces the first, and the music always gets home.

**All five chords contain the note C.** C is the root of Cm, the third of Ab, the
fifth of Fm and F, and the third of Am. The walk goes five sixths of the way round
the hexagon around C, turns, and comes back. The one chord with a C that it never
reaches is C major.

That is why the loop feels like one place in changing light. The C stays put and
changes its meaning. In the piano part it is at the bottom and the top of every
chord:

| Chord | Piano notes | What moved |
|---|---|---|
| Cm | C4 E♭4 G4 C5 | |
| Ab | C4 E♭4 A♭4 C5 | G up to A♭ |
| Fm | C4 F4 A♭4 C5 | E♭ up to F |
| F | C4 F4 A4 C5 | A♭ up to A |
| Am | C4 E4 A4 C5 | F down to E |

The second half undoes these one by one. The top inner voice climbs G, A♭, A and
then sinks back, which is the closest thing the loop has to a melody.

With the source `glass`, intensity follows the same arch. It is lowest at home and
highest around Am. Intense chords also use longer rhythmic cycles, so they last
longer: about 10 seconds near home and 25 near the turn. In the default settings
the loop takes 2 minutes 30 seconds.

▶ [Hear the loop](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=wood&lead=piano)

## 4. Freedom: how far from home

**`strict`** plays only the progression above. Each chord lasts four rhythmic
cycles. The source still controls intensity and arpeggio shape, so a source that
never repeats gives an endless set of variations over a fixed ground. This is how a
passacaglia works.

**`varied`** adds trips. At home, the source may ask for a visit to a neighbouring
minor key. The whole eight-move progression is then played from there, and the same
way leads back:

```text
To G minor:  Cm Eb │ Gm Eb Cm C Em C Cm Eb Gm │ Eb Cm
To F minor:  Cm Ab │ Fm C# Bbm Bb Dm Bb Bbm C# Fm │ Ab Cm
```

Two trips never follow each other directly, so you always hear home in between. The
note that all chords share shifts with the key: C at home, G in G minor and F in F
minor. The source also decides how many cycles each chord lasts.

**`free`** lets the source choose every move. Any of the 24 chords can come up, and
there is no home. One rule applies: the same move may not come twice in a row,
because that would only undo the last change and the music would stutter between two
chords. The program then takes the previous letter of L R P instead.

The `glass` source is exempt, because the double L at its turning point is
deliberate. So `glass` with `free` still plays the original loop.

▶ [The same source, strict](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=strict&style=glass&beat=wood&lead=piano),
[varied](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=varied&style=glass&beat=wood&lead=piano) and
[free](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=free&style=glass&beat=wood&lead=piano)

## 5. Voicing: how chords are spread out

A chord name says which notes, not where they are. If every chord started on its
root, a smooth move like Cm to A♭ would jump by a sixth. So the program looks for the
arrangement nearest to where the hands already are.

For each new chord it takes three neighbouring chord notes whose average is closest
to a target, then adds the lowest one again an octave up:

- 60% of the target is the average of the previous chord.
- 40% is the register that intensity asks for, which rises by up to an octave.

The first keeps the voices smooth. The second lets the music climb as it grows. In
`strict` no voice ever moves by more than a whole tone. In `free` this holds for
about 80 to 90% of changes, and the rest reach at most five semitones, when the
register shifts.

Other parts stay in fixed places:

| Part | Notes | Register |
|---|---|---|
| Organ pad | Root and fifth; the third joins from load 0.45 | Root between C2 and B2 |
| Bass | Root and fifth | The same low octave as the pad's root |
| Piano or organ lead | The four notes above | Around middle C and up |
| Synth arpeggio | The same four, an octave or two higher | On top |

Leaving the third out of a quiet pad matters. A third that low sounds muddy, and
without it the pad is neither major nor minor, so the upper notes decide.

## 6. Load: one number for intensity

*Load* runs from 0 (calm) to 1 (intense). It never jumps: every quarter note it
covers 12% of the distance to its target, which takes about four seconds for most of
the way at 122 bpm.

It affects many things at once, much as a conductor's hands do:

| Load | What joins or changes |
|---|---|
| Always | Louder notes, stronger accents, higher register |
| 0.30 | Claps (`moroder`); churning strings (dark organ) |
| 0.35 | Longer rhythmic cycles; shaker; choir stabs begin (`adams`) |
| 0.40 | Low brass (dark organ) |
| 0.45 | The pad's third |
| 0.50 | Busier synth arpeggio (`moroder`); brass (organ with `moroder`) |
| 0.55 | Tom |
| 0.60 | Choir (dark organ); extra hi-hats (`moroder`) |
| 0.70 | The longest rhythmic cycles |
| 0.75 | Choir stabs stop again (`adams`) |

Because the thresholds are spread out, a slow rise is heard as an orchestra
gathering rather than as a volume knob.

The tempo never changes with load.

▶ [Drag the Load slider](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=none&lead=organ)
to hear the instruments gather.

## 7. Rhythm in the glass style

### Additive cells

Western music usually divides: a bar into beats, a beat into halves. Additive rhythm
builds up instead, by joining small groups of unequal length. The eighth notes run
on evenly, and only the accent at the start of each group tells you where it begins.

| Load | Cells | Total eighths |
|---|---|---|
| Below 0.35 | 3+3+4 | 10 |
| 0.35 to 0.70 | 3+3+4+4+5+4 | 23 |
| From 0.70 | 3+4+5+5+6+4 | 27 |

One pass through the cells is a *rhythmic cycle*. Settings and chords change only
between cycles, so a phrase is never cut in half.

```text
Eighths   1 2 3 4 5 6 7 8 9 10
Cells     X . . X . . X . . .      3+3+4
```

There is no bar line, and none of these totals can be split into even groups of four.
You can tap along to the eighths, but a steady foot drifts against the accents.

### Arpeggio shapes

Inside each cell the lead plays the chord's four notes, numbered 0 (lowest) to 3, in
one of four shapes:

| Contour | Order | Feel |
|---|---|---|
| 0 | 0 2 1 3 2 1 | Rocking; the original |
| 1 | 0 1 2 3 1 2 | Climbs, then turns back |
| 2 | 0 1 2 3 2 1 | A plain wave |
| 3 | 3 1 2 0 1 2 | Starts from the top |

Every cell starts the shape again. A cell of 3 hears only its first three notes, and
a cell of 6 hears all of it. So longer cells also reveal more of the chord's range.

### Three against two

The bass plays every 6 eighths, alternating root and fifth. The low woodblock plays
every 4. Neither follows the cells:

```text
Eighths   1 2 3 4 5 6 7 8 9 10 11 12
Bass      R . . . . . 5 . . .  .  .     2 hits
Wood      X . . . X . . . X .  .  .     3 hits
```

Two hits in one part fill the time of three in the other. With the cells on top,
three separate pulses run over the same eighth notes.

## 8. Rhythm in the additive style

Here a single figure grows and shrinks by one note at a time, the process Glass used
in *Two Pages*:

```text
0 2 1          played four times
0 2 1 2        four times
0 2 1 2 3      four times
0 2 1 2 3 2    four times …
```

The length runs from 3 to 8 notes. Load sets the goal, and each cycle moves one note
towards it. On arrival it doesn't stop. It keeps alternating with a neighbouring
length, so no two cycles in a row are the same.

| Contour | The full figure |
|---|---|
| 0 | 0 2 1 2 3 2 1 2 |
| 1 | 0 1 2 3 2 1 2 1 |
| 2 | 0 1 2 1 3 1 2 1 |
| 3 | 3 2 1 2 0 1 2 1 |

Under it run two loops whose lengths share no common factor:

```text
Bass, 11 eighths        R . . 5 . . R . 5 . .
Woodblock, 7 eighths    X . X . . X .
```

Two such loops line up only after 7 × 11 = 77 eighths, about 19 seconds at 122 bpm.
The changing figure above them has usually moved on by then, so the three rarely meet
in the same way.

▶ [Hear it](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=strict&style=additive&beat=wood&lead=piano)

## 9. The adams style

The `glass` style turns a prism in place. The `adams` style breathes: loops slide
past each other while a choir slowly opens and closes. It is faster, at 152 bpm, but
the harmony is slower. In `strict` each chord lasts 25 seconds.

### Loops out of phase

| Part | Loop | Content |
|---|---|---|
| Strings | 7 eighths | 1 5 2 5 3 5 2 |
| Piano or organ | 11 eighths | 1 2 3 1 5 3 2 1 6 1 2 |
| Choir and brass stabs | 8 eighths | 1 · 1 3 · 5 · · |
| Bass | 12 eighths | 1 · · · · · 5 · · · · · |

The numbers are scale degrees, with 1 as the root. The whole arrangement repeats after 1,848
eighths, a little over six minutes, and the chord has changed many times by then.

The loops are not plain triads. Added notes give the open, shimmering sound:

| Chord | Notes in the loops | Equivalent |
|---|---|---|
| C major | C D E G A | C6/9, the major pentatonic scale |
| C minor | C D E♭ G B♭ | Cm9 |

The "6" in the table is the major sixth over a major chord and the minor seventh
over a minor one. Neither makes a semitone clash with the root.

### Entries

The parts fade in one at a time: strings at once, then piano after 6 seconds, bass
after 13, and choir and brass after 19. The last is at full strength at 25 seconds.

### The bloom

The held choir follows its own slow wave, *bloom*, from 0 to 1. Each threshold adds
a voice:

| Bloom | Voice added | Sound |
|---|---|---|
| 0 | Root | One note |
| 0.20 | Fifth | Open and hollow |
| 0.40 | Third | Major or minor at last |
| 0.60 | Low root | Depth |
| 0.78 | Root an octave up | Brightness |
| 0.90 | Fifth above that | The full width |

Bloom is the sum of two waves, 42 and 59 seconds long. Their ratio is √2, which is
not a fraction, so the combined wave never repeats. It also ignores the chords. A
change may come at the crest, in a trough or halfway up, and it feels carried along
instead of switched.

With `pulse`, the piano opens the same way, from one repeated note to four.

### The late bass

When the chord changes, the bass waits one quarter note before it follows. For that
moment the old root sounds under the new chord:

| Move | What you hear for one beat |
|---|---|
| P, either way | Nothing unusual; the root is the same |
| L from minor, R from major | The new chord in inversion, such as A♭ over C |
| L from major | A major seventh: Em over C is Cmaj7 |
| R from minor | A minor seventh: E♭ over C is Cm7 |

It blurs the seam between chords, as a piano's pedal does.

### The ceiling

Loud notes are softened and quiet ones raised, so that no accent jumps out. Accents
remain audible, but the texture stays even.

▶ [Hear it](https://john-schreiber.github.io/infinite-glass/#source=golden&freedom=varied&style=adams&beat=none&lead=piano)

## 10. Beats

### wood

The woodblocks and claves don't keep time for the piano. They show its structure:

- **Claves** mark the start of each rhythmic cycle.
- **The high woodblock** marks the other cells (not in `additive`).
- **The low woodblock** runs a steady four against everything, or a loop of seven in
  `additive`.
- **The tom** adds weight every 12 eighths from load 0.55.
- **The shaker** fills the offbeats from load 0.35.

The woodblocks are tuned: the low one plays the chord's root and the high one its
fifth.

In `adams` the cells are 3+3+2, four times over. This is the *tresillo*, a rhythm
found in much Cuban and African-derived music. Here it supplies syncopation that the
loops lack.

### moroder

This borrows from disco. The kick lands on every quarter note, the hi-hat between
kicks, and the clap on beats 2 and 4. The synth bass replaces the normal bass:

```text
Sixteenths   1 2 3 4 5 6 7 8
Bass         R R 8 R 5 R 8 5      (8 is the root an octave up)
```

The kick gives a regular bar of four, while the piano's cells of 3, 4, 5 and 6 carry
on as before. Minimalism and disco fit together because both rest on an unbroken
pulse and slow change.

The synth arpeggio climbs and falls through an octave in a loop of six sixteenths,
against the sixteen of the bar. It returns to the same place every three bars, though
its accents stay with the beat. From load 0.5 a busier, wider loop of twelve takes over.

▶ [Hear it](https://john-schreiber.github.io/infinite-glass/#source=glass&freedom=strict&style=glass&beat=moroder&lead=organ)

### none

No percussion. The cells are then marked by the lead's accents alone, which makes
them harder to count and the music calmer.

## 11. Leads and the ensemble

**`piano`** plays the arpeggio.

**`pulse`** repeats the chord in even eighths instead. With the arpeggio gone,
the lead has only harmony and accents left. Extra notes are played more softly, so that
a full chord isn't louder than one note.

**`organ`** plays the arpeggio on an organ. Unless the beat is `moroder`, an ensemble
gathers behind it:

| From load | Part | Role |
|---|---|---|
| 0.30 | Strings | Rock through the chord: 0 2 1 2 |
| 0.40 | Brass | Hold the chord an octave lower, for weight |
| 0.60 | Choir | Hold all four notes |

On a real organ, pressing a key harder doesn't make it louder. An organist builds a
crescendo by adding stops, and this does the same by adding instruments. In
`adams`, the ensemble is replaced by that style's own choir and strings.

With `moroder` only the brass joins, from load 0.5 and at normal pitch. The low notes
belong to the synth bass and kick.

## 12. Tuning

A piano divides the octave into twelve equal steps. This lets it play in every key,
but only octaves are exact. Singers tend towards simple frequency ratios, which sound
still, without beating:

| Interval | Pure ratio | Equal steps | Pure | Difference |
|---|---|---|---|---|
| Minor third | 6:5 | 300 cents | 315.6 | +15.6 |
| Major third | 5:4 | 400 cents | 386.3 | −13.7 |
| Fifth | 3:2 | 700 cents | 702.0 | +2.0 |

A cent is a hundredth of a semitone.

In `adams`, held choir notes start at the piano's pitch and glide towards the pure
interval, covering most of the distance in a quarter of a second and nearly all of it
within a second. How far they go depends on bloom: the wider the choir, the purer its
chords, and only at the crest are they fully pure. The roots never shift.

Strings and piano stay in equal steps. The slight disagreement between them and the
choir gives a live shimmer, as when real singers join a piano.

Pure intervals are measured from each chord's own root. A note that two chords share
may therefore need a small correction when the chord changes: over Cm, E♭ is a pure
minor third, and over A♭ it is a pure fifth. It glides from one to the other without
being struck again.

Surge and the browser version always do this. Over MIDI it is optional, because the
synth has to bend each note separately.

## 13. Sources: where the numbers come from

Whenever a chord ends, the source answers four questions:

| Question | Used by |
|---|---|
| How intense next? | Every freedom |
| Which arpeggio shape? | Every freedom, except that `adams` and `pulse` have none |
| How many cycles per chord? | `varied` and `free` |
| Which move: P, L or R? | `free`; `varied` uses it to choose trips |

| Source | Intensity | Repeats? |
|---|---|---|
| `glass` | One arch per eight chords | Yes |
| `thue-morse` | Steps between eight levels | Never |
| `golden` | A smooth wave of 77 beats | Never |
| `lorenz` | Orbits of about 60 beats, then sudden swings | Not in practice |
| `ecc` | Restless jumps | Never |
| `zeta` | Uneven, but never crowded | Never |
| `computer` | Your CPU use | Live |

"Never" is about the source's numbers. With `strict`, the chords still loop, and the
intensity and shapes above them don't.

### Why not random numbers?

Random choices have no shape. They cluster, they forget, and after a while they all
sound alike. These sequences lie between a loop and chance: each has a structure you
can half hear, yet it can't be predicted by ear.

### thue-morse: patterns inside patterns

Count in binary and note whether each number has an even or odd number of ones:

```text
0 1 1 0 1 0 0 1 1 0 0 1 0 1 1 0 …
```

This is the Thue–Morse sequence. The first 2, 4, 8, 16 … numbers are always followed
by the same numbers inverted, and no block ever occurs three times in a row. So there
is always some repetition, but never a rut.

Three copies of it, running at different speeds, are added up to give the intensity.
The moves come from the same idea in base 3: add a number's ternary digits and take
the remainder after dividing by 3.

### golden: as even as possible

Go round a circle in steps of 0.618… of a turn, the golden ratio. You never land on
the same point twice, and the points always stay well spread. Sunflowers place their
seeds this way. Split the circle into thirds for L, R and P, and the three moves turn
up almost equally often, in an order that never repeats.

Intensity is a smooth wave that takes about 77 beats, or 38 seconds at 122 bpm. Its
length comes from √2 and bears no simple relation to the chords. `golden` is the most
even-tempered of the sources.

### lorenz: weather

Edward Lorenz's three equations are a much simplified model of rising warm air. The
state circles one centre for a while, then flips to the other without warning:

- The height gives the intensity, so it rises and falls about once every 60 beats.
- The side gives the move: L on one, R on the other, and P when crossing between.

The moves are therefore linked to the motion. While the state stays on one side, the
source keeps asking for the same move, and the rule against repeats alternates it
with one neighbour.

### ecc: a walk on an elliptic curve

Points on the curve y² + y = x³ − 7x + 6 can be added to one another, and the result
is again a point on the curve. This one has three independent starting points: no
combination of them, other than none at all, leads back to zero.

The program adds the first every 3 beats, the second every 4 and the third every 5.
That is a 3:4:5 polyrhythm, and since all the counts only grow, the walk can never
return to a point. The point's position around the curve gives the move and the
arpeggio shape, and its x coordinate gives the intensity.

Written as fractions, the points would soon need thousands of digits. But each also
corresponds to an angle, and adding points is the same as adding angles. So the
program stores only an angle, and which of the curve's two separate pieces the point
is on.

### zeta: the rhythm of the primes

The Riemann[^riemann] zeta function reaches zero at infinitely many points on one
vertical line. The Riemann hypothesis says that all its non-trivial zeros lie there. It
was open from 1859 until a computer-checked proof was announced in November 2026. The
heights of the first few are:

```text
14.13   21.02   25.01   30.42   32.94   37.59   40.92 …
```

They look irregular, but they keep their distance. Two zeros are rarely very close or
very far apart, and the gaps follow the same statistics as the energy levels of heavy
atoms. This makes them a natural middle ground between a steady beat and pure chance.

Each chord is one zero, and the walk climbs the line:

- **The gap** since the last zero sets the chord's length: narrow, medium or wide gives
  2, 3 or 4 cycles.
- **The peak** the function reached in between sets the intensity. Wide gaps leave room
  for high peaks, so long chords tend to be the intense ones.
- **The primes 2 and 3** set the move and the arpeggio shape. The zeros encode how the
  primes are spread. If each prime is a wave along the line, the program looks at where
  the zero falls on the waves of 2 and 3.

That last link is audible in principle. Zeros avoid the crests of the primes' waves, so
the moves aren't quite equally common. Over the first 20,000 zeros, R comes up 36% of
the time, and L and P 32% each.

The zeros are calculated as the music goes, not read from a table. Another seed starts
higher up the line.

### glass and computer

`glass` follows the original progression with one arch of intensity. `computer` does
the same but takes the intensity from your processor, so you can hear your machine
work. The browser version leaves it out.

### How they compare

From a run of 600 chords each with `free`, in the `glass` style at 122 bpm:

| Source | Typical range of load | Average chord | All 24 chords heard after |
|---|---|---|---|
| `golden` | 0.15 to 0.85 | 12.6 s | 78 changes |
| `lorenz` | 0.21 to 0.69 | 13.7 s | 58 |
| `ecc` | 0.13 to 0.92 | 13.9 s | 88 |
| `zeta` | 0.19 to 0.75 | 14.9 s | 37 |
| `thue-morse` | 0.07 to 0.95 | 15.2 s | 45 |

The range leaves out the lowest and highest 5%. Another seed gives other numbers.

## 14. The presets explained

These are named after pieces whose techniques they borrow. They don't quote them.

| Preset | Settings | What to listen for |
|---|---|---|
| **Pruit Igoe** | `glass`, `strict`, organ, no beat | The dark ensemble gathers once per loop, around Am |
| **Harmonium** | `adams`, `golden`, `varied`, pulse | One repeated note opens into a chord, with the choir behind it |
| **Shaker Loops** | `adams`, `thue-morse`, `varied`, piano | Loops of 7 and 11 sliding past each other |
| **Two Pages** | `additive`, `lorenz`, `strict`, organ | Notes added and taken away, over a fixed progression |
| **Another Look** | `additive`, `golden`, `varied`, organ | The same process, now tied to swells: the choir enters about every 34 seconds, as the figure grows |
| **Elliptic** | `glass`, `ecc`, `free`, piano | No home chord at all |
| **Glass meets Moroder** | `glass`, `strict`, organ, disco beat | Cells of 3 to 6 against a steady four |
| **Adams at the disco** | `adams`, `golden`, `varied`, pulse, disco beat | The slow choir over a fast beat |

*Two Pages* and *Another Look* make a good pair. In Glass's early pieces, rhythm
changes and harmony mostly stands still. *Another Look at Harmony* brought chord changes back and
joined them to the additive process.

## 15. synth.py: music that can't go wrong

The children's instrument solves a different problem: whatever is pressed, it should
sound good. It doesn't use the chords above.

**The scale** is C major pentatonic: C D E G A. It has no semitones, so nothing can
clash harshly.

**The tuning** is pure, not equal: D is 9/8 of C, E is 5/4, G is 3/2 and A is 5/3.
That leaves one trap. D to A should be a fifth, 3:2, but in this tuning it is 40:27,
which sounds sour.

**The rule** is that two notes may sound together only if both sides of their frequency
ratio are 1, 3 or 5, leaving out factors of 2. So 8:5 passes and 9:8 doesn't. This
allows octaves, fifths, fourths, thirds and sixths. It forbids seconds, sevenths and
that sour fifth. If a second finger would break the rule, it gets the nearest note
that doesn't.

**The bass** moves between C, A and G and chooses whichever suits the notes being
held, so the child leads and the harmony follows.

## 16. Where the ideas come from

**The moves** go back to Hugo Riemann in the 19th century. David Lewin recast them as
transformations in the 1980s, and Brian Hyer, Richard Cohn and others developed them
into *neo-Riemannian theory*. The note map is older: Leonhard Euler published one in
1739.

**The music:**

| Piece | Year | What is borrowed |
|---|---|---|
| Philip Glass, *Two Pages* | 1968 | Adding and removing one note at a time |
| Glass, *Music in Twelve Parts* | 1971–74 | Layers with different cycles |
| Glass, *Another Look at Harmony* | from 1975 | Chord changes joined to additive rhythm |
| Glass, *Koyaanisqatsi* ("Pruit Igoe") | 1982 | Dark organ, low brass and choir that pile up |
| John Adams, *Shaker Loops* | 1978 | Loops of different lengths in the strings |
| Adams, *Harmonium* | 1980–81 | A choir that opens from one repeated note |
| Adams, *Nixon in China* | 1987 | The chorus as a rhythm section |
| Donna Summer and Giorgio Moroder, "I Feel Love" | 1977 | Sixteenth-note synth bass over a steady kick |

**To read further:**

- Wikipedia, [Neo-Riemannian theory](https://en.wikipedia.org/wiki/Neo-Riemannian_theory), a good place to start.
- Richard Cohn, *Audacious Euphony* (2012), on chords that move by small steps.
- David Lewin, *Generalized Musical Intervals and Transformations* (1987); demanding.
- Robert Fink, *Repeating Ourselves* (2005), on minimalism and disco.
- Keith Potter, *Four Musical Minimalists* (2000), on Glass's early methods.

**In the code**, [composer.py](../glass/composer.py) holds sections 2 to 11 and
[sources.py](../glass/sources.py) section 13.

## Glossary

| Term | Meaning |
|---|---|
| Additive rhythm | Rhythm built by joining groups of unequal length |
| Arpeggio | A chord played one note at a time |
| Bloom | The slow wave that opens and closes the choir in `adams` |
| Cell | A group of 3 to 8 eighth notes with an accent on the first |
| Cent | A hundredth of a semitone |
| Contour | The order in which an arpeggio visits the chord's notes |
| Equal temperament | The octave split into twelve equal steps, as on a piano |
| Eighth note | Half a beat; the smallest step of the lead part |
| Fifth | Seven semitones, such as C to G |
| Inversion | A chord with a note other than its root at the bottom |
| Just intonation | Tuning by simple frequency ratios |
| Load | Intensity, from 0 to 1 |
| Polyrhythm | Two or more pulses at once, such as 3 against 2 |
| Register | How high or low something is played |
| Rhythmic cycle | One pass through the list of cells |
| Root | The note a chord is named after |
| Third | Three semitones (minor) or four (major) |
| Tonnetz | A map of notes on which triads are triangles |
| Triad | A chord of three notes: root, third and fifth |
| Voicing | Which octave each note of a chord is played in |

[^riemann]: Bernhard. The chord moves are Hugo's. No relation, until now.
