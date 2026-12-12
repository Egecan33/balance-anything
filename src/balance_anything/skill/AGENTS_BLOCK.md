## Game balance (balance-anything)

Balance questions are answered by simulation, not opinion. The model lives in
`balance/game.py`, the targets in `balance/balance.json`.

- Before changing a number that affects who wins, run `ba compare balance/ --set name=value`.
- After changing rules or numbers, mirror the change in `balance/game.py`, then run `ba verify balance/ && ba check balance/`. Both must pass.
- A band that fails is a finding to report with its measured value and 95% interval, not something to loosen without the designer's say.
- Full workflow: run `ba skill`.
