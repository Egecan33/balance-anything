"""Dice Duel: a starter model. Replace the rules with your game's.

Two fighters take turns. A die is rolled for you at the start of your turn and
you decide what to do with it: strike for that much, mend for half of it, or
focus it into your next strike. Whoever moves first lands the first blow, and
that is the first thing `ba check` will show you.
"""

from balance_anything import Game


class DiceDuel(Game):
    name = "Dice Duel"
    players = 2
    heuristic_scale = 6.0

    # Every number you may want to change goes here, with its current value.
    defaults = {
        "start_hp": 14,
        "die": 6,
        "max_focus": 6,
        "catch_up": 0,  # extra health for whoever moves second
    }

    def initial_state(self, rng, loadouts):
        # (hp of each seat, focus of each seat, whose turn, this turn's roll).
        # Tuples are immutable, so step() cannot change a position by accident.
        p = self.params
        return ((p["start_hp"], p["start_hp"] + p["catch_up"]), (0, 0), 0, rng.randint(1, p["die"]))

    def current_player(self, state):
        return state[2]

    def legal_actions(self, state):
        return ["strike", "mend", "focus"]

    def step(self, state, action, rng):
        hp, focus, me, roll = state
        hp, focus = list(hp), list(focus)
        foe = 1 - me
        if action == "strike":
            hp[foe] -= roll + focus[me]
            focus[me] = 0
        elif action == "mend":
            cap = self.params["start_hp"] + (self.params["catch_up"] if me == 1 else 0)
            hp[me] = min(cap, hp[me] + roll // 2 + 1)
        else:
            focus[me] = min(self.params["max_focus"], focus[me] + roll)
        # All randomness comes from the rng that was passed in.
        return (tuple(hp), tuple(focus), foe, rng.randint(1, self.params["die"]))

    def is_terminal(self, state):
        return min(state[0]) <= 0

    def returns(self, state):
        return [1.0, 0.0] if state[0][1] <= 0 else [0.0, 1.0]

    def heuristic(self, state, player):
        # What a decent player weighs: the health lead, and focus as damage in waiting.
        hp, focus = state[0], state[1]
        return (hp[player] - hp[1 - player]) + 0.7 * (focus[player] - focus[1 - player])

    def metrics(self, state):
        return {"winner_hp": max(state[0])}
