"""What's wrong with the config of a check that plays an Unreal game, found before the editor starts.

The rules are the checks' own (gv_unreal/*.py). They only look at the config, but their modules import `unreal`, which
exists only inside the editor, so they're loaded here with a stand-in for it.
"""
import contextlib
import os
import sys
from unittest import mock

import play_rules

CHECKS = {"gameplay", "travel", "ai", "multiplayer", "dedicated", "gas", "gas_prediction"}


@contextlib.contextmanager
def outside_unreal(python_dir):
    """gv_unreal, importable without Unreal; nothing of it stays behind."""
    mine = {k: v for k, v in sys.modules.items() if k == "unreal" or k.split(".")[0] == "gv_unreal"}
    for k in mine:
        del sys.modules[k]
    sys.path.insert(0, python_dir)
    try:
        with mock.patch.dict(os.environ, {"GV_CORE": os.path.dirname(os.path.abspath(__file__))}):
            sys.modules["unreal"] = mock.MagicMock()
            yield
    finally:
        sys.path.remove(python_dir)
        for k in [k for k in sys.modules if k == "unreal" or k.split(".")[0] == "gv_unreal"]:
            del sys.modules[k]
        sys.modules.update(mine)


def validate(check, cfg):
    import importlib
    mod = importlib.import_module("gv_unreal." + check)
    if check in ("travel", "multiplayer", "dedicated", "gas_prediction"):
        return mod.validate(cfg)
    if check == "ai":
        trees = play_rules.objects(cfg["trees"], "trees") if cfg.get("trees") else []
        for spec in trees:
            mod.validate_tree(spec)
        if not trees or "runs" in cfg or "scene" in cfg:
            for spec in play_rules.objects(cfg.get("runs", [cfg]), "runs"):
                mod.Encounter({**cfg, **spec})
        return None
    for spec in play_rules.objects(cfg.get("runs", [cfg]), "runs"):
        mod.Scenario({**cfg, **spec})


def problem(python_dir, check, cfg):
    """Why CFG can't be played, or ""."""
    try:
        play_rules.check_shape(cfg)
        with outside_unreal(python_dir):
            validate(check, cfg)
    except ValueError as exc:
        return str(exc) or "invalid config"
    return ""
