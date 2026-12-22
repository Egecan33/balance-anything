# Validation

What has been run, and what each run shows. Updated with each release.

## Unreleased

| Check | How | Result |
| --- | --- | --- |
| pytest plugin | `pytest -q` runs pytest inside the tests on the starter project with one band added for a metric that does not exist | five tests: `verify` and two bands pass, the first-player band fails with its measured value and interval, the missing metric fails by name; `-k` selects one band; a malformed `balance.json` is a collection error with the config message; without `--balance` nothing is collected; `--balance-strict` fails a band whose interval crosses its limit |
| pytest plugin on the examples | `pytest --balance examples` | 18 tests pass (4 `verify`, 14 bands), the same verdicts as `ba check` |

## 0.1.0

| Check | How | Result |
| --- | --- | --- |
| Unit and end-to-end tests | `pytest -q` on Python 3.10 and 3.11 (macOS); CI adds 3.12 and 3.13 on Linux | 39 tests pass |
| Zero-sum solver | Rock-paper-scissors, a dominant option, and 25 random symmetric games of 2 to 6 options: value 0.5, no pure reply beats the mixture, exploitability under 1e-7 | pass |
| Determinism | The same job on 1 and 3 worker processes returns identical match records | pass |
| Search bots | MCTS finds the forced win in a take-away game from 5 coins; greedy takes a win that is on the table | pass |
| Model checks | `ba verify` rejects a model that edits positions in place, one that uses unseeded randomness and one with no legal actions | pass |
| Tuner | On the starter project the held-out band loss falls and the first-player edge shrinks | pass |
| Shipped examples | `ba verify` and `ba check` on all four, every band in range | pass |
| Known answer | Pig with both players holding at 20, solved exactly by dynamic programming (`examples/pig/exact.py`), against the simulated win rate at three head starts | the exact value is inside the 95% interval each time |
| Tuner against the known answer | `ba tune` on Pig searches head starts 0 to 12 for a 49% to 51% first-player win rate | picks 6, which the exact solution puts at 50.29%; the exact solution has 5, 6, 7 and 8 inside the band and the other nine outside |
| README tables | `python scripts/readme_numbers.py --check` | match a fresh run |

## Scope notes

- Three example games are original and were written for this repository, and the fourth is the public-domain dice game Pig; the tool has not yet been run against a commercial game's rules.
- Skill personas are look-ahead depth plus an error rate over one heuristic. They rank players by reliability; they are not fitted to human play data.
- The meta analysis covers two-player games with a pre-match choice.
- The pytest plugin plays a project's matches once per pytest process; under `pytest-xdist` each worker that runs one of its bands plays them again.
- `edge` verdicts depend on the number of matches; raise `games` in a scenario to settle one.
- Win rates with draws use the Wilson interval on win-equivalents (a draw counts as half), which is approximate when draws are common.
