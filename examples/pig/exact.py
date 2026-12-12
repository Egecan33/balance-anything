"""The exact first-player win rate in Pig, by dynamic programming.

Both players follow a hold-at-N plan, so a turn from a given score has a fixed
distribution of points gained. The win probability of the player to move then
satisfies a small linear recurrence over the two scores, solved here with no
sampling. `ba check` should land on the same number, inside its interval.

    python examples/pig/exact.py
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

METRIC = "mirror.seat0.win_rate"
HOLD = {"hold_15": 15, "hold_20": 20, "hold_25": 25, "hold_30": 30}


def first_player_win_rate(target=100, die_sides=6, second_player_start=0, plans=("hold_20", "hold_20")) -> float:
    hold = [HOLD[p] for p in plans]

    @lru_cache(maxsize=None)
    def turn(score: int, hold_at: int) -> tuple[tuple[int, float], ...]:
        """Points gained in one turn from `score`, as (gain, probability) pairs."""
        gains: dict[int, float] = {0: 0.0}
        open_totals = {0: 1.0}
        while open_totals:
            nxt: dict[int, float] = {}
            for total, p in open_totals.items():
                gains[0] += p / die_sides  # rolled a 1
                for face in range(2, die_sides + 1):
                    t = total + face
                    if t >= hold_at or score + t >= target:
                        gains[t] = gains.get(t, 0.0) + p / die_sides
                    else:
                        nxt[t] = nxt.get(t, 0.0) + p / die_sides
            open_totals = nxt
        return tuple(gains.items())

    @lru_cache(maxsize=None)
    def win(me: int, foe: int, seat: int) -> float:
        """Chance that the player in `seat`, about to move, wins from these scores."""

        def split(score, other, s):
            bust, rest = 0.0, 0.0
            for gain, p in turn(score, hold[s]):
                if gain == 0:
                    bust = p
                elif score + gain >= target:
                    rest += p
                else:
                    rest += p * (1.0 - win(other, score + gain, 1 - s))
            return bust, rest

        # A bust hands the same scores back, so the two positions define each other:
        #   w_me = bust_me * (1 - w_foe) + rest_me,   w_foe = bust_foe * (1 - w_me) + rest_foe
        bust_me, rest_me = split(me, foe, seat)
        bust_foe, rest_foe = split(foe, me, 1 - seat)
        return (bust_me * (1.0 - bust_foe - rest_foe) + rest_me) / (1.0 - bust_me * bust_foe)

    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20 * target + 1000))
    return win(0, second_player_start, 0)


def exact(params: dict) -> float:
    """Hook for scripts/readme_numbers.py: the exact value of `mirror.seat0.win_rate`."""
    return first_player_win_rate(**params)


if __name__ == "__main__":
    tuned = json.loads((Path(__file__).parent / "balance.json").read_text())["params"]
    print(f"rules as written: {first_player_win_rate():.4%}")
    print(f"with {tuned}: {first_player_win_rate(**tuned):.4%}")
