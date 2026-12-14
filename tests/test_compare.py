"""topout/compare.py: the measures on known answers, and an arm read against itself."""
from collections import Counter

import pytest

from topout import compare


def test_overlap_known_answers():
    assert compare.overlap(Counter(a=2, b=2), Counter(a=1, b=1)) == pytest.approx(1.0)     # same shape, any size
    assert compare.overlap(Counter(a=1), Counter(b=1)) == 0.0
    assert compare.overlap(Counter(a=3, b=1), Counter(a=1, b=3)) == pytest.approx(0.5)


def test_overlap_of_an_empty_sample_is_unknown_not_zero():
    assert compare.overlap(Counter(), Counter(a=1)) != compare.overlap(Counter(), Counter(a=1))    # nan


def test_shift_known_answers():
    assert compare.shift([0, 0], [1, 1]) == pytest.approx(1.0)
    assert compare.shift([0, 1, 2], [0, 1, 2]) == pytest.approx(0.0)
    assert compare.shift([0], [3]) == compare.shift([3], [0]) == pytest.approx(3.0)
    assert compare.shift([0, 2], [1, 1]) == pytest.approx(1.0)


def _game(tokens_plan, tokens_exec, sealing):
    plan = dict(tokens=tokens_plan, calls=Counter({1: len(tokens_plan)}), verbs=Counter(start=len(tokens_plan)))
    execute = dict(tokens=tokens_exec, calls=Counter({1: len(tokens_exec)}), verbs=Counter(drop=len(tokens_exec)))
    pieces = [dict(cleared=0, sealing=s) for s in sealing]
    return dict(phases=([plan, execute], Counter({2: len(sealing)})), pieces=pieces)


def _sampled(rng, n):
    """n games drawn from one distribution: lognormal tokens, a few sealed-cell outcomes."""
    return [_game([int(rng.lognormal(10, 1)) for _ in range(5)], [int(rng.lognormal(6, 1.5)) for _ in range(15)],
                  list(rng.integers(-2, 4, size=6))) for _ in range(n)]


def test_two_arms_of_one_distribution_read_inside_their_self_bands():
    import numpy as np
    rng = np.random.default_rng(1)
    c = compare.compare(_sampled(rng, 16), _sampled(rng, 16), r=100)
    for k, v in c["columns"].items():          # topout-plot's "!" rule never fires
        assert v["cross"]["overlap"][1] >= min(v["self a"]["overlap"][0], v["self b"]["overlap"][0]), k
        if v["cross"]["shift"] is not None:
            assert v["cross"]["shift"][1] <= max(v["self a"]["shift"][2], v["self b"]["shift"][2]), k


def test_a_shifted_arm_reads_outside_the_self_band():
    a = [_game([1000 + 10 * i], [100], [0]) for i in range(8)]
    b = [_game([16000 + 10 * i], [100], [0]) for i in range(8)]          # planning four doublings up
    c = compare.compare(a, b, r=50)["columns"]["planning tokens"]
    assert c["cross"]["overlap"][1] < c["self a"]["overlap"][0]
    assert c["cross"]["shift"][1] == pytest.approx(4.0, abs=0.1)


def test_too_few_games_refuses():
    with pytest.raises(ValueError):
        compare.compare([_game([1], [1], [0])] * 3, [_game([1], [1], [0])] * 3)
