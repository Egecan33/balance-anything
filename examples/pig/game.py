"""Pig: the classic dice game, with its real rules.

On your turn you roll one die as often as you like. Every roll adds to a
running turn total, a 1 wipes that total and ends the turn, and holding banks
it. First to 100 wins. Whoever goes first gets one more turn on average, and
this model measures how much that is worth and what head start for the second
player pays it back.

The game is small enough to solve exactly, so `exact.py` next to this file
computes the true win rate and the simulation can be held against it.
"""

from balance_anything import Game

PLANS = {"hold_15": 15, "hold_20": 20, "hold_25": 25, "hold_30": 30}


class Pig(Game):
    name = "Pig"
    players = 2
    defaults = {"target": 100, "die_sides": 6, "second_player_start": 0}
    heuristic_scale = 30.0

    def options(self):
        return list(PLANS)

    def strategies(self):
        return {"plan": self.follow_plan}

    def follow_plan(self, game, state, legal, rng):
        """Roll until the turn total reaches the plan's number, or the bank would win."""
        scores, turn_total, player, plans, _ = state
        if scores[player] + turn_total >= self.params["target"]:
            return "hold"
        return "hold" if turn_total >= PLANS[plans[player]] else "roll"

    def initial_state(self, rng, loadouts):
        plans = tuple(loadouts) if loadouts else ("hold_20", "hold_20")
        return ((0, self.params["second_player_start"]), 0, 0, plans, 0)

    def current_player(self, state):
        return state[2]

    def legal_actions(self, state):
        return ["roll", "hold"] if state[1] else ["roll"]

    def step(self, state, action, rng):
        scores, turn_total, player, plans, turns = state
        if action == "hold":
            banked = list(scores)
            banked[player] += turn_total
            return (tuple(banked), 0, 1 - player, plans, turns + 1)
        face = rng.randint(1, self.params["die_sides"])
        if face == 1:
            return (scores, 0, 1 - player, plans, turns + 1)
        return (scores, turn_total + face, player, plans, turns)

    def is_terminal(self, state):
        return max(state[0]) >= self.params["target"]

    def returns(self, state):
        return [1.0, 0.0] if state[0][0] >= self.params["target"] else [0.0, 1.0]

    def heuristic(self, state, player):
        scores, turn_total, mover = state[0], state[1], state[2]
        lead = scores[player] - scores[1 - player]
        return lead + turn_total if mover == player else lead - turn_total

    def metrics(self, state):
        return {"turns": state[4]}
