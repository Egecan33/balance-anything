"""Run seeded matches, in parallel when it pays off."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from .agents import make_agent
from .game import Game

_CLASSES: dict[tuple[str, str | None], type] = {}


def load_game_class(path: str | Path, class_name: str | None = None) -> type:
    """Import a game file and return its ``Game`` subclass."""
    full = str(Path(path).resolve())
    key = (full, class_name)
    if key in _CLASSES:
        return _CLASSES[key]
    if not Path(full).is_file():
        raise FileNotFoundError(f"game file not found: {full}")
    mod_name = "ba_game_" + hashlib.sha1(full.encode()).hexdigest()[:12]
    spec = importlib.util.spec_from_file_location(mod_name, full)
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    found = [
        v for v in vars(module).values()
        if isinstance(v, type) and issubclass(v, Game) and v is not Game and v.__module__ == mod_name
    ]
    if class_name:
        found = [c for c in found if c.__name__ == class_name]
    if len(found) != 1:
        names = [c.__name__ for c in found]
        raise ValueError(
            f"{full}: expected exactly one Game subclass, found {names or 'none'}"
            + ("; set \"class\" in balance.json" if names else "")
        )
    _CLASSES[key] = found[0]
    return found[0]


def play(game: Game, agents: list, seed: str, loadouts: list[str] | None) -> dict[str, Any]:
    """Play one match. The game and every seat get their own random stream."""
    g_rng = random.Random(f"{seed}:game")
    a_rngs = [random.Random(f"{seed}:seat{i}") for i in range(game.players)]
    state = game.initial_state(g_rng, loadouts)
    length = 0
    while not game.is_terminal(state) and length < game.max_actions:
        p = game.current_player(state)
        legal = game.legal_actions(state)
        if not legal:
            raise RuntimeError(f"{game.name}: no legal actions in a non-terminal state (seed {seed})")
        action = legal[0] if len(legal) == 1 else agents[p].choose(game, state, legal, a_rngs[p])
        state = game.step(state, action, g_rng)
        length += 1
    done = game.is_terminal(state)
    returns = list(game.returns(state)) if done else [1.0 / game.players if game.players > 1 else 0.0] * game.players
    return {
        "returns": returns,
        "length": length,
        "truncated": not done,
        "metrics": dict(game.metrics(state)),
    }


def _loadouts_for(game: Game, spec: Any, seed: str, index: int) -> list[str] | None:
    options = game.options()
    if spec is None:
        if not options:
            return None
        spec = "random"
    if isinstance(spec, list):
        return list(spec)
    rng = random.Random(f"{seed}:{index}:loadout")
    if spec == "mirror":
        return [rng.choice(options)] * game.players
    if spec == "random":
        return [rng.choice(options) for _ in range(game.players)]
    raise ValueError(f"loadouts must be a list, \"random\" or \"mirror\", got {spec!r}")


def run_chunk(job: dict[str, Any]) -> list[dict[str, Any]]:
    """Worker entry point: play matches ``start .. start+count`` of a job."""
    cls = load_game_class(job["game"], job.get("class"))
    game = cls(**job["params"])
    specs = job["agents"]
    if len(specs) != game.players:
        raise ValueError(f"{game.name} has {game.players} seat(s) but {len(specs)} agent(s) were given")
    agents = [make_agent(s, game) for s in specs]
    out = []
    for i in range(job["start"], job["start"] + job["count"]):
        shift = i % game.players if job.get("swap_seats") else 0
        seats = [(k + shift) % game.players for k in range(game.players)]  # seat -> agent index
        loadouts = _loadouts_for(game, job.get("loadouts"), job["seed"], i)
        rec = play(game, [agents[a] for a in seats], f"{job['seed']}:{i}", loadouts)
        rec["seats"] = seats
        rec["loadouts"] = loadouts
        out.append(rec)
    return out


class Runner:
    """Maps jobs over a process pool; ``workers=1`` runs in this process."""

    def __init__(self, workers: int | None = None) -> None:
        if workers is None:
            workers = max(1, (os.cpu_count() or 2) - 1)
        self.workers = max(1, int(workers))
        self._pool: ProcessPoolExecutor | None = None
        self.games_played = 0

    def __enter__(self) -> "Runner":
        return self

    def __exit__(self, *exc) -> None:
        if self._pool is not None:
            self._pool.shutdown(cancel_futures=True)
            self._pool = None

    def run(self, job: dict[str, Any], games: int) -> list[dict[str, Any]]:
        """Play ``games`` matches of ``job`` and return their records in order."""
        games = int(games)
        self.games_played += games
        if self.workers == 1 or games < 2 * self.workers:
            return run_chunk({**job, "start": 0, "count": games})
        size = max(4, -(-games // (self.workers * 4)))
        chunks = [{**job, "start": s, "count": min(size, games - s)} for s in range(0, games, size)]
        if self._pool is None:
            self._pool = ProcessPoolExecutor(max_workers=self.workers)
        out: list[dict[str, Any]] = []
        for part in self._pool.map(run_chunk, chunks):
            out.extend(part)
        return out
