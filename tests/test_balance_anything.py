import json
import math
import random
import re
import textwrap
from pathlib import Path

import pytest

from balance_anything import Game
from balance_anything.agents import GreedyAgent, MCTSAgent, RandomAgent, make_agent
from balance_anything.analysis import band_loss, check_bands, evaluate, histogram, nash_meta, summarize
from balance_anything.cli import main
from balance_anything.config import ConfigError, load
from balance_anything.sim import Runner, load_game_class, play, run_chunk
from balance_anything.stats import mean_ci, percentile, solve_zero_sum, wilson
from balance_anything.tune import tune
from balance_anything.verify import verify

pytest_plugins = ["pytester"]

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ["ember-duel", "lantern-descent", "tin-legions", "pig"]


@pytest.fixture
def project(tmp_path):
    assert main(["init", str(tmp_path / "p")]) == 0
    return tmp_path / "p"


def small(project, **changes):
    cfg = json.loads((project / "balance.json").read_text())
    for sc in cfg["scenarios"].values():
        sc["games"] = 300
    cfg.update(changes)
    (project / "balance.json").write_text(json.dumps(cfg))
    return load(project)


# ---- stats -----------------------------------------------------------------


def test_wilson_contains_rate_and_narrows():
    p, lo, hi = wilson(50, 100)
    assert lo < p == 0.5 < hi
    assert wilson(500, 1000)[2] - wilson(500, 1000)[1] < hi - lo
    assert wilson(0, 0) == (0.0, 0.0, 1.0)
    assert 0 <= wilson(0, 20)[1] and wilson(20, 20)[2] <= 1


def test_mean_ci_and_percentile():
    m, lo, hi = mean_ci([1, 2, 3, 4, 5])
    assert m == 3 and lo < 3 < hi
    assert percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert percentile([0, 10], 0.25) == 2.5


def test_zero_sum_rock_paper_scissors():
    mix, value, gap = solve_zero_sum([[0.5, 0, 1], [1, 0.5, 0], [0, 1, 0.5]])
    assert all(abs(x - 1 / 3) < 1e-9 for x in mix)
    assert abs(value - 0.5) < 1e-9 and gap < 1e-9


def test_zero_sum_dominant_row_takes_everything():
    mix, value, _ = solve_zero_sum([[0.5, 0.9, 0.8], [0.1, 0.5, 0.6], [0.2, 0.4, 0.5]])
    assert mix[0] > 0.999 and abs(value - 0.5) < 1e-9


def test_zero_sum_matches_brute_force_on_random_games():
    rng = random.Random(3)
    for _ in range(25):
        k = rng.randint(2, 6)
        P = [[0.5] * k for _ in range(k)]
        for a in range(k):
            for b in range(a + 1, k):
                P[a][b] = rng.random()
                P[b][a] = 1 - P[a][b]
        mix, value, gap = solve_zero_sum(P)
        assert abs(sum(mix) - 1) < 1e-9 and min(mix) >= 0
        assert abs(value - 0.5) < 1e-7 and gap < 1e-7  # symmetric game: value is a draw
        worst = min(sum(mix[i] * P[i][j] for i in range(k)) for j in range(k))
        assert worst > 0.5 - 1e-7  # no pure reply beats the mixture


# ---- agents ----------------------------------------------------------------


class TakeAway(Game):
    """Take 1-3 coins; whoever takes the last coin wins."""

    players = 2
    defaults = {"coins": 5}

    def initial_state(self, rng, loadouts):
        return (self.params["coins"], 0)

    def current_player(self, s):
        return s[1]

    def legal_actions(self, s):
        return [n for n in (1, 2, 3) if n <= s[0]]

    def step(self, s, a, rng):
        return (s[0] - a, 1 - s[1])

    def is_terminal(self, s):
        return s[0] == 0

    def returns(self, s):
        return [0.0, 1.0] if s[1] == 0 else [1.0, 0.0]


def test_bots_find_the_winning_move():
    # Greedy plans its own turn only: it must take the win that is on the table.
    game = TakeAway(coins=3)
    state = game.initial_state(None, None)
    assert {GreedyAgent(depth=2).choose(game, state, [1, 2, 3], random.Random(i)) for i in range(5)} == {3}
    # MCTS searches replies too: from 5, taking 1 leaves the opponent a lost position.
    game = TakeAway(coins=5)
    state = game.initial_state(None, None)
    agent = MCTSAgent(iterations=400)
    assert {agent.choose(game, state, [1, 2, 3], random.Random(i)) for i in range(5)} == {1}


def test_make_agent_specs_and_errors():
    game = TakeAway()
    assert isinstance(make_agent("random", game), RandomAgent)
    assert make_agent("greedy:depth=3,error=0.2", game).error == 0.2
    assert make_agent("novice", game).label == "novice"
    assert make_agent("mcts:iterations=50", game).iterations == 50
    for bad in ("wizard", "greedy:depth", "greedy:speed=3", "strategy:none"):
        with pytest.raises(ValueError):
            make_agent(bad, game)


def test_unknown_parameter_is_rejected():
    with pytest.raises(ValueError, match="unknown parameter"):
        TakeAway(cions=3)


# ---- simulation ------------------------------------------------------------


def job(project, **kw):
    return {"game": str(project / "game.py"), "params": {}, "agents": ["expert", "random"], "seed": "t", **kw}


def test_same_seed_same_matches_across_worker_counts(project):
    with Runner(1) as one, Runner(3) as three:
        a = one.run(job(project), 60)
        b = three.run(job(project), 60)
    assert a == b and len(a) == 60
    assert a != run_chunk({**job(project, seed="other"), "start": 0, "count": 60})


def test_swap_seats_alternates_and_expert_wins(project):
    recs = run_chunk({**job(project, swap_seats=True), "start": 0, "count": 200})
    assert {tuple(r["seats"]) for r in recs} == {(0, 1), (1, 0)}
    metrics, detail = summarize(recs, 2, ["expert", "random"])
    assert metrics["agent.expert.win_rate"]["value"] > 0.7
    assert abs(metrics["seat0.win_rate"]["value"] + metrics["seat1.win_rate"]["value"] - 1) < 1e-9
    assert sum(detail["histogram"]["counts"]) == 200


def test_runaway_match_is_cut_off_and_counted(tmp_path):
    (tmp_path / "game.py").write_text(textwrap.dedent("""
        from balance_anything import Game
        class Forever(Game):
            players = 1
            max_actions = 50
            def initial_state(self, rng, loadouts): return 0
            def legal_actions(self, s): return ["a", "b"]
            def step(self, s, a, rng): return s + 1
            def is_terminal(self, s): return False
            def returns(self, s): return [1.0]
    """))
    game = load_game_class(tmp_path / "game.py")()
    rec = play(game, [RandomAgent()], "x", None)
    assert rec["truncated"] and rec["length"] == 50 and rec["returns"] == [0.0]


def test_histogram_integer_bins():
    h = histogram([1, 1, 2, 5])
    assert h["counts"] == [2, 1, 0, 0, 1] and (h["lo"], h["hi"]) == (0.5, 5.5)


# ---- bands and meta ---------------------------------------------------------


def test_band_statuses():
    metrics = {
        "a": {"value": 0.5, "lo": 0.48, "hi": 0.52, "n": 1},
        "b": {"value": 0.52, "lo": 0.5, "hi": 0.55, "n": 1},
        "c": {"value": 0.6, "lo": 0.58, "hi": 0.62, "n": 1},
    }
    bands = {"a": [0.47, 0.53], "b": [0.47, 0.53], "c": [0.47, 0.53], "d": [0, 1], "a ": [None, None]}
    status = {r["metric"]: r["status"] for r in check_bands(metrics, bands)}
    assert status == {"a": "pass", "b": "edge", "c": "fail", "d": "missing", "a ": "missing"}
    assert band_loss(metrics, {"a": [0.47, 0.53]}) < 0.01
    assert band_loss(metrics, {"c": [0.47, 0.53]}) > 1
    assert band_loss(metrics, {"c": [None, 0.7]}) == 0


def test_meta_flags_the_option_nobody_should_pick():
    opts = ["rock", "paper", "scissors", "pebble"]  # pebble: a rock that loses a bit more everywhere
    P = [[0.5, 0.1, 0.9, 0.7], [0.9, 0.5, 0.1, 0.9], [0.1, 0.9, 0.5, 0.3], [0.3, 0.1, 0.7, 0.5]]
    N = [[2000] * 4 for _ in range(4)]
    metrics, detail = nash_meta(P, N, opts, 0.03, 100, 1)
    assert detail["dead"] == ["pebble"] and metrics["dead_options"]["value"] == 1
    assert metrics["nash.pebble"]["value"] < 0.01 and metrics["top_share"]["value"] < 0.6
    assert metrics["exploitability"]["value"] < 1e-9
    assert abs(sum(detail["nash"]) - 1) < 1e-9


# ---- config ------------------------------------------------------------------


@pytest.mark.parametrize("patch, message", [
    ({"speed": 1}, "unknown key"),
    ({"bands": {"x.y": [1, 0]}}, "above high"),
    ({"bands": {"x.y": 3}}, "expected"),
    ({"scenarios": {"a.b": {"agents": ["random"]}}}, "dot"),
    ({"scenarios": {"a": {"agents": []}}}, "agents"),
    ({"tune": {"params": {"x": {"min": 2, "max": 1}}}}, "min"),
])
def test_config_errors_are_explained(project, patch, message):
    cfg = json.loads((project / "balance.json").read_text())
    cfg.update(patch)
    (project / "balance.json").write_text(json.dumps(cfg))
    with pytest.raises(ConfigError, match=message):
        load(project)


def test_missing_project_is_explained(tmp_path):
    with pytest.raises(ConfigError, match="ba init"):
        load(tmp_path)


# ---- verify ------------------------------------------------------------------


def test_verify_passes_the_starter(project):
    rows = verify(load(project))
    assert [r["status"] for r in rows] == ["ok"] * 6


BROKEN = {
    "mutates": ("def step(self, s, a, rng):\n        s['n'] += 1\n        return s", "copy"),
    "unseeded": ("def step(self, s, a, rng):\n        import random\n        return {'n': s['n'] + random.randint(1, 3)}", "bypasses rng"),
    "stuck": ("def legal_actions(self, s):\n        return []", "empty"),
}


@pytest.mark.parametrize("kind", BROKEN)
def test_verify_catches_broken_models(tmp_path, kind):
    override, message = BROKEN[kind]
    (tmp_path / "game.py").write_text(textwrap.dedent("""
        from balance_anything import Game
        class G(Game):
            players = 1
            def initial_state(self, rng, loadouts): return {'n': 0}
            def legal_actions(self, s): return ['a', 'b']
            def step(self, s, a, rng): return {'n': s['n'] + 1}
            def is_terminal(self, s): return s['n'] >= 6
            def returns(self, s): return [1.0]
            def heuristic(self, s, p): return s['n']
    """) + "    " + override + "\n")
    (tmp_path / "balance.json").write_text("{}")
    rows = verify(load(tmp_path))
    failed = [r for r in rows if r["status"] == "fail"]
    assert failed and message in failed[0]["detail"]


# ---- the loop: check, compare, tune ------------------------------------------


def test_check_fails_then_tune_fixes_first_player_edge(project, capsys):
    cfg = small(project)
    with Runner(1) as runner:
        before = evaluate(cfg, runner)["metrics"]["mirror.seat0.win_rate"]
        assert before["lo"] > 0.53  # the starter ships with a first-player edge
        out = tune(cfg, runner, budget=10)
    assert out["changed"] and out["improved"]
    assert out["holdout"]["best"]["loss"] < out["holdout"]["start"]["loss"]
    seat = next(r for r in out["holdout"]["best"]["bands"] if r["metric"] == "mirror.seat0.win_rate")
    assert abs(seat["value"] - 0.5) < abs(before["value"] - 0.5)


def test_cli_check_exit_codes_and_outputs(project, capsys):
    small(project)
    assert main(["verify", str(project)]) == 0
    assert main(["check", str(project), "--workers", "1"]) == 1
    assert "Balance check failed" in capsys.readouterr().out
    results = json.loads((project / ".balance" / "results.json").read_text())
    assert {r["status"] for r in results["bands"]} >= {"fail"}
    html = (project / ".balance" / "report.html").read_text()
    assert html.startswith("<!doctype html>") and "Dice Duel" in html and "<script" not in html
    assert main(["check", str(project), "--workers", "1", "--set", "catch_up=4", "--set", "start_hp=20", "--json"]) in (0, 1)
    assert json.loads(capsys.readouterr().out)["metrics"]["mirror.seat0.win_rate"]["value"] < 0.6


def test_cli_compare_reports_what_moved(project, capsys):
    small(project)
    assert main(["compare", str(project), "--workers", "1", "--set", "catch_up=6", "--json"]) == 0
    rows = {r["metric"]: r for r in json.loads(capsys.readouterr().out)}
    assert rows["mirror.seat0.win_rate"]["delta"] < -0.05 and rows["mirror.seat0.win_rate"]["beyond_noise"]


def test_cli_errors_exit_2(tmp_path, project, capsys):
    assert main(["check", str(tmp_path / "nope")]) == 2
    assert main(["init", str(project)]) == 2
    assert main(["check", str(project), "--set", "typo=1"]) == 2
    assert "unknown parameter" in capsys.readouterr().err


def test_skill_install(tmp_path, capsys):
    assert main(["skill", "--install", str(tmp_path)]) == 0
    assert (tmp_path / ".claude/skills/balance-anything/SKILL.md").read_text().startswith("---\nname: balance-anything")
    assert "ba verify" in (tmp_path / "AGENTS.md").read_text()
    main(["skill", "--install", str(tmp_path)])
    assert (tmp_path / "AGENTS.md").read_text().count("## Game balance") == 1


# ---- pytest plugin ------------------------------------------------------------


def run_plugin(pytester, *args):
    return pytester.runpytest_inprocess("-p", "balance_anything.pytest_plugin", "-p", "no:cacheprovider", *args)


def test_pytest_plugin_turns_bands_into_tests(project, pytester):
    small(project, bands={**load(project)["bands"], "mirror.nothing.mean": [0, 1]})
    out = run_plugin(pytester, "--balance", "--balance-workers", "1", "-v", str(project))
    out.assert_outcomes(passed=3, failed=2)
    text = out.stdout.str()
    for name, verdict in [("verify", "PASSED"), ("mirror.seat0.win_rate", "FAILED"),
                          ("skill.agent.expert.win_rate", "PASSED"), ("mirror.length.mean", "PASSED"),
                          ("mirror.nothing.mean", "FAILED")]:
        assert re.search(rf"balance.json::{re.escape(name)} {verdict}", text), name
    assert "mirror.seat0.win_rate: fail, measured" in text and "95% interval" in text
    assert "no such metric was produced" in text
    out = run_plugin(pytester, "--balance", "--balance-workers", "1", str(project), "-k", "length")
    out.assert_outcomes(passed=1, deselected=4)


def test_pytest_plugin_is_off_by_default_and_explains_bad_files(project, pytester):
    run_plugin(pytester, str(project)).assert_outcomes()
    (project / "balance.json").write_text('{"bands": {"x": [1]}}')
    out = run_plugin(pytester, "--balance", str(project))
    out.assert_outcomes(errors=1)
    assert "expected [low, high]" in out.stdout.str()


def test_pytest_plugin_strict_counts_edge_as_failure(project, pytester):
    cfg = small(project)
    with Runner(1) as runner:
        m = evaluate(cfg, runner)["metrics"]["mirror.length.mean"]
    small(project, bands={"mirror.length.mean": [m["value"] - 1e-9, None]})
    run_plugin(pytester, "--balance", "--balance-workers", "1", str(project)).assert_outcomes(passed=2)
    out = run_plugin(pytester, "--balance", "--balance-strict", "--balance-workers", "1", str(project))
    out.assert_outcomes(passed=1, failed=1)
    assert "mirror.length.mean: edge" in out.stdout.str()


# ---- the shipped examples ----------------------------------------------------


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_model_is_sound(name):
    rows = verify(load(ROOT / "examples" / name))
    assert all(r["status"] == "ok" for r in rows), rows


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_runs_and_reports(name):
    cfg = load(ROOT / "examples" / name)
    with Runner(1) as runner:
        res = evaluate(cfg, runner, scale=0.05)
    assert res["metrics"] and all(math.isfinite(m["value"]) for m in res["metrics"].values())
    assert {r["status"] for r in check_bands(res["metrics"], cfg["bands"])} <= {"pass", "edge", "fail"}


def test_simulation_agrees_with_the_exact_answer():
    """Pig is small enough to solve: the measured interval has to contain the true win rate."""
    scope = {"__name__": "exact"}
    exec((ROOT / "examples/pig/exact.py").read_text(encoding="utf-8"), scope)
    cfg = load(ROOT / "examples" / "pig")
    with Runner(1) as runner:
        for params in ({"second_player_start": 0}, cfg["params"], {"second_player_start": 11}):
            m = evaluate(cfg, runner, params, scale=0.5)["metrics"]["mirror.seat0.win_rate"]
            truth = scope["exact"](params)
            assert m["lo"] <= truth <= m["hi"], (params, truth, m)
    # With a target of 1 any roll but a 1 wins on the spot: p = 5/6 + 1/6 * (1 - p), so p = 6/7.
    assert abs(scope["first_player_win_rate"](target=1) - 6 / 7) < 1e-12
