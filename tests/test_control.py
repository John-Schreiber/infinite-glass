"""Control messages: the validator agrees with the schema, and time-outs work."""

import json
import re
import socket
import time
from pathlib import Path

import pytest

from glass.composer import Composer
from glass.control import CHOICES, PARTS, Control, parse

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "glass/control.schema.json").read_text())

GOOD = [
    {"load": 0}, {"load": 1}, {"op": "P"}, {"contour": 3}, {"contour": 2.0},
    {"hold": 8}, {"hit": {"part": "tom"}}, {"hit": {"part": "wood", "strength": 0}},
    {"load": {"value": 0.42, "min": 0.05, "max": 2.0, "scale": "log"}},
    {"load": {"value": 37, "min": 200, "max": 0}}, {"v": 1}, {"v": 1.0},
    {"ttl": 3600, "from": "x" * 64, "seq": 0}, {"get": "state"},
    {"set": {"source": "lorenz", "freedom": "varied", "style": "adams",
             "beat": "moroder", "lead": "organ", "bpm": 20, "playing": False,
             "levels": {"bass": -3, "choir": 24}, "muted": []}},
    {"set": {"levels": {}}}, {"set": {"muted": ["arp", "kick"]}},
]  # fmt: skip
BAD = [
    {}, [], 5, None, "load", {"lod": 1}, {"load": 1.01}, {"load": -0.1},
    {"load": True}, {"load": "0.5"}, {"load": None}, {"load": {}},
    {"load": {"value": 1, "min": 0}}, {"load": {"value": 1, "min": 0, "max": 2, "x": 1}},
    {"load": {"value": 1, "min": 1, "max": 2, "scale": "cubic"}},
    {"op": "X"}, {"op": ""}, {"op": "PL"}, {"op": ["P"]}, {"contour": 4},
    {"contour": 1.5}, {"hold": 0}, {"hold": 9}, {"hit": {}}, {"hit": {"part": "arp"}},
    {"hit": {"part": "tom", "strength": 2}}, {"hit": {"part": ["tom"]}},
    {"ttl": 0}, {"ttl": 3601}, {"from": ""}, {"from": "x" * 65}, {"from": 3},
    {"seq": -1}, {"seq": 1.5}, {"v": 2}, {"v": True}, {"get": "all"}, {"set": {}},
    {"set": {"source": "noise"}}, {"set": {"style": 1}}, {"set": {"bpm": 19}},
    {"set": {"playing": 1}}, {"set": {"playing": None}}, {"set": {"levels": []}},
    {"set": {"levels": {"tuba": 1}}}, {"set": {"levels": {"bass": 25}}},
    {"set": {"muted": ["arp", "arp"]}}, {"set": {"muted": "arp"}},
    {"set": {"muted": [["arp"]]}}, {"load": 0.5, "set": {"bpm": 1000}},
]  # fmt: skip


def fresh(**settings):
    return Control(mix_file=None, **settings)


@pytest.mark.parametrize("message", GOOD, ids=json.dumps)
def test_good_messages(message):
    pytest.importorskip("jsonschema").validate(message, SCHEMA)
    parse(message)


@pytest.mark.parametrize("message", BAD, ids=json.dumps)
def test_bad_messages_change_nothing(message):
    jsonschema = pytest.importorskip("jsonschema")
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(message, SCHEMA)
    control = fresh()
    before = {k: repr(v) for k, v in vars(control).items()}
    control.ingest(json.dumps(message))
    changed = {k for k, v in vars(control).items() if repr(v) != before[k]}
    assert changed == {"dropped", "last_error"}


@pytest.mark.parametrize("raw", [
    b"", b"{", b"\xff", b'{"load": NaN}', b'{"load": 1e999}', b"[" * 1300,
    b'{"from": "' + b"x" * 1400 + b'"}', b'{"seq": 1e999}',
    b'{"load": {"value": 1, "min": 1, "max": 1}}',
    b'{"load": {"value": 1, "min": 0, "max": 1, "scale": "log"}}',
])  # fmt: skip
def test_hostile_packets(raw):
    control = fresh()
    assert control.ingest(raw) is None
    assert control.dropped == 1 and control.last_error and not control.temporary


def test_schema_lists_the_same_choices():
    settings = SCHEMA["properties"]["set"]["properties"]
    for name, options in CHOICES.items():
        assert tuple(settings[name]["enum"]) == options
    assert tuple(SCHEMA["$defs"]["part"]["enum"]) == PARTS


def test_every_example_in_the_readme():
    """JSON code and inline JSON in the docs has to be valid."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    examples = re.findall(r"`(\{\".*?\})`", text)
    examples = [e for e in examples if not e.startswith('{"part"')]
    assert len(examples) >= 6
    for example in examples:
        parse(json.loads(example))


def test_scaling():
    def load(**raw):
        return parse({"load": raw})["load"]

    assert load(value=5, min=0, max=10) == 0.5
    assert load(value=2, min=0, max=10) == pytest.approx(0.2)
    assert load(value=2, min=10, max=0) == pytest.approx(0.8)
    assert load(value=99, min=0, max=10) == 1 and load(value=99, min=10, max=0) == 0
    assert load(value=10, min=1, max=100, scale="log") == pytest.approx(0.5)
    assert load(value=0, min=1, max=100, scale="log") == 0
    assert load(value=0, min=100, max=1, scale="log") == 1


def test_seq_and_senders():
    control = fresh()
    control.ingest('{"from": "a", "seq": 5, "load": 0.1}')
    control.ingest('{"from": "a", "seq": 5, "load": 0.2}')
    control.ingest('{"from": "a", "seq": 4, "load": 0.3}')
    assert control.held("load") == 0.1 and control.dropped == 2
    control.ingest('{"from": "b", "seq": 1, "load": 0.4}')  # newest wins
    assert control.held("load") == 0.4 and control.last_sender == "b"


def test_source_takes_over_when_ttl_runs_out():
    control = fresh()
    composer = Composer(control)
    control.ingest('{"load": 0.9, "contour": 3, "ttl": 0.2}')
    for _ in range(100):
        composer.next_step()
    assert composer.load > 0.85 and composer.contour == 3
    time.sleep(0.25)
    for _ in range(100):
        composer.next_step()
    assert composer.load < 0.6 and composer.contour == 0


def test_moves_hold_and_hits():
    control = fresh()
    composer = Composer(control)
    for op in "PPPPPPPPP":  # only 8 wait in line
        control.ingest(json.dumps({"op": op}))
    control.ingest('{"hit": {"part": "tom", "strength": 1}}')
    events = composer.next_step()
    assert [e.velocity for e in events if e.part == "tom"] == [127]
    assert composer.chord == (0, "maj") and len(control.ops) == 7
    control.ingest('{"hold": 1}')
    moves = set()
    for _ in range(400):
        composer.next_step()
        moves.add(composer.chord_step)
    assert len(moves) >= 20  # a chord per cycle, instead of every fourth


def test_stdin_shorthand():
    control = fresh()
    control.ingest("0.62", stdin=True)
    assert control.held("load") == 0.62
    control.ingest('{"load": 7, "op": "L"}', stdin=True)
    assert control.held("load") == 1 and list(control.ops) == ["L"]
    control.ingest("0.5")  # over UDP a message has to be an object
    assert control.dropped == 1


def test_udp_round_trip():
    control = fresh()
    Composer(control)
    server = control.start_udp(port=0)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(2)
    try:
        for packet in (b"junk", b"x" * 5000, b'{"set": {"muted": ["pad"]}, "get": "state"}'):
            client.sendto(packet, server.getsockname())
        state = json.loads(client.recv(4096))
        assert state["muted"] == ["pad"] and state["dropped"] == 2 and state["chord"] == "Cm"
        # A reply to someone who has left must not stop the listener
        gone = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        gone.sendto(b'{"get": "state"}', server.getsockname())
        gone.close()
        time.sleep(0.1)
        client.sendto(b'{"get": "state"}', server.getsockname())
        assert json.loads(client.recv(4096))["v"] == 1
    finally:
        client.close()
        server.close()


def test_mix_file(tmp_path):
    path = tmp_path / "mix.json"
    path.write_text('{"bass": -3}')  # an older file without the newer parts
    control = Control(path)
    assert control.levels["bass"] == -3 and control.levels["choir"] == 0
    control.set_level("choir", 99)
    assert Control(path).levels["choir"] == 24
    path.write_text("broken")
    assert Control(path).levels["bass"] == 0
