"""Bots that stand in for players.

Each one sees a position through ``Game.determinize`` first, so none of them
plans on hidden information, and each draws from its own random stream.
"""

from __future__ import annotations

import math
import random
from typing import Any, Hashable

from .game import Game

WIN = 1e6


def terminal_value(game: Game, state: Any, player: int) -> float:
    r = game.returns(state)
    if game.players == 1:
        return (2 * r[0] - 1) * WIN
    return (r[player] - max(v for i, v in enumerate(r) if i != player)) * WIN


class Agent:
    label = "agent"

    def choose(self, game: Game, state: Any, legal: list, rng: random.Random) -> Hashable:
        raise NotImplementedError


class RandomAgent(Agent):
    """Picks uniformly. The floor every other bot should beat."""

    label = "random"

    def choose(self, game, state, legal, rng):
        return rng.choice(legal)


class GreedyAgent(Agent):
    """Looks ``depth`` of its own actions ahead and takes the best heuristic.

    The search stops early when the turn passes to someone else, so in a game
    with several actions per turn it plans the turn, not the opponent's reply.
    ``budget`` caps the positions examined per decision. When an action's
    outcome is a roll of the dice, raise ``samples`` to average several rolls
    instead of trusting one.
    """

    def __init__(self, depth: int = 2, budget: int = 96, samples: int = 1) -> None:
        self.depth = max(1, int(depth))
        self.budget = int(budget)
        self.samples = max(1, int(samples))
        self.label = f"greedy(depth={self.depth})"

    def choose(self, game, state, legal, rng):
        me = game.current_player(state)
        view = game.determinize(state, me, rng)
        best: list = []
        best_v = -math.inf
        for a in legal:
            v = 0.0
            for _ in range(self.samples):
                self._left = self.budget // len(legal) + 1
                v += self._value(game, game.step(view, a, rng), me, self.depth - 1, rng)
            v /= self.samples
            if v > best_v + 1e-9:
                best, best_v = [a], v
            elif abs(v - best_v) <= 1e-9:
                best.append(a)
        return rng.choice(best)

    def _value(self, game, state, me, depth, rng) -> float:
        self._left -= 1
        if game.is_terminal(state):
            return terminal_value(game, state, me)
        if depth <= 0 or self._left <= 0 or game.current_player(state) != me:
            return game.heuristic(state, me)
        return max(
            self._value(game, game.step(state, a, rng), me, depth - 1, rng)
            for a in game.legal_actions(state)
        )


class NoisyAgent(Agent):
    """Wraps a bot and plays a random legal action ``error`` of the time.

    This is how skill levels are modelled: the same judgement, applied less
    reliably.
    """

    def __init__(self, base: Agent, error: float) -> None:
        if not 0 <= error <= 1:
            raise ValueError("error must be between 0 and 1")
        self.base, self.error = base, float(error)
        self.label = f"{base.label}+error={self.error:g}"

    def choose(self, game, state, legal, rng):
        if rng.random() < self.error:
            return rng.choice(legal)
        return self.base.choose(game, state, legal, rng)


class StrategyAgent(Agent):
    """Runs a hand-written policy from ``Game.strategies()``."""

    def __init__(self, name: str, fn) -> None:
        self.fn, self.label = fn, f"strategy:{name}"

    def choose(self, game, state, legal, rng):
        action = self.fn(game, state, legal, rng)
        if action not in legal:
            raise ValueError(f"{self.label} returned {action!r}, which is not legal here")
        return action


class _Node:
    __slots__ = ("n", "w", "children")

    def __init__(self) -> None:
        self.n = 0
        self.w = 0.0
        self.children: dict = {}


class MCTSAgent(Agent):
    """Open-loop UCT: a tree over action sequences, resampled every iteration.

    Because each iteration replays from a freshly determinized root, chance and
    hidden information are averaged over instead of peeked at. Rollouts are
    random and fall back on the squashed heuristic after ``rollout`` actions.
    """

    def __init__(self, iterations: int = 200, c: float = 1.4, rollout: int = 30) -> None:
        self.iterations, self.c, self.rollout = int(iterations), float(c), int(rollout)
        self.label = f"mcts(iterations={self.iterations})"

    def choose(self, game, state, legal, rng):
        me = game.current_player(state)
        root = _Node()
        for _ in range(self.iterations):
            s = game.determinize(state, me, rng)
            node, path = root, []
            while not game.is_terminal(s):
                acts = game.legal_actions(s)
                mover = game.current_player(s)
                untried = [a for a in acts if a not in node.children]
                if untried:
                    a = rng.choice(untried)
                    child = node.children[a] = _Node()
                    s = game.step(s, a, rng)
                    path.append((child, mover))
                    break
                log_n = math.log(node.n + 1)
                a = max(
                    acts,
                    key=lambda x: node.children[x].w / node.children[x].n
                    + self.c * math.sqrt(log_n / node.children[x].n),
                )
                node = node.children[a]
                s = game.step(s, a, rng)
                path.append((node, mover))
            depth = 0
            while not game.is_terminal(s) and depth < self.rollout:
                s = game.step(s, rng.choice(game.legal_actions(s)), rng)
                depth += 1
            value = self._value(game, s)
            root.n += 1
            for visited, mover in path:
                visited.n += 1
                visited.w += value[mover]
        return max(legal, key=lambda a: (root.children[a].n if a in root.children else -1, rng.random()))

    @staticmethod
    def _value(game: Game, state: Any) -> list[float]:
        if game.is_terminal(state):
            return game.returns(state)
        scale = game.heuristic_scale or 1.0
        return [0.5 + 0.5 * math.tanh(game.heuristic(state, p) / scale) for p in range(game.players)]


#: Named skill levels. Same heuristic, different depth and reliability.
PERSONAS = {
    "random": "random",
    "novice": "greedy:depth=1,error=0.35",
    "average": "greedy:depth=2,error=0.15",
    "expert": "greedy:depth=4",
    "greedy": "greedy:depth=2",
    "mcts": "mcts:iterations=200",
}


def _args(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        if "=" not in part:
            raise ValueError(f"expected key=value in agent spec, got {part!r}")
        k, v = part.split("=", 1)
        out[k.strip()] = float(v)
    return out


def make_agent(spec: str, game: Game) -> Agent:
    """Build a bot from a spec: a persona name, ``greedy:depth=3,error=0.1,samples=4``,
    ``mcts:iterations=400``, ``random`` or ``strategy:<name>``."""
    original = spec
    spec = PERSONAS.get(spec, spec)
    kind, _, rest = spec.partition(":")
    if kind == "random":
        agent: Agent = RandomAgent()
    elif kind == "greedy":
        a = _args(rest)
        error = a.pop("error", 0.0)
        agent = GreedyAgent(int(a.pop("depth", 2)), int(a.pop("budget", 96)), int(a.pop("samples", 1)))
        if a:
            raise ValueError(f"unknown greedy option(s): {sorted(a)}")
        if error:
            agent = NoisyAgent(agent, error)
    elif kind == "mcts":
        a = _args(rest)
        agent = MCTSAgent(int(a.pop("iterations", 200)), a.pop("c", 1.4), int(a.pop("rollout", 30)))
        if a:
            raise ValueError(f"unknown mcts option(s): {sorted(a)}")
    elif kind == "strategy":
        table = game.strategies()
        if rest not in table:
            raise ValueError(f"no strategy {rest!r}; this game defines: {sorted(table) or 'none'}")
        agent = StrategyAgent(rest, table[rest])
    else:
        raise ValueError(
            f"unknown agent {original!r}; use one of {sorted(PERSONAS)}, "
            "greedy:depth=N,error=E, mcts:iterations=N or strategy:<name>"
        )
    agent.label = original
    return agent
