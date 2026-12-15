"""topout-nudge's classes, on nudges taken from published journals (Qwen4 35B A3B arms, 2026-12-15)."""
from __future__ import annotations

import importlib.util

import pytest

from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("topout_nudge", ROOT / "topout-nudge.py")
nudge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nudge)


@pytest.mark.parametrize("text, cls", [
    ('{\n  "name": "drop",\n  "arguments": {}\n}', "json-call"),
    ('{\n  "name": "drop"\n}', "json-call"),
    ('{\n  "name": "start",\n  "arguments": "{}\n}', "json-bad"),
    ('{\n"start": true\n}', "json-other"),
    ('{\n  "plan": "drop it",\n  "buttons": ["start", "drop"]\n}', "json-buttons"),
    ('<｜DSML｜tool_call>\n<｜DSML｜invoke name="functions.drop">\n</｜DSML｜invoke>\n</｜DSML｜tool_call>', "dsml"),
    ('<tool_call>\n<function=drop>\n</function>\n</tool_call>', "native-xml"),
    ('<invoke name="start"></invoke>', "xml-other"),
    ('<start/>', "tag-verbs"),
    ('<start></start>\n\n<drop></drop>', "tag-verbs"),
    ('<|begin_of_thought|>', "xml-bad"),
    ('start\nleft\nleft', "verb-list"),
    ('The S piece is settled at rows 16-17.', "prose"),
])
def test_class(text, cls):
    assert nudge.classify(text)[0] == cls
