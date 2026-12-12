# Design

Why Balance-Anything is built the way it is. Each entry is a decision and its reason.

## Purpose

Game balance is usually argued from feel and a handful of playtests. A rule
set is a program, so its balance can be measured: play it many times with
players of known skill and count. The tool makes that loop cheap enough to
run on every change, and gives a coding agent a fixed procedure to follow.

## Decisions

**A model, not the game itself.** The tool runs a headless re-statement of the
rules in Python, not the shipped build. A model plays thousands of matches a
second, has no engine to boot, and forces every tunable number into one
table. The cost is keeping model and game in step, which is why `defaults`
uses the game's own names and the agent skill ends with carrying numbers back.

**One interface for every genre.** `initial_state`, `legal_actions`, `step`,
`is_terminal`, `returns`. Card games, roguelite runs and auto-battlers all fit
it, so every analysis works on every game. A game with no decisions (an
auto-battler) is a game with one legal action.

**No dependencies.** Standard library only. Installing a balance tool should
never be the reason a CI job breaks, and an agent can read the whole package.

**Skill is depth plus error.** `novice`, `average` and `expert` share the
game's `heuristic` and differ in look-ahead and in how often they play a
random action. One judgement, applied with different reliability, is a model
of skill that needs no training and that a designer can reason about.

**Greedy search stops when the turn passes.** In games with several actions
per turn, a one-step look-ahead ends turns early. Searching until control
passes plans the whole turn at a bounded cost. Reply search is left to MCTS.

**Hidden information is reshuffled, not ignored.** Bots receive the position
through `determinize`, and MCTS is open-loop: each iteration replays from a
fresh determinization, so chance is averaged and never exploited.

**Bands, with three outcomes.** A band passes when the 95% interval is inside
it, is an `edge` when only the estimate is, and fails otherwise. Two outcomes
would either hide uncertainty or fail builds on noise. `--strict` turns `edge`
into a failure for teams that want certainty.

**The meta is solved, not eyeballed.** Average win rate across a roster
rewards beating weak options. The Nash mixture of the matchup matrix asks the
right question: against players who pick well, is this option ever correct?
The matrix game is solved exactly with a small simplex, and resampled so that
sampling noise in one matchup cannot flip which options are called dead.
`min_viability` is the continuous version of `dead_options`, which gives the
tuner a slope to follow.

**Common random numbers everywhere.** Comparing two settings on different
seeds measures luck. Every candidate in `ba tune` and both sides of
`ba compare` replay identical seeded matches.

**Tuning is checked on seeds it never saw.** A search over noisy measurements
finds settings that passed by luck. The tuner picks among its leaders on a
second set of seeds and reports before and after on a third. `--apply` writes
nothing unless the held-out result improved.

**Reports are one static file.** No scripts, no network, so a report can be
attached to a pull request or published as-is. Colours follow function:
status colours for verdicts, one hue for magnitudes, a red–gray–blue scale
centred on 50% for matchups.

**README numbers come from a script.** `scripts/readme_numbers.py` plays the
matches and writes the tables; CI fails when they differ from a fresh run.

## Scope

A model answers questions about the rules it contains. It measures outcomes:
who wins, how often, how long it takes. Feel, clarity and pacing are for
playtests with people.
