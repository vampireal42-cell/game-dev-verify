"""core/l10n.py: translation tables, PO files, scene and script scanning, the example's planted bugs."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "core"))
import l10n  # noqa: E402


class L10n(unittest.TestCase):
    def test_example_finds_each_planted_bug(self):
        cfg = json.load(open(os.path.join(ROOT, "examples", "l10n", "l10n.json"), encoding="utf-8"))
        res = l10n.run(ROOT, cfg)
        by = {}
        for f in res["findings"]:
            by.setdefault(f["check"], []).append(f["text"])
        self.assertEqual(by["l10n_missing"], ["de: 1 key(s) untranslated: MENU_OPTIONS"])
        self.assertEqual(len(by["l10n_placeholders"]), 1)
        self.assertIn("fr HUD_COINS", by["l10n_placeholders"][0])
        self.assertEqual(len(by["l10n_long"]), 1, "short words growing isn't a problem: %s" % by["l10n_long"])
        self.assertIn("MENU_CREDITS", by["l10n_unknown_key"][0])
        self.assertIn("OLD_TITLE", by["l10n_unused"][0])
        self.assertEqual(len(by["l10n_hardcoded"]), 1)
        self.assertIn("Early access build", by["l10n_hardcoded"][0])

    def test_po_and_project_list(self):
        d = tempfile.mkdtemp()
        try:
            open(os.path.join(d, "project.godot"), "w").write('[internationalization]\n\nlocale/translations=PackedStringArray("res://de.po")\n')
            open(os.path.join(d, "de.po"), "w", encoding="utf-8").write(
                'msgid ""\nmsgstr ""\n"Language: de\\n"\n\nmsgid "Play"\nmsgstr "Spielen"\n\nmsgid "Hello %s"\nmsgstr ""\n"Hallo "\n"%d"\n')
            self.assertEqual(l10n.project_translations(d), ["res://de.po"])
            loc, entries = l10n.read_po(os.path.join(d, "de.po"))
            self.assertEqual(loc, "de")
            self.assertEqual(entries, {"Play": "Spielen", "Hello %s": "Hallo %d"})
        finally:
            shutil.rmtree(d)

    def test_unreal_and_unity_find_their_po_files(self):
        root = tempfile.mkdtemp()
        try:
            open(os.path.join(root, "Game.uproject"), "w").close()
            loc = os.path.join(root, "Content", "Localization", "Game")
            for lang, body in (("en", 'msgid "Start"\nmsgstr "Start"\n\nmsgid "Lit {0} of {1}"\nmsgstr "Lit {0} of {1}"\n'),
                               ("de", 'msgid "Start"\nmsgstr "Starten"\n\nmsgid "Lit {0} of {1}"\nmsgstr "{0} angez\u00fcndet"\n')):
                os.makedirs(os.path.join(loc, lang))
                with open(os.path.join(loc, lang, "Game.po"), "w", encoding="utf-8") as fh:
                    fh.write('msgid ""\nmsgstr "Language: %s\\n"\n\n' % lang + body)
            self.assertEqual(l10n.default_translations(root), ["Content/Localization/**/*.po"])
            res = l10n.run(root, {})
            texts = [f["text"] for f in res["findings"] if f["check"] == "l10n_placeholders"]
            self.assertTrue(texts and "{1}" in texts[0], "de drops a placeholder: %s" % res["findings"])
            shutil.rmtree(root)
            os.makedirs(os.path.join(root, "Assets"))
            self.assertEqual(l10n.default_translations(root), ["Assets/**/*.po"])
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_scene_texts_and_placeholders(self):
        tscn = '[node name="Menu" type="Control"]\n\n[node name="Tip" type="Label" parent="."]\ntext = "two\nlines \\"quoted\\""\n'
        self.assertEqual(l10n.scene_texts(tscn), [("Tip", "Label", "text", 'two\nlines "quoted"')])
        self.assertEqual(l10n.placeholders("%d of {max} [b]x[/b] 100%%"), sorted(["%d", "{max}", "[b]", "[/b]", "%%"]))


if __name__ == "__main__":
    unittest.main()
