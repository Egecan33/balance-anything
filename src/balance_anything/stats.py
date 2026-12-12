"""Small statistics, standard library only."""

from __future__ import annotations

import math

Z95 = 1.959964


def wilson(successes: float, n: int, z: float = Z95) -> tuple[float, float, float]:
    """Rate with a Wilson score interval. Draws may be passed as half successes."""
    if n <= 0:
        return 0.0, 0.0, 1.0
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(max(p * (1 - p), 0.0) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, centre - half), min(1.0, centre + half)


def mean_ci(xs: list[float], z: float = Z95) -> tuple[float, float, float]:
    n = len(xs)
    if n == 0:
        return 0.0, 0.0, 0.0
    m = sum(xs) / n
    if n < 2:
        return m, m, m
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    half = z * math.sqrt(var / n)
    return m, m - half, m + half


def percentile(sorted_xs: list[float], q: float) -> float:
    if not sorted_xs:
        return 0.0
    pos = q * (len(sorted_xs) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(sorted_xs) - 1)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def solve_zero_sum(payoff: list[list[float]]) -> tuple[list[float], float, float]:
    """Optimal mixed strategy for the row player of a zero-sum matrix game.

    ``payoff[i][j]`` is what row ``i`` earns against column ``j``. Solved
    exactly as a linear program with a dense simplex (Bland's rule, so it
    cannot cycle). Returns ``(strategy, value, exploitability)`` where
    exploitability is how much the best column reply takes below the value; it
    is the solver's own error check and should be ~0.
    """
    n, m = len(payoff), len(payoff[0])
    shift = 1.0 - min(min(r) for r in payoff)
    # maximise sum(z) subject to (payoff + shift) z <= 1, z >= 0
    rows = [
        [v + shift for v in payoff[i]] + [1.0 if k == i else 0.0 for k in range(n)] + [1.0]
        for i in range(n)
    ]
    obj = [-1.0] * m + [0.0] * (n + 1)
    basis = [m + i for i in range(n)]
    for _ in range(50 * (n + m) + 100):
        col = next((j for j in range(m + n) if obj[j] < -1e-11), None)
        if col is None:
            break
        row, best = -1, math.inf
        for i in range(n):
            if rows[i][col] > 1e-11:
                ratio = rows[i][-1] / rows[i][col]
                if ratio < best - 1e-13 or (abs(ratio - best) <= 1e-13 and basis[i] < basis[row]):
                    row, best = i, ratio
        if row < 0:
            raise ArithmeticError("zero-sum solver: unbounded program")
        pivot = rows[row][col]
        rows[row] = [v / pivot for v in rows[row]]
        for i in range(n):
            f = rows[i][col]
            if i != row and f != 0.0:
                rows[i] = [a - f * b for a, b in zip(rows[i], rows[row])]
        f = obj[col]
        obj = [a - f * b for a, b in zip(obj, rows[row])]
        basis[row] = col
    else:
        raise ArithmeticError("zero-sum solver: did not converge")
    total = obj[-1]
    strategy = [max(obj[m + i], 0.0) for i in range(n)]
    s = sum(strategy)
    strategy = [x / s for x in strategy]
    value = 1.0 / total - shift
    worst = min(sum(strategy[i] * payoff[i][j] for i in range(n)) for j in range(m))
    return strategy, value, max(0.0, value - worst)
