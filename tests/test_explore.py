"""The explorer's digests agree with the journal, the cache follows the journal, and the address is
the only state."""
from __future__ import annotations

import importlib.util
import os

import pytest

from tests.conftest import ROOT, play
from topout import decisions, figures, index, journals, ledger, store
from topout.data import Data

spec = importlib.util.spec_from_file_location("topout_explore", ROOT / "topout-explore.py")
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)


@pytest.fixture
def game(fake_engine, tmp_path):
    (tmp_path / "games").mkdir()
    r, _ = play(fake_engine(), tmp_path / "games" / "0", pieces=3)
    assert r.returncode == 0
    return tmp_path / "games" / "0" / "journal.jsonl"


def test_a_digest_is_what_the_journal_holds(game):
    d = store.digest(game)
    run = journals.run_record(game)
    first = {}
    for t in journals.records(game):
        if t.get("kind") == "tick":
            first.setdefault(t["pieces"], t)
    dead = [ledger.regions(ledger.spawn_board(t)[0])["dead_rows"] for t in first.values()]
    assert [p["dead"] for p in d["pieces"]] == dead and d["burden"] == ledger.burden(dead, run["max_pieces"])
    assert d["phases"] == decisions.count(journals.records(game))
    assert sum(p["cleared"] for p in d["pieces"]) == d["lines"]
    summary = journals.summary(game)
    assert (d["score"], d["seconds"]) == (summary["score"], summary["frames"] / 60 / len(d["pieces"]))
    for p in d["pieces"]:
        rs = store.replies(game, p["piece"])
        assert len(rs) == sum(p["replies"]) and sum(r["tokens"] for r in rs) == sum(p["tokens"])
        assert [q["action"] for r in rs for q in r["presses"]] == p["presses"]


def test_the_cache_is_reused_and_a_changed_journal_is_read_again(game, tmp_path):
    cache = tmp_path / "cache"
    first = store.load([game], cache, 1)
    files = {f: f.stat().st_mtime_ns for f in cache.iterdir()}
    assert store.load([game], cache, 1) == first and {f: f.stat().st_mtime_ns for f in cache.iterdir()} == files
    for f in files:
        f.write_bytes(b"cut off")                              # a damaged entry is computed again
    assert store.load([game], cache, 1) == first
    lines = game.read_text().splitlines()
    game.write_text("\n".join(lines[:-1]) + "\n")              # no summary: running again
    os.utime(game)
    assert store.load([game], cache, 1) == [None]


def test_the_address_round_trips_the_choice_and_keeps_it_on_the_way_down():
    data = type("D", (), {"arms": dict.fromkeys(["a low", "a & b?", "c=d", "e"])})
    for picked in ([], ["a low"], ["a & b?", "c=d", "e"], ["a low", "a & b?", "c=d", "e"]):
        nav = ex.Nav(data, {})
        back = ex.Nav(data, ex.query(ex.search_of(nav.to(picked, show="ladders", perf="score", arm="c=d"))))
        assert back.picked == picked and back.names == (picked or list(data.arms)) and (back.show, back.perf) == ("ladders", "score")
    assert ex.link() == "/" and ex.Nav(data, {}).to() == "/"               # nothing chosen is every arm, the default view


def test_mounted_at_a_prefix_every_link_starts_with_it(game, tmp_path):
    data = Data(index.arms(None, [f"a={game.parent}"]), tmp_path / "cache")
    try:
        app = ex.build(data, "explorer")
        assert app.config.url_base_pathname == "/explorer/" and ex.link(arm="a") == "/explorer/?arm=a"
        assert ex.search_of(ex.Nav(data, {}).to(arm="a", game="g")) == "?arm=a&game=g"
        client = app.server.test_client()
        assert client.get("/explorer/").status_code == 200 and client.get("/explorer/assets/nes/worker.js").status_code == 200
        assert client.get("/").status_code == 404
    finally:
        ex.build(data)                                         # PREFIX back to "/" for the other tests


def test_every_level_renders(game, tmp_path):
    data = Data(index.arms(None, [f"a={game.parent}"]), tmp_path / "cache")
    nav = ex.Nav(data, {})
    key = data.arms["a"]["games"][0]["key"]
    assert ex.overview(data, nav) and ex.arm_view(data, nav, "a", []) and ex.game_view(data, nav, "a", key)
    assert ex.piece_view(data, nav, "a", key, 1)
    ex.build(data)
    two = Data(index.arms(None, [f"a={game.parent}", f"b={game.parent}"]), tmp_path / "cache")
    for narrow in (False, True):
        nav = ex.Nav(two, {}, narrow)
        assert ex.arm_view(two, nav, "a", ["b"]) and ex.overview(two, nav) and ex.game_view(two, nav, "b", key)
    with pytest.raises(KeyError):
        ex.arm_view(two, nav, "a", ["nobody"])


def test_signed_thinking_blocks_are_not_shown_and_the_words_are():
    assert ex.readable("plan.\n\n\n[anthropic-blocks:" + "Q" * 5000 + "]") == "plan."
    assert ex.readable("board [4, 5] stays") == "board [4, 5] stays"


def test_one_per_model_by_performance_and_by_cost_and_the_filter_does_not_move_the_scale():
    arm = lambda model, tokens, burden: dict(arm=index.Arm("", [], model), mean=tokens, burden=burden)
    data = type("D", (), {"arms": {"m low": arm("m", 1000, 14), "m mid": arm("m", 3000, 3), "m max": arm("m", 30000, 1),
                                   "n": arm("n", 60000, 16)}})
    pick = lambda names, show: figures.one_per_model(data, names, show)
    assert pick(list(data.arms), "cost") == ["m mid", "n"] and pick(list(data.arms), "performance") == ["m max", "n"]
    assert pick(["m low", "m mid"], "performance") == ["m mid"] and pick(["m low", "m max"], "cost") == ["m max"]
    for n, s in (("m low", 100), ("m mid", 900), ("m max", 1000), ("n", 50)):    # score: more is better
        data.arms[n]["score"] = s
    assert figures.one_per_model(data, list(data.arms), "performance", "score") == ["m max", "n"]


def test_the_table_ranks_best_first_and_every_arm_refuses_past_five_ladders(game, tmp_path):
    specs = [f"{c}={game.parent}" for c in "abcdef"]
    data = Data(index.arms(None, specs), tmp_path / "cache")
    for i, n in enumerate(data.arms):                          # one game each: its burden is the arm's
        data.arms[n]["burden"] = 10 - i
    assert figures.ranked(data, list(data.arms)) == list("fedcba")
    a = data.arms["a"]
    assert a["pieces"] == len(a["games"][0]["pieces"]) and sum(a["clears"]) == sum(p["cleared"] > 0 for p in a["games"][0]["pieces"])
    page = str(ex.overview(data, ex.Nav(data, {"show": "ladders"})))
    assert "Narrow the filter" in page and "to-arm" not in page
    assert "to-arm" in str(ex.overview(data, ex.Nav(data, {"show": "ladders", "only": "a~b~c~d~e"})))
    for show in ("performance", "cost", "ladders"):          # the table lists the arms the plot draws
        rows = str(ex.overview(data, ex.Nav(data, {"show": show, "only": "a~b~c"}))[2]).count("className='arm'")
        assert rows == len(figures.drawn(data, ["a", "b", "c"], show))


def test_labels_of_neighbouring_points_take_different_sides():
    assert figures.place_labels([(100, 100)], ["one"], [(90, 110)]) == ["bottom right"]
    a, b = figures.place_labels([(100, 100), (160, 98)], ["a long label here", "another"], [(90, 110), (88, 108)])
    assert a != b
