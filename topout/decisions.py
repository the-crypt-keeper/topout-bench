"""Replies by phase: planning (conv_turn 0) and execution (the rest), counted, never pooled.

Contract. Counts a journal's replies; draws nothing. topout/figures.py draws these counts.

A reply is planning when it opens a conversation: a piece's first reply, or the first after a restart (and, in journals
before 2026-11-28, a retry of it). Every reply the engine returned counts, a truncated one included. Replies per piece is
a property of the piece, so it is counted over both phases.

A decision is what pressed something: an accepted reply (one not cut off), or a truncated one, where the driver pressed
wait (its tick, parse_error "capped"; topout-play's LOST line). From 2026-11-28 a truncated decision is one the model ran out
of room for: a reply cut off at the context, or the conversation refused as too long (no reply). In older journals it was one
where every capped attempt was cut off (a max_tokens cap and retries; the run record's on_length says which), and a cut
attempt whose retry succeeded cost no decision: it is in the token bins (cut), not in truncated. Truncated is counted in
the phase of its turn.

A nudged reply (one with no tool call) is counted in its token bin too (nudged), as a cut reply is (cut), so either can
be read against the length of the reply it ended: by_tokens, with wilson for a share's interval. The bin is the whole
reply's completion tokens.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable

from topout.calls import is_reply
from topout.prompt import BUTTONS

VERBS = list(BUTTONS)
BINS, LOW, HIGH = 28, 4, 18            # token bins, log2 range: 16 to 256k, two to an octave
CALLS, REPLIES = 6, 16                 # the last bar of each is "or more"


def token_bin(t: int) -> int:
    return min(BINS - 1, max(0, int((math.log2(max(t, 1)) - LOW) / (HIGH - LOW) * BINS)))


def _empty() -> dict:
    return dict(n=0, tokens=[], bins=Counter(), cut=Counter(), nudged=Counter(), calls=Counter(), verbs=Counter(), truncated=0, cut_replies=0)


def count(records: Iterable[dict]) -> tuple[list[dict], Counter]:
    """Counts for planning (0) and execution (1), and replies per piece, over one game's records."""
    out, pieces = [_empty(), _empty()], Counter()
    for r in records:
        if r.get("kind") == "tick" and r.get("parse_error") == "capped":
            out[0 if r["conv_turn"] == 0 else 1]["truncated"] += 1
            continue
        if not is_reply(r):
            continue
        d, t = out[0 if r["conv_turn"] == 0 else 1], int((r["usage"] or {}).get("completion_tokens") or 0)
        d["n"] += 1
        d["tokens"].append(t)
        d["bins"][token_bin(t)] += 1
        pieces[r["pieces"]] += 1
        if r["kind"] == "capped":
            d["cut_replies"] += 1
            d["cut"][token_bin(t)] += 1
            continue
        calls = r.get("tool_calls") or []
        d["calls"][min(len(calls), CALLS)] += 1
        if not calls:
            d["nudged"][token_bin(t)] += 1
        for c in calls:
            d["verbs"][(c.get("function") or {}).get("name")] += 1
    return out, Counter(min(n, REPLIES) for n in pieces.values())


def merge(games: Iterable[tuple[list[dict], Counter]]) -> tuple[list[dict], Counter]:
    out, per_piece = [_empty(), _empty()], Counter()
    for both, pieces in games:
        per_piece.update(pieces)
        for d, g in zip(out, both):
            for k, v in g.items():
                d[k].update(v) if isinstance(v, Counter) else d.__setitem__(k, d[k] + v)
    return out, per_piece


def share(counter: Counter, keys) -> list[float]:
    total = sum(counter.values()) or 1
    return [counter[k] / total for k in keys]


def bin_edges(k: int) -> tuple[float, float]:
    """The tokens a bin runs from and to."""
    edge = lambda j: 2 ** (LOW + j / BINS * (HIGH - LOW))
    return edge(k), edge(k + 1)


def bin_at(tokens: int) -> int:
    """The bin that starts at this many tokens (a bin's edge, rounded as it is printed), or a ValueError naming the edges."""
    edges = [round(bin_edges(k)[0]) for k in range(BINS)]
    if tokens not in edges:
        raise ValueError(f"{tokens} is not where a token bin starts; the bins start at {', '.join(map(str, edges))}")
    return edges.index(tokens)


def by_tokens(d: dict, starts: list[int] | None = None) -> list[tuple[int, int, int, int, int]]:
    """A phase's replies by token bin, for the rows that hold any: (first bin, bin after the last, replies, cut off,
    nudged). A row is one bin, or with `starts` (bins, ascending) the bins from one start to the next, the bins below
    the first start and from the last start up being rows too. Refuses counts whose nudges by bin do not add up to the
    phase's nudges (digests merged from before the bins were counted): read as they are, they would say nothing was
    nudged at any length."""
    if sum(d["nudged"].values()) != d["calls"][0] or sum(d["cut"].values()) != d["cut_replies"]:
        raise ValueError(f"by bin {sum(d['nudged'].values())} nudged and {sum(d['cut'].values())} cut off, "
                         f"in all {d['calls'][0]} and {d['cut_replies']}")
    bounds = list(range(BINS + 1)) if starts is None else [0, *starts, BINS]
    rows = [(a, b, *(sum(d[key][k] for k in range(a, b)) for key in ("bins", "cut", "nudged")))
            for a, b in zip(bounds, bounds[1:]) if b > a]
    return [r for r in rows if r[2]]


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """The Wilson score interval (95% by default) for k of n, each of the n read as an independent draw. A game's
    replies share its boards, so they are not quite that: it is a reading of the counts, not of the games."""
    if not n:
        return 0.0, 1.0
    p, zz = k / n, z * z / n
    half = z * math.sqrt(p * (1 - p) / n + zz / (4 * n)) / (1 + zz)
    mid = (p + zz / 2) / (1 + zz)
    return max(0.0, mid - half), min(1.0, mid + half)


def outcome(d: dict, waits: bool = False) -> dict:
    """A phase in a few numbers: its replies and their tokens at p10, p50, p90, p99 and the longest (a length, so never a
    mean), the share of accepted replies that made exactly one call, and how many replies were nudged and decisions
    truncated. waits adds wait's share of the buttons, which says something in execution only: a paused board needs none."""
    ts, accepted = sorted(d["tokens"]), sum(d["calls"].values())
    out = {"n": d["n"], "p10_p50_p90_p99_max": [ts[min(len(ts) - 1, int(p * len(ts)))] for p in (.1, .5, .9, .99, 1)] if ts else None,
           "one_call": round(d["calls"][1] / accepted, 2) if accepted else None, "nudged": d["calls"][0], "truncated": d["truncated"]}
    if waits:
        pressed = sum(d["verbs"].values())
        out["wait"] = round(d["verbs"]["wait"] / pressed, 2) if pressed else None
    return out


def rates(d: dict) -> dict[str, float]:
    """The share of the phase's decisions truncated (out of room, wait pressed), and of its replies nudged (no tool call)."""
    made = d["n"] - d["cut_replies"] + d["truncated"]
    return {"truncated": d["truncated"] / (made or 1), "nudged": d["calls"][0] / (d["n"] or 1)}
