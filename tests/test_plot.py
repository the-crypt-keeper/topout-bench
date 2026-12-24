"""topout-plot: every figure and table on a real (fake engine) game, refusals without a traceback, and writes only -o."""
from __future__ import annotations

import json
import subprocess
import sys

from tests.conftest import ROOT, play

KINDS = ("burden", "games", "decisions", "moves")


def _plot(*argv, cwd=ROOT):
    return subprocess.run([sys.executable, ROOT / "topout-plot.py", *map(str, argv)], capture_output=True, text=True, timeout=120, cwd=cwd)


def test_every_kind_writes_its_page_and_prints_its_table(fake_engine, tmp_path):
    (tmp_path / "games").mkdir()
    assert play(fake_engine(), tmp_path / "games" / "0", pieces=3)[0].returncode == 0
    arms = ["--arm", f"one={tmp_path / 'games'}", "--arm", f"two={tmp_path / 'games'}", "--cache", tmp_path / "c"]
    for kind in KINDS:
        out = tmp_path / f"{kind}.html"
        r = _plot(kind, *arms, "-o", out, "--table")
        assert r.returncode == 0, (kind, r.stderr)
        assert "one" in r.stdout and "two" in r.stdout and out.stat().st_size > 1000
    r = _plot("decisions", *arms, "--table", "--by-tokens")
    assert r.returncode == 0 and "nudged share" in r.stdout and "one" in r.stdout and "two" in r.stdout, r.stderr
    assert _plot("moves", *arms, "--table", "--by-tokens").returncode       # it is the decisions table's
    r = _plot("decisions", *arms, "--table", "--by-tokens", "1024,8192")
    assert r.returncode == 0 and "Wilson" in r.stdout, r.stderr
    r = _plot("decisions", *arms, "--table", "--by-tokens", "1000")
    assert r.returncode and "not where a token bin starts" in r.stderr and "Traceback" not in r.stderr
    r = _plot("decisions", *arms, "--outcomes")                         # a name and one JSON object a line, nothing else
    lines = [line.split(None, 1) for line in r.stdout.splitlines()]
    assert r.returncode == 0 and [name for name, _ in lines] == ["one", "two"], r.stderr
    one = json.loads(lines[0][1])
    assert list(one) == ["burden", "interval", "alive", "planning", "execution"] and one["alive"][1] == 1
    assert one["planning"]["n"] >= 3 and "wait" in one["execution"] and "wait" not in one["planning"]
    r = _plot("burden", *arms, "--outcomes")
    assert r.returncode and "--outcomes is for decisions" in r.stderr and "Traceback" not in r.stderr
    r = _plot("burden", *arms, "--only", "one", "--table")
    assert "one" in r.stdout and "two" not in r.stdout
    r = _plot("burden", *arms, "--only", "on", "--table")               # the start of a name ends at a word
    assert r.returncode and "matches no arm" in r.stderr
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(["c", "games", *(f"{k}.html" for k in KINDS)])


def test_a_just_started_game_and_bad_arguments_are_refused_without_a_traceback(tmp_path):
    (tmp_path / "g").mkdir()
    (tmp_path / "g" / "journal.jsonl").write_text(json.dumps(json.loads((ROOT / "tests" / "fixtures" / "v1-run.json").read_text())) + "\n")
    arm = ["--arm", f"a={tmp_path / 'g'}", "--cache", tmp_path / "c"]
    for argv in (["burden", *arm, "-o", tmp_path / "b.html"], ["burden", *arm], ["burden", *arm, "-o", tmp_path / "b.gif"], ["burden", "--table"]):
        r = _plot(*argv)
        assert r.returncode and "Traceback" not in r.stderr, (argv, r.stderr)
    assert not list(tmp_path.glob("b.*"))
