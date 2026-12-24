"""Whether a built Unity player is still the game (core/build_cache.py), and gv-unity's use of it, without Unity:
python tests/core/test_build_cache.py"""
import contextlib
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
for part in ("core", "bin"):
    sys.path.insert(0, os.path.join(HERE, "..", "..", part))
import build_cache  # noqa: E402

unity = importlib.import_module("gv-unity")


class Cache(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp(prefix="gv-cache-test-")
        self.addCleanup(shutil.rmtree, self.top, True)
        self.project = os.path.join(self.top, "Game")
        for path, text in (("Assets/Player.cs", "class Player {}"), ("Assets/Player.cs.meta", "guid: 1"), ("Assets/Art/rock.png", "rock"), ("Assets/Main.unity", "scene"),
                           ("Packages/manifest.json", json.dumps({"dependencies": {"com.gamedevverify.unity": "file:../../gv", "com.unity.ugui": "2.0.0"}})),
                           ("Packages/packages-lock.json", "{}"), ("ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.1.0f1"),
                           ("ProjectSettings/ProjectSettings.asset", "a"), ("../gv/Runtime/NetObserve.cs", "probe")):
            self.write(path, text)
        self.editor = os.path.join(self.top, "Unity.exe")
        with open(self.editor, "w") as fh:
            fh.write("editor")
        self.builds, self.works = 0, True
        self.scenes = ["Assets/Main.unity", "Assets/Other.unity"]
        self.touch_settings = True

    def path(self, name):
        return os.path.normpath(os.path.join(self.project, name))

    def write(self, name, text, keep_time=False):
        full = self.path(name)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        times = os.stat(full) if keep_time else None
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        if times:
            os.utime(full, ns=(times.st_atime_ns, times.st_mtime_ns))

    @staticmethod
    def parts(built):
        """(the program, a file of its data) of what Unity builds: on a Mac both are inside a folder, Peer.app."""
        name = os.path.splitext(built)[0]
        if built.endswith(".app"):
            return os.path.join(built, "Contents", "MacOS", os.path.basename(name)), os.path.join(built, "Contents", "Resources", "Data", "globalgamemanagers")
        return built, os.path.join(name + "_Data", "globalgamemanagers")

    def fake_main(self, argv):
        self.assertIn("coopbuild", argv)
        self.builds += 1
        with open(argv[argv.index("coopbuild") + 1], encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["scenes"], self.scenes)
        if self.touch_settings:  # Unity rewrites the project's settings as it builds
            self.write("ProjectSettings/ProjectSettings.asset", "a, build %d" % self.builds)
        exe, data = self.parts(argv[argv.index("--exe") + 1])
        for made in (exe, data):
            os.makedirs(os.path.dirname(made), exist_ok=True)
        if self.works in (True, "no exe"):
            with open(data, "w") as fh:
                fh.write("data")
        if self.works in (True, "no data"):
            with open(exe, "w") as fh:
                fh.write("exe")
        return 0 if self.works else 1

    def player(self, fresh=False):
        """(what net_player returned, whether it built)."""
        before = self.builds
        with mock.patch.object(unity, "main", self.fake_main), mock.patch.object(unity, "find_unity", lambda p: (self.editor, "")), contextlib.redirect_stdout(
                io.StringIO()) as said, contextlib.redirect_stderr(io.StringIO()):
            exe = unity.net_player(self.project, self.scenes, fresh)
        self.said = said.getvalue()
        return exe, self.builds > before

    def rebuilds(self, why):
        exe, built = self.player()
        self.assertTrue(exe and built, why)
        self.assertIn(why, self.said)
        self.assertEqual(self.player()[1], False, "and then it's current again")

    def test_built_once_then_used_again(self):
        exe, built = self.player()
        self.assertTrue(built and os.path.exists(exe))
        for _ in range(3):
            self.assertEqual(self.player(), (exe, False))

    def test_any_change_builds_again(self):
        self.player()
        rock, script = self.path("Assets/Art/rock.png"), self.path("Assets/Player.cs")
        for change, why in (
                (lambda: self.write("Assets/Player.cs", "class Player { }"), "Assets"),
                (lambda: self.write("Assets/Player.cs", "class Player {1}", keep_time=True), "Assets"),
                (lambda: self.write("Assets/Player.cs.meta", "guid: 2"), "Assets"),
                (lambda: self.write("Assets/New.cs", ""), "Assets"),
                (lambda: os.remove(self.path("Assets/New.cs")), "Assets"),
                (lambda: os.rename(rock, rock + "2"), "Assets"),
                (lambda: self.write("Packages/packages-lock.json", '{"a": 1}'), "Packages"),
                (lambda: self.write("Packages/com.x/Runtime/X.cs", "x"), "Packages"),
                (lambda: self.write("../gv/Runtime/NetObserve.cs", "probe 2"), "package com.gamedevverify.unity"),
                (lambda: self.write("ProjectSettings/ProjectSettings.asset", "mine"), "ProjectSettings"),
                (lambda: self.write("Library/EditorUserBuildSettings.asset", "Linux"), "the build target"),
                (lambda: self.scenes.append("Assets/Third.unity"), "scenes"),
                (lambda: self.scenes.reverse(), "scenes"),
                (lambda: self.write("../Unity.exe", "a newer editor"), "the Unity editor"),
                (lambda: os.remove(script), "Assets")):
            change()
            self.rebuilds(why)

    def test_an_older_file_that_changes_under_a_newer_one(self):
        os.utime(self.path("Assets/Main.unity"), (4e9, 4e9))
        self.player()
        self.write("Assets/Player.cs", "older, and different")
        os.utime(self.path("Assets/Player.cs"), (1e9, 1e9))
        self.rebuilds("Assets")

    def test_the_same_time_on_every_file(self):
        def same_time():
            for full in build_cache.files_in(self.path("Assets")).values():
                os.utime(full, (1e9, 1e9))
        same_time()
        self.player()
        os.remove(self.path("Assets/Art/rock.png"))
        self.write("Assets/Player.cs", "class Player {2}")
        same_time()
        self.rebuilds("Assets")

    def test_reverted(self):
        self.player()
        self.write("Assets/Player.cs", "try something")
        self.rebuilds("Assets")
        self.write("Assets/Player.cs", "class Player {}")
        self.rebuilds("Assets")

    def test_platform(self):
        self.player()
        with mock.patch("platform.machine", lambda: "other"):
            self.rebuilds("the platform")

    def test_what_is_not_the_game_changes_nothing(self):
        self.player()
        for name in ("Library/cache", "Temp/x", "Logs/a.log", "obj/x", "reports/gv/net.json", "builds/other/x.exe", "verify/multiplayer.json", "Assets/.DS_Store",
                     "Assets/Samples~/Demo.cs", "Assets/.git/HEAD", "Packages/com.y/__pycache__/x.pyc"):
            self.write(name, "x")
        self.assertEqual(self.player()[1], False)
        self.write("Assets/StreamingAssets/maps~/a.txt", "ships as it is")
        self.rebuilds("Assets")

    def test_an_incomplete_build(self):
        exe, _ = self.player()
        folder = self.path("builds/gv-net")
        data = self.parts(os.path.join(folder, "Peer.app") if ".app" in exe else exe)[1]
        for spoil in (lambda: os.remove(exe), lambda: os.remove(data), lambda: open(data, "w").close(), lambda: shutil.rmtree(os.path.dirname(data))):
            spoil()
            self.rebuilds("incomplete")
        shutil.rmtree(folder)
        self.rebuilds("no finished build")

    def test_a_broken_record(self):
        self.player()
        record = self.path("builds/gv-net/built.json")
        for text in ("", "{", "[]", "null", "3", "{}", '{"facts": 1, "sources": {}, "output": {}}', '{"facts": {}, "sources": {}, "output": {}}', '{"scenes": ["old kind"], "game": 1.5}'):
            with open(record, "w") as fh:
                fh.write(text)
            self.rebuilds("no finished build")
        with open(record, encoding="utf-8") as fh:
            data = json.load(fh)
        data["facts"]["schema"] = 0
        build_cache.save(record, data)
        self.rebuilds("schema")

    def test_a_failed_build_is_never_a_player(self):
        self.player()
        for works in (False, "no exe", "no data"):
            self.write("Assets/Player.cs", "broken %s" % works)
            self.works = works
            self.assertEqual(self.player(), ("", True), works)
            self.assertEqual(self.player(), ("", True), "nor the next time")
        self.works = True
        self.assertTrue(self.player()[1])

    def test_forced(self):
        exe, _ = self.player()
        self.assertEqual(self.player(fresh=True), (exe, True))
        self.assertEqual(self.player()[1], False)

    def test_a_change_during_the_build_builds_again(self):
        real = self.fake_main

        def main(argv):
            self.write("Assets/Player.cs", "saved while it was building")
            return real(argv)
        self.fake_main = main
        self.player()
        self.fake_main = real
        self.rebuilds("Assets")

    def test_what_cannot_be_read_is_not_unchanged(self):
        self.player()
        real = build_cache.file_hash

        def locked(path):
            if path.endswith("rock.png"):
                raise PermissionError(path)
            return real(path)
        with mock.patch.object(build_cache, "file_hash", locked):
            self.assertTrue(self.player()[1])
            self.assertTrue(self.player()[1])

    def test_a_player_still_running_is_said_plainly(self):
        self.player()
        with mock.patch("shutil.rmtree", side_effect=PermissionError("in use")):
            self.assertEqual(self.player(fresh=True), ("", False))
        self.assertIn("still running", self.said)

    def test_a_folder_that_links_to_itself(self):
        try:
            os.symlink(self.path("Assets"), self.path("Assets/Again"), target_is_directory=True)
        except OSError:
            self.skipTest("this account can't make links")
        self.assertEqual(len(build_cache.files_in(self.path("Assets"))), 4)


class CacheOnAMac(Cache):
    """The same where a player is a folder, Peer.app."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(sys, "platform", "darwin")
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_program_inside_is_what_starts(self):
        self.assertTrue(self.player()[0].replace(os.sep, "/").endswith("builds/gv-net/Peer.app/Contents/MacOS/Peer"))


class CommandLine(unittest.TestCase):
    """gv-unity's own handling of configs: nothing is built or opened for a bad one."""

    def run_it(self, command, text, files=()):
        with tempfile.TemporaryDirectory() as project:
            os.makedirs(os.path.join(project, "ProjectSettings"))
            open(os.path.join(project, "ProjectSettings", "ProjectVersion.txt"), "w").close()
            for f in files:
                os.makedirs(os.path.dirname(os.path.join(project, f)), exist_ok=True)
                open(os.path.join(project, f), "w").close()
            os.makedirs(os.path.join(project, "reports", "gv"))
            old = os.path.join(project, "reports", "gv", "old.json")
            with open(old, "w") as fh:
                json.dump({"count": 1, "findings": []}, fh)
            with open(os.path.join(project, "reports", "gv", ".last"), "w") as fh:
                fh.write(old)
            if text is not None:
                with open(os.path.join(project, "c.json"), "w") as fh:
                    fh.write(text)

            def never(*_, **__):
                raise AssertionError("started Unity")
            with mock.patch.object(unity, "run_unity", never), mock.patch.object(unity, "built_player", never), mock.patch.object(unity, "find_unity", never), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
                rc = unity.main(["--project", project, command, "c.json"])
            report = os.path.join(project, "reports", "gv", command + ".json")
            found = []
            if os.path.exists(report):
                with open(report, encoding="utf-8") as fh:
                    found = [f["check"] for f in json.load(fh)["findings"]]
            self.assertNotIn("PASSED", out.getvalue())
            return rc, found, out.getvalue()

    def test_bad_configs(self):
        for command in ("gameplay", "travel", "ai", "multiplayer", "dedicated"):
            for text in (None, "", "{", "null", "[]", '"x"', "3", "{}", '{"scene": 5, "steps": [1]}'):
                rc, found, _ = self.run_it(command, text)
                self.assertEqual((rc, found), (2, [command + "_config"]), "%s %s" % (command, text))
        for command in ("coop", "build", "data"):
            for text in (None, "{", "null", "[]", "3"):
                self.assertEqual(self.run_it(command, text)[0], 2, "%s %s" % (command, text))

    def test_a_scene_that_is_not_there(self):
        cfg = {"scene": "Assets/A.unity", "scenes": ["Assets/B.unity"], "steps": [{"name": "x", "kind": "player_sync"}]}
        rc, found, said = self.run_it("multiplayer", json.dumps(cfg), files=["Assets/A.unity"])
        self.assertEqual((rc, found), (2, ["multiplayer_config"]))
        self.assertIn("no Assets/B.unity", said)


if __name__ == "__main__":
    unittest.main()
