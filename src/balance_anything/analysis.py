"""Turn match records into named metrics, the meta, and band verdicts."""

from __future__ import annotations

import random
from typing import Any

from .sim import Runner, load_game_class
from .stats import mean_ci, percentile, solve_zero_sum, wilson

Metric = dict[str, float]


def _m(value: float, lo: float | None = None, hi: float | None = None, n: int = 0) -> Metric:
    return {"value": value, "lo": value if lo is None else lo, "hi": value if hi is None else hi, "n": n}


def _rate(successes: float, n: int) -> Metric:
    return _m(*wilson(successes, n), n=n)


def _spread(name: str, xs: list[float], out: dict[str, Metric]) -> None:
    out[f"{name}.mean"] = _m(*mean_ci(xs), n=len(xs))
    s = sorted(xs)
    for q, tag in ((0.1, "p10"), (0.5, "p50"), (0.9, "p90")):
        out[f"{name}.{tag}"] = _m(percentile(s, q), n=len(xs))


def summarize(records: list[dict[str, Any]], players: int, agents: list[str]) -> tuple[dict[str, Metric], dict[str, Any]]:
    """Metrics for one scenario, plus chart data for the report."""
    n = len(records)
    out: dict[str, Metric] = {}
    if players == 1:
        out["win_rate"] = _rate(sum(r["returns"][0] for r in records), n)
    else:
        for k in range(players):
            out[f"seat{k}.win_rate"] = _rate(sum(r["returns"][k] for r in records), n)
        out["draw_rate"] = _rate(sum(1 for r in records if max(r["returns"]) - min(r["returns"]) < 1e-9), n)
        if len(set(agents)) > 1:
            for idx, spec in enumerate(agents):
                if agents.index(spec) != idx:
                    continue
                got = cnt = 0.0
                for r in records:
                    for seat, a in enumerate(r["seats"]):
                        if agents[a] == spec:
                            got += r["returns"][seat]
                            cnt += 1
                out[f"agent.{spec}.win_rate"] = _rate(got, int(cnt))
    out["truncated_rate"] = _rate(sum(1 for r in records if r["truncated"]), n)

    by_option: dict[str, list[float]] = {}
    for r in records:
        if r["loadouts"] and len(set(r["loadouts"])) > 1:
            for seat, opt in enumerate(r["loadouts"]):
                by_option.setdefault(opt, []).append(r["returns"][seat])
    if len(by_option) > 1:
        for opt in sorted(by_option):
            out[f"option.{opt}.win_rate"] = _rate(sum(by_option[opt]), len(by_option[opt]))
        rates = [out[f"option.{o}.win_rate"]["value"] for o in by_option]
        out["option.spread"] = _m(max(rates) - min(rates), n=n)

    lengths = [float(r["length"]) for r in records]
    _spread("length", lengths, out)
    names = sorted({k for r in records for k in r["metrics"]})
    for name in names:
        xs = [float(r["metrics"][name]) for r in records if name in r["metrics"]]
        if xs:
            _spread(name, xs, out)

    detail: dict[str, Any] = {"games": n, "agents": agents}
    first = names[0] if names else "length"
    xs = [float(r["metrics"][first]) for r in records if first in r["metrics"]] if names else lengths
    detail["histogram"] = {"metric": first, **histogram(xs)}
    return out, detail


def histogram(xs: list[float], bins: int = 24) -> dict[str, Any]:
    lo, hi = min(xs), max(xs)
    if all(float(x).is_integer() for x in xs) and hi - lo <= 40:
        lo, hi, bins = lo - 0.5, hi + 0.5, int(hi - lo) + 1
    if hi <= lo:
        hi = lo + 1
    counts = [0] * bins
    width = (hi - lo) / bins
    for x in xs:
        counts[min(bins - 1, int((x - lo) / width))] += 1
    return {"lo": lo, "hi": hi, "counts": counts}


# ---- meta: every option against every other ------------------------------


def nash_meta(P: list[list[float]], N: list[list[int]], options: list[str], dead_margin: float,
              bootstrap: int, seed: Any) -> tuple[dict[str, Metric], dict[str, Any]]:
    """Equilibrium of the pre-match choice, with sampling noise carried through.

    ``P[a][b]`` is option a's win rate against b. The Nash mixture is what a
    field of players who all pick optimally would bring. An option whose
    expected result against that field falls ``dead_margin`` short of 0.5 is
    never worth picking: it is dead. Shares are averaged over bootstrap
    resamples of the matrix so a coin-flip matchup cannot flip the verdict.
    """
    k = len(options)
    base, _, exploit = solve_zero_sum(P)
    rng = random.Random(f"{seed}:meta-bootstrap")
    shares = [[] for _ in range(k)]
    dead_counts = [0] * k
    draws = max(1, int(bootstrap))
    for _ in range(draws):
        Q = [[0.5] * k for _ in range(k)]
        for a in range(k):
            for b in range(a + 1, k):
                p, n = P[a][b], max(N[a][b], 1)
                q = min(1.0, max(0.0, rng.gauss(p, (max(p * (1 - p), 1e-4) / n) ** 0.5)))
                Q[a][b], Q[b][a] = q, 1 - q
        mix, _, _ = solve_zero_sum(Q)
        for a in range(k):
            shares[a].append(mix[a])
            if sum(mix[b] * Q[a][b] for b in range(k)) < 0.5 - dead_margin:
                dead_counts[a] += 1
    mean_share = [sum(s) / draws for s in shares]
    viability = [sum(mean_share[b] * P[a][b] for b in range(k)) for a in range(k)]
    field = [sum(P[a][b] for b in range(k) if b != a) / max(1, k - 1) for a in range(k)]
    dead = [a for a in range(k) if viability[a] < 0.5 - dead_margin]

    out: dict[str, Metric] = {}
    for a, opt in enumerate(options):
        s = sorted(shares[a])
        out[f"nash.{opt}"] = _m(mean_share[a], percentile(s, 0.05), percentile(s, 0.95), draws)
        out[f"viability.{opt}"] = _m(viability[a])
        out[f"winrate.{opt}"] = _m(field[a])
    out["top_share"] = _m(max(mean_share))
    out["dead_options"] = _m(float(len(dead)))
    out["min_viability"] = _m(min(viability))
    out["viable_options"] = _m(float(k - len(dead)))
    out["spread"] = _m(max(field) - min(field))
    out["worst_matchup"] = _m(min(P[a][b] for a in range(k) for b in range(k) if a != b))
    out["exploitability"] = _m(exploit)
    detail = {
        "options": options, "matrix": P, "games": N, "nash": mean_share, "point_nash": base,
        "viability": viability, "field": field, "dead": [options[a] for a in dead],
        "dead_probability": [c / draws for c in dead_counts],
    }
    return out, detail


def run_meta(cfg: dict[str, Any], params: dict[str, Any], runner: Runner, scale: float, seed: Any):
    game = load_game_class(cfg["game"], cfg["class"])(**params)
    options = game.options()
    if len(options) < 2:
        raise ValueError("meta analysis needs a game with at least two options()")
    if game.players != 2:
        raise ValueError("meta analysis is for two-player games")
    meta = cfg["meta"]
    per_side = max(2, int(meta["games_per_pair"] * scale / 2))
    k = len(options)
    P = [[0.5] * k for _ in range(k)]
    N = [[0] * k for _ in range(k)]
    job = {"game": cfg["game"], "class": cfg["class"], "params": params, "agents": [meta["agent"]] * 2}
    for a in range(k):
        for b in range(a + 1, k):
            first = runner.run({**job, "loadouts": [options[a], options[b]], "seed": f"{seed}:meta:{a}:{b}:0"}, per_side)
            second = runner.run({**job, "loadouts": [options[b], options[a]], "seed": f"{seed}:meta:{a}:{b}:1"}, per_side)
            wins = sum(r["returns"][0] for r in first) + sum(r["returns"][1] for r in second)
            P[a][b] = wins / (2 * per_side)
            P[b][a] = 1 - P[a][b]
            N[a][b] = N[b][a] = 2 * per_side
    return nash_meta(P, N, options, meta["dead_margin"], meta["bootstrap"], seed)


# ---- the whole project ----------------------------------------------------


def evaluate(cfg: dict[str, Any], runner: Runner, params: dict[str, Any] | None = None,
             scale: float = 1.0, seed: Any = None) -> dict[str, Any]:
    """Run every scenario (and the meta) and return ``{"metrics", "detail"}``.

    Metric names are ``<scenario>.<metric>`` and ``meta.<metric>``.
    """
    merged = {**cfg["params"], **(params or {})}
    seed = cfg["seed"] if seed is None else seed
    game = load_game_class(cfg["game"], cfg["class"])(**merged)
    metrics: dict[str, Metric] = {}
    detail: dict[str, Any] = {"scenarios": {}, "meta": None, "game": game.name,
                              "params": game.params, "players": game.players, "seed": seed}
    for name, sc in cfg["scenarios"].items():
        games = max(8, int(sc["games"] * scale))
        job = {"game": cfg["game"], "class": cfg["class"], "params": merged, "agents": sc["agents"],
               "loadouts": sc["loadouts"], "swap_seats": sc["swap_seats"], "seed": f"{seed}:{name}"}
        ms, d = summarize(runner.run(job, games), game.players, sc["agents"])
        d["note"] = sc.get("note", "")
        detail["scenarios"][name] = d
        metrics.update({f"{name}.{k}": v for k, v in ms.items()})
    if cfg["meta"]:
        ms, d = run_meta(cfg, merged, runner, scale, seed)
        detail["meta"] = d
        metrics.update({f"meta.{k}": v for k, v in ms.items()})
    return {"metrics": metrics, "detail": detail}


# ---- bands ------------------------------------------------------------------


def check_bands(metrics: dict[str, Metric], bands: dict[str, list]) -> list[dict[str, Any]]:
    """One row per band. ``pass``: the whole 95% interval is inside. ``edge``:
    the estimate is inside but the interval crosses a limit. ``fail``: the
    estimate is outside. ``missing``: no such metric was produced."""
    rows = []
    for name, (lo, hi) in bands.items():
        row: dict[str, Any] = {"metric": name, "low": lo, "high": hi}
        m = metrics.get(name)
        if m is None:
            rows.append({**row, "status": "missing"})
            continue
        v = m["value"]
        inside = (lo is None or v >= lo) and (hi is None or v <= hi)
        sure = (lo is None or m["lo"] >= lo) and (hi is None or m["hi"] <= hi)
        rows.append({**row, "value": v, "ci_low": m["lo"], "ci_high": m["hi"],
                     "status": "pass" if inside and sure else "edge" if inside else "fail"})
    return rows


def band_loss(metrics: dict[str, Metric], bands: dict[str, list]) -> float:
    """0 when every band holds; grows with how far estimates sit outside.

    Distances are in band widths so metrics on different scales add up. A
    small pull toward the middle of two-sided bands breaks ties in favour of
    settings that pass with room to spare.
    """
    loss = 0.0
    for name, (lo, hi) in bands.items():
        m = metrics.get(name)
        if m is None:
            loss += 10.0
            continue
        v = m["value"]
        ref = max(abs(x) for x in (lo, hi) if x is not None) if (lo is not None or hi is not None) else 1.0
        scale = max((hi - lo) if (lo is not None and hi is not None) else 0.0, 0.1 * ref, 1e-9)
        if lo is not None and v < lo:
            loss += (lo - v) / scale
        elif hi is not None and v > hi:
            loss += (v - hi) / scale
        if lo is not None and hi is not None:
            loss += 0.02 * abs(v - (lo + hi) / 2) / scale
    return loss
