"""Ember Duel: a small two-player card game with four deck archetypes.

Each turn you gain mana, your minions strike the enemy hero, you draw a card
and play what you can afford. First hero to zero loses. The model exists to
answer three questions a card-game designer asks before a set ships: does
going first win too often, does any deck crowd the others out, and how long
do matches run.
"""

import random

from balance_anything import Game

DECKS = {
    "aggro": {"whelp": 6, "spark": 5, "bolt": 4, "knight": 5},
    "midrange": {"knight": 5, "ward": 4, "giant": 3, "bolt": 4, "whelp": 2, "blaze": 2},
    "control": {"mend": 4, "sweep": 4, "purge": 2, "giant": 3, "study": 4, "ward": 3},
    "burn": {"spark": 5, "bolt": 5, "blaze": 5, "study": 5},
}


class State:
    __slots__ = ("player", "turn", "mana", "hp", "power", "hands", "decks")

    def copy(self):
        s = State()
        s.player, s.turn, s.mana = self.player, self.turn, self.mana
        s.hp, s.power = list(self.hp), list(self.power)
        s.hands = [list(h) for h in self.hands]
        s.decks = [list(d) for d in self.decks]
        return s


class EmberDuel(Game):
    name = "Ember Duel"
    players = 2
    heuristic_scale = 12.0
    defaults = {
        "start_hp": 23,
        "start_hand": 3,
        "second_player_cards": 0,  # extra cards for whoever goes second
        "second_player_hp": 0,  # extra health for whoever goes second
        "max_mana": 7,
        "turn_limit": 60,
        "spark_damage": 2,
        "bolt_damage": 3,
        "blaze_damage": 7,
        "whelp_power": 1,
        "knight_power": 4,
        "giant_power": 6,
        "mend_heal": 5,
        "sweep_cut": 3,
        "purge_cut": 6,
    }

    def setup(self):
        p = self.params
        # name -> (cost, face damage, power gained, heal, enemy power removed, cards drawn)
        self.cards = {
            "spark": (1, p["spark_damage"], 0, 0, 0, 0),
            "bolt": (2, p["bolt_damage"], 0, 0, 0, 0),
            "blaze": (4, p["blaze_damage"], 0, 0, 0, 0),
            "whelp": (1, 0, p["whelp_power"], 0, 0, 0),
            "knight": (3, 0, p["knight_power"], 0, 0, 0),
            "giant": (5, 0, p["giant_power"], 0, 0, 0),
            "mend": (2, 0, 0, p["mend_heal"], 0, 0),
            "ward": (3, 0, 1, 3, 0, 0),
            "sweep": (3, 0, 0, 0, p["sweep_cut"], 0),
            "purge": (5, 0, 0, 0, p["purge_cut"], 0),
            "study": (2, 0, 0, 0, 0, 2),
        }

    def options(self):
        return list(DECKS)

    def initial_state(self, rng, loadouts):
        s = State()
        s.player, s.turn, s.mana = 0, 0, 0
        s.hp = [self.params["start_hp"], self.params["start_hp"] + self.params["second_player_hp"]]
        s.power = [0, 0]
        s.decks, s.hands = [], []
        for seat in range(2):
            deck = [c for c, n in DECKS[loadouts[seat]].items() for _ in range(n)]
            rng.shuffle(deck)
            take = self.params["start_hand"] + (self.params["second_player_cards"] if seat == 1 else 0)
            s.hands.append(deck[:take])
            s.decks.append(deck[take:])
        self._begin_turn(s, 0)
        return s

    def _begin_turn(self, s, player):
        s.player = player
        s.turn += 1
        s.mana = min((s.turn + 1) // 2, self.params["max_mana"])
        s.hp[1 - player] -= s.power[player]
        if s.decks[player]:
            s.hands[player].append(s.decks[player].pop())
        else:
            s.hp[player] -= 2  # fatigue

    def current_player(self, s):
        return s.player

    def legal_actions(self, s):
        afford = sorted({c for c in s.hands[s.player] if self.cards[c][0] <= s.mana})
        return afford + ["end"]

    def step(self, s, action, rng):
        s = s.copy()
        me, foe = s.player, 1 - s.player
        if action == "end":
            self._begin_turn(s, foe)
            return s
        cost, damage, power, heal, cut, draw = self.cards[action]
        s.hands[me].remove(action)
        s.mana -= cost
        s.hp[foe] -= damage
        s.power[me] += power
        if heal:
            cap = self.params["start_hp"] + (self.params["second_player_hp"] if me == 1 else 0)
            s.hp[me] = max(s.hp[me], min(cap, s.hp[me] + heal))
        s.power[foe] = max(0, s.power[foe] - cut)
        for _ in range(draw):
            if s.decks[me]:
                s.hands[me].append(s.decks[me].pop())
        return s

    def is_terminal(self, s):
        return s.hp[0] <= 0 or s.hp[1] <= 0 or s.turn > self.params["turn_limit"]

    def returns(self, s):
        if s.hp[0] <= 0 and s.hp[1] <= 0:
            return [0.5, 0.5]
        if s.hp[1] <= 0:
            return [1.0, 0.0]
        if s.hp[0] <= 0:
            return [0.0, 1.0]
        return [0.5, 0.5]

    def heuristic(self, s, player):
        foe = 1 - player
        # Power keeps hitting every turn, so it is worth a few turns of damage.
        return (
            (s.hp[player] - s.hp[foe])
            + 2.5 * (s.power[player] - s.power[foe])
            + 0.4 * (len(s.hands[player]) - len(s.hands[foe]))
        )

    def determinize(self, s, player, rng):
        # A player knows their own hand, not the order of their deck, and not
        # which of the opponent's unseen cards are in hand.
        s = s.copy()
        rng.shuffle(s.decks[player])
        foe = 1 - player
        unseen = s.hands[foe] + s.decks[foe]
        rng.shuffle(unseen)
        n = len(s.hands[foe])
        s.hands[foe], s.decks[foe] = unseen[:n], unseen[n:]
        return s

    def metrics(self, s):
        return {"rounds": (s.turn + 1) // 2}
