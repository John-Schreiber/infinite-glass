"""Every control works by mouse and by keyboard, and follows outside changes."""

import asyncio
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("textual")

from textual import events

from glass import gui
from glass.composer import Composer
from glass.control import CHOICES, PARTS, Control


FEW = "arp", "bass", "pad", "tom", "hat"  # enough for most tests, and faster


def fake_engine(parts=FEW, **settings):
    control = Control(mix_file=None, **settings)
    composer = Composer(control)
    composer.next_step()
    return SimpleNamespace(
        composer=composer, control=control, voices=dict.fromkeys(parts),
        peaks=dict.fromkeys(parts, 0.0), elapsed=761.0, error="",
    )  # fmt: skip


class FakePatches:
    """Like patches.Patches, without Surge or a file."""

    def __init__(self):
        kinds = "Basses", "Keys", "Leads", "Pads"
        self.names = sorted(
            f"patches_factory/{kinds[n % 4]}/{kinds[n % 4][:-1]} {n}" for n in range(3000)
        )
        self.names += [
            "C:/Users/me/Surge XT/Patches/My [b]Organ",
            "patches_3rdparty/Broken",
        ]
        self.chosen, self.calls = {}, []

    def current(self, part):
        return self.chosen.get(part, "patches_factory/Keys/Key 1001")

    def choose(self, part, name):
        assert threading.current_thread() is threading.main_thread()
        self.calls.append((part, name))
        if name and "Broken" in name:
            raise RuntimeError("cannot load [it]\nsorry")
        self.chosen[part] = name or "patches_factory/Keys/Key 1001"


class FakePresets:
    """Like settings.Presets, without a file."""

    def __init__(self, control):
        self.control, self.current, self.calls = control, "", []
        self.presets = {
            "Glass meets Moroder": {"beat": "moroder", "lead": "organ", "bpm": 126},
            "My [b]sound": {"style": "adams", "patches": {"bass": "x", "hat": "y"}},
            "Broken": {"source": "ecc"},
        }
        self.settings = self  # resolve() is in there

    @property
    def names(self):
        return list(self.presets)

    def resolve(self, name):
        base = {key: options[0] for key, options in CHOICES.items()}
        return {**base, "bpm": None, "patches": {}, **self.presets.get(name, {})}

    def use(self, name):
        assert threading.current_thread() is threading.main_thread()
        self.calls.append(("use", name))
        for key in CHOICES:
            setattr(self.control, key, self.resolve(name)[key])
        self.current = name or ""
        if name == "Broken":
            raise ValueError("bass: no patch called [x]\npad: cannot load")

    def save(self, name):
        self.calls.append(("save", name))
        if not name:
            raise ValueError("a preset needs a name")
        self.presets[name], self.current = {"style": self.control.style}, name

    def save_defaults(self):
        self.calls.append(("save_defaults",))
        raise OSError("disk full")


def with_patches(parts=FEW):
    engine = fake_engine(parts)
    engine.patches, engine.presets = FakePatches(), FakePresets(engine.control)
    return engine


def drive(check, size=(110, 32), engine=None, udp="127.0.0.1:9123"):
    """Run check(app, pilot, control) inside the app."""

    async def main():
        app = gui.GlassApp(engine or fake_engine(), udp)
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            app.tick()
            await check(app, pilot, app.control)

    asyncio.run(main())


def text(app, line: str) -> str:
    return app.query_one(f"#{line}").render().plain


def test_keyboard():
    async def check(app, pilot, control):
        await pilot.press("2", "down", "minus", "minus", "up")
        assert control.levels["bass"] == -2
        await pilot.press("plus", "=")
        assert control.levels["bass"] == 0
        await pilot.press("m", "0", "s")
        assert (control.muted, control.solo) == ({"bass"}, {PARTS[9]})
        assert app.query_one("#row-arp").has_class("silent")
        await pilot.press("s", "2", "m")
        assert not control.muted and not control.solo
        await pilot.press("9")
        for part in (*PARTS[9:], PARTS[0]):  # all 15, then round again
            await pilot.press("]")
            assert app.part == part
        await pilot.press("[")
        assert app.part == PARTS[-1]
        await pilot.press("up", "r")
        assert set(control.levels.values()) == {0.0}
        await pilot.press("h")
        assert (control.source, control.freedom) == ("ecc", "free")
        assert app.query_one("#source").value == "ecc"
        await pilot.press("space")
        assert not control.playing and "paused" in text(app, "title")
        await pilot.press("space")
        assert control.playing and "playing" in text(app, "title")
        await pilot.press(".", ".", ",")
        assert control.bpm == 124 and text(app, "tempo") == "124"
        await pilot.press("a")
        assert control.bpm is None
        control.bpm = 399
        await pilot.press(".")
        assert control.bpm == 400

    drive(check, engine=fake_engine(PARTS))


@pytest.mark.parametrize("key", ["q", "Q", "ctrl+c"])
def test_quit_keys(key):
    async def check(app, pilot, control):
        await pilot.press("o" if key == "ctrl+c" else "1")  # even with a list open
        await pilot.press(key)
        await pilot.pause()
        assert app._exit

    drive(check)


def test_selectors_by_keyboard():
    async def check(app, pilot, control):
        before = dict(control.levels)
        for name, key in gui.SELECTORS.items():
            choice = app.query_one(f"#{name}")
            await pilot.press(key)
            assert choice.expanded
            if name == "source":  # global keys don't get through an open list
                await pilot.press("m", "s", "space", "h", "r", "q", "2", ",")
            await pilot.press("home", "down", "enter")
            assert not choice.expanded
            assert getattr(control, name) == CHOICES[name][1] == choice.value
        assert control.playing and not control.muted and not control.solo
        assert control.bpm is None and app.picked == 0
        assert control.levels == before and not app._exit
        # With the list closed again, they work even though it has the focus
        await pilot.press("space", "down")
        assert not control.playing and control.levels["arp"] == -1
        # Tab reaches everything too, and Escape changes nothing
        app.set_focus(None)
        seen = []
        for _ in range(12):
            await pilot.press("tab")
            seen.append(app.focused.id)
        assert seen == [
            "source", "freedom", "style", "beat", "lead", "slower", "faster", "auto",
            "pause", "reset", "help", "quit",
        ]  # fmt: skip
        await pilot.press("shift+tab", "shift+tab", "shift+tab", "enter")
        assert control.playing
        app.query_one("#source").focus()
        await pilot.press("enter", "end", "escape")
        assert control.source == CHOICES["source"][1]

    drive(check, engine=fake_engine())


def test_every_choice_fits_its_selector():
    async def check(app, pilot, control):
        for name, options in CHOICES.items():
            label = app.query_one(f"#{name} SelectCurrent #label")
            for value in options:
                setattr(control, name, value)
                app.tick()
                await pilot.pause()
                shown = label.render().plain
                assert shown == gui.LABELS.get(value, value.capitalize())
                assert len(shown) <= label.size.width
        control.lead = "pulse"
        app.tick()
        await pilot.pause()
        assert app.query_one("#lead SelectCurrent #label").render().plain == "Piano pulse"

    drive(check, (80, 24))


def test_mouse():
    async def check(app, pilot, control):
        app.engine.composer.bpm = 152.0
        for button, bpm in (("slower", 150), ("faster", 152), ("auto", None)):
            await pilot.click(f"#{button}")
            await pilot.pause()
            assert control.bpm == bpm
        for name, options in CHOICES.items():
            choice = app.query_one(f"#{name}")
            await pilot.click(f"#{name}")
            await pilot.pause()
            assert choice.expanded
            await pilot.click(f"#{name} SelectOverlay", offset=(3, 1))
            await pilot.pause()
            assert getattr(control, name) == options[1] == choice.value
        await pilot.click("#row-pad .mute")
        await pilot.click("#row-tom .solo")
        assert (control.muted, control.solo, app.part) == ({"pad"}, {"tom"}, "tom")
        await pilot.click("#row-pad .mute")
        await pilot.click("#row-tom .solo")
        assert not control.muted and not control.solo

        fader = app.query_one("#row-bass Fader")
        await pilot.mouse_down(fader, offset=(0, 0))
        assert control.levels["bass"] == -40 and app.part == "bass"
        await pilot.hover(fader, offset=(fader.cell(0), 0))
        assert control.levels["bass"] == 0
        await pilot.hover("#row-hat Fader", offset=(fader.size.width - 1, 0))
        assert control.levels["bass"] == 24 and control.levels["hat"] == 0
        await pilot.mouse_up("#row-hat Fader", offset=(fader.size.width - 1, 0))
        await pilot.hover(fader, offset=(2, 0))
        assert control.levels["bass"] == 24  # let go
        for kind, db in ((events.MouseScrollUp, 24), (events.MouseScrollDown, 23)):
            fader.post_message(kind(fader, 1, 0, 0, 0, 0, False, False, False))
            await pilot.pause()
            assert control.levels["bass"] == db

        await pilot.click("#pause")
        assert not control.playing and str(app.pause_button.label) == "Play"
        await pilot.click("#reset")
        assert control.levels["bass"] == 0
        await pilot.click("#quit")
        await pilot.pause()
        assert app._exit

    drive(check, engine=fake_engine())


def test_changes_from_outside():
    async def check(app, pilot, control):
        assert "listening" in text(app, "udp")
        new = {"source": "lorenz", "freedom": "varied", "style": "adams", "beat": "none"}
        control.ingest(
            b'{"from": "ot\\u001b[2Jel", "set": {"source": "lorenz", "freedom": "varied",'
            b' "style": "adams", "beat": "none", "lead": "organ", "bpm": 90,'
            b' "playing": false, "levels": {"bass": -3.5}, "muted": ["pad"]}}'
        )
        control.ingest(b'{"loud": 1}')
        app.tick()
        await pilot.pause()
        for name, value in new.items():
            assert app.query_one(f"#{name}").value == value == getattr(control, name)
        assert app.query_one("#row-bass Fader").db == -3.5
        assert app.query_one("#row-bass .db").render().plain == "-3.5 dB"
        assert app.query_one("#row-pad").has_class("muted")
        assert "paused" in text(app, "title") and text(app, "tempo") == "90"
        line = text(app, "udp")
        assert "ot?[2Jel 0s ago" in line and "1 dropped: unknown field 'loud'" in line

        # A list that is open is left alone, then catches up
        await pilot.press("o")
        control.source = "golden"
        app.tick()
        assert app.query_one("#source").value == "lorenz"
        await pilot.press("escape")
        app.tick()
        assert app.query_one("#source").value == control.source == "golden"

    drive(check, engine=fake_engine())


def test_live_view():
    async def check(app, pilot, control):
        composer = app.engine.composer

        def chords():
            return text(app, "harmony").split("Cells")[0].split()[1::2]

        assert chords() == "Cm Ab Fm F".split()
        names = [app.chord]
        while len(names) < 5:
            composer.next_step()
            app.tick()
            if app.chord != names[-1]:
                names.append(app.chord)
        assert names == "Cm Ab Fm F Am".split()
        assert chords()[:4] == names[1:]
        cells = text(app, "harmony").split("Cells")[1]
        assert cells.replace(" ", "") == "+".join(map(str, composer.lengths))
        control.freedom = "free"
        app.tick()
        assert chords() == names[1:]  # what comes next is not known

        meter = app.query_one("#row-arp Meter")
        app.engine.peaks["arp"] = 0.5
        app.tick()
        loud = meter.lit
        app.engine.peaks["arp"] = 0.0
        app.tick()
        assert 0 < meter.lit < loud
        for _ in range(20):
            app.tick()
        assert meter.lit == 0

        def busy():
            raise RuntimeError("deque mutated during iteration")

        composer.upcoming = busy
        app.engine.error = "device [lost]"
        app.tick()
        await pilot.pause()
        assert "stopped" in text(app, "title")
        assert "device [lost]" in text(app, "error") and app.query_one("#error").display

    drive(check)


def test_nothing_is_redrawn_when_nothing_changes(monkeypatch):
    async def check(app, pilot, control):
        control.playing = False
        app.tick()
        await pilot.pause()
        drawn = []
        for widget in app.query("Line, Fader, Meter, Choice, Button"):
            monkeypatch.setattr(
                widget, "refresh", lambda *a, w=widget, **k: drawn.append(w)
            )
        for _ in range(5):
            app.tick()
        assert not drawn
        control.set_level("bass", -5)
        app.tick()
        assert {w.parent.part for w in drawn} == {"bass"}

    drive(check)


@pytest.mark.parametrize("size", [(80, 24), (110, 32)])
def test_fits(size):
    async def check(app, pilot, control):
        screen = app.screen.region
        for widget in app.query("Screen > Line, Choice, Button, FooterKey"):
            if widget.display:
                assert widget.region.area and screen.contains_region(widget.region), widget
        mixer = app.query_one("#mixer").region
        assert mixer.height >= (15 if size[1] == 24 else len(PARTS))
        await pilot.press("[")  # the last part scrolls into view
        await pilot.pause()
        for widget in app.query_one(f"#row-{PARTS[-1]}").displayed_children:
            assert widget.region.area and mixer.contains_region(widget.region), widget
        await pilot.press("1")
        await pilot.pause()
        assert mixer.contains_region(app.query_one("#row-arp").region)

    drive(check, size, engine=with_patches(PARTS))


def test_fewer_parts_and_no_udp():
    async def check(app, pilot, control):
        assert len(app.rows) == 3 and "off" in text(app, "udp")
        await pilot.press("3", "7", "down", "]")
        assert control.levels["pad"] == 0 == control.levels["shaker"]
        assert control.levels["wood"] == -1 and app.part == "arp"

    drive(check, engine=fake_engine(("arp", "bass", "wood")), udp=None)


def test_patches_by_keyboard():
    async def check(app, pilot, control):
        patches, levels = app.patches, dict(control.levels)
        await pilot.press("o", "escape", "2", "p")  # the selector keeps the focus
        picker = app.screen
        assert isinstance(picker, gui.PatchPicker) and picker.part == "bass"
        assert picker.listed[picker.list.highlighted] == patches.current("bass")
        assert len(picker.listed) == gui.MOST_PATCHES + 1 and picker.listed[0] is None
        await pilot.press(*"BASS", "space", *"smq")  # none of these act on the mixer
        assert picker.query_one("Input").value == "BASS smq" and not picker.listed
        await pilot.press("enter")
        assert not patches.calls
        await pilot.press(*["backspace"] * 3, *"96")
        assert len(picker.listed) > 2
        assert all("bass" in n.lower() and "96" in n for n in picker.listed)
        await pilot.press("down", "enter")  # try one, then the next
        await pilot.pause()
        first = picker.listed[1]
        assert patches.calls == [("bass", first)] and app.screen is picker
        assert "Loaded" in picker.found.render().plain
        marked = [o.prompt for o in picker.list.options if str(o.prompt).startswith("●")]
        assert picker.heading.render().plain.endswith(first.rpartition("/")[2])
        assert marked == ["● " + first.removeprefix("patches_")]
        await pilot.press("down", "enter")
        await pilot.pause()
        assert patches.calls[-1] == ("bass", picker.listed[2])

        picker.query_one("Input").value = "broken"
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert picker.found.has_class("error")
        assert picker.found.render().plain == "cannot load [it]\nsorry"
        assert app.screen is picker
        picker.query_one("Input").value = "default"
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert patches.calls[-1] == ("bass", None) and not picker.found.has_class("error")

        await pilot.press("escape")
        assert app.screen is not picker and app.focused.id == "source"
        assert control.playing and not control.muted and not control.solo
        assert control.levels == levels
        await pilot.press("m", "p", "ctrl+c")
        assert control.muted == {"bass"} and app._exit

    drive(check, engine=with_patches())


@pytest.mark.parametrize("size", [(80, 24), (110, 32)])
def test_patches_by_mouse(size):
    async def check(app, pilot, control):
        patches = app.patches
        organ = app.patches.chosen["tom"] = patches.names[-2]
        app.tick()
        await pilot.pause()
        name = app.query_one("#row-tom .patch")
        assert name.display == (size[0] >= 100)
        assert name.render().plain == "My [b]Organ"
        await pilot.click("#row-tom .part")
        await pilot.click("#row-tom .patch" if name.display else "#patch")
        await pilot.pause()
        picker = app.screen
        assert picker.part == "tom" and picker.current == organ
        box = picker.query_one(".box").region
        assert app.screen.region.contains_region(box)
        for widget in picker.query(".box *"):
            assert widget.region.area and box.contains_region(widget.region), widget
        await pilot.press(*"pad 7")  # typing still works after a click
        await pilot.click("OptionList", offset=(5, 2))
        await pilot.pause()
        assert patches.calls == [("tom", picker.listed[2])]
        await pilot.press("7")
        assert picker.query_one("Input").value == "pad 77"
        await pilot.click("#close")
        assert app.screen is not picker and control.playing
        await pilot.press("p")
        await pilot.click(app.screen, offset=(0, 0))  # outside the box
        assert len(app.screen_stack) == 1

    drive(check, size, engine=with_patches())


def test_patch_search_is_quick():
    async def check(app, pilot, control):
        await pilot.press("p")
        slowest = 0
        for query in ("", "p", "pa", "pads 1", "", "e"):
            start = time.perf_counter()
            app.screen.filter(query)
            slowest = max(slowest, time.perf_counter() - start)
        assert slowest < 0.1

    drive(check, engine=with_patches())


def test_without_patches():
    async def check(app, pilot, control):
        assert (
            not app.query("#patch, #presets")
            and not app.query_one("#row-arp .patch").display
        )
        await pilot.press("p", "e")
        assert len(app.screen_stack) == 1

    drive(check)


def test_presets_by_keyboard():
    async def check(app, pilot, control):
        presets = app.presets
        await pilot.press("e")
        picker = app.screen
        assert isinstance(picker, gui.PresetPicker)

        def prompts():
            return [option.prompt for option in picker.list.options]

        assert prompts() == ["● Defaults", *(f"  {name}" for name in presets.names)]
        await pilot.press("down")
        summary = picker.query_one("#summary").render().plain
        assert summary == (
            "Glass style · Moroder beat · Organ lead · Glass source, strict · 126 bpm"
        )
        await pilot.press("enter")
        await pilot.pause()
        assert presets.calls == [("use", "Glass meets Moroder")] and app.screen is picker
        assert control.lead == "organ" == app.choices["lead"].value
        assert prompts()[1] == "● Glass meets Moroder" and picker.list.highlighted == 1
        assert app.lines["title"].render().plain.endswith("Glass meets Moroder")
        await pilot.press("down", "enter")
        await pilot.pause()
        assert app.lines["title"].render().plain.endswith("My [b]sound")
        await pilot.press("down", "enter")  # this one has a patch that won't load
        await pilot.pause()
        assert picker.found.has_class("error") and picker.found.size.height == 2
        assert "pad: cannot load" in picker.found.render().plain

        # Save under a new name; the letters are only text here
        await pilot.press("s", "ctrl+u", *"smq", "space", *"e", "enter")
        await pilot.pause()
        assert presets.calls[-1] == ("save", "smq e") and app.screen is picker
        assert prompts()[-1] == "● smq e"
        assert control.playing and not control.muted and not control.solo
        # An existing name needs a yes
        await pilot.press("s", "enter", "escape")
        assert presets.calls.count(("save", "smq e")) == 1 and app.screen is picker
        await pilot.press("s", "enter", "enter")
        await pilot.pause()
        assert presets.calls.count(("save", "smq e")) == 2
        await pilot.press("s", "escape")
        assert len(presets.calls) == 5 and app.screen is picker
        await pilot.press("s", "ctrl+u", "enter")
        await pilot.pause()
        assert "needs a name" in picker.found.render().plain
        await pilot.press("d", "escape")
        assert presets.calls[-1] == ("save", "")
        await pilot.press("d", "enter")
        await pilot.pause()
        assert presets.calls[-1] == ("save_defaults",)
        assert "disk full" in picker.found.render().plain
        await pilot.press("home", "enter")
        await pilot.pause()
        assert presets.calls[-1] == ("use", None) and control.style == "glass"
        await pilot.press("escape")
        assert len(app.screen_stack) == 1

    drive(check, engine=with_patches())


@pytest.mark.parametrize("size", [(80, 24), (110, 32)])
def test_presets_by_mouse(size):
    async def check(app, pilot, control):
        async def click(*args, **options):
            await pilot.click(*args, **options)
            await pilot.pause()  # dialogs open and close a moment later

        presets = app.presets
        await click("#presets")
        picker = app.screen
        box = picker.query_one(".box").region
        for widget in picker.query(".box *"):
            assert widget.region.area and box.contains_region(widget.region), widget
        await click("OptionList", offset=(5, 2))
        assert presets.calls == [("use", "My [b]sound")] and app.screen is picker
        await click("#save")
        assert app.screen.query_one("Input").value == "My [b]sound"
        await click("#yes")
        await click("#close")  # don't replace it
        assert len(presets.calls) == 1 and app.screen is picker
        await click("#defaults")
        await click("#yes")
        assert presets.calls[-1] == ("save_defaults",)
        await click("#close")
        assert len(app.screen_stack) == 1

    drive(check, size, engine=with_patches())


def test_every_choice_has_a_blurb():
    for name, options in CHOICES.items():
        assert gui.BLURBS[name].keys() == set(options)
        for blurb in gui.BLURBS[name].values():  # one line at 110 columns, or at 80
            assert len(blurb) <= 100 and len(blurb.partition(". ")[0]) < 76


def test_web_version_has_the_same_blurbs():
    page = (Path(gui.__file__).parents[1] / "web/app.js").read_text(encoding="utf-8")
    for name in CHOICES:
        for value, blurb in gui.BLURBS[name].items():
            assert value == "computer" or blurb in page


@pytest.mark.parametrize("size", [(80, 24), (110, 32)])
def test_blurbs(size):
    big = size[0] > 100

    async def check(app, pilot, control):
        def lit():
            return [name for name in CHOICES if app.labels[name].has_class("-described")]

        assert text(app, "blurb") == ("" if big else gui.BLURBS["style"]["glass"])
        assert app.lines["info-lead"].display == big
        await pilot.press("l", "down", "down")  # browsing changes nothing yet
        app.tick()
        assert lit() == ["lead"] and control.lead == "piano"
        organ = gui.BLURBS["lead"]["organ"]
        shown = text(app, "blurb")
        assert shown == (organ if big else organ.partition(". ")[0] + ".")
        row = app.lines["blurb"].region
        for choice in app.choices.values():
            assert not row.overlaps(choice.query_one("SelectOverlay").region)
        await pilot.press("escape")
        app.tick()
        assert text(app, "info-lead").endswith(gui.BLURBS["lead"]["piano"])
        app.set_focus(None)
        control.ingest(b'{"set": {"beat": "moroder"}}')
        app.tick()
        assert lit() == ["beat"]
        assert text(app, "info-beat").endswith(gui.BLURBS["beat"]["moroder"])
        if not big:
            assert text(app, "blurb") == gui.BLURBS["beat"]["moroder"]

    drive(check, size)


def test_help():
    async def check(app, pilot, control):
        await pilot.press("?", "m", "space")
        assert isinstance(app.screen, gui.Help)
        scroll = app.screen.query_one("VerticalScroll")
        await pilot.press("end")
        await pilot.wait_for_scheduled_animations()
        assert scroll.scroll_offset.y > 0 and not control.muted and control.playing
        await pilot.press("?")
        assert len(app.screen_stack) == 1
        await pilot.click("#help")
        await pilot.pause()
        await pilot.click("#close")
        assert len(app.screen_stack) == 1

    drive(check, (80, 24))
