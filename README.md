<div align="center">

# Balance-Anything

### Simulate any game. Balance anything.

Bots play your rules thousands of times before a player does.<br>
Band tests fail the build when balance drifts, and a tuner finds the numbers that pass.

[![CI](https://github.com/Egecan33/balance-anything/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Egecan33/balance-anything/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-0E5C8A)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-4B5E64)](LICENSE)
[![Live reports](https://img.shields.io/badge/see-live%20reports-D97706)](https://egecan33.github.io/balance-anything/)

[Quick start](#quick-start) · [Use it from your coding agent](#use-it-from-your-coding-agent) · [Examples](#four-games-four-questions) · [How it works](#how-it-works) · [Balance tests in CI](#balance-tests-in-ci)

<a href="https://egecan33.github.io/balance-anything/reports/ember-duel.html"><img src="assets/report.png" alt="Balance report for a card game: every band passes, a matchup heat map, and the share of each deck at equilibrium" width="820"></a>

</div>

## What it is

Balance-Anything turns a game's rules into a small headless model, lets bots of
different skill play it thousands of times, and reports what a designer needs
to know, each with a confidence interval:

- **Does going first win too often?**
- **Is any deck, unit or hero never worth picking? Does one crowd out the rest?**
- **How often does a new player finish a run, and an expert?**
- **What happens to all of that if this card costs one more?**

You write down what "balanced" means as **bands** (`"mirror.seat0.win_rate": [0.47, 0.53]`).
`ba check` tests them and exits 1 when one fails, so balance becomes a test
like any other. `ba tune` searches the game's numbers for a setting where
every band holds.

It is one Python package with no dependencies, and it ships as a skill for
coding agents: describe your game to Claude Code, Codex or any agent that
reads `AGENTS.md`, and it builds the model and runs the loop for you.

## Quick start

```bash
pip install git+https://github.com/Egecan33/balance-anything
```

```bash
ba init my-game
```

```bash
ba check my-game
```

The starter is a small dice duel, and it ships with a flaw on purpose:

```text
Dice Duel: 5,000 matches in 0.2s (seed 7)

status  metric                       measured  95% interval    band
------  ---------------------------  --------  --------------  -------------
✕ fail  mirror.seat0.win_rate        63.7%     62.2% .. 65.2%  47.0% – 53.0%
✓ pass  skill.agent.expert.win_rate  83.5%     81.1% .. 85.7%  65.0% – 95.0%
✓ pass  mirror.length.mean           7.96      7.89 .. 8.03    6 – 16

Balance check failed.
```

Whoever moves first wins 64% of mirror matches. Let the tuner look for a fix:

```bash
ba tune my-game --apply
```

It tries settings for the numbers you allowed it to move, then replays the
winner on seeds the search never saw: first-player wins land at 48.5% and all
three bands pass. Open `my-game/.balance/report.html` for the full picture, then
replace `my-game/game.py` with your own rules.

## Use it from your coding agent

```bash
ba skill --install .
```

This writes `.claude/skills/balance-anything/SKILL.md` and adds a short block
to `AGENTS.md`. Then ask in plain words:

> Model the combat rules in `src/combat/` and tell me whether going first is an advantage. Target is 47–53%.

> Three of our twelve units never show up in ranked play. Check the roster and suggest cost changes.

> Add a balance test to CI so a boss can't drift outside a 30–50% clear rate for average players.

The agent reads your rules, writes `balance/game.py`, runs `ba verify` to prove
the model is sound, agrees the bands with you, measures, and proposes changes
with the numbers behind them. The skill is one short file:
[`SKILL.md`](src/balance_anything/skill/SKILL.md).

## Four games, four questions

Every table below is written by [`scripts/readme_numbers.py`](scripts/readme_numbers.py)
from a fresh run, and CI fails if the README and the run disagree. "First
draft" is the game with the numbers its designer first wrote down.

### A card game: is going first an edge, and is every deck playable?

[`examples/ember-duel`](examples/ember-duel) is a two-player card game with four
deck archetypes. · [Live report](https://egecan33.github.io/balance-anything/reports/ember-duel.html)

<!-- numbers:ember-duel -->
| Metric | Band | First draft | After `ba tune` |
| --- | --- | --- | --- |
| `mirror.seat0.win_rate` | 47.0% – 53.0% | ❌ 74.7% | ✅ 50.2% |
| `mirror.rounds.mean` | 7 – 11 | ✅ 9.21 | ✅ 9.41 |
| `skill.agent.expert.win_rate` | 60.0% – 85.0% | ✅ 69.5% | ✅ 76.4% |
| `meta.dead_options` | exactly 0 | ✅ 0 | ✅ 0 |
| `meta.top_share` | ≤ 45.0% | ✅ 34.9% | ✅ 33.1% |

6,400 matches per run, seed 7. Numbers the tuner moved: `second_player_cards` 0 → 1, `second_player_hp` 0 → 3.
<!-- /numbers:ember-duel -->

### A roguelite: who reaches the bottom?

[`examples/lantern-descent`](examples/lantern-descent) is a solo run of eight
duels where reading the enemy's heavy blow is the skill. Three personas play
it: a first-week player, an average one and an expert. · [Live report](https://egecan33.github.io/balance-anything/reports/lantern-descent.html)

<!-- numbers:lantern-descent -->
| Metric | Band | First draft | After `ba tune` |
| --- | --- | --- | --- |
| `novice.win_rate` | 5.0% – 15.0% | ❌ 1.8% | ✅ 10.6% |
| `average.win_rate` | 30.0% – 50.0% | ❌ 14.8% | 🟡 48.8% |
| `expert.win_rate` | 70.0% – 90.0% | ❌ 67.0% | ✅ 75.3% |
| `novice.floor.mean` | ≥ 4 | ✅ 6.02 | ✅ 6.69 |

6,000 matches per run, seed 7. Numbers the tuner moved: `enemy_atk_growth` 1.0 → 1.02, `enemy_hp_growth` 6 → 4.51, `heavy_multiplier` 2.5 → 2.0, `rest_heal` 0.25 → 0.14, `start_potions` 1 → 3.
<!-- /numbers:lantern-descent -->

### An auto-battler: is every unit worth fielding?

[`examples/tin-legions`](examples/tin-legions) has six units and no decisions
after the pick, so the roster is the whole game. · [Live report](https://egecan33.github.io/balance-anything/reports/tin-legions.html)

<!-- numbers:tin-legions -->
| Metric | Band | First draft | After `ba tune` |
| --- | --- | --- | --- |
| `meta.min_viability` | ≥ 47.0% | ❌ 0.0% | ✅ 49.1% |
| `meta.top_share` | ≤ 45.0% | ❌ 99.8% | ✅ 39.1% |
| `meta.dead_options` | exactly 0 | ❌ 5 | ✅ 0 |

4,500 matches per run, seed 7. Numbers the tuner moved: `swarmling_cost` 5 → 7, `shieldbearer_cost` 20 → 23, `cannon_cost` 34 → 20, `flamer_cost` 22 → 27, `lancer_cost` 16 → 19, `longbow_damage` 9 → 12, `cannon_cooldown` 8 → 9, `shieldbearer_armor` 3 → 2, `longbow_hp` 22 → 25.
<!-- /numbers:tin-legions -->

### A classic dice game: does the measurement match the exact answer?

[`examples/pig`](examples/pig) is Pig with its real rules: roll as often as
you dare, a 1 wipes the turn, first to 100. Both players hold at 20, so only
the seat differs. The game is small enough to solve, and
[`exact.py`](examples/pig/exact.py) computes the true first-player win rate
for comparison. · [Live report](https://egecan33.github.io/balance-anything/reports/pig.html)

<!-- numbers:pig -->
| Metric | Band | First draft | After `ba tune` |
| --- | --- | --- | --- |
| `mirror.seat0.win_rate` | 49.0% – 51.0% | ❌ 53.3% | ✅ 50.2% |
| `mirror.turns.mean` | 15 – 25 | ✅ 19.86 | ✅ 19.46 |

40,000 matches per run, seed 7. Numbers the tuner moved: `second_player_start` 0 → 6.

Exact `mirror.seat0.win_rate` by dynamic programming, no sampling: 53.47% first draft, 50.29% after.
<!-- /numbers:pig -->

## How it works

```mermaid
flowchart LR
    R[Your rules] --> M[game.py<br>headless model]
    M --> V[ba verify<br>is the model sound?]
    V --> S[Bots play<br>seeded matches]
    S --> B[ba check<br>bands pass or fail]
    B -->|fail| T[ba tune / ba compare<br>change numbers]
    T --> S
    B -->|pass| C[CI keeps it there]
```

**The model** is one class: the starting position, the legal actions, what an
action does, when the match ends and who won. No rendering, no clock. Every
tunable number lives in one `defaults` table.

**The players** are bots that share one judgement, your `heuristic`, and differ
in how far they look and how often they slip:

| Agent | Plays like |
| --- | --- |
| `random` | someone pressing buttons |
| `novice` | looks one action ahead, slips 35% of the time |
| `average` | plans two actions, slips 15% of the time |
| `expert` | plans four actions ahead, never slips |
| `mcts` | tree search over both sides' replies |
| `strategy:<name>` | a policy you wrote by hand |

**The methods** are the ones you would want a careful analyst to use:

- **Seeded, reproducible matches.** Same seed, same numbers, on any machine and any number of cores.
- **Intervals on everything.** Win rates carry a Wilson 95% interval. A band is `pass` only when the whole interval is inside; an estimate that is inside while its interval crosses a limit is `edge`.
- **Common random numbers.** `ba compare` and `ba tune` replay the same matches under each setting, so a difference comes from the numbers and not from luck.
- **No peeking.** Bots plan on a position with hidden information reshuffled, and the search bot is open-loop MCTS, which averages over chance instead of exploiting one roll.
- **The meta as a game.** Every option plays every other. The matchup matrix is solved exactly as a zero-sum game by linear programming, which gives the mix a field of good players would bring. An option that loses to that field is **dead**. The matrix is resampled 200 times so one coin-flip matchup cannot change the verdict.
- **Tuning that does not fool itself.** A Latin-hypercube screen at 30% of the matches, a full-size replay of the leaders, a coordinate walk from the best, a second set of seeds to pick the setting that holds up, and a final report on seeds the search never used.

Design decisions and their reasons are in [`docs/DESIGN.md`](docs/DESIGN.md);
what has been run and checked is in [`docs/VALIDATION.md`](docs/VALIDATION.md).

## Balance tests in CI

```yaml
- run: pip install git+https://github.com/Egecan33/balance-anything
- run: ba verify balance/ && ba check balance/
```

`ba check` exits 1 when a band fails. A pull request that makes the second
boss unbeatable for average players now fails the same way a broken unit test
does.

If the project already runs pytest, the bands can run there instead. The
plugin comes with the package and does nothing until you pass `--balance`:

```bash
pytest --balance balance/
```

Each `balance.json` becomes a test file with a `verify` test for the model
checks and one test per band, named after its metric:

```text
balance/balance.json::verify PASSED
balance/balance.json::mirror.seat0.win_rate FAILED
balance/balance.json::skill.agent.expert.win_rate PASSED
```

A failing band reports the measured value, its 95% interval and the band.
`-k` picks bands by name, and `--balance-strict` fails `edge` verdicts too.
The matches are played once per project.

## Commands

| Command | What it does |
| --- | --- |
| `ba init <dir>` | Create a starter project: `game.py` and `balance.json` |
| `ba verify <dir>` | Check the model: runs without errors, ends, replays from a seed, never edits a position in place, and has a heuristic that beats random play |
| `ba check <dir>` | Simulate every scenario, test the bands, write `results.json` and `report.html`; exit 1 on failure |
| `ba compare <dir> --set name=value` | Replay the same seeds with a number changed and list what moved beyond noise |
| `ba tune <dir> [--apply]` | Search the tunable numbers for a setting that passes every band |
| `ba skill [--install <dir>]` | Print the coding-agent skill, or install it into a project |

Add `--json` to any of them for machine-readable output.

## The model interface

```python
from balance_anything import Game

class MyGame(Game):
    players = 2
    defaults = {"start_hp": 20, "fireball_damage": 6}   # every tunable number

    def initial_state(self, rng, loadouts): ...   # start a match
    def current_player(self, state): ...          # who acts next
    def legal_actions(self, state): ...           # what they may do
    def step(self, state, action, rng): ...       # the next position, as a new object
    def is_terminal(self, state): ...             # is it over
    def returns(self, state): ...                 # result per seat, 0..1
    def heuristic(self, state, player): ...       # how good it looks; the bots' judgement

    # optional
    def options(self): ...                        # decks, units, heroes: enables the meta analysis
    def determinize(self, state, player, rng): ...# reshuffle what this player cannot see
    def metrics(self, state): ...                 # extra numbers to record at the end
```

The four shipped games are under 170 lines each and make good
starting points: [card game](examples/ember-duel/game.py),
[roguelite](examples/lantern-descent/game.py),
[auto-battler](examples/tin-legions/game.py),
[dice game](examples/pig/game.py).

## Roadmap

- Level-curve and economy templates (idle, puzzle and hyper-casual progressions)
- Meta analysis for three or more players and for team formats
- Bayesian optimisation as a second tuner
- Adapters that read rules straight from Unity ScriptableObjects and Godot resources

## Sibling projects

[Puzzle-Anything](https://github.com/Egecan33/puzzle-anything) does the same
job for puzzle levels: it proves each one solvable, measures its difficulty
and orders a pack on a curve.
[Migrate-Anything](https://github.com/Egecan33/migrate-anything) does it for
ports and rewrites: it records what the old code does and fails the build when
the new code differs.

## Contributing

New example games are the most useful contribution: a genre that is not here
yet, modelled in under 200 lines, with bands that say what its designer would
want. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

[MIT](LICENSE)
