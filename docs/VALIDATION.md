# Validation

What has been run, and what each run shows. Updated with each release.

## 0.1.0

| Check | How | Result |
| --- | --- | --- |
| Unit and end-to-end tests | `pytest -q` on Python 3.10 and 3.11 (macOS); CI adds 3.12 and 3.13 on Linux | 36 tests pass |
| Zero-sum solver | Rock-paper-scissors, a dominant option, and 25 random symmetric games of 2 to 6 options: value 0.5, no pure reply beats the mixture, exploitability under 1e-7 | pass |
| Determinism | The same job on 1 and 3 worker processes returns identical match records | pass |
| Search bots | MCTS finds the forced win in a take-away game from 5 coins; greedy takes a win that is on the table | pass |
| Model checks | `ba verify` rejects a model that edits positions in place, one that uses unseeded randomness and one with no legal actions | pass |
| Tuner | On the starter project the held-out band loss falls and the first-player edge shrinks | pass |
| Shipped examples | `ba verify` and `ba check` on all three, every band in range | pass |
| README tables | `python scripts/readme_numbers.py --check` | match a fresh run |

## Scope notes

- The three example games are original and were written for this repository; the tool has not yet been run against a commercial game's rules.
- Skill personas are look-ahead depth plus an error rate over one heuristic. They rank players by reliability; they are not fitted to human play data.
- The meta analysis covers two-player games with a pre-match choice.
- `edge` verdicts depend on the number of matches; raise `games` in a scenario to settle one.
- Win rates with draws use the Wilson interval on win-equivalents (a draw counts as half), which is approximate when draws are common.
