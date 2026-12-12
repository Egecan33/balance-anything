"""The one interface a game has to implement.

A model is a headless, seeded version of the rules: no rendering, no input,
no clock. Everything random goes through the ``rng`` that is passed in, so a
seed replays the same match on any machine.
"""

from __future__ import annotations

import random
from typing import Any, Callable, Hashable


class Game:
    """Subclass this and fill in the rule methods.

    ``step`` must return a new state and leave its input untouched: the bots
    look ahead by stepping copies of the position (``ba verify`` checks this).
    Actions must be hashable (str, int, tuple).
    """

    #: Shown in reports.
    name: str = "game"
    #: 1 for a solo run, 2+ for versus.
    players: int = 2
    #: Every tunable number, with its shipped value. ``self.params`` holds the
    #: values in effect after overrides from ``balance.json`` or ``ba tune``.
    defaults: dict[str, Any] = {}
    #: A match longer than this many actions is cut off and counted.
    max_actions: int = 5000
    #: Rough size of a decisive heuristic lead; used to squash heuristics to 0..1.
    heuristic_scale: float = 10.0

    def __init__(self, **params: Any) -> None:
        unknown = sorted(set(params) - set(self.defaults))
        if unknown:
            known = ", ".join(sorted(self.defaults)) or "none"
            raise ValueError(f"unknown parameter(s) {unknown}; this game has: {known}")
        self.params: dict[str, Any] = {**self.defaults, **params}
        self.setup()

    # ---- optional hooks -------------------------------------------------

    def setup(self) -> None:
        """Build lookup tables from ``self.params``. Called once."""

    def options(self) -> list[str]:
        """What a player picks before the match: decks, units, heroes.

        Return names here and the meta analysis can play every option against
        every other one. Leave empty for games without a pre-match choice.
        """
        return []

    def strategies(self) -> dict[str, Callable[["Game", Any, list, random.Random], Hashable]]:
        """Named hand-written policies, usable as agents with ``strategy:<name>``."""
        return {}

    def heuristic(self, state: Any, player: int) -> float:
        """How good the position looks for ``player``; higher is better.

        The greedy and search bots are only as good as this number, so give it
        the two or three things a decent human would weigh.
        """
        return 0.0

    def metrics(self, state: Any) -> dict[str, float]:
        """Extra numbers to record when a match ends (rounds, floor reached)."""
        return {}

    def determinize(self, state: Any, player: int, rng: random.Random) -> Any:
        """Return ``state`` with everything ``player`` cannot see reshuffled.

        Bots plan on the result, so a model that keeps a deck order in its
        state should shuffle it here. The default assumes nothing is hidden.
        """
        return state

    # ---- the rules ------------------------------------------------------

    def initial_state(self, rng: random.Random, loadouts: list[str] | None) -> Any:
        """Start a match. ``loadouts`` has one option name per seat, or is None."""
        raise NotImplementedError

    def current_player(self, state: Any) -> int:
        """Seat index of whoever acts next."""
        return 0

    def legal_actions(self, state: Any) -> list[Hashable]:
        """Every action the current player may take. Never empty before the end."""
        raise NotImplementedError

    def step(self, state: Any, action: Hashable, rng: random.Random) -> Any:
        """Apply ``action`` and return the next state as a new object."""
        raise NotImplementedError

    def is_terminal(self, state: Any) -> bool:
        raise NotImplementedError

    def returns(self, state: Any) -> list[float]:
        """Result per seat in 0..1: 1 win, 0 loss, 0.5 draw. Solo: 1 cleared, 0 failed."""
        raise NotImplementedError
