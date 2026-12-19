"""Decisions: planning and execution never pooled; truncated counts decisions the model ran out of room for, not cut replies."""
from __future__ import annotations

import json

from topout import decisions


def _reply(kind, piece, turn, tokens, verbs, **kw):
    calls = [{"function": {"name": v, "arguments": "{}"}} for v in verbs]
    return json.dumps({"kind": kind, "pieces": piece, "conv_turn": turn, "usage": {"completion_tokens": tokens},
                       "tool_calls": calls, **kw})


def test_phases_split_by_conversation_turn_and_a_truncated_reply_has_no_calls():
    records = [json.loads(x) for x in [
        _reply("capped", 1, 0, 49152, []),                       # truncated plan, then its retry
        _reply("reply", 1, 0, 3000, ["start"]),
        _reply("tick", 1, 1, 100, ["left", "drop"]),
        json.dumps({"kind": "tick", "pieces": 1, "conv_turn": 1, "action": "drop"}),       # same reply's second press
        _reply("tick", 1, 2, 50, [], parse_error="no tool call"),
        _reply("tick", 2, 0, 2000, ["start", "drop"])]]
    (plan, execute), per_piece = decisions.merge([decisions.count(records)])
    assert (plan["n"], execute["n"], plan["cut_replies"], plan["truncated"]) == (3, 2, 1, 0)     # a retry that worked cost nothing
    assert plan["calls"] == {1: 1, 2: 1} and execute["calls"] == {2: 1, 0: 1}      # the nudge is the 0
    assert plan["verbs"] == {"start": 2, "drop": 1} and execute["verbs"] == {"left": 1, "drop": 1}
    assert per_piece == {4: 1, 1: 1}                         # both phases, every attempt
    # by length: the nudge sits in its own reply's bin, in its own phase; the cut plan has no call either and is not one
    assert plan["nudged"] == {} and execute["nudged"] == {decisions.token_bin(50): 1}
    assert plan["cut"] == {decisions.token_bin(49152): 1}
    assert [r[2:] for r in decisions.by_tokens(plan)] == [(1, 0, 0), (1, 0, 0), (1, 1, 0)]     # 2,000 and 3,000 tokens are two bins
    assert [r[2:] for r in decisions.by_tokens(execute)] == [(1, 0, 1), (1, 0, 0)]
    # summed between token edges: everything below the first edge and from the last up are rows too, and none is lost
    at = decisions.bin_at
    assert [r[2:] for r in decisions.by_tokens(plan, [at(2048), at(4096)])] == [(1, 0, 0), (1, 0, 0), (1, 1, 0)]
    assert [r[2:] for r in decisions.by_tokens(plan, [at(4096)])] == [(2, 0, 0), (1, 1, 0)]
    assert [r[2:] for r in decisions.by_tokens(execute, [at(64)])] == [(1, 0, 1), (1, 0, 0)]


def test_wilson_against_values_worked_by_hand():
    lo, hi = decisions.wilson(0, 10)
    assert lo == 0 and abs(hi - 0.2775) < 5e-4                    # z^2 / (n + z^2)
    lo, hi = decisions.wilson(5, 10)
    assert abs(lo - 0.2366) < 5e-4 and abs(hi - 0.7634) < 5e-4
    assert decisions.wilson(0, 0) == (0.0, 1.0)


def test_a_truncated_decision_is_counted_in_its_phase_and_is_not_a_reply():
    capped = lambda turn: _reply("capped", 1, turn, 49152, [])
    records = [json.loads(x) for x in [
        *[capped(0)] * 4,                                         # every attempt cut off: wait pressed, rebooted
        _reply("tick", 1, 0, 49152, [], action="wait", parse_error="capped"),
        _reply("tick", 1, 0, 3000, ["start", "drop"])]]
    (plan, execute), _ = decisions.count(records)
    assert (plan["n"], plan["cut_replies"], plan["truncated"], execute["truncated"]) == (5, 4, 1, 0)
    assert decisions.rates(plan)["truncated"] == 1 / 2            # two decisions: the truncated one and the accepted reply


def test_out_of_room_is_one_truncated_decision_with_or_without_a_reply():
    """Journals from 2026-11-28 on: no retries, so a decision the model ran out of room for is one cut reply and its
    wait; a conversation refused as too long is a truncated decision with no reply at all."""
    records = [json.loads(x) for x in [
        _reply("capped", 1, 2, 90000, [], reason="context"),          # ran out of room mid-piece
        _reply("tick", 1, 2, 90000, [], action="wait", parse_error="capped", reason="context"),
        json.dumps({"kind": "tick", "pieces": 1, "conv_turn": 3, "action": "wait", "parse_error": "capped",
                    "reason": "refused"}),                            # refused as too long: no reply
        _reply("tick", 1, 0, 3000, ["start", "drop"])]]
    (plan, execute), _ = decisions.count(records)
    assert (plan["n"], plan["cut_replies"], plan["truncated"]) == (1, 0, 0)
    assert (execute["n"], execute["cut_replies"], execute["truncated"]) == (1, 1, 2)
