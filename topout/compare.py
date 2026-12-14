"""How alike two arms are, column by column of the fingerprint, against how alike each arm is with itself.

Contract. Reads digests (topout/store.py, through topout/data.py); draws nothing and writes nothing. topout-plot prints it.

Columns, each a distribution per game, the decisions figure's and the moves figure's own:
  planning tokens / execution tokens   completion tokens per reply, on decisions.token_bin's bins
  planning calls / execution calls     tool calls per reply, 0 to 6+ (decisions.CALLS)
  planning buttons / execution buttons the presses called for, by verb
  replies / piece                      both phases together, 1 to 16+ (decisions.REPLIES)
  moves                                each placement's (lines cleared, sealed cells added), as the moves figure

Two measures between two samples of a column:
  overlap  sum over the column's bins of min(p, q): the share of probability two samples have in common. 1 is the same
           histogram, 0 nothing in common. Every column has it.
  shift    Wasserstein-1 between the samples on an ordinal axis: tokens in doublings (log2), calls, replies per piece,
           sealed cells. How far mass has to move to turn one into the other. Buttons have none (they are not ordered).

Both depend on sample size: two samples of one distribution overlap less, and sit further apart, the smaller they are.
So arms are only read at matched size, and against themselves. R times, at H games a side (half the smaller arm):
  cross  H games of A against H games of B
  self   each arm's games shuffled and split into two halves of H, one against the other
Games are resampled, never decisions: a game's decisions share its boards and are not independent. The reading is the
cross band against the self bands. Cross inside them: no difference these games can see. This says nothing about why two
arms differ, only whether, column by column, the games can tell them apart.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from topout import decisions

COLUMNS = ("planning tokens", "execution tokens", "planning calls", "execution calls", "planning buttons",
           "execution buttons", "replies / piece", "moves")
ORDINAL = {"planning tokens", "execution tokens", "planning calls", "execution calls", "replies / piece", "moves"}
R = 200                                     # resamples per band
BAND = (5, 50, 95)                          # percentiles reported


def game_columns(g: dict) -> dict[str, tuple[Counter, list[float]]]:
    """One game's columns: a Counter over the column's bins (for overlap) and its values on an ordinal axis (for shift)."""
    (plan, execute), per_piece = g["phases"]
    out: dict[str, tuple[Counter, list[float]]] = {}
    for name, d in (("planning", plan), ("execution", execute)):
        ts = d["tokens"]
        out[f"{name} tokens"] = (Counter(decisions.token_bin(t) for t in ts), [math.log2(max(t, 1)) for t in ts])
        out[f"{name} calls"] = (Counter(d["calls"]), [k for k, n in d["calls"].items() for _ in range(n)])
        out[f"{name} buttons"] = (Counter(d["verbs"]), [])
    out["replies / piece"] = (Counter(per_piece), [k for k, n in per_piece.items() for _ in range(n)])
    moves = [(p["cleared"], p["sealing"]) for p in g["pieces"] if p["sealing"] is not None]
    out["moves"] = (Counter(moves), [s for _, s in moves])
    return out


def overlap(a: Counter, b: Counter) -> float:
    na, nb = sum(a.values()), sum(b.values())
    if not na or not nb:
        return float("nan")
    return sum(min(a[k] / na, b[k] / nb) for k in a.keys() | b.keys())


def shift(x: list[float], y: list[float]) -> float:
    """Wasserstein-1 between two samples: the area between their empirical CDFs."""
    if not x or not y:
        return float("nan")
    xs, ys = np.sort(x), np.sort(y)
    every = np.sort(np.concatenate([xs, ys]))
    gaps = np.diff(every)
    fx = np.searchsorted(xs, every[:-1], side="right") / len(xs)
    fy = np.searchsorted(ys, every[:-1], side="right") / len(ys)
    return float(np.sum(np.abs(fx - fy) * gaps))


def _pool(games: list[dict[str, tuple[Counter, list[float]]]], column: str) -> tuple[Counter, list[float]]:
    bins, values = Counter(), []
    for g in games:
        b, v = g[column]
        bins.update(b)
        values.extend(v)
    return bins, values


def _measure(a, b, column: str) -> tuple[float, float]:
    (ba, va), (bb, vb) = _pool(a, column), _pool(b, column)
    return overlap(ba, bb), (shift(va, vb) if column in ORDINAL else float("nan"))


def compare(games_a: list[dict], games_b: list[dict], r: int = R, seed: int = 0) -> dict:
    """Per column, the cross band (A's halves against B's) and each arm's self band, at H games a side."""
    a, b = [game_columns(g) for g in games_a], [game_columns(g) for g in games_b]
    h = min(len(a), len(b)) // 2
    if h < 2:
        raise ValueError(f"compare needs at least 4 games an arm; have {len(a)} and {len(b)}")
    rng = np.random.default_rng(seed)
    draws = {k: {"cross": [], "self a": [], "self b": []} for k in COLUMNS}
    for _ in range(r):
        ia, ib = rng.permutation(len(a)), rng.permutation(len(b))
        pairs = {"cross": ([a[i] for i in ia[:h]], [b[i] for i in ib[:h]]),
                 "self a": ([a[i] for i in ia[:h]], [a[i] for i in ia[h:2 * h]]),
                 "self b": ([b[i] for i in ib[:h]], [b[i] for i in ib[h:2 * h]])}
        for k in COLUMNS:
            for which, (x, y) in pairs.items():
                draws[k][which].append(_measure(x, y, k))
    out = {"h": h, "r": r, "columns": {}}
    for k in COLUMNS:
        out["columns"][k] = {which: {"overlap": np.nanpercentile([m[0] for m in ms], BAND),
                                     "shift": (np.nanpercentile([m[1] for m in ms], BAND) if k in ORDINAL else None)}
                             for which, ms in draws[k].items()}
    return out
