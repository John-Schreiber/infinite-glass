"""The Textual screen: settings, what is playing, and a mixer.

Settings are written straight to the Control object. Ten times a second the
screen looks at the engine, composer and control and redraws only what changed,
so a setting that arrives over UDP shows up like any other.
"""

from __future__ import annotations

import math
import time
from collections import deque

from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.markup import escape
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, Footer, Input, OptionList, Select, Static

from .composer import chord_name
from .control import CHOICES, DEFAULT_TTL

LABELS = {  # where capitalizing the name is not enough
    "ecc": "Elliptic curve",
    "zeta": "Zeta zeros",
    "thue-morse": "Thue-Morse",
    "golden": "Golden ratio",
    "computer": "Computer (CPU)",
    "wood": "Woodblock",
    "pulse": "Piano pulse",
}
# What you will hear. Where web/app.js has a text too, it is the same one.
# If a line has no room for all of it, it shows the first sentence.
BLURBS = {
    "source": {
        "glass": "The original eight chords. They swell in the middle and calm down on the way home.",
        "ecc": "A walk along an elliptic curve that never lands on the same point twice.",
        "zeta": "Zeros of the Riemann zeta function. The wider the gap, the longer and stronger the chord.",
        "thue-morse": "Sums of digits: patterns inside patterns that never settle into a loop.",
        "golden": "Steps of the golden ratio: evenly spread changes that never repeat.",
        "lorenz": "A simple weather model: calm stretches, then sudden swings.",
        "computer": "Follows how hard your computer is working: a busy CPU makes busier music.",
    },
    "freedom": {
        "strict": "The same eight chord moves every time, always ending on the home chord.",
        "varied": "The eight moves, with detours to nearby keys and back.",
        "free": "The source picks every chord, so the music can drift into any key.",
    },
    "style": {
        "glass": "Broken chords in groups of three, four, five and six notes.",
        "additive": "One pattern that grows or shrinks by a note each time.",
        "adams": "Loops of different lengths slide past each other while a choir swells."
        " Parts join over 25 seconds.",
    },
    "beat": {
        "wood": "Claves and woodblocks tick along. Shaker and tom join as it gets more intense.",
        "moroder": "Disco kick, hi-hat and claps, a fast synth bass and a climbing arpeggio.",
        "none": "No percussion, just the other instruments.",
    },
    "lead": {
        "piano": "A piano plays the fast notes.",
        "pulse": "The piano repeats the chord in steady eighth notes."
        " In Adams it opens from one note with the choir.",
        "organ": "Dark organ; strings, low brass and choir gather as it builds."
        " With Moroder, only brass.",
    },
}
HELP = """\
[b]Load[/b]
How intense the music is, from 0 to 1. More load brings louder notes and more \
instruments. The source sets it; the bars on the right are its recent history.

[b]Cells[/b]
How the eighth notes are grouped: 3+3+4 is two groups of three, then one of \
four. The lit group is playing now.

[b]Chords[/b]
The last few, the one playing now (lit), and the next ones if they are known. \
Each move keeps two of the three notes and shifts the other. From C, there are \
three such moves: P to Cm, L to Em and R to Am.

[b]Parts[/b]
Not every part plays all the time. Adams never uses the pad, for example, and \
Moroder has a synth bass in place of the usual one.

[b]Keys[/b]
1-9, 0        Pick a part; [ and ] go to the one before or after
Up, Down      Its volume, also + and -
M, S          Mute or solo it
P             Change its patch, which is its sound
R             Reset all volumes
Space         Pause
E             Presets: use one, or save the present sound
O F Y B L     Choose source, freedom, style, beat or lead
, and .       Slower or faster; A for automatic tempo
H             Switch between Glass, strict and Elliptic curve, free
Tab, Enter    Go to a selector or button, and use it
Q, Ctrl+C     Quit""".replace("[ and ]", r"\[ and ]")
# This letter opens the selector, and is underlined in its label
SELECTORS = {"source": "o", "freedom": "f", "style": "y", "beat": "b", "lead": "l"}
LOWEST, HIGHEST = -40, 24  # dB, as in Control.set_level
METER_FLOOR = -48  # dB
METER_FALL = 3  # dB per tick
MOST_PATCHES = 300  # listed at once; drawing thousands would feel slow
BARS = "▁▂▃▄▅▆▇█"


def name_of(value: str) -> str:
    return LABELS.get(value, value.capitalize())


def clean(text: str, width: int) -> str:
    """Text from other programs, with nothing in it that could upset a terminal."""
    text = "".join(c if c.isprintable() else "?" for c in text)
    return text if len(text) <= width else text[: width - 1] + "…"


def clock(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


class Line(Static):
    """A line of text that is redrawn only when the text changes."""

    shown = ""

    def show(self, text: str, layout: bool = False) -> None:
        if text != self.shown:
            self.shown = text
            self.update(text, layout=layout)


class Choice(Select, inherit_bindings=False):
    """A drop-down that leaves the arrows and Space alone until it is open."""

    BINDINGS = [Binding("enter", "show_overlay", "Choose", show=False)]


class Fader(Widget):
    db = reactive(0.0)

    def cell(self, db: float) -> int:
        share = (db - LOWEST) / (HIGHEST - LOWEST)
        return round(share * max(0, self.size.width - 1))

    def render(self) -> Content:
        knob, zero = self.cell(self.db), self.cell(0)
        rail = ["━"] * knob + ["●"] + ["─"] * (self.size.width - knob - 1)
        if zero != knob:
            rail[zero] = "┿" if zero < knob else "┼"
        text = "".join(rail)
        return Content.assemble(
            (text[:knob], "$primary"), (text[knob], "bold"), (text[knob + 1 :], "dim")
        )

    def drag_to(self, x: int) -> None:
        x = max(0, min(self.size.width - 1, x))
        db = LOWEST + x / max(1, self.size.width - 1) * (HIGHEST - LOWEST)
        self.set_db(0 if x == self.cell(0) else round(db))

    def set_db(self, db: float) -> None:
        if db != self.db:
            self.app.set_level(self.parent.part, db)

    def on_mouse_down(self, event: events.MouseDown) -> None:
        if event.button == 1:
            self.capture_mouse()
            self.drag_to(event.x)

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self.app.mouse_captured is self:
            self.drag_to(event.x)

    def on_mouse_up(self) -> None:
        self.release_mouse()

    def on_mouse_scroll_up(self, event: events.MouseScrollUp) -> None:
        event.stop()
        self.set_db(min(HIGHEST, self.db + 1))

    def on_mouse_scroll_down(self, event: events.MouseScrollDown) -> None:
        event.stop()
        self.set_db(max(LOWEST, self.db - 1))


class Meter(Widget):
    """Jumps up with the sound and falls back slowly."""

    lit = reactive(0)  # cells
    db = float(METER_FLOOR)

    def feed(self, peak: float) -> None:
        now = 20 * math.log10(peak) if peak > 0 else METER_FLOOR
        self.db = max(METER_FLOOR, now, self.db - METER_FALL)
        share = min(1.0, 1 - self.db / METER_FLOOR)
        self.lit = math.ceil(share * self.size.width)

    def render(self) -> Content:
        width, bar = self.size.width, "▆" * self.lit
        amber, red = (round(width * (1 - db / METER_FLOOR)) for db in (-12, -3))
        return Content.assemble(
            (bar[:amber], "$success"), (bar[amber:red], "$warning"), (bar[red:], "$error")
        )


class Row(Horizontal):
    """One part in the mixer."""

    def __init__(self, number: int, part: str) -> None:
        super().__init__(id=f"row-{part}")
        self.number, self.part = number, part
        self.fader, self.meter, self.level = Fader(), Meter(), Line(classes="db")
        self.patch = Line(classes="patch", markup=False)

    def compose(self) -> ComposeResult:
        yield Static(f"{self.number:>2} {self.part}", classes="part")
        yield self.patch
        yield self.fader
        yield self.level
        yield Static(" M ", classes="mute")
        yield Static(" S ", classes="solo")
        yield self.meter

    def sync(self, control, patches, peak: float) -> None:
        if patches:
            self.patch.show(clean(patches.current(self.part).rpartition("/")[2], 60))
        self.fader.db = db = control.levels[self.part]
        self.level.show(f"{round(db, 1):+g} dB" if db else "0 dB")
        self.set_class(self.part in control.muted, "muted")
        self.set_class(self.part in control.solo, "soloed")
        self.set_class(control.gain(self.part) == 0, "silent")
        self.meter.feed(peak)

    def on_mouse_down(self) -> None:
        self.app.pick(self.number - 1)

    @on(events.Click, ".mute")
    def mute(self) -> None:
        self.app.action_mute()

    @on(events.Click, ".solo")
    def solo(self) -> None:
        self.app.action_solo()

    @on(events.Click, ".patch")
    def choose_patch(self) -> None:
        self.app.action_patch()


class Box(ModalScreen):
    """A box over the main screen. Esc, its button or a click outside closes it."""

    BINDINGS = [Binding("escape", "close", "Close")]

    @on(Button.Pressed)
    def press(self, event: Button.Pressed) -> None:
        event.stop()
        getattr(self, f"action_{event.button.id}")()

    def action_close(self) -> None:
        self.dismiss(None)

    def on_click(self, event: events.Click) -> None:
        if event.widget is self:
            self.action_close()


class Help(Box):
    AUTO_FOCUS = "VerticalScroll"
    BINDINGS = [Binding("question_mark", "close", "Close", show=False)]

    def compose(self) -> ComposeResult:
        with Vertical(classes="box"):
            with VerticalScroll():
                yield Static(HELP)
            with Horizontal(classes="keys"):
                yield Static("↑↓ Scroll   Esc: close")
                yield Button("Close", id="close", compact=True)


class Ask(Box):
    """A yes or no question, or with a text to start from, a question for a text."""

    AUTO_FOCUS = "Input, #yes"

    def __init__(self, question: str, yes: str, text: str | None = None) -> None:
        super().__init__()
        self.question, self.yes, self.text = question, yes, text

    def compose(self) -> ComposeResult:
        with Vertical(classes="box small"):
            yield Static(self.question, markup=False, classes="heading")
            if self.text is not None:
                yield Input(self.text, max_length=40, compact=True)
            with Horizontal(classes="keys"):
                yield Button(self.yes, id="yes", compact=True)
                yield Button("Cancel", id="close", compact=True)

    @on(Input.Submitted)
    def action_yes(self) -> None:
        self.dismiss(True if self.text is None else self.query_one(Input).value.strip())


class Picker(Box):
    """A list to try things from while the music plays."""

    BINDINGS = [
        Binding("up", "move('cursor_up')"),
        Binding("down", "move('cursor_down')"),
        Binding("pageup", "move('page_up')"),
        Binding("pagedown", "move('page_down')"),
    ]

    listed: list[str | None] = []  # None: the default
    current: str | None = None

    def on_mount(self) -> None:
        self.list = self.query_one(OptionList)
        self.heading, self.found = self.query_one(".heading"), self.query_one("#found")
        self.begin()
        self.call_after_refresh(self.list.scroll_to_highlight)

    def label(self, name: str | None) -> str:
        return ("● " if name == self.current else "  ") + self.describe(name)

    def say(self, text: str, error: bool = False) -> None:
        self.found.show(text, layout=True)  # an error can take several lines
        self.found.set_class(error, "error")

    def attempt(self, done: str, action, *args) -> None:
        try:
            action(*args)
        except (ValueError, RuntimeError, OSError) as error:
            lines = [clean(line, 200) for line in str(error).splitlines()]
            self.say("\n".join(lines) or type(error).__name__, error=True)
        else:
            self.say(done)

    def action_move(self, how: str) -> None:
        getattr(self.list, f"action_{how}")()

    @on(OptionList.OptionSelected)
    def selected(self, event: OptionList.OptionSelected) -> None:
        self.say("Loading…")  # that blocks, so let this be drawn first
        self.call_after_refresh(self.load, self.listed[event.option_index])

    def load(self, name: str | None) -> None:
        """Must stay on the main thread, where Surge lives."""
        self.attempt("Loaded. It starts with the next cycle.", self.use, name)
        self.used()
        self.app.tick()


class PatchPicker(Picker):
    AUTO_FOCUS = "Input"

    def __init__(self, patches, part: str) -> None:
        super().__init__()
        self.patches, self.part = patches, part
        self.names = [(name, name.lower()) for name in patches.names]
        self.current = patches.current(part)

    def compose(self) -> ComposeResult:
        with Vertical(classes="box"):
            yield Line(classes="heading", markup=False)
            yield Input(placeholder="Search", compact=True, select_on_focus=False)
            yield OptionList(compact=True, markup=False)
            yield Line(id="found", markup=False)
            with Horizontal(classes="keys"):
                yield Static("↑↓ Move   Enter or click: load   Esc: close")
                yield Button("Close", id="close", compact=True)

    def begin(self) -> None:
        self.list.can_focus = self.query_one(Button).can_focus = False  # keep typing
        self.filter("")
        self.name_current()

    def name_current(self) -> None:
        name = clean(self.current.rpartition("/")[2], 60)
        self.heading.show(f"Patch for {self.part}: {name}")

    def describe(self, name: str | None) -> str:
        if name is None:
            return "Default (the built-in sound)"
        text = clean(name.removeprefix("patches_"), 500)
        room = max(20, self.app.size.width - 16)
        return text if len(text) <= room else "…" + text[1 - room :]  # the end says most

    @on(Input.Changed)
    def typed(self, event: Input.Changed) -> None:
        self.filter(event.value)

    def filter(self, query: str) -> None:
        words = query.lower().split()
        matches = [n for n, text in self.names if all(word in text for word in words)]
        at = matches.index(self.current) if self.current in matches else 0
        first = max(0, min(at - MOST_PATCHES // 2, len(matches) - MOST_PATCHES))
        self.listed = matches[first : first + MOST_PATCHES]
        if all(word in "default" for word in words):
            self.listed.insert(0, None)
        self.list.set_options(self.label(name) for name in self.listed)
        if self.listed:
            mark = not words and self.current in self.listed
            self.list.highlighted = self.listed.index(self.current) if mark else 0
        more = ". Type to see others" if len(matches) > MOST_PATCHES else ""
        self.say(f"{min(len(matches), MOST_PATCHES)} of {len(self.names)} patches{more}")

    @on(Input.Submitted)
    def entered(self) -> None:
        self.list.action_select()

    def use(self, name: str | None) -> None:
        self.patches.choose(self.part, name)

    def used(self) -> None:
        before, self.current = self.current, self.patches.current(self.part)
        for changed in {before, self.current}.intersection(self.listed):
            index = self.listed.index(changed)
            self.list.replace_option_prompt_at_index(index, self.label(changed))
        self.name_current()


class PresetPicker(Picker):
    AUTO_FOCUS = "OptionList"

    BINDINGS = [
        Binding("s,S", "save", "Save as"),
        Binding("d,D", "defaults", "Save as defaults"),
    ]

    def __init__(self, presets) -> None:
        super().__init__()
        self.presets = presets

    def compose(self) -> ComposeResult:
        with Vertical(classes="box"):
            yield Line("Presets", classes="heading")
            yield OptionList(compact=True, markup=False)
            yield Static(id="summary", markup=False)
            yield Line(id="found", markup=False)
            with Horizontal(classes="keys"):
                yield Button("[u]S[/u]ave as…", id="save", compact=True)
                yield Button("Save as [u]d[/u]efaults", id="defaults", compact=True)
                yield Static("Enter or click: use")
                yield Button("Close", id="close", compact=True)

    def begin(self) -> None:
        self.used()
        self.list.highlighted = self.listed.index(self.current)

    def used(self) -> None:
        """Show the list again; the file may have changed too."""
        at = self.list.highlighted
        self.listed, self.current = (
            [None, *self.presets.names],
            self.presets.current or None,
        )
        self.list.set_options(self.label(name) for name in self.listed)
        if at is not None:
            self.list.highlighted = min(at, len(self.listed) - 1)

    def describe(self, name: str | None) -> str:
        return "Defaults" if name is None else clean(name, 60)

    @on(OptionList.OptionHighlighted)
    def summarize(self, event: OptionList.OptionHighlighted) -> None:
        options = self.presets.settings.resolve(self.listed[event.option_index])
        style, beat, lead, source = (
            name_of(options[key]) for key in ("style", "beat", "lead", "source")
        )
        words = [f"{style} style", "no beat" if beat == "None" else f"{beat} beat"]
        words += [f"{lead} lead", f"{source} source, {options['freedom']}"]
        if options["bpm"]:
            words.append(f"{options['bpm']:g} bpm")
        if options["patches"]:
            words.append(f"patches for {', '.join(options['patches'])}")
        if options.get("levels"):
            words.append("its own volumes")
        self.query_one("#summary", Static).update(" · ".join(words))

    def use(self, name: str | None) -> None:
        self.presets.use(name)

    def action_save(self) -> None:
        ask = Ask(
            "Save the present sound as a preset called:", "Save", self.presets.current
        )
        self.app.push_screen(ask, self.save)

    def save(self, name: str | None) -> None:
        def keep(sure: bool | None) -> None:
            if sure:
                self.attempt("Saved.", self.presets.save, name)
                self.used()
                self.app.tick()

        if name in self.presets.names:
            self.app.push_screen(Ask(f"Replace the preset {name}?", "Replace"), keep)
        else:
            keep(name is not None)

    def action_defaults(self) -> None:
        def keep(sure: bool | None) -> None:
            if sure:
                done = "Saved. The program will start like this."
                self.attempt(done, self.presets.save_defaults)
                self.used()

        question = (
            "Replace the defaults, which the program starts with, by the present sound?"
        )
        self.app.push_screen(Ask(question, "Replace"), keep)


class GlassApp(App):
    TITLE = "Infinite Glass"
    ENABLE_COMMAND_PALETTE = False
    AUTO_FOCUS = None
    VERTICAL_BREAKPOINTS = [(0, "-short"), (32, "-tall")]
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (100, "-wide")]

    CSS = """
    Screen { padding: 0 1; }
    Screen.-tall .gap { margin-bottom: 1; }
    Line { height: 1; text-wrap: nowrap; text-overflow: ellipsis; }
    #title { background: $primary 25%; padding: 0 1; }
    #error { display: none; color: $error; text-style: bold; }
    #error.-on { display: block; }

    #blurb { padding: 0 1; }
    .info { display: none; color: $text-muted; }
    Screen.-tall.-wide .info { display: block; }

    .settings { height: 1; }
    .label { width: 8; color: $text-muted; }
    .label.-described { color: $text; text-style: bold; }
    Choice { width: 17; margin-right: 1; }
    Choice > SelectOverlay { width: 22; }
    Choice:focus > SelectCurrent { background: $primary 40%; }
    Button { margin-right: 1; min-width: 3; width: auto; }
    #tempo { width: 5; text-align: center; }
    .settings Button { margin: 0; padding: 0; line-pad: 1; }
    #auto { margin-left: 1; }
    #auto.-on { background: $primary; color: $text; text-style: bold; }

    #mixer { height: 1fr; }
    Row { height: 1; }
    Row.picked { background: $primary 25%; }
    Row.silent .part, Row.silent .patch, Row.silent Fader, Row.silent .db { opacity: 50%; }
    .part { width: 13; }
    .patch { display: none; width: 20; margin-right: 1; color: $text-muted; }
    .patch:hover { background: $foreground 20%; }
    Screen.-wide #mixer.-patches .patch { display: block; }
    Row.picked .part { text-style: bold; }
    Fader { width: 2fr; height: 1; }
    Fader:hover { background: $foreground 10%; }
    .db { width: 9; text-align: right; margin-right: 1; }
    .mute, .solo { width: 3; margin-right: 1; background: $surface; color: $text-muted; }
    .mute:hover, .solo:hover { background: $foreground 20%; }
    Row.muted .mute { background: $error; color: $text; text-style: bold; }
    Row.soloed .solo { background: $warning; color: $text; text-style: bold; }
    Meter { width: 1fr; height: 1; background: $surface; margin-right: 1; }
    #buttons { height: 1; }

    Box { align: center middle; padding: 0; }
    .box { width: 90%; max-width: 100; height: 90%; background: $surface; padding: 1 2; }
    .box.small { width: 60; height: auto; border: round $primary; }
    .box > * { margin-bottom: 1; }
    .heading { text-style: bold; height: auto; }
    .box Input { background: $foreground 10%; padding: 0 1; }
    .box OptionList { height: 1fr; background: $surface; scrollbar-size-vertical: 1; }
    .box VerticalScroll { height: 1fr; scrollbar-size-vertical: 1; }
    #summary { height: 2; margin: 0; }
    #found { color: $text-muted; }
    #found.error { color: $error; height: auto; max-height: 5; text-wrap: wrap; }
    .box .keys { height: 1; margin: 0; }
    .keys Static { width: 1fr; color: $text-muted; }
    """

    BINDINGS = [
        Binding("1", "pick(0)", "Part", key_display="1-0"),
        *(Binding(str(n % 10), f"pick({n - 1})", show=False) for n in range(2, 11)),
        Binding("left_square_bracket,left", "step(-1)", "Previous part", show=False),
        Binding("right_square_bracket,right", "step(1)", "Next part", show=False),
        Binding("up,plus,equals_sign", "volume(1)", "Volume", key_display="↑↓"),
        Binding("down,minus", "volume(-1)", "Softer", show=False),
        Binding("m,M", "mute", "Mute", key_display="m"),
        Binding("s,S", "solo", "Solo", key_display="s"),
        Binding("p,P", "patch", "Patch", key_display="p"),
        Binding("e,E", "presets", "Presets", key_display="e"),
        Binding("r,R", "reset", "Reset", show=False),
        Binding("h,H", "toggle_ecc", "ECC", show=False),
        Binding("space", "pause", "Pause"),
        Binding("question_mark", "help", "Help", key_display="?"),
        Binding("q,Q", "quit", "Quit", key_display="q"),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
        *(
            Binding(f"{key},{key.upper()}", f"open('{name}')", name, show=False)
            for name, key in SELECTORS.items()
        ),
        Binding("comma,less_than_sign", "tempo(-2)", "Slower", show=False),
        Binding("full_stop,greater_than_sign", "tempo(2)", "Faster", show=False),
        Binding("a,A", "auto_tempo", "Automatic tempo", show=False),
    ]

    def __init__(self, engine, udp: str | None = None) -> None:
        super().__init__()
        self.engine, self.control, self.udp = engine, engine.control, udp
        self.patches = getattr(engine, "patches", None)
        self.presets = getattr(engine, "presets", None)
        self.rows = [Row(n, part) for n, part in enumerate(engine.voices, 1)]
        self.picked = 0
        self.settings = {key: getattr(self.control, key) for key in CHOICES}
        self.described = "style"  # the setting used or changed last
        self.chords: deque[str] = deque(maxlen=3)  # already played
        self.chord, self.chord_step = "", None
        self.loads: deque[float] = deque(maxlen=400)
        self.next_sample = 0.0

    def compose(self) -> ComposeResult:
        def selector(name: str) -> ComposeResult:
            label, at = name.capitalize(), name.index(SELECTORS[name])
            label = f"{label[:at]}[u]{label[at]}[/u]{label[at + 1 :]}"
            yield Static(label, classes="label", id=f"label-{name}")
            yield Choice(
                [(name_of(value), value) for value in CHOICES[name]],
                value=self.settings[name], allow_blank=False, compact=True, id=name,
            )  # fmt: skip

        yield Line(id="title")
        yield Line(id="blurb", markup=False)
        yield Line(id="error", markup=False)
        with Horizontal(classes="settings"):
            for name in ("source", "freedom", "style"):
                yield from selector(name)
        with Horizontal(classes="settings"):
            for name in ("beat", "lead"):
                yield from selector(name)
            yield Static("Tempo", classes="label")
            yield Button("-", id="slower", compact=True, tooltip="Slower (,)")
            yield Line(id="tempo")
            yield Button("+", id="faster", compact=True, tooltip="Faster (.)")
            yield Button("[u]A[/u]uto", id="auto", compact=True, tooltip="The style's own")
        for name in CHOICES:
            yield Line(id=f"info-{name}", classes="info", markup=False)
        yield Line(id="udp", classes="gap", markup=False)
        yield Line(id="harmony")
        yield Line(id="load", classes="gap")
        classes = "-patches" if self.patches else ""
        with VerticalScroll(id="mixer", classes=classes, can_focus=False):
            yield from self.rows
        with Horizontal(id="buttons"):
            yield Button("Pause", id="pause", compact=True)
            if self.patches:
                yield Button("Patch", id="patch", compact=True, tooltip="For this part")
            if self.presets:
                yield Button("Presets", id="presets", compact=True)
            yield Button("Reset levels", id="reset", compact=True)
            yield Button("Help", id="help", compact=True)
            yield Button("Quit", id="quit", compact=True)
        yield Footer(compact=True)

    def on_mount(self) -> None:
        self.lines = {line.id: line for line in self.query(Line) if line.id}
        self.choices = {choice.id: choice for choice in self.query(Choice)}
        self.labels = {name: self.query_one(f"#label-{name}") for name in CHOICES}
        self.auto = self.query_one("#auto")
        self.pause_button = self.query_one("#pause", Button)
        self.pick(0)
        self.set_interval(0.1, self.tick)
        self.call_after_refresh(self.tick)

    # Looking ---------------------------------------------------------------

    def tick(self) -> None:
        self._settings()
        self._blurbs()
        self._title()
        self._udp()
        self._harmony()
        self._load()
        sounding = self.control.playing and not self.engine.error
        for row in self.rows:
            peak = self.engine.peaks.get(row.part, 0) if sounding else 0
            row.sync(self.control, self.patches, peak)

    def _settings(self) -> None:
        """Show settings that something else changed."""
        for name, choice in self.choices.items():
            value = getattr(self.control, name)
            if value != self.settings[name] and not choice.expanded:
                self.settings[name], self.described = value, name
                with self.prevent(Select.Changed):
                    choice.value = value

    def _blurbs(self) -> None:
        """Say what each setting does, or the option being looked at in a list."""
        values, browsing = dict(self.settings), False
        for name, choice in self.choices.items():
            if choice.has_focus_within:
                self.described = name
            if choice.expanded:
                browsing = True
                at = choice.query_one(OptionList).highlighted
                values[name] = values[name] if at is None else CHOICES[name][at]

        def blurb(name: str, room: int) -> str:
            text = BLURBS[name].get(values[name], "")
            return text if len(text) <= room else text.partition(". ")[0].rstrip(".") + "."

        main = self.screen_stack[0]
        for name in CHOICES:
            line = self.lines[f"info-{name}"]
            line.show(f"{name.capitalize():<8}{blurb(name, main.size.width - 10)}")
            self.labels[name].set_class(name == self.described, "-described")
        # With room for all five lines, this one is only for an open list, which
        # covers them
        spare = main.has_class("-tall", "-wide") and not browsing
        self.lines["blurb"].show(
            "" if spare else blurb(self.described, main.size.width - 4)
        )

    def _title(self) -> None:
        engine, playing = self.engine, self.control.playing
        state = "■ stopped" if engine.error else "▶ playing" if playing else "‖ paused"
        bpm = f"{self.control.bpm or engine.composer.bpm:g}"
        title = f"[b]{self.TITLE}[/b]    {state}    {clock(engine.elapsed)}"
        if self.presets and self.presets.current:
            title += f"    {escape(clean(self.presets.current, 40))}"
        self.lines["title"].show(title)
        self.lines["tempo"].show(bpm)
        self.auto.set_class(self.control.bpm is None, "-on")
        label = "Pause" if playing else "Play"
        if str(self.pause_button.label) != label:
            self.pause_button.label = label
        if engine.error:
            self.lines["error"].show(f"Sound stopped: {clean(engine.error, 200)}")
        self.lines["error"].set_class(bool(engine.error), "-on")

    def _udp(self) -> None:
        control = self.control
        text = f"UDP     {self.udp or 'off'}"
        ago = time.monotonic() - control.last_time
        if ago < math.inf:
            dot = "●" if ago < DEFAULT_TTL else "○"
            since = f"{ago:.0f}s" if ago < 60 else clock(ago)
            text += f"   {dot} {clean(control.last_sender, 24)} {since} ago"
        elif self.udp:
            text += "   ○ listening"
        if control.dropped:
            text += f"   {control.dropped} dropped: {clean(control.last_error, 120)}"
        self.lines["udp"].show(text)

    def _harmony(self) -> None:
        composer = self.engine.composer
        step = composer.chord_step  # set after the chord, so read before it
        if step != self.chord_step:
            if self.chord:
                self.chords.append(self.chord)
            self.chord, self.chord_step = chord_name(composer.chord), step
        try:
            coming = composer.upcoming()
        except (RuntimeError, IndexError):  # it changed while we were reading
            return
        lit = "[b $text on $primary] {} [/]"
        chords = [f"[dim]{name}[/]" for name in self.chords]
        chords += [lit.format(self.chord), *(f"[dim]{name}[/]" for name in coming)]
        width = len(" → ".join([*self.chords, f" {self.chord} ", *coming]))
        cells = [str(n) for n in composer.lengths]
        if (group := composer.group) < len(cells):
            cells[group] = lit.format(cells[group])
        self.lines["harmony"].show(
            f"Chords  {' → '.join(chords)}{' ' * max(3, 42 - width)}Cells  {'+'.join(cells)}"
        )

    def _load(self) -> None:
        load, now = self.engine.composer.load, time.monotonic()
        if self.control.playing and now >= self.next_sample:
            self.loads.append(load)
            self.next_sample = now + 0.5
        line, bar = self.lines["load"], round(load * 20)
        room = max(1, line.size.width - 36)  # what is left beside the bar
        recent = "".join(BARS[min(7, int(x * 8))] for x in list(self.loads)[-room:])
        line.show(
            f"Load    [$primary]{'█' * bar}[/][dim]{'░' * (20 - bar)}[/]"
            f"  {load:.2f}  [$primary]{recent}[/]"
        )

    # Doing -----------------------------------------------------------------

    @property
    def part(self) -> str:
        return self.rows[self.picked].part

    def pick(self, index: int) -> None:
        if index < len(self.rows):
            self.picked = index
            for i, row in enumerate(self.rows):
                row.set_class(i == index, "picked")
            self.rows[index].scroll_visible(animate=False)

    def check_action(self, action: str, parameters: tuple) -> bool:
        if action in ("patch", "presets"):
            return getattr(self, "patches" if action == "patch" else action) is not None
        # The arrows belong to an open list, so the footer mustn't offer them
        return action != "volume" or not isinstance(self.focused, OptionList)

    def set_level(self, part: str, db: float) -> None:
        self.control.set_level(part, db)
        self.tick()

    def action_pick(self, index: int) -> None:
        self.pick(index)

    def action_step(self, by: int) -> None:
        self.pick((self.picked + by) % len(self.rows))

    def action_volume(self, by: int) -> None:
        self.set_level(self.part, self.control.levels[self.part] + by)

    def action_mute(self) -> None:
        self.control.muted = self.control.muted ^ {self.part}
        self.tick()

    def action_solo(self) -> None:
        self.control.solo = self.control.solo ^ {self.part}
        self.tick()

    def action_patch(self) -> None:
        self.push_screen(PatchPicker(self.patches, self.part))

    def action_presets(self) -> None:
        self.push_screen(PresetPicker(self.presets))

    def action_help(self) -> None:
        self.push_screen(Help())

    def action_reset(self) -> None:
        self.control.reset_levels()
        self.tick()

    def action_toggle_ecc(self) -> None:
        self.control.toggle_ecc()
        self.tick()

    def action_pause(self) -> None:
        self.control.playing = not self.control.playing
        self.tick()

    def action_tempo(self, by: int) -> None:
        bpm = (self.control.bpm or self.engine.composer.bpm) + by
        self.control.bpm = max(20, min(400, bpm))
        self.tick()

    def action_auto_tempo(self) -> None:
        self.control.bpm = None
        self.tick()

    def action_open(self, name: str) -> None:
        self.choices[name].action_show_overlay()

    @on(Select.Changed)
    def choose(self, event: Select.Changed) -> None:
        name = event.select.id
        if event.value != self.settings[name]:
            self.settings[name], self.described = event.value, name
            setattr(self.control, name, event.value)

    @on(Button.Pressed)
    async def press(self, event: Button.Pressed) -> None:
        actions = {"slower": "tempo(-2)", "faster": "tempo(2)", "auto": "auto_tempo"}
        await self.run_action(actions.get(event.button.id, event.button.id))


def run(engine, udp: str | None = None) -> None:
    GlassApp(engine, udp).run()
