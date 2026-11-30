"""topout-play: an LLM plays NES Tetris (tetris100) through tool calls, one tool per button.

Contract. Plays: talks to one OpenAI-compatible endpoint, presses buttons, and writes OUTPUT/journal.jsonl (with
--games, OUTPUT/<i>/journal.jsonl per game) and nothing else. The journal is the record of everything that happened;
the player computes no statistic over it: its summary holds only how the game ended, and every count, rate or
distribution is analysis (topout-plot, topout-explore, ...). Prints live events for whoever
watches: one progress line per press, and NUDGE: / LOST: / ERROR: lines.

The decisions are the tools: start() left() right() rotate() drop() wait(), against any OpenAI-compatible
chat completions endpoint that parses tool calls. The game, its timing and the v1 instructions are
topout's (topout/game.py, topout/prompt.py):

- Every piece is one conversation. Its one user turn is the board, the instructions and "the game is
  paused: press start to resume"; after that come only tool calls and tool results until the piece locks,
  then it resets. A template that renders thinking only after the last user turn therefore renders all of
  the piece's thinking.
- tool_choice "auto": nothing is forced (every forcing technique is brittle per engine). The instructions
  say every reply is tool calls. parallel_tool_calls is never sent.
- A reply may make several calls. They run in order, one after another, each costing game time while the
  piece falls, each result the board after that press. Calls left once the piece has locked are not
  read: the next piece starts a fresh conversation, so their results would never be sent. A button before start,
  or start once running, is refused and costs nothing.
- A reply with no tool call is not asked again: wait is pressed, and the reply stays in the conversation
  followed by a user turn saying so (the only valid next message). A last-user-turn template stops
  rendering the thinking before it; that is the model's own exit (a "nudge").
- No output cap is sent (the sampler may not carry max_tokens) and no reply is retried: a cap, a retry or a rule
  that depends on the turn each picks which replies survive, and the replies that fit are a cherry-pick of the
  planning distribution. The model's only wall is the context.
- A request that produced no result (no finish_reason: the connection failed, or an error came back that is not the
  engine refusing the conversation as too long) is sent again, identically, at most twice: no reply was received,
  so nothing is selected, and game time does not pass while waiting. Each failed attempt is an ERROR line; after
  the third the game ends (exit 1).
- Out of room: when the model has used the context up, wait is pressed (a lost decision) and the piece's
  conversation starts fresh on the board as it now is, on every turn alike. Engines say so two ways: a reply cut off
  with finish_reason "length" (vLLM >= 0.32 clamps the output budget to the room left), or a 400 refusing the
  conversation as too long (SGLang, llama-server, vLLM < 0.32, and vLLM when the prompt alone fills the context). The
  engine is the only judge of fit; nothing is predicted. A reply cut off with room left in the context means an output
  cap is set somewhere topout cannot see (an engine default, the weights' generation_config max_new_tokens): it is
  played as out of room and printed as an ERROR, because it is censoring again.

tetris100: the game is --max-pieces long, counted in pieces. It ends once piece --max-pieces has locked
and its clear has played out, or at a top-out.

Journal (journal.jsonl): a "run" record, one "tick" per executed press (the board and text shown before it,
the action, frames and the per-frame "inputs"), the reply's usage / reasoning / content / tool_calls on
its first tick, "capped" records for cut-off replies, "reply" records for replies that pressed nothing, and
a "summary": how the game ended (termination, pieces, lines, score, frames). The seed and the inputs replay the game
exactly (topout-video.py).

Prints one "[pieces/max_pieces]" line per press; errors are lines containing "ERROR:". LOST: and NUDGE: are the
model's behaviour, measured, not errors.

Usage:
    python topout-play.py --apibase URL/v1 --model NAME --output DIR --sampler FILE
                          --seed N --lag-frames N --context-length N [--max-pieces 100] [--games N] [--parallel P]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

from topout import game as tg
from topout.calls import button_of, call_text
from topout.parallel import fan_out
from topout.prompt import BUTTONS, INSTRUCTIONS, NUDGE, TOOLS, state_text

# Each engine's context-overflow refusal, read from its source: vLLM (renderers/params.py "This model's
# maximum context length is ..."); SGLang (tokenizer_manager "... longer than the model's context length",
# "Requested token count exceeds the model's maximum context length"); llama-server (type
# exceed_context_size_error). Any other 400 is not this.
CONTEXT_OVERFLOW = ("maximum context length", "longer than the model's context length",
                    "exceeds the available context size", "larger than the max context size")


NO_RESULT_ATTEMPTS = 3      # a request that produced no result is sent at most this many times in all


def finish_reason(r: requests.Response) -> str | None:
    """The reply's finish_reason; None when the response carries none (an error body, or not JSON)."""
    try:
        return r.json()["choices"][0]["finish_reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def context_overflow(r: requests.Response) -> bool:
    """True when the engine refused the request because the conversation does not fit its context."""
    if r.status_code != 400:
        return False
    try:
        err = r.json()
        err = err.get("error", err) if isinstance(err, dict) else {}
    except ValueError:
        err = {}
    if isinstance(err, dict) and err.get("type") == "exceed_context_size_error":
        return True
    text = (err.get("message") if isinstance(err, dict) else None) or r.text
    return any(phrase in text for phrase in CONTEXT_OVERFLOW)


def play(a) -> int:
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    sampler = json.loads(Path(a.sampler).read_text())
    url = a.apibase.rstrip("/") + "/chat/completions"
    game, session = tg.Game(a.seed), requests.Session()
    journal = open(out / "journal.jsonl", "w")
    journal.write(json.dumps({"kind": "run", "mode": "tetris-tool", "decision": "verbs", "url": url, "model": a.model,
                              "protocol": "tetris-v3", "prompt": "v1",
                              "instructions": INSTRUCTIONS,
                              "seed": a.seed, "max_pieces": a.max_pieces,
                              "inputs": "per tick, the buttons held on each frame, run-length [[buttons, frames], ...]",
                              "tick": "max(lag, until the play area changes) or the lock, then 2 frames still at playState 1 or 3",
                              "lag_frames": a.lag_frames, "max_frames_per_tick": a.max_frames_per_tick,
                              "board": "text", "drop_rows": tg.DROP_ROWS,
                              "conversation": "piece: one user turn (paused), then tool calls and results, thinking carried",
                              "tool_choice": "auto", "no_tool_call": "wait pressed, then a user turn: " + NUDGE,
                              "on_length": "out of room (a reply cut off at the context, or the conversation refused "
                                           "as too long): wait pressed and the piece's conversation starts fresh on "
                                           "the board as it is; no output cap sent, nothing retried, every turn alike",
                              "tools": TOOLS, "context_length": a.context_length,
                              "sampler": sampler, "sampler_name": Path(a.sampler).stem}) + "\n")
    decisions = replies = 0       # numbered in the live lines and the records; never summarised
    conv: list = []
    conv_piece, conv_last, running, nudged = None, None, False, False
    reboot = None                 # "out of room": start the piece's conversation over on the next request

    def out_of_room(rec: dict, why: str) -> None:
        """Wait pressed for a decision the model ran out of room for (a lost decision); the next request starts the
        piece's conversation over on the board as it is then."""
        nonlocal decisions, tick, reboot
        rec["frames"] = tg.apply(game, "wait", a.lag_frames, a.max_frames_per_tick)
        rec["inputs"] = game.inputs_since(start)
        journal.write(json.dumps(rec) + "\n")
        journal.flush()
        decisions += 1
        tick += 1
        reboot = "out of room"
        print(f"LOST: decision {decisions}: {why}; wait pressed, a fresh conversation", flush=True)
        print(f"[{rec['pieces']}/{a.max_pieces}] wait lines={rec['lines']} decision={decisions}", flush=True)

    tick = 0
    while not game.game_over:
        info = game.info()
        if info["pieces"] > a.max_pieces:     # piece max_pieces has locked, its clear played out
            break
        start = len(game.inputs)
        if not game.piece_in_play:
            rec = {"kind": "tick", "tick": tick, **info, "action": None, "no_piece": True,
                   "frames": tg.advance_to_piece(game, a.max_frames_per_tick)}
            rec["inputs"] = game.inputs_since(start)
            journal.write(json.dumps(rec) + "\n")
            journal.flush()
            tick += 1
            continue
        reset = None
        if conv_piece != info["pieces"]:
            reset = "new piece"
        elif reboot:
            reset = reboot
        if reset:   # a fresh paused user turn on the board as it is now
            text = f"{state_text(game.board_text(), info)}\n\n{INSTRUCTIONS}"
            conv = [{"role": "user", "content": [{"type": "text", "text": text}]}]
            conv_piece, conv_last, running, seen = info["pieces"], None, False, text
        reboot = None
        conv_turn = sum(m["role"] == "assistant" for m in conv)
        body = {"model": a.model, "messages": conv, "tools": TOOLS, "tool_choice": "auto", **sampler}
        for attempt in range(1, NO_RESULT_ATTEMPTS + 1):
            t0 = time.monotonic()
            try:
                r = session.post(url, json=body, timeout=a.timeout)
            except requests.RequestException as e:
                why = f"{type(e).__name__}: {e}"
            else:
                ms = round((time.monotonic() - t0) * 1000, 1)
                if context_overflow(r) or finish_reason(r) is not None:
                    break
                why = f"({r.status_code}): {r.text[:500]}"
            last = attempt == NO_RESULT_ATTEMPTS
            print(f"ERROR: request produced no result, attempt {attempt} of {NO_RESULT_ATTEMPTS} {why}"
                  f"{'; the game ends' if last else '; sent again'}", flush=True)
            if last:
                return 1
        if context_overflow(r):      # the engine is the judge of fit
            if conv_turn == 0:       # a fresh conversation has nothing left to drop: that is broken
                print(f"ERROR: engine refused a fresh conversation as too long: {r.text[:500]}", flush=True)
                r.raise_for_status()
            out_of_room({"kind": "tick", "tick": tick, **game.info(), "conv_turn": conv_turn, "conv_reset": reset,
                         "board": game.board_text(), "text": seen, "action": "wait", "parse_error": "capped",
                         "reason": "refused", "plan": None, "call": 0, "calls": 0},
                        f"piece {info['pieces']} conversation ({conv_turn} replies) refused by the engine as too long")
            continue
        resp = r.json()
        msg = resp["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        usage = resp.get("usage") or {}
        replies += 1
        reasoning = msg.get("reasoning") or msg.get("reasoning_content")
        pt, ct = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        # Check: the history reached the prompt. After a nudge the prompt may shrink (the nudge is a user turn
        # and a last-user-turn template drops the thinking before it): the template answering the model's exit.
        carry = None
        if conv_turn > 0 and conv_last:
            carry = {"grew": pt - conv_last[0], "last_completion": conv_last[1], "after_nudge": nudged}
            if carry["grew"] <= 0 and not nudged:
                print(f"ERROR: history not carried at reply {replies}: prompt grew {carry['grew']}", flush=True)
        reply = {"reply": replies, "conv_turn": conv_turn, "conv_reset": reset, "carry_check": carry,
                 "max_tokens": body.get("max_tokens"),
                 "content": msg.get("content"), "reasoning": reasoning, "usage": usage, "call_ms": ms,
                 "finish_reason": resp["choices"][0].get("finish_reason"), "tool_calls": calls}
        if reply["finish_reason"] == "length":       # out of room: not looped back, not nudged, not retried
            reply["reason"] = "context" if pt + ct >= a.context_length else "max_tokens"
            journal.write(json.dumps({"kind": "capped", **reply, "pieces": info["pieces"]}) + "\n")
            journal.flush()
            if reply["reason"] == "max_tokens":
                print(f"ERROR: reply {replies} cut off at {ct} completion tokens with room left in the context "
                      f"({pt} + {ct} < {a.context_length}): an output cap is set somewhere topout sends none (the "
                      "engine's default, or the weights' generation_config max_new_tokens)", flush=True)
            out_of_room({"kind": "tick", "tick": tick, **game.info(), **reply, "board": game.board_text(),
                         "text": seen, "action": "wait", "parse_error": "capped", "plan": None, "call": 0,
                         "calls": 0},
                        f"reply {replies} cut off at {pt} + {ct} of {a.context_length} tokens (piece {info['pieces']})")
            continue
        conv_last = (pt, ct)
        nudged = False             # only an accepted reply moves on from a nudge
        if not calls:              # no tool call: wait is pressed and the model is told so in a user turn
            nudged = True
            rec = {"kind": "tick", "tick": tick, **game.info(), **reply, "board": game.board_text(), "text": seen,
                   "action": "wait", "parse_error": "no tool call", "plan": None, "call": 0, "calls": 0}
            rec["frames"] = tg.apply(game, "wait", a.lag_frames, a.max_frames_per_tick)
            rec["inputs"] = game.inputs_since(start)
            journal.write(json.dumps(rec) + "\n")
            journal.flush()
            decisions += 1
            tick += 1
            running = True
            board = (state_text(game.board_text(), game.info()) if game.piece_in_play
                     else "The piece locked.")
            seen = f"{NUDGE}\n\n{board}"
            conv += [{"role": "assistant", "content": msg.get("content") or "", "reasoning_content": reasoning or ""},
                     {"role": "user", "content": [{"type": "text", "text": seen}]}]
            print(f"NUDGE: no tool call at reply {replies} ({reply['finish_reason']}); wait pressed", flush=True)
            print(f"[{rec['pieces']}/{a.max_pieces}] wait lines={rec['lines']} decision={decisions}", flush=True)
            continue
        conv.append({"role": "assistant", "content": msg.get("content") or "",
                     "reasoning_content": reasoning or "", "tool_calls": calls})
        plan = " ".join(call_text(c) for c in calls)
        pressed, piece = 0, info["pieces"]
        for i, c in enumerate(calls):
            button, why = button_of(c)
            if game.game_over or not game.piece_in_play or game.info()["pieces"] != piece:
                break        # the rest are never pressed, and the next piece starts a fresh conversation
            if why:
                result, button = f"Not pressed: {why}.", None
            elif button == "start":
                result = ("The game is already running." if running else
                          f"Resumed.\n\n{state_text(game.board_text(), game.info())}")
                running = True
            elif not running:
                result, button = "Not pressed: the game is paused; press start first.", None
            else:
                start, before = len(game.inputs), game.info()
                rec = {"kind": "tick", "tick": tick, **before, **(reply if pressed == 0 else {}),
                       "conv_turn": conv_turn, "conv_reset": reset if pressed == 0 else None,
                       "board": game.board_text(), "text": seen, "action": button, "parse_error": None,
                       "plan": plan, "reply": replies, "call": i, "calls": len(calls)}
                rec["frames"] = tg.apply(game, button, a.lag_frames, a.max_frames_per_tick)
                rec["inputs"] = game.inputs_since(start)
                journal.write(json.dumps(rec) + "\n")
                journal.flush()
                pressed += 1
                decisions += 1
                tick += 1
                print(f"[{rec['pieces']}/{a.max_pieces}] {button} lines={rec['lines']} decision={decisions}",
                      flush=True)
                if game.piece_in_play:
                    result = f"Pressed {button}.\n\n{state_text(game.board_text(), game.info())}"
                else:
                    result = f"Pressed {button}. The piece locked."
            conv.append({"role": "tool", "tool_call_id": c.get("id"), "content": result})
            seen = result
        if not pressed:
            journal.write(json.dumps({"kind": "reply", **reply, "plan": plan, "pieces": piece}) + "\n")
            journal.flush()
    end = game.info()
    # how the game ended, which only the player knows; every count over the records is analysis
    summary = {"kind": "summary", "termination": "game_over" if game.game_over else "max_pieces",
               "game_over": game.game_over, "pieces": end["pieces"] if game.game_over else a.max_pieces,
               "lines": end["lines"], "score": end["score"], "frames": len(game.inputs)}
    journal.write(json.dumps(summary) + "\n")
    journal.close()
    print(json.dumps(summary))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apibase", required=True, help="engine base URL ending in /v1")
    p.add_argument("--model", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--sampler", required=True,
                   help="JSON file of chat-completions sampling fields (temperature, top_p, chat_template_kwargs); no "
                        "max_tokens: topout sends no output cap")
    p.add_argument("--seed", type=int, required=True, help="deal seed (gym np_random -> NES RNG)")
    p.add_argument("--lag-frames", type=int, required=True,
                   help="minimum game frames per button: the perception lag (12 = 200 ms)")
    p.add_argument("--context-length", type=int, required=True,
                   help="the engine's context window (max_model_len): a reply cut off at prompt + completion = this "
                        "ran out of room; cut off below it, an output cap is set somewhere (ERROR)")
    p.add_argument("--max-pieces", type=int, default=100,
                   help="tetris100: the game ends once this piece has locked (and cleared), or at a top-out")
    p.add_argument("--max-frames-per-tick", type=int, default=1200,
                   help="safety cap on the frames one press may run")
    p.add_argument("--timeout", type=float, default=None,
                   help="per request; a stall detector, not a budget. Default --context-length / 5 seconds: a reply "
                        "may now run to the whole context, and one slower than 5 tok/s over all of it is stalled")
    p.add_argument("--games", type=int, default=None,
                   help="games of this seed to play in all, each under OUTPUT/<i> (default: --parallel)")
    p.add_argument("--parallel", type=int, default=1,
                   help="games playing at once against the engine; as one ends the next starts, until --games")
    a = p.parse_args()
    if a.lag_frames < 1:
        p.error("--lag-frames must be >= 1: a decision of 0 frames observes a state the game holds for no time")
    if a.max_pieces < 1:
        p.error("--max-pieces must be >= 1")
    if a.context_length <= 0:
        p.error("--context-length must be positive")
    if a.parallel < 1:
        p.error("--parallel must be >= 1")
    if a.games is None:
        a.games = a.parallel
    if a.games < a.parallel:
        p.error(f"--games ({a.games}) must be >= --parallel ({a.parallel}): slots beyond the games would sit idle")
    capped = {"max_tokens", "max_completion_tokens"} & set(json.loads(Path(a.sampler).read_text()))
    if capped:
        p.error(f"the sampler sets {', '.join(sorted(capped))}: topout sends no output cap (a cap censors the "
                "planning distribution)")
    if a.timeout is None:
        a.timeout = a.context_length / 5
    if a.games > 1:
        return fan_out(a.games, a.parallel, a.output, a.max_pieces)
    return play(a)


if __name__ == "__main__":
    sys.exit(main())
