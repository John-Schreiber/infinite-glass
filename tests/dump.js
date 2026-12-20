// Plays the browser composer through the runs given on stdin and prints what
// it did, one line of JSON per run. test_parity.py compares that with Python.
// With the argument "midi", prints its MIDI messages instead.

const { Composer, Control } = require("../web/composer.js");
const { Translator } = require("../web/midi.js");

function act(control, [kind, ...args]) {
  if (kind === "set") Object.assign(control, args[0]);
  else if (kind === "op") control.queueOp(args[0]);
  else if (kind === "hit") control.hit(...args);
  else if (kind === "mute") control.muted = new Set(args[0]);
  else if (kind === "level") control.setLevel(...args);
  else if (kind === "override") control.override(...args);
  else control.release(args[0]);
}

/** Everything one run sends, as lists of bytes. */
function* messages(composer, steps, script, tuning) {
  const { control } = composer;
  const translator = new Translator(control, tuning);
  yield* translator.setup();
  for (let step = 0; step < steps; step++) {
    for (const action of script[step] ?? []) act(control, action);
    const events = composer.nextStep();
    yield* translator.volumes(composer.gains());
    for (const event of events) yield* translator.messages(event);
    yield* translator.glide();
  }
  yield* translator.silence();
  yield* translator.restore();
}

for (const { settings, seed, steps, script, tuning } of JSON.parse(require("fs").readFileSync(0, "utf8"))) {
  const control = new Control(settings);
  const composer = new Composer(control, seed);
  if (process.argv[2] === "midi") {
    console.log(JSON.stringify([...messages(composer, steps, script, tuning)]));
    continue;
  }
  const played = [];
  for (let step = 0; step < steps; step++) {
    for (const action of script[step] ?? []) act(control, action);
    const events = composer.nextStep().map((e) => [e.at, e.kind, e.part, e.note, e.velocity, e.cents]);
    const { lengths, load, bpm } = composer;
    played.push([events, lengths, composer.upcoming(9), load, bpm, composer.bloom(), composer.gains()]);
  }
  console.log(JSON.stringify(played));
}
