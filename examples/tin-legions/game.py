"""Tin Legions: an auto-battler where the only choice is which unit to field.

Both sides spend the same gold on one unit type and the armies fight it out
on a lane with no further input. There is nothing to play well or badly, so
the whole balance question is the roster: is every unit worth picking against
a field of players who pick well, or does one of them never make the cut.
"""

from balance_anything import Game

# name: cost, hp, damage, cooldown (ticks), range, speed, armor, splash (extra targets)
UNITS = {
    "swarmling": (5, 12, 3, 2, 1, 3, 0, 0),
    "shieldbearer": (20, 110, 7, 3, 1, 2, 3, 0),
    "longbow": (14, 22, 9, 4, 9, 2, 0, 0),
    "cannon": (34, 40, 55, 8, 11, 1, 1, 0),
    "flamer": (22, 60, 6, 2, 2, 2, 1, 4),
    "lancer": (16, 45, 16, 4, 1, 5, 1, 0),
}
STATS = ("cost", "hp", "damage", "cooldown", "range", "speed", "armor", "splash")


class TinLegions(Game):
    name = "Tin Legions"
    players = 2
    # Every stat of every unit is a parameter: "cannon_cost", "lancer_hp", ...
    defaults = {
        "gold": 200,
        "lane": 24,
        "tick_limit": 400,
        "luck": 0.2,
        **{f"{u}_{s}": v for u, vals in UNITS.items() for s, v in zip(STATS, vals)},
    }

    def options(self):
        return list(UNITS)

    def setup(self):
        self.unit = {u: {s: self.params[f"{u}_{s}"] for s in STATS} for u in UNITS}

    def initial_state(self, rng, loadouts):
        return {"loadouts": tuple(loadouts), "result": None, "ticks": 0, "left": 0.0}

    def legal_actions(self, state):
        return ["fight"]

    def is_terminal(self, state):
        return state["result"] is not None

    def returns(self, state):
        return list(state["result"])

    def metrics(self, state):
        return {"ticks": state["ticks"], "survivors": state["left"]}

    def step(self, state, action, rng):
        kinds = [self.unit[name] for name in state["loadouts"]]
        armies = []
        for u in kinds:
            count = max(1, int(self.params["gold"] // u["cost"]))
            armies.append([[u["hp"], rng.randint(0, u["cooldown"] - 1)] for _ in range(count)])  # [hp, wait]
        start = [len(a) for a in armies]
        pos = [0.0, float(self.params["lane"])]
        # How well each side's formation holds on the day: the luck of the draw.
        form = [rng.uniform(1 - self.params["luck"], 1 + self.params["luck"]) for _ in (0, 1)]
        ticks = 0
        while armies[0] and armies[1] and ticks < self.params["tick_limit"]:
            ticks += 1
            gap = pos[1] - pos[0]
            hits = [[], []]  # damage queued against each side, resolved together
            for side in (0, 1):
                u, foe = kinds[side], kinds[1 - side]
                if gap > u["range"]:
                    move = min(u["speed"], gap - u["range"])
                    pos[side] += move if side == 0 else -move
                    gap = pos[1] - pos[0]
                    continue
                for soldier in armies[side]:
                    if soldier[1] > 0:
                        soldier[1] -= 1
                        continue
                    soldier[1] = u["cooldown"] - 1
                    dmg = max(1.0, u["damage"] * form[side] * rng.uniform(0.9, 1.1) - foe["armor"])
                    hits[1 - side].append((dmg, u["splash"]))
            for side in (0, 1):
                army = armies[side]
                for dmg, splash in hits[side]:
                    if not army:
                        break
                    # Melee and arrows land on the front rank; splash carries past it.
                    for i in range(min(1 + splash, len(army))):
                        army[i][0] -= dmg if i == 0 else dmg * 0.5
                    army[:] = [s for s in army if s[0] > 0]
        share = [len(armies[i]) / start[i] for i in (0, 1)]
        if armies[0] and not armies[1]:
            result = (1.0, 0.0)
        elif armies[1] and not armies[0]:
            result = (0.0, 1.0)
        else:
            result = (0.5, 0.5)
        return {"loadouts": state["loadouts"], "result": result, "ticks": ticks, "left": max(share)}
