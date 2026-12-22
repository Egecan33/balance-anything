# Changelog

## Unreleased

- pytest plugin: `pytest --balance <dir>` collects each `balance.json` as a test file, with a `verify` test and one test per band. `--balance-strict` fails `edge` verdicts, `--balance-workers N` sets the worker processes. Inactive without `--balance`.

## 0.1.0 - 2026-12-12

First release.

- `Game` interface for headless, seeded game models.
- Agents: `random`, `novice`, `average`, `expert`, `greedy`, open-loop `mcts`, hand-written `strategy:<name>`.
- `ba verify`, `ba check`, `ba compare`, `ba tune`, `ba init`, `ba skill`.
- Bands with pass, edge and fail verdicts from 95% intervals.
- Meta analysis: matchup matrix, exact Nash mixture, dead options, bootstrap ranges.
- Static HTML report.
- Coding-agent skill and `AGENTS.md` block.
- Four example games: a card game, a roguelite, an auto-battler and the classic dice game Pig, whose exact solution checks the simulation.
