"""topout-play end to end against the fake engine."""
from __future__ import annotations

import json
import subprocess
import sys

from tests.conftest import ROOT, counts, play


def test_plays_to_the_piece_cap_and_records_v1(fake_engine, tmp_path):
    r, rows = play(fake_engine(), tmp_path / "g")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    run = rows[0]
    assert (run["kind"], run["mode"], run["decision"], run["prompt"], run["protocol"]) == \
        ("run", "tetris-tool", "verbs", "v1", "tetris-v3")
    assert "first_turn_max_tokens" not in run and "max_tokens" not in run["sampler"]
    assert rows[-1] == {"kind": "summary", "termination": "max_pieces", "game_over": False, "pieces": 3,
                        "lines": rows[-1]["lines"], "score": rows[-1]["score"], "frames": rows[-1]["frames"]}
    assert "ERROR" not in r.stdout


def test_out_of_room_presses_wait_and_starts_fresh_never_retried(fake_engine, tmp_path):
    """A reply that runs until the context has no room left: journalled as cut off (reason "context"), never looped back,
    never nudged, never retried. Wait is pressed (LOST:) and the next request is a fresh conversation on the board as it
    is, on whatever turn it happened. LOST is not an ERROR."""
    r, rows = play(fake_engine(length_rate=0.6, seed=0), tmp_path / "g", pieces=4)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    n = counts(rows)
    assert n["cut"] > 0 and n["lost"] == n["cut"] and n["hidden"] == 0, n
    assert n["nudges"] == 0                             # a cut-off reply is never treated as no-tool-call
    assert "ERROR" not in r.stdout and "CAPPED:" not in r.stdout and "RESET:" not in r.stdout
    assert r.stdout.count("LOST:") == n["lost"]
    cut = [x for x in rows if x.get("kind") == "capped"]
    assert all(x["usage"]["prompt_tokens"] + x["usage"]["completion_tokens"] == 100000 for x in cut)
    assert all("attempt" not in x for x in cut)
    assert {x["conv_turn"] > 0 for x in cut} == {True, False}   # both turns played, and handled alike
    for i, x in enumerate(rows):
        if x.get("kind") == "capped":                  # never retried: the wait for it comes next
            assert rows[i + 1].get("parse_error") == "capped" and rows[i + 1]["action"] == "wait", rows[i + 1]
        if x.get("parse_error") == "capped":           # every lost decision starts a fresh conversation
            nxt = next((y for y in rows[i + 1:] if "conv_turn" in y), None)
            if nxt is not None:
                assert nxt["conv_turn"] == 0 and nxt.get("conv_reset") in ("out of room", "new piece"), nxt


def test_no_tool_call_presses_wait_then_a_user_turn(fake_engine, tmp_path):
    """A reply with no tool call: wait is pressed, counted as a nudge, and the next request carries that reply
    and a user turn saying so (the only valid next message). A NUDGE is not an ERROR."""
    r, rows = play(fake_engine(no_call_rate=0.5, seed=1), tmp_path / "g", pieces=4)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    n = counts(rows)
    nudged = [x for x in rows if x.get("parse_error") == "no tool call"]
    assert n["nudges"] == len(nudged) > 0
    assert all(x["action"] == "wait" for x in nudged)
    assert r.stdout.count("NUDGE:") == n["nudges"] and "ERROR" not in r.stdout


def test_a_nudge_under_a_last_user_template_is_not_lost_history(fake_engine, tmp_path):
    """A last-user-turn template drops the piece's thinking at a nudge's user turn, so the next prompt shrinks: the
    model's own exit, not lost history (1728 game 8, reply 190, once logged ERROR: history not carried)."""
    for seed in range(10):
        r, rows = play(fake_engine(no_call_rate=0.5, length_rate=0.2, seed=seed, thinking="last_user"),
                       tmp_path / f"g{seed}", pieces=4)
        assert r.returncode == 0, r.stdout[-2000:]
        assert "history not carried" not in r.stdout, (seed, r.stdout[-3000:])


def test_lost_history_is_an_error(fake_engine, tmp_path):
    """An engine that renders only the first message: the prompt stops growing, and the player says so."""
    r, _ = play(fake_engine(thinking="forget"), tmp_path / "g", pieces=2)
    assert "ERROR: history not carried" in r.stdout


def test_parallel_counts_each_game_when_it_exits(fake_engine, tmp_path):
    """--parallel: every game reports its exit, and the last progress line counts all of them."""
    sampler = tmp_path / "s.json"
    sampler.write_text('{"temperature": 1.0}')
    argv = [sys.executable, str(ROOT / "topout-play.py"), "--apibase", fake_engine(), "--model", "fake",
            "--output", str(tmp_path / "g"), "--sampler", str(sampler), "--seed", "1", "--lag-frames", "12",
            "--context-length", "100000", "--max-pieces", "2", "--parallel", "3"]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stdout[-2000:]
    assert sorted(line.split()[0] for line in r.stdout.splitlines() if " exited " in line) == ["[g0]", "[g1]", "[g2]"]
    last = [line for line in r.stdout.splitlines() if line.startswith("[") and "/6]" in line][-1]
    assert last.startswith("[6/6]") and "games running=0" in last, last
    assert all((tmp_path / "g" / str(i) / "journal.jsonl").exists() for i in range(3))


def test_games_beyond_parallel_queue_and_all_play(fake_engine, tmp_path):
    """--games 5 --parallel 2: never more than 2 games running, each next game starting as one ends, all 5 played."""
    sampler = tmp_path / "s.json"
    sampler.write_text('{"temperature": 1.0}')
    argv = [sys.executable, str(ROOT / "topout-play.py"), "--apibase", fake_engine(), "--model", "fake",
            "--output", str(tmp_path / "g"), "--sampler", str(sampler), "--seed", "1", "--lag-frames", "12",
            "--context-length", "100000", "--max-pieces", "2", "--games", "5", "--parallel", "2"]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stdout[-2000:]
    running, peak, order = 0, 0, []
    for line in r.stdout.splitlines():                 # started / exited are printed under the pool's lock, in order
        if line.endswith("] started"):
            running += 1
            order.append(line.split()[0])
        elif " exited " in line:
            running -= 1
        peak = max(peak, running)
    assert peak == 2, r.stdout[-2000:]
    assert order == [f"[g{i}]" for i in range(5)]
    last = [line for line in r.stdout.splitlines() if line.startswith("[") and "/10]" in line][-1]
    assert last.startswith("[10/10]") and "running=0 queued=0" in last, last
    assert all((tmp_path / "g" / str(i) / "journal.jsonl").exists() for i in range(5))


def test_games_below_parallel_is_refused(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "topout-play.py"), "--apibase", "http://x/v1", "--model", "fake",
                        "--output", str(tmp_path / "g"), "--sampler", str(tmp_path / "s.json"), "--seed", "1",
                        "--lag-frames", "12", "--context-length", "100000", "--games", "2", "--parallel", "3"],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert r.returncode != 0 and "--games (2) must be >= --parallel (3)" in r.stderr


def test_a_sampler_with_an_output_cap_is_refused(tmp_path):
    """topout sends no output cap: a sampler carrying max_tokens or max_completion_tokens is refused before anything
    plays, because a cap censors the planning distribution."""
    for field in ("max_tokens", "max_completion_tokens"):
        sampler = tmp_path / f"{field}.json"
        sampler.write_text(json.dumps({field: 49152, "temperature": 1.0}))
        r = subprocess.run([sys.executable, str(ROOT / "topout-play.py"), "--apibase", "http://x/v1", "--model", "fake",
                            "--output", str(tmp_path / field), "--sampler", str(sampler), "--seed", "1",
                            "--lag-frames", "12", "--context-length", "100000"],
                           capture_output=True, text=True, timeout=60, cwd=ROOT)
        assert r.returncode != 0 and f"the sampler sets {field}" in r.stderr, r.stderr
        assert not (tmp_path / field / "journal.jsonl").exists()


def test_a_cut_with_room_left_is_an_output_cap_and_an_error(fake_engine, tmp_path):
    """A reply cut off with room left in the context means an output cap is set somewhere topout cannot see (an engine
    default, the weights' generation_config max_new_tokens). It is played as out of room, and each one is an ERROR,
    because it is censoring again."""
    r, rows = play(fake_engine(length_rate=0.6, seed=0, cap=500), tmp_path / "g", pieces=4)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    n = counts(rows)
    assert n["hidden"] == n["cut"] > 0 and n["lost"] == n["cut"], n
    assert r.stdout.count("an output cap is set somewhere") == n["hidden"]
    assert all(x["usage"]["completion_tokens"] == 500 for x in rows if x.get("kind") == "capped")


def test_conversation_filling_the_context_is_out_of_room(fake_engine, tmp_path):
    """A piece's conversation that grows until the engine refuses it as too long (the 400 of SGLang, llama-server,
    vLLM < 0.32, and vLLM when the prompt alone fills the context) is out of room like a cut reply: wait pressed, a fresh
    conversation. Nothing is predicted; the engine judges fit."""
    for clamp in (False, True):
        r, rows = play(fake_engine(context=3000, clamp=clamp), tmp_path / f"g{clamp}", pieces=4, context_length=3000)
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
        assert "ERROR" not in r.stdout and "RESET:" not in r.stdout
        n = counts(rows)
        assert n["lost"] > 0 and n["hidden"] == 0, n
        assert r.stdout.count("LOST:") == n["lost"]
        for i, x in enumerate(rows):
            if x.get("parse_error") == "capped":
                assert x["action"] == "wait"
                nxt = next((y for y in rows[i + 1:] if "conv_turn" in y), None)
                if nxt is not None:
                    assert nxt["conv_turn"] == 0 and nxt.get("conv_reset") in ("out of room", "new piece"), nxt
    r0, rows0 = play(fake_engine(), tmp_path / "g0", pieces=4)
    assert r0.returncode == 0 and "LOST:" not in r0.stdout and counts(rows0)["lost"] == 0


def test_context_overflow_matches_vllm_033_refusals():
    """The 400s vLLM 0.33.0 still sends, copied from its source: renderers/params.py _token_len_check (a prompt that
    alone passes the context) and serve/utils/api_utils.py get_max_tokens. Both must read as a context overflow."""
    import importlib.util

    import requests
    spec = importlib.util.spec_from_file_location("topout_play", ROOT / "topout-play.py")
    tp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tp)
    for message in ("This model's maximum context length is 131072 tokens. However, your prompt contains 131080 input "
                    "tokens, which exceeds this limit even without any output tokens. Please reduce the length of the "
                    "input prompt.",
                    "Input length (131080) exceeds model's maximum context length (131072)."):
        r = requests.Response()
        r.status_code = 400
        r._content = json.dumps({"error": {"message": message, "type": "BadRequestError", "code": 400}}).encode()
        assert tp.context_overflow(r), message


# A request that produced no result (no finish_reason) is sent again, identically, at most twice; then the game ends.
# A flare must leave the game exactly as if it had not happened.

def _no_ms(rows):
    return [{k: v for k, v in r.items() if k != "call_ms"} for r in rows]


def test_requests_without_a_result_are_sent_again_and_leave_the_game_untouched(fake_engine, tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()             # one leaf name: the sampler file names the run
    clean_r, clean = play(fake_engine(seed=3), tmp_path / "a" / "g", pieces=4)
    assert clean_r.returncode == 0, clean_r.stderr
    flared_r, flared = play(fake_engine(seed=3, fail={4: "502", 5: "drop", 9: "drop"}), tmp_path / "b" / "g", pieces=4)
    assert flared_r.returncode == 0, flared_r.stderr
    diffs = [(i, sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k)))
             for i, (a, b) in enumerate(zip(_no_ms(flared), _no_ms(clean))) if a != b]
    assert len(flared) == len(clean) and not diffs, (len(flared), len(clean), diffs[:5])  # the same game, press for press
    errors = [line for line in flared_r.stdout.splitlines() if "ERROR: request produced no result" in line]
    assert len(errors) == 3 and all("sent again" in e for e in errors), errors
    assert "attempt 2 of 3" in errors[1]                         # 4 and 5 are one request, failing twice


def test_a_request_without_a_result_three_times_ends_the_game(fake_engine, tmp_path):
    r, rows = play(fake_engine(seed=3, fail={4: "502", 5: "drop", 6: "502"}), tmp_path / "g", pieces=4)
    assert r.returncode == 1
    errors = [line for line in r.stdout.splitlines() if "ERROR: request produced no result" in line]
    assert len(errors) == 3 and "the game ends" in errors[-1], errors
    assert rows and rows[-1].get("kind") != "summary"            # unfinished: never published as a game


def test_a_runaway_of_tool_calls_plays_until_the_lock_then_a_fresh_conversation(fake_engine, tmp_path):
    api = fake_engine(seed=3, burst=(3, "wait", 20000))
    r, rows = play(api, tmp_path / "g", pieces=3)
    assert r.returncode == 0, r.stderr
    burst_ticks = [x for x in rows if x.get("kind") == "tick" and x.get("calls") == 20000]
    assert 0 < len(burst_ticks) < 100                            # every press until the lock, none after it
    after = fake_engine.bodies()[3]                                   # the request after the burst (request 3, no failures)
    assert [m["role"] for m in after["messages"]] == ["user"]    # a fresh conversation: no 20,000 tool results
    assert rows[-1]["kind"] == "summary"
