"""Check that a game model is safe to draw conclusions from."""

from __future__ import annotations

import math
import pickle
import random
from typing import Any

from .agents import GreedyAgent, RandomAgent, make_agent
from .sim import load_game_class, play

Check = dict[str, Any]


def _row(name: str, ok: bool, detail: str = "", warn: bool = False) -> Check:
    return {"check": name, "status": "ok" if ok else "warn" if warn else "fail", "detail": detail}


def verify(cfg: dict[str, Any], games: int = 30) -> list[Check]:
    """Run the model checks and return one row each: ok, warn or fail."""
    rows: list[Check] = []
    try:
        cls = load_game_class(cfg["game"], cfg["class"])
        game = cls(**cfg["params"])
    except Exception as e:  # the report is the point; show what broke
        return [_row("loads", False, f"{type(e).__name__}: {e}")]
    rows.append(_row("loads", True, f"{game.name}: {game.players} seat(s), {len(game.defaults)} parameter(s)"))

    options = game.options()
    problems: list[str] = []
    lengths: list[int] = []
    decisions = 0
    truncated = 0
    for i in range(games):
        rng = random.Random(f"verify:{i}")
        loadouts = [rng.choice(options) for _ in range(game.players)] if options else None
        try:
            state = game.initial_state(rng, loadouts)
            n = 0
            while not game.is_terminal(state) and n < game.max_actions:
                legal = game.legal_actions(state)
                if not legal:
                    problems.append("legal_actions() was empty before the match ended")
                    break
                hash(legal[0])
                decisions += len(legal) > 1
                p = game.current_player(state)
                if not 0 <= p < game.players:
                    problems.append(f"current_player() returned {p}")
                    break
                h = game.heuristic(state, p)
                if not isinstance(h, (int, float)) or not math.isfinite(h):
                    problems.append(f"heuristic() returned {h!r}")
                    break
                before = pickle.dumps(state)
                view = game.determinize(state, p, random.Random(i))
                if pickle.dumps(state) != before:
                    problems.append("determinize() changed the state it was given")
                    break
                if n < 3 and not game.is_terminal(view):
                    game.step(view, rng.choice(game.legal_actions(view)), random.Random(i))
                nxt = game.step(state, rng.choice(legal), rng)
                if pickle.dumps(state) != before:
                    problems.append("step() changed the state it was given; return a copy instead")
                    break
                state = nxt
                n += 1
            else:
                lengths.append(n)
                if game.is_terminal(state):
                    r = game.returns(state)
                    if len(r) != game.players or any(not 0 <= x <= 1 for x in r):
                        problems.append(f"returns() gave {r!r}; expected {game.players} value(s) in 0..1")
                    for k, v in game.metrics(state).items():
                        if not isinstance(v, (int, float)):
                            problems.append(f"metrics()[{k!r}] is not a number")
                else:
                    truncated += 1
        except Exception as e:
            problems.append(f"{type(e).__name__}: {e}")
        if problems:
            break
    rows.append(_row("rules run", not problems, problems[0] if problems else f"{games} random matches, no errors"))
    if problems:
        return rows
    rows.append(_row("matches end", truncated == 0,
                     f"{truncated} of {games} random matches hit max_actions={game.max_actions}" if truncated
                     else f"random play ends in {min(lengths)} to {max(lengths)} actions"))

    def one(seed: str, agents: list) -> dict:
        rng = random.Random(seed)
        loadouts = [rng.choice(options) for _ in range(game.players)] if options else None
        return play(game, agents, seed, loadouts)

    def trace(seed: str) -> list[bytes]:
        rng = random.Random(seed)
        loadouts = [rng.choice(options) for _ in range(game.players)] if options else None
        state = game.initial_state(rng, loadouts)
        seen = [pickle.dumps(state)]
        while not game.is_terminal(state) and len(seen) < game.max_actions:
            state = game.step(state, rng.choice(game.legal_actions(state)), rng)
            seen.append(pickle.dumps(state))
        return seen

    same = all(trace(f"verify:replay:{i}") == trace(f"verify:replay:{i}") for i in range(8))
    rows.append(_row("seeds replay", same, "the same seed replays the same match, position by position" if same
                     else "the same seed gave two different matches: something random bypasses rng"))

    # Is the heuristic worth anything? A greedy bot should out-play a random one.
    trials = max(40, games)
    if not decisions:
        ok, text = True, "no decisions in this game, so the choice of agent does not matter"
    elif game.players == 1:
        g = sum(one(f"verify:h:{i}", [GreedyAgent(2)])["returns"][0] for i in range(trials)) / trials
        r = sum(one(f"verify:h:{i}", [RandomAgent()])["returns"][0] for i in range(trials)) / trials
        ok, text = g > r, f"greedy clears {g:.0%}, random clears {r:.0%}"
    else:
        score = 0.0
        for i in range(trials):
            seats = [RandomAgent() for _ in range(game.players)]
            seat = i % game.players
            seats[seat] = GreedyAgent(2)
            score += one(f"verify:h:{i}", seats)["returns"][seat]
        g = score / trials
        ok, text = g > 1 / game.players + 0.05, f"greedy scores {g:.0%} against random bots"
    rows.append(_row("heuristic helps", ok, text if ok else text + "; skill-based agents will not mean much until heuristic() is better", warn=True))

    bad = []
    for name, sc in cfg["scenarios"].items():
        if len(sc["agents"]) != game.players:
            bad.append(f"{name}: {len(sc['agents'])} agent(s) for {game.players} seat(s)")
        for spec in sc["agents"]:
            try:
                make_agent(spec, game)
            except ValueError as e:
                bad.append(f"{name}: {e}")
        if isinstance(sc["loadouts"], list):
            bad += [f"{name}: unknown option {o!r}" for o in sc["loadouts"] if o not in options]
    prefixes = set(cfg["scenarios"]) | ({"meta"} if cfg["meta"] else set())
    bad += [f"band {b!r} names no scenario" for b in cfg["bands"] if b.split(".")[0] not in prefixes]
    if cfg["meta"] and (len(options) < 2 or game.players != 2):
        bad.append("meta needs a two-player game with at least two options()")
    rows.append(_row("config matches the game", not bad, "; ".join(bad) if bad
                     else f"{len(cfg['scenarios'])} scenario(s), {len(cfg['bands'])} band(s)"))
    return rows
