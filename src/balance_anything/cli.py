"""The ``ba`` command."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__
from .agents import PERSONAS
from .analysis import check_bands, evaluate
from .config import ConfigError, load, save_params
from .report import band_text, fmt, render
from .sim import Runner
from .tune import tune as run_tune
from .verify import verify as run_verify

MARK = {"pass": "✓", "edge": "≈", "fail": "✕", "missing": "?", "ok": "✓", "warn": "!"}


def _parse_sets(pairs: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for p in pairs or []:
        if "=" not in p:
            raise ConfigError(f"--set expects name=value, got {p!r}")
        k, v = p.split("=", 1)
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def _table(rows: list[list[str]], head: list[str]) -> str:
    widths = [max(len(str(r[i])) for r in [head] + rows) for i in range(len(head))]
    line = lambda r: "  ".join(str(c).ljust(w) for c, w in zip(r, widths)).rstrip()
    return "\n".join([line(head), line(["-" * w for w in widths])] + [line(r) for r in rows])


def _band_rows(rows: list[dict[str, Any]]) -> str:
    body = []
    for r in rows:
        n = r["metric"]
        if r["status"] == "missing":
            body.append([MARK["missing"] + " missing", n, "", "", ""])
        else:
            body.append([f"{MARK[r['status']]} {r['status']}", n, fmt(n, r["value"]),
                         f"{fmt(n, r['ci_low'])} .. {fmt(n, r['ci_high'])}", band_text(n, r["low"], r["high"])])
    return _table(body, ["status", "metric", "measured", "95% interval", "band"])


def _failed(rows: list[dict[str, Any]], strict: bool) -> bool:
    bad = {"fail", "missing"} | ({"edge"} if strict else set())
    return any(r["status"] in bad for r in rows)


def _write(cfg: dict[str, Any], result: dict[str, Any], rows: list, games: int, report: str | None,
           tuned: dict[str, Any] | None = None) -> tuple[Path, Path]:
    out_dir = Path(cfg["_root"]) / ".balance"
    out_dir.mkdir(exist_ok=True)
    results = out_dir / "results.json"
    results.write_text(json.dumps({"version": __version__, "games": games, "bands": rows,
                                   "metrics": result["metrics"], "detail": result["detail"]}, indent=1), encoding="utf-8")
    html = Path(report) if report else out_dir / "report.html"
    html.parent.mkdir(parents=True, exist_ok=True)
    title = cfg.get("title") or result["detail"]["game"]
    html.write_text(render(result, rows, title, games, __version__, tuned), encoding="utf-8")
    return results, html


def cmd_init(a) -> int:
    dest = Path(a.dir)
    if (dest / "balance.json").exists() or (dest / "game.py").exists():
        print(f"{dest} already has a project; nothing written.", file=sys.stderr)
        return 2
    dest.mkdir(parents=True, exist_ok=True)
    src = resources.files("balance_anything") / "templates"
    for name in ("game.py", "balance.json"):
        (dest / name).write_text((src / name).read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Created {dest}/game.py and {dest}/balance.json\n\nNext:\n  ba verify {dest}\n  ba check {dest}")
    return 0


def cmd_verify(a) -> int:
    cfg = load(a.dir)
    rows = run_verify(cfg, games=a.games)
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        print(_table([[f"{MARK[r['status']]} {r['status']}", r["check"], r["detail"]] for r in rows], ["status", "check", "detail"]))
    return 1 if any(r["status"] == "fail" for r in rows) else 0


def cmd_check(a) -> int:
    cfg = load(a.dir)
    overrides = _parse_sets(a.set)
    t = time.time()
    with Runner(a.workers) as runner:
        result = evaluate(cfg, runner, overrides, scale=a.scale, seed=a.seed)
        games = runner.games_played
    rows = check_bands(result["metrics"], cfg["bands"])
    results, html = _write(cfg, result, rows, games, a.report)
    if a.json:
        print(json.dumps({"bands": rows, "metrics": result["metrics"]}, indent=1))
    else:
        print(f"{result['detail']['game']}: {games:,} matches in {time.time() - t:.1f}s (seed {result['detail']['seed']})\n")
        if rows:
            print(_band_rows(rows))
        else:
            keys = [k for k in result["metrics"] if k.endswith(("win_rate", "draw_rate", ".mean")) or k.startswith("meta.")]
            print(_table([[k, fmt(k, result["metrics"][k]["value"]),
                           f"{fmt(k, result['metrics'][k]['lo'])} .. {fmt(k, result['metrics'][k]['hi'])}"] for k in keys],
                         ["metric", "measured", "95% interval"]))
            print("\nNo bands yet: add \"bands\" to balance.json to turn these into tests.")
        if result["detail"]["meta"] and result["detail"]["meta"]["dead"]:
            print(f"\nDead options (never worth picking against a good field): {', '.join(result['detail']['meta']['dead'])}")
        print(f"\nresults  {results}\nreport   {html}")
    failed = _failed(rows, a.strict)
    if failed and not a.json:
        print("\nBalance check failed." + (" (--strict counts edge as failure)" if a.strict else ""))
    return 1 if failed else 0


def cmd_compare(a) -> int:
    cfg = load(a.dir)
    overrides = _parse_sets(a.set)
    if not overrides:
        raise ConfigError("compare needs at least one --set name=value")
    with Runner(a.workers) as runner:
        base = evaluate(cfg, runner, scale=a.scale, seed=a.seed)["metrics"]
        new = evaluate(cfg, runner, overrides, scale=a.scale, seed=a.seed)["metrics"]
    rows, data = [], []
    for k in base:
        if k not in new or not (k.endswith(("win_rate", "draw_rate", ".mean")) or k.startswith("meta.")):
            continue
        b, n = base[k], new[k]
        delta = n["value"] - b["value"]
        # Half-widths of the two intervals combined; conservative, since both
        # sides replay the same seeds.
        noise = (((b["hi"] - b["lo"]) / 2) ** 2 + ((n["hi"] - n["lo"]) / 2) ** 2) ** 0.5
        real = abs(delta) > noise and abs(delta) > 1e-12
        data.append({"metric": k, "before": b["value"], "after": n["value"], "delta": delta, "beyond_noise": real})
        if real or a.all:
            sign = "+" if delta >= 0 else "-"
            rows.append([k, fmt(k, b["value"]), fmt(k, n["value"]), sign + fmt(k, abs(delta)), "yes" if real else "within noise"])
    if a.json:
        print(json.dumps(data, indent=1))
        return 0
    print("Change: " + ", ".join(f"{k}={v}" for k, v in overrides.items()) + "\n")
    print(_table(rows, ["metric", "before", "after", "change", "beyond noise"]) if rows
          else "Nothing moved beyond sampling noise. Use --all to list every metric.")
    return 0


def cmd_tune(a) -> int:
    cfg = load(a.dir)
    t = time.time()
    with Runner(a.workers) as runner:
        def progress(e):
            if not a.json:
                print(f"  try {len(seen) + 1:>3}  loss {e['loss']:.3f}  " + ", ".join(f"{k}={v}" for k, v in e["params"].items()), flush=True)
            seen.append(e)
        seen: list = []
        out = run_tune(cfg, runner, a.budget, progress)
        final = evaluate(cfg, runner, out["best"], seed=f"{cfg['seed']}:holdout")
        games = runner.games_played
    rows = out["holdout"]["best"]["bands"]
    if a.json:
        print(json.dumps({k: out[k] for k in ("start", "best", "changed", "improved", "holdout", "evaluations")}, indent=1))
    else:
        print(f"\n{out['evaluations']} settings tried, {games:,} matches, {time.time() - t:.1f}s\n")
        print(_table([[k, str(out["start"][k]), str(out["best"][k])] for k in out["best"]], ["parameter", "before", "after"]))
        print("\nBefore, on held-out seeds:\n" + _band_rows(out["holdout"]["start"]["bands"]))
        print("\nAfter, on held-out seeds:\n" + _band_rows(rows))
    if a.apply and out["changed"] and out["improved"]:
        save_params(cfg, out["best"])
        if not a.json:
            print(f"\nWrote the new values to {cfg['_path']}")
    elif a.apply and out["changed"] and not a.json:
        print("\nNot applied: the new values did no better than the old ones on held-out seeds.")
    elif out["changed"] and not a.json:
        print("\nRun again with --apply to write these values into balance.json.")
    if a.report:
        _write(cfg, final, rows, games, a.report, tuned=out)
    return 1 if _failed(rows, False) else 0


def cmd_skill(a) -> int:
    text = (resources.files("balance_anything") / "skill" / "SKILL.md").read_text(encoding="utf-8")
    if not a.install:
        print(text)
        return 0
    dest = Path(a.install) / ".claude" / "skills" / "balance-anything"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "SKILL.md").write_text(text, encoding="utf-8")
    print(f"Installed {dest}/SKILL.md")
    agents = Path(a.install) / "AGENTS.md"
    block = (resources.files("balance_anything") / "skill" / "AGENTS_BLOCK.md").read_text(encoding="utf-8")
    existing = agents.read_text(encoding="utf-8") if agents.exists() else ""
    if "balance-anything" not in existing:
        agents.write_text((existing.rstrip() + "\n\n" if existing else "") + block, encoding="utf-8")
        print(f"Added the Balance-Anything block to {agents}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ba", description="Balance-Anything: simulate any game, balance anything.",
        epilog="Agents: " + ", ".join(PERSONAS) + ", greedy:depth=N,error=E, mcts:iterations=N, strategy:<name>",
    )
    p.add_argument("--version", action="version", version=f"balance-anything {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(s, run=True):
        s.add_argument("dir", help="project folder with balance.json")
        s.add_argument("--json", action="store_true", help="machine-readable output")
        if run:
            s.add_argument("--workers", type=int, default=None, help="processes to use (default: cores - 1)")
            s.add_argument("--scale", type=float, default=1.0, help="multiply every scenario's match count")
            s.add_argument("--seed", default=None, help="override the seed in balance.json")

    s = sub.add_parser("init", help="create a starter project")
    s.add_argument("dir")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("verify", help="check that the game model is sound")
    common(s, run=False)
    s.add_argument("--games", type=int, default=30)
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("check", help="simulate, test the bands, write the report; exit 1 if a band fails")
    common(s)
    s.add_argument("--set", action="append", metavar="NAME=VALUE", help="override a game parameter for this run")
    s.add_argument("--strict", action="store_true", help="also fail when a 95%% interval crosses a band limit")
    s.add_argument("--report", help="where to write the HTML report")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("compare", help="what moves if a number changes, on the same seeds")
    common(s)
    s.add_argument("--set", action="append", metavar="NAME=VALUE")
    s.add_argument("--all", action="store_true", help="list metrics that stayed within noise too")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("tune", help="search the tunable numbers for a setting that passes every band")
    common(s)
    s.add_argument("--budget", type=int, default=None, help="settings to try (default: tune.budget)")
    s.add_argument("--apply", action="store_true", help="write the result into balance.json")
    s.add_argument("--report", help="write an HTML report of the tuned game")
    s.set_defaults(fn=cmd_tune)

    s = sub.add_parser("skill", help="print the coding-agent skill, or install it into a project")
    s.add_argument("--install", metavar="DIR", help="write .claude/skills/balance-anything and an AGENTS.md block")
    s.set_defaults(fn=cmd_skill)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except (ConfigError, FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
