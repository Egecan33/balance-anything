"""Read and validate a project's ``balance.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FILE = "balance.json"
TOP = {"game", "class", "params", "seed", "scenarios", "meta", "bands", "tune", "title"}
SCENARIO = {"agents", "games", "loadouts", "swap_seats", "note"}
META = {"agent", "games_per_pair", "dead_margin", "bootstrap"}
TUNE = {"params", "budget"}


class ConfigError(ValueError):
    pass


def _only(d: dict, allowed: set, where: str) -> None:
    extra = sorted(set(d) - allowed)
    if extra:
        raise ConfigError(f"{where}: unknown key(s) {extra}; allowed: {sorted(allowed)}")


def load(project: str | Path) -> dict[str, Any]:
    """Load ``<project>/balance.json`` (or a direct path to the file)."""
    path = Path(project)
    if path.is_dir():
        path = path / FILE
    if not path.is_file():
        raise ConfigError(f"no {FILE} at {path}. Run `ba init <dir>` to create a project.")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path}: not valid JSON ({e})") from e
    if not isinstance(cfg, dict):
        raise ConfigError(f"{path}: the top level must be an object")
    _only(cfg, TOP, str(path))
    root = path.parent
    cfg["_path"] = str(path)
    cfg["_root"] = str(root)
    cfg["game"] = str((root / cfg.get("game", "game.py")).resolve())
    cfg.setdefault("class", None)
    cfg.setdefault("params", {})
    cfg.setdefault("seed", 7)
    cfg.setdefault("scenarios", {})
    cfg.setdefault("bands", {})
    for name, sc in cfg["scenarios"].items():
        if "." in name:
            raise ConfigError(f"scenario name {name!r} must not contain a dot")
        _only(sc, SCENARIO, f"scenario {name!r}")
        if not isinstance(sc.get("agents"), list) or not sc["agents"]:
            raise ConfigError(f"scenario {name!r}: \"agents\" must be a list with one agent per seat")
        sc.setdefault("games", 1000)
        sc.setdefault("loadouts", None)
        sc.setdefault("swap_seats", False)
    if "meta" in cfg and cfg["meta"] is not None:
        _only(cfg["meta"], META, "meta")
        cfg["meta"].setdefault("agent", "expert")
        cfg["meta"].setdefault("games_per_pair", 200)
        cfg["meta"].setdefault("dead_margin", 0.03)
        cfg["meta"].setdefault("bootstrap", 200)
    else:
        cfg["meta"] = None
    for name, band in cfg["bands"].items():
        if not (isinstance(band, list) and len(band) == 2):
            raise ConfigError(f"band {name!r}: expected [low, high]; use null for an open side")
        lo, hi = band
        if lo is not None and hi is not None and lo > hi:
            raise ConfigError(f"band {name!r}: low {lo} is above high {hi}")
    if "tune" in cfg and cfg["tune"] is not None:
        _only(cfg["tune"], TUNE, "tune")
        cfg["tune"].setdefault("budget", 40)
        for p, spec in cfg["tune"].get("params", {}).items():
            if "choices" in spec:
                if not spec["choices"]:
                    raise ConfigError(f"tune param {p!r}: \"choices\" is empty")
            elif not ("min" in spec and "max" in spec and spec["min"] < spec["max"]):
                raise ConfigError(f"tune param {p!r}: give \"min\" < \"max\" (and optional \"type\": \"int\") or \"choices\"")
    else:
        cfg["tune"] = None
    return cfg


def save_params(cfg: dict[str, Any], params: dict[str, Any]) -> None:
    """Write tuned values into the ``params`` block of the project's file."""
    path = Path(cfg["_path"])
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.setdefault("params", {}).update(params)
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
