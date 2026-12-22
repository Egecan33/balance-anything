---
name: balance-anything
description: Balance a game by simulation. Use when asked whether a game, card set, unit roster, level curve or economy is fair, too hard, too easy or dominated by one option; when tuning game numbers; or when adding balance tests to CI. Turns the rules into a headless model, has bots play thousands of seeded matches, tests the results against target bands and searches for numbers that pass.
---

# Balance-Anything

Answer balance questions with matches played, not with opinion. The loop:
model the rules, verify the model, write down what "balanced" means as bands,
measure, change numbers, measure again.

## 1. Find the rules

Read the game's rule code, design doc or the user's description. List:

- who acts and in what order, what they may do, how a match ends, who wins
- every number a designer could change (costs, damage, health, odds, rewards)
- what a player picks before a match, if anything (deck, unit, hero)
- what is hidden from a player (hands, deck order)

Ask the user only for rules you cannot find. Do not invent mechanics.

## 2. Write the model

Run `ba init balance/` and replace `balance/game.py`. One `Game` subclass:

| Method | Returns |
| --- | --- |
| `defaults` | every tunable number with its shipped value |
| `initial_state(rng, loadouts)` | the starting position |
| `current_player(state)` | seat that acts next |
| `legal_actions(state)` | hashable actions, never empty before the end |
| `step(state, action, rng)` | the next state as a **new** object |
| `is_terminal(state)`, `returns(state)` | end test; result per seat in 0..1 |
| `heuristic(state, player)` | how good the position looks; higher is better |
| `options()`, `determinize()`, `metrics()` | optional: pre-match picks, hidden information, extra end-of-match numbers |

Rules for a model that can be trusted:

- Copy the game's real numbers. Keep each as a key in `defaults`, named as in the game.
- All randomness goes through the `rng` argument. Never `import random` and call it directly.
- `step` must not modify the state it receives.
- Leave out rendering, timing and input. Keep every rule that changes who wins.
- Give `heuristic` the two or three things a decent player weighs. The bots are only as good as it is.
- If the state holds hidden information, reshuffle it in `determinize` so bots cannot peek.

## 3. Verify before measuring

```
ba verify balance/
```

Every row must be `ok`. A `fail` means the numbers that follow would be wrong;
fix the model first. `heuristic helps` on `warn` means skill levels will not
separate: improve `heuristic`.

## 4. Write the bands with the user

A band is a range a metric must stay inside. Ask the designer what they want;
propose these when they have no numbers yet:

| Intent | Band |
| --- | --- |
| Going first is not an edge | `"mirror.seat0.win_rate": [0.47, 0.53]` |
| Skill is rewarded | `"skill.agent.expert.win_rate": [0.6, 0.85]` |
| New players clear some runs | `"novice.win_rate": [0.05, 0.15]` |
| No option is a wasted pick | `"meta.dead_options": [0, 0]` |
| No option crowds out the rest | `"meta.top_share": [null, 0.45]` |
| Matches have the right length | `"mirror.length.mean": [20, 40]` |

Scenarios name who plays: `"agents": ["expert", "novice"]`, one per seat.
Agents: `random`, `novice`, `average`, `expert`, `mcts`,
`greedy:depth=N,error=E,samples=S`, `mcts:iterations=N`, `strategy:<name>`.
Metric names are `<scenario>.<metric>` and `meta.<metric>`; `ba check --json`
lists every one produced.

## 5. Measure

```
ba check balance/
```

Read `balance/.balance/results.json`. Statuses: `pass`; `edge` (inside, but the
95% interval crosses a limit: raise `games`); `fail`. Report failures to the
user with the measured value, the interval and the band. Do not call a
difference real when the intervals overlap.

## 6. Change numbers

- One idea: `ba compare balance/ --set knight_power=3`. It replays the same seeds and lists what moved beyond noise.
- Many numbers: add a `tune` block with a range per parameter, then `ba tune balance/`. It reports before and after on seeds the search never used. `--apply` writes the result.
- When no setting passes, say so. The fix is then a rule change, not a number.

## 7. Carry the numbers back

Change the same values in the real game, and tell the user exactly which
values moved and why. Keep `balance/` in the repository.

## 8. Keep it from drifting

Add to CI:

```
ba verify balance/ && ba check balance/
```

`ba check` exits 1 when a band fails, so a change that breaks balance fails
the build.
If the project runs pytest, `pytest --balance balance/` runs the same checks
as test cases, one per band.

## Reporting

State what was simulated (matches, agents, seed), each band with its measured
value and interval, and what the model leaves out. A model answers questions
about the rules it contains; it does not measure fun, clarity or feel.
