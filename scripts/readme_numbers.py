"""Regenerate the measured tables in README.md from real runs.

    python scripts/readme_numbers.py            # rewrite the tables
    python scripts/readme_numbers.py --check    # exit 1 if README is out of date

Numbers in the README are never typed by hand: this script plays the matches
and writes what it measured between the marker comments.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from balance_anything.analysis import check_bands, evaluate  # noqa: E402
from balance_anything.config import load  # noqa: E402
from balance_anything.report import band_text, fmt  # noqa: E402
from balance_anything.sim import Runner, load_game_class  # noqa: E402

EXAMPLES = ["ember-duel", "lantern-descent", "tin-legions", "pig"]
ICON = {"pass": "✅", "edge": "🟡", "fail": "❌", "missing": "❔"}


def table(name: str, runner: Runner) -> str:
    cfg = load(ROOT / "examples" / name)
    defaults = load_game_class(cfg["game"], cfg["class"]).defaults
    shipped = {k: defaults[k] for k in cfg["params"]}
    before_played = runner.games_played
    before = check_bands(evaluate(cfg, runner, shipped)["metrics"], cfg["bands"])
    after = check_bands(evaluate(cfg, runner)["metrics"], cfg["bands"])
    games = (runner.games_played - before_played) // 2
    lines = ["| Metric | Band | First draft | After `ba tune` |", "| --- | --- | --- | --- |"]
    for b, a in zip(before, after):
        n = b["metric"]
        lines.append(f"| `{n}` | {band_text(n, b['low'], b['high'])} | {ICON[b['status']]} {fmt(n, b['value'])} "
                     f"| {ICON[a['status']]} {fmt(n, a['value'])} |")
    changed = ", ".join(f"`{k}` {shipped[k]} → {v}" for k, v in cfg["params"].items() if shipped[k] != v)
    lines.append("")
    lines.append(f"{games:,} matches per run, seed {cfg['seed']}. Numbers the tuner moved: {changed}.")
    solver = ROOT / "examples" / name / "exact.py"
    if solver.exists():  # a game small enough to solve: print the true value next to the measured one
        scope: dict = {"__name__": "exact"}
        exec(compile(solver.read_text(encoding="utf-8"), str(solver), "exec"), scope)
        exact = scope["exact"]
        lines.append("")
        lines.append(f"Exact `{scope['METRIC']}` by dynamic programming, no sampling: "
                     f"{100 * exact(shipped):.2f}% first draft, {100 * exact(cfg['params']):.2f}% after.")
    return "\n".join(lines)


def main() -> int:
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    with Runner() as runner:
        for name in EXAMPLES:
            start, end = f"<!-- numbers:{name} -->", f"<!-- /numbers:{name} -->"
            if start not in text or end not in text:
                print(f"README.md is missing the markers for {name}", file=sys.stderr)
                return 2
            head, rest = text.split(start, 1)
            _, tail = rest.split(end, 1)
            text = f"{head}{start}\n{table(name, runner)}\n{end}{tail}"
    if "--check" in sys.argv:
        if text != readme.read_text(encoding="utf-8"):
            print("README.md tables are out of date: run python scripts/readme_numbers.py", file=sys.stderr)
            return 1
        print("README.md tables match a fresh run.")
        return 0
    readme.write_text(text, encoding="utf-8")
    print("README.md tables rewritten.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
