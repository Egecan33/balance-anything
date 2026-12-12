"""Search the game's numbers for a setting that puts every band in range."""

from __future__ import annotations

import random
from typing import Any, Callable

from .analysis import band_loss, check_bands, evaluate
from .sim import Runner, load_game_class

SCREEN_SCALE = 0.3


def _from_unit(spec: dict[str, Any], u: float) -> Any:
    if "choices" in spec:
        c = spec["choices"]
        return c[min(int(u * len(c)), len(c) - 1)]
    v = spec["min"] + u * (spec["max"] - spec["min"])
    return int(round(v)) if spec.get("type") == "int" else round(v, 2)


def _to_unit(spec: dict[str, Any], v: Any) -> float:
    if "choices" in spec:
        c = spec["choices"]
        return (c.index(v) + 0.5) / len(c) if v in c else 0.5
    return min(1.0, max(0.0, (v - spec["min"]) / (spec["max"] - spec["min"])))


def tune(cfg: dict[str, Any], runner: Runner, budget: int | None = None,
         on_eval: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    """Four stages, then a check on seeds the search never saw.

    1. Screen a Latin-hypercube sample at 30% of the games.
    2. Replay the best few at full size.
    3. Walk one number at a time from the winner, halving the step when stuck.
    4. Replay the five leaders on fresh seeds and keep the one that holds up.

    Every candidate plays the same seeded matches (common random numbers), so
    differences come from the numbers and not from luck. The winner and the
    starting point are then both replayed on held-out seeds, and that is the
    result reported.
    """
    if not cfg["tune"] or not cfg["tune"].get("params"):
        raise ValueError("balance.json has no \"tune\": {\"params\": ...} block")
    if not cfg["bands"]:
        raise ValueError("nothing to tune toward: balance.json has no bands")
    space: dict[str, dict] = cfg["tune"]["params"]
    names = list(space)
    budget = int(budget or cfg["tune"]["budget"])
    defaults = load_game_class(cfg["game"], cfg["class"]).defaults
    missing = [n for n in names if n not in defaults]
    if missing:
        raise ValueError(f"tune params not in the game's defaults: {missing}")
    start = {n: cfg["params"].get(n, defaults[n]) for n in names}
    rng = random.Random(f"{cfg['seed']}:tune")
    cache: dict[tuple, float] = {}
    trace: list[dict[str, Any]] = []

    def score(params: dict[str, Any], scale: float) -> float:
        key = (tuple(params[n] for n in names), scale)
        if key not in cache:
            res = evaluate(cfg, runner, params, scale=scale)
            cache[key] = band_loss(res["metrics"], cfg["bands"])
            entry = {"params": dict(params), "loss": cache[key], "scale": scale}
            trace.append(entry)
            if on_eval:
                on_eval(entry)
        return cache[key]

    # 1. screen
    n_screen = max(4, budget // 2)
    columns = []
    for n in names:
        strata = [(i + rng.random()) / n_screen for i in range(n_screen)]
        rng.shuffle(strata)
        columns.append([_from_unit(space[n], u) for u in strata])
    candidates = [start] + [dict(zip(names, row)) for row in zip(*columns)]
    screened = sorted(candidates, key=lambda p: score(p, SCREEN_SCALE))

    # 2. confirm the best few at full size
    finalists = []
    for p in screened[:3] + [start]:
        if p not in finalists:
            finalists.append(p)
    best = min(finalists, key=lambda p: score(p, 1.0))
    best_loss = score(best, 1.0)

    # 3. coordinate walk
    step = 0.15
    while len(trace) < budget + len(finalists) and step >= 0.01 and best_loss > 0:
        improved = False
        for n in names:
            u = _to_unit(space[n], best[n])
            for direction in (-1, 1):
                v = _from_unit(space[n], min(0.999999, max(0.0, u + direction * step)))
                if v == best[n]:
                    continue
                cand = {**best, n: v}
                loss = score(cand, 1.0)
                if loss < best_loss - 1e-9:
                    best, best_loss, improved = cand, loss, True
                    break
        if not improved:
            step /= 2

    # 4. Re-score the leaders on a second set of seeds and keep the one that
    # holds up on both, so a setting that passed by luck does not win.
    full = sorted((dict(zip(names, k[0])) for k in cache if k[1] == 1.0), key=lambda p: score(p, 1.0))
    leaders = full[:5]
    if len(leaders) > 1:
        seed2 = f"{cfg['seed']}:validate"
        second = {i: band_loss(evaluate(cfg, runner, p, seed=seed2)["metrics"], cfg["bands"]) for i, p in enumerate(leaders)}
        pick = min(second, key=lambda i: (score(leaders[i], 1.0) + second[i], i))
        best, best_loss = leaders[pick], score(leaders[pick], 1.0)

    holdout_seed = f"{cfg['seed']}:holdout"
    before = evaluate(cfg, runner, start, seed=holdout_seed)
    after = evaluate(cfg, runner, best, seed=holdout_seed) if best != start else before
    return {
        "start": start, "best": best, "changed": best != start,
        "improved": band_loss(after["metrics"], cfg["bands"]) < band_loss(before["metrics"], cfg["bands"]),
        "search_loss": {"start": score(start, 1.0), "best": best_loss},
        "holdout": {
            "start": {"loss": band_loss(before["metrics"], cfg["bands"]),
                      "bands": check_bands(before["metrics"], cfg["bands"])},
            "best": {"loss": band_loss(after["metrics"], cfg["bands"]),
                     "bands": check_bands(after["metrics"], cfg["bands"])},
        },
        "evaluations": len(trace), "trace": trace,
    }
