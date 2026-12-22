"""Run balance bands as pytest test cases.

Installed with the package and inactive until asked for::

    pytest --balance balance/

Every ``balance.json`` under the given paths becomes a test file: one
``verify`` test for the model checks, then one test per band, named after its
metric. The matches are played once per project, when its first band test
runs. ``--balance-strict`` counts ``edge`` verdicts as failures.

pytest imports this module; the rest of the package does not, so it adds no
runtime dependency.
"""

from __future__ import annotations

from typing import Any

import pytest

from .analysis import check_bands, evaluate
from .config import FILE, ConfigError, load
from .report import band_text, fmt
from .sim import Runner
from .verify import verify


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("balance", "balance-anything band tests")
    group.addoption("--balance", action="store_true", default=False,
                    help=f"collect each {FILE} as tests: model checks and one test per band")
    group.addoption("--balance-strict", action="store_true", default=False,
                    help="fail bands whose 95%% interval crosses a limit (edge), as `ba check --strict` does")
    group.addoption("--balance-workers", type=int, default=None, metavar="N",
                    help="worker processes for the matches (default: CPU count - 1)")


def pytest_collect_file(file_path, parent):
    if file_path.name == FILE and parent.config.getoption("balance"):
        return BalanceFile.from_parent(parent, path=file_path)
    return None


class BalanceFailure(Exception):
    pass


class BalanceFile(pytest.File):
    """A ``balance.json``: the model checks plus one test per band."""

    _rows: dict[str, dict[str, Any]] | None = None

    def collect(self):
        try:
            self.cfg = load(self.path)
        except ConfigError as e:
            raise self.CollectError(str(e)) from e
        yield VerifyItem.from_parent(self, name="verify")
        for metric in self.cfg["bands"]:
            yield BandItem.from_parent(self, name=metric, metric=metric)

    def rows(self) -> dict[str, dict[str, Any]]:
        if self._rows is None:
            with Runner(self.config.getoption("balance_workers")) as runner:
                result = evaluate(self.cfg, runner)
            self._rows = {r["metric"]: r for r in check_bands(result["metrics"], self.cfg["bands"])}
        return self._rows


class VerifyItem(pytest.Item):
    def runtest(self) -> None:
        bad = [r for r in verify(self.parent.cfg) if r["status"] == "fail"]
        if bad:
            raise BalanceFailure("\n".join(f"{r['check']}: {r['detail']}" for r in bad))

    def repr_failure(self, excinfo):
        if isinstance(excinfo.value, BalanceFailure):
            return "model checks failed (`ba verify` shows all of them):\n" + str(excinfo.value)
        return super().repr_failure(excinfo)


class BandItem(pytest.Item):
    def __init__(self, *, metric: str, **kw) -> None:
        super().__init__(**kw)
        self.metric = metric

    def runtest(self) -> None:
        r = self.parent.rows()[self.metric]
        bad = {"fail", "missing"} | ({"edge"} if self.config.getoption("balance_strict") else set())
        self.user_properties.append(("status", r["status"]))
        if r["status"] in bad:
            raise BalanceFailure(describe(r))

    def repr_failure(self, excinfo):
        if isinstance(excinfo.value, BalanceFailure):
            return str(excinfo.value)
        return super().repr_failure(excinfo)


def describe(r: dict[str, Any]) -> str:
    n = r["metric"]
    if r["status"] == "missing":
        return f"{n}: no such metric was produced (`ba check --json` lists every one)"
    return (f"{n}: {r['status']}, measured {fmt(n, r['value'])}, "
            f"95% interval {fmt(n, r['ci_low'])} .. {fmt(n, r['ci_high'])}, "
            f"band {band_text(n, r['low'], r['high'])}")
