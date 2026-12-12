# Contributing

Thanks for helping. The most useful contributions, in order:

1. **A new example game** in a genre that is not here yet (deck-builder, tower defence, idle economy, puzzle levels, fighting game, 4X opening).
2. **A bug in a verdict**: a case where a band, an interval or the meta analysis says something wrong.
3. **A new agent or metric** that existing games can use unchanged.

## Adding an example

```bash
ba init examples/my-game
```

- Keep `game.py` under 200 lines, original, and free of anyone else's names, characters or card text.
- Put every tunable number in `defaults`.
- Write bands that say what the game's designer would want, and a `tune` block.
- `ba verify examples/my-game` must be all `ok`, and `ba check examples/my-game` must pass.
- Add the folder name to `EXAMPLES` in `tests/test_balance_anything.py`.

## Before a pull request

```bash
pip install -e . pytest
pytest -q
python scripts/readme_numbers.py --check
```

The package has no runtime dependencies; please keep it that way. Numbers in
the README are written by `scripts/readme_numbers.py`, never by hand.
