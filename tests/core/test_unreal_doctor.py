"""core/unreal_doctor.py: each thing that stops Unreal's checks is named with its fix, and a ready machine passes."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "core"))
import unreal_doctor as doctor  # noqa: E402

RULES = {"MinVersion": "10.0.22621.0", "MaxVersion": "10.9.99999.0", "MainVersion": "10.0.26100.0", "MinimumVisualCppVersion": "14.38.33130",
         "PreferredVisualCppVersions": ["14.50.35717-14.50.99999"], "BannedVisualCppVersions": ["14.51.0-14.51.99999"]}


def ready(**changes):
    f = {"project": True, "described": {"Plugins": [{"Name": "PythonScriptPlugin", "Enabled": True}]}, "editor": __file__, "note": "",
         "plugin": True, "windows": True, "target": "GameEditor", "free": 80 * doctor.GB, "built": True, "rules": RULES,
         "vs": [{"name": "Visual Studio Community 2026", "major": 18, "toolsets": ["14.50.35800"]}], "sdks": ["10.0.26100.0"],
         "ini": "Compiler=VisualStudio2026\n", "targets": {"Game.Target.cs": "BuildSettingsVersion.Latest"}}
    f.update(changes)
    return f


class Doctor(unittest.TestCase):
    def bad(self, level="fail", **changes):
        return [(what, fix) for lv, what, fix in doctor.judge(ready(**changes)) if lv == level]

    def test_a_ready_machine_has_nothing_to_say(self):
        self.assertEqual(self.bad(), [])
        self.assertEqual(self.bad("warn"), [])

    def test_blueprint_project_needs_no_compiler(self):
        f = {k: v for k, v in ready(target=None).items() if k not in ("vs", "sdks", "rules", "ini", "targets", "built")}
        self.assertEqual([r for r in doctor.judge(f) if r[0] != "ok"], [])

    def test_the_visual_studio_the_project_asks_for(self):
        (what, fix), = self.bad(ini="Compiler=VisualStudio2022\n")
        self.assertIn("2022", what)
        self.assertIn("Compiler=VisualStudio2026", fix)
        self.assertEqual(self.bad(ini="; Compiler=VisualStudio2022\n"), [])

    def test_compilers_the_engine_refuses_and_one_it_only_tolerates(self):
        for v in ("14.51.36000", "14.30.1"):
            (what, fix), = self.bad(vs=[{"name": "VS", "major": 18, "toolsets": [v]}])
            self.assertIn(v, what)
            self.assertIn("14.50.35717", fix)
        self.assertEqual(self.bad(vs=[{"name": "VS", "major": 18, "toolsets": ["14.51.36000", "14.52.37025"]}]), [])

    def test_missing_tools(self):
        self.assertIn("isn't installed", self.bad(vs=[])[0][0])
        self.assertIn("no C++ compiler", self.bad(vs=[{"name": "VS", "major": 18, "toolsets": []}])[0][0])
        self.assertIn("Windows SDK", self.bad(sdks=[])[0][0])
        self.assertIn("10.0.19041.0", self.bad(sdks=["10.0.19041.0"])[0][0])

    def test_disk_plugins_and_editor(self):
        self.assertIn("1.0 GB", self.bad(free=doctor.GB)[0][0])
        self.assertIn("9.0 GB", self.bad("warn", free=9 * doctor.GB)[0][0])
        self.assertIn("install", self.bad(plugin=False)[0][1])
        self.assertIn("Python", self.bad(described={})[0][0])
        self.assertIn("JSON", self.bad(described=None)[0][0])
        self.assertIn("no Unreal editor", self.bad(editor="")[0][0])
        self.assertIn("doesn't exist", self.bad(editor="Z:/gone/UnrealEditor-Cmd.exe")[0][0])
        self.assertEqual(len(self.bad(project=False)), 1)

    def test_old_build_settings_matter_only_on_a_newer_engine(self):
        old = {"Game.Target.cs": "BuildSettingsVersion.V5"}
        self.assertEqual(self.bad("warn", targets=old), [])
        self.assertIn("Game.Target.cs", self.bad("warn", targets=old, note="the project wants Unreal 5.5; using 5.9")[1][0])


if __name__ == "__main__":
    unittest.main()
