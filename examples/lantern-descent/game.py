"""Lantern Descent: a solo run through a tower of duels.

Each floor is one enemy. Every third round it winds up a heavy blow that the
player can see coming: guarding through it is the skill the game asks for.
Between floors the player picks one upgrade. The model answers the question a
roguelite lives on: how often does a new, an average and a strong player
reach the bottom, and where do the others stop.
"""

from balance_anything import Game


class State:
    __slots__ = ("floor", "hp", "max_hp", "weapon", "potions", "enemy_hp", "enemy_atk", "round", "phase", "dead")

    def copy(self):
        s = State()
        for k in State.__slots__:
            setattr(s, k, getattr(self, k))
        return s


class LanternDescent(Game):
    name = "Lantern Descent"
    players = 1
    heuristic_scale = 150.0
    defaults = {
        "floors": 8,
        "start_hp": 40,
        "start_weapon": 6,
        "start_potions": 1,
        "enemy_hp_base": 14,
        "enemy_hp_growth": 6,
        "enemy_atk_base": 4.0,
        "enemy_atk_growth": 1.0,
        "heavy_multiplier": 2.5,
        "guard_block": 0.75,  # share of damage a guard absorbs
        "rest_heal": 0.25,  # share of max hp restored after a floor
        "potion_heal": 0.5,
    }

    def initial_state(self, rng, loadouts):
        p = self.params
        s = State()
        s.floor, s.hp, s.max_hp = 1, p["start_hp"], p["start_hp"]
        s.weapon, s.potions = p["start_weapon"], p["start_potions"]
        s.phase, s.dead = "fight", False
        self._spawn(s)
        return s

    def _spawn(self, s):
        p = self.params
        s.enemy_hp = p["enemy_hp_base"] + p["enemy_hp_growth"] * s.floor
        s.enemy_atk = p["enemy_atk_base"] + p["enemy_atk_growth"] * s.floor
        s.round = 0

    def legal_actions(self, s):
        if s.phase == "reward":
            return ["sharpen", "vigor", "brew"]
        acts = ["strike", "guard"]
        if s.potions > 0 and s.hp < s.max_hp:
            acts.append("potion")
        return acts

    def step(self, s, action, rng):
        p = self.params
        s = s.copy()
        if s.phase == "reward":
            if action == "sharpen":
                s.weapon += 2
            elif action == "vigor":
                s.max_hp += 8
                s.hp += 8
            else:
                s.potions += 1
            s.floor += 1
            s.phase = "fight"
            self._spawn(s)
            return s

        heavy = s.round % 3 == 2
        if action == "strike":
            s.enemy_hp -= s.weapon + rng.randint(0, 2)
        elif action == "guard":
            # A guard through the heavy blow opens the enemy up for a counter.
            s.enemy_hp -= s.weapon * (1.5 if heavy else 0.4)
        else:
            s.potions -= 1
            s.hp = min(s.max_hp, s.hp + p["potion_heal"] * s.max_hp)

        if s.enemy_hp <= 0:
            if s.floor >= p["floors"]:
                s.phase = "won"
                return s
            s.hp = min(s.max_hp, s.hp + p["rest_heal"] * s.max_hp)
            s.phase = "reward"
            return s

        hit = s.enemy_atk * (p["heavy_multiplier"] if heavy else 1.0) * rng.uniform(0.8, 1.2)
        if action == "guard":
            hit *= 1 - p["guard_block"]
        s.hp -= hit
        s.round += 1
        if s.hp <= 0:
            s.dead = True
        return s

    def is_terminal(self, s):
        return s.dead or s.phase == "won"

    def returns(self, s):
        return [1.0 if s.phase == "won" else 0.0]

    def heuristic(self, s, player):
        fight = -1.2 * max(s.enemy_hp, 0) if s.phase == "fight" else 0
        return s.floor * 100 + s.hp + 0.5 * s.max_hp + 9 * s.weapon + 12 * s.potions + fight

    def metrics(self, s):
        return {"floor": s.floor if s.phase != "won" else self.params["floors"] + 1}
