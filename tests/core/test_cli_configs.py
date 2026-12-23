"""gv and gv-unreal with configs that can't be played: a report that says why, exit code 2, no traceback, and no engine
started. gv-unity's are in test_build_cache.py. Run it: python tests/core/test_cli_configs.py"""
import contextlib
import copy
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
for part in ("core", "bin"):
    sys.path.insert(0, os.path.join(ROOT, part))
import gv  # noqa: E402
import unreal_config  # noqa: E402

unreal = importlib.import_module("gv-unreal")
PYTHON = os.path.join(ROOT, "unreal", "Plugins", "GameDevVerify", "Content", "Python")
with open(os.path.join(ROOT, "examples", "gameplay", "gameplay.json"), encoding="utf-8") as example:
    GAMEPLAY = json.load(example)
BAD = (None, "", "{", "null", "[]", '"x"', "3", "{}", '{"scene": 5, "steps": [1]}', '{"runs": [null]}')


def never(*_, **__):
    raise AssertionError("started the engine")


def report_of(project, command):
    path = os.path.join(project, "reports", "gv", command + ".json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return [f["check"] for f in json.load(fh)["findings"]]


class Godot(unittest.TestCase):
    def run_it(self, command, text):
        with tempfile.TemporaryDirectory() as project, contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            open(os.path.join(project, "project.godot"), "w").close()
            if text is not None:
                with open(os.path.join(project, "c.json"), "w") as fh:
                    fh.write(text)
            runner = mock.Mock()
            runner.check_exe.side_effect = runner.run.side_effect = never
            runner.exe = "no-such-godot"
            call = gv.cmd_played if command in gv.PLAYED else gv.cmd_networked
            rc = call(runner, project, command, ["res://c.json"])
            return rc, report_of(project, command), out.getvalue()

    def test_bad_configs(self):
        for command in ("gameplay", "travel", "ai", "multiplayer", "dedicated"):
            for text in BAD:
                rc, found, said = self.run_it(command, text)
                self.assertEqual((rc, found), (2, [command + "_config"]), "%s %s" % (command, text))
                self.assertIn("NOT RUN", said)

    def test_a_scene_that_is_not_there(self):
        for command, steps in (("multiplayer", [{"name": "x", "kind": "player_sync"}]), ("gameplay", None)):
            cfg = {"scene": "res://gone.tscn", "steps": steps} if steps else GAMEPLAY
            rc, found, said = self.run_it(command, json.dumps(cfg))
            self.assertEqual((rc, found), (2, [command + "_config"]))
            self.assertIn("there is no res://", said)


class Unreal(unittest.TestCase):
    def config(self, check):
        with open(os.path.join(ROOT, "unreal", "Example", "verify", check + ".json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_bad_configs_open_no_editor(self):
        for command in sorted(unreal_config.CHECKS):
            for text in BAD:
                with tempfile.TemporaryDirectory() as project, contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
                    if text is not None:
                        with open(os.path.join(project, "c.json"), "w") as fh:
                            fh.write(text)
                    with mock.patch.object(unreal, "plugin_dir", lambda _: os.path.dirname(os.path.dirname(PYTHON))), mock.patch.object(unreal, "find_unreal", never):
                        rc = unreal.config_problem(project, command, ["c.json"])
                    self.assertEqual((rc, report_of(project, command)), (2, [command + "_config"]), "%s %s" % (command, text))

    def test_the_examples_are_fine(self):
        for check in unreal_config.CHECKS:
            self.assertEqual(unreal_config.problem(PYTHON, check, self.config(check)), "", check)

    def places(self, value, at=()):
        yield at
        for k in list(value) if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ():
            yield from self.places(value[k], at + (k,))

    def test_every_wrong_value_is_a_config_error(self):
        bad_values = [None, [], {}, "", 0, -1, 1.5, True, float("nan"), "x", [None], {"x": None}, [[]], 10 ** 400]
        for check in sorted(unreal_config.CHECKS):
            good, refused = self.config(check), 0
            with unreal_config.outside_unreal(PYTHON):
                for at in self.places(good):
                    for bad in bad_values:
                        cfg = copy.deepcopy(good) if at else bad
                        if at:
                            spot = cfg
                            for k in at[:-1]:
                                spot = spot[k]
                            spot[at[-1]] = bad
                        try:
                            unreal_config.play_rules.check_shape(cfg)
                            unreal_config.validate(check, cfg)
                        except ValueError:
                            refused += 1
            self.assertGreater(refused, 40, check)

    def test_it_leaves_no_stand_in_behind(self):
        unreal_config.problem(PYTHON, "ai", {})
        self.assertNotIn("unreal", sys.modules)
        self.assertNotIn(PYTHON, sys.path)


if __name__ == "__main__":
    unittest.main()
