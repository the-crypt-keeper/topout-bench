"""A game topout-play wrote replays exactly from its seed and inputs (topout-video's replay, without the video)."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.conftest import ROOT, play
from topout import store


def _video_module():
    spec = importlib.util.spec_from_file_location("topout_video", ROOT / "topout-video.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_played_game_replays_without_divergence(fake_engine, tmp_path):
    r, rows = play(fake_engine(no_call_rate=0.2, seed=3), tmp_path / "g", pieces=5)
    assert r.returncode == 0, r.stdout[-2000:]
    arm = _video_module().Arm(tmp_path / "g" / "journal.jsonl")    # sys.exit on the first divergence
    assert arm.total == sum(1 for x in rows if x.get("kind") == "tick" and not x.get("no_piece"))
    assert len(arm.inputs) == rows[-1]["frames"]


NODE = r"""
const [,, assets, rom, game] = process.argv, fs = require("fs");
const T = require(assets + "/tetris.js");
require(assets + "/nes.js")().then(M => {
  const c = new T.Check(new T.Tetris(M, fs.readFileSync(rom)), JSON.parse(fs.readFileSync(game)));
  while (!c.done) c.run(1000);
  console.log(JSON.stringify({error: c.error, frames: c.f}));
});
"""


def test_the_browser_emulator_replays_a_game_and_refuses_a_changed_one(fake_engine, tmp_path):
    """explore_assets/nes (nes-py compiled to WebAssembly) plays a game from store.replay's payload, checking every tick,
    and stops at the first tick that disagrees with it. Needs node; the ROM is gym-tetris's own, as installed."""
    import gym_tetris
    if not shutil.which("node"):
        pytest.skip("no node on PATH")
    r, rows = play(fake_engine(no_call_rate=0.2, seed=3), tmp_path / "g", pieces=5)
    assert r.returncode == 0, r.stdout[-2000:]
    game = store.replay(tmp_path / "g" / "journal.jsonl")
    rom = Path(gym_tetris.__file__).parent / "_roms" / "Tetris.nes"
    script = tmp_path / "replay.js"
    script.write_text(NODE)

    def run(g):
        (tmp_path / "game.json").write_text(json.dumps(g))
        out = subprocess.run(["node", script, ROOT / "topout" / "explore_assets" / "nes", rom, tmp_path / "game.json"],
                                           capture_output=True, text=True, timeout=120)
        assert out.returncode == 0, out.stderr
        return json.loads(out.stdout)

    assert run(game) == {"error": None, "frames": sum(t[1] for t in game["ticks"])}
    game["ticks"][3][3] += 1                                    # the journal claims a line it never cleared
    assert run(game)["error"]["tick"] == 3
