"""core/project_map.py on the Unity and Unreal examples: the names an agent needs, read from the files."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "core"))
import project_map  # noqa: E402


class Maps(unittest.TestCase):
    def test_unity(self):
        text = project_map.unity_map(os.path.join(ROOT, "unity", "Example"))
        self.assertIn("`Player/Jump`", text)
        self.assertIn("class `GameState` : `MonoBehaviour`", text)
        self.assertIn("- fields: gold: int; health: int; player: Transform", text, "a nested class's fields stay its own")
        self.assertIn("### `Assets/Scenes/Save.unity`", text)
        self.assertIn("`Assets/Scripts/GameState.cs`", text)

    def test_unreal(self):
        text = project_map.unreal_map(os.path.join(ROOT, "unreal", "Example"))
        self.assertIn("GameDefaultMap: `/Game/Maps/L_Clean.L_Clean`", text)
        self.assertIn("- `/Game/Maps/L_Play`", text)
        self.assertIn("- `/Game/Input/IA_Jump`", text)
        blueprints = text.split("## Blueprints")[1].split("##")[0]
        self.assertIn("BP_Hero", blueprints, "a Blueprint that uses a mapping context is still a Blueprint")
        self.assertNotIn("_BuiltData", text)

    def test_unreal_placed_actors_are_not_assets(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "Content", "__ExternalActors__", "Maps", "Town", "00", "4M")
            os.makedirs(folder)
            open(os.path.join(folder, "F12X.uasset"), "wb").close()
            self.assertNotIn("__External", project_map.unreal_map(root))

    def test_cs_classes_and_cpp(self):
        classes = project_map.cs_classes('/// <summary>A door.</summary>\npublic class Door : MonoBehaviour\n{\n'
                                         '    public float width = 2f;\n    [SerializeField] private int keys;\n'
                                         '    public UnityEvent opened;\n    public void Open(bool fast) { }\n}\n')
        self.assertEqual(classes[0][:3], ("Door", "MonoBehaviour", "A door."))
        self.assertIn("width: float", classes[0][3])
        self.assertIn("keys: int", classes[0][3])
        self.assertEqual(classes[0][4], ["opened"])
        self.assertEqual(classes[0][5], ["Open(bool fast)"])
        m = project_map.CPP_CLASS.search("UCLASS()\nclass GAME_API AHero : public ACharacter\n{")
        self.assertEqual(m.groups(), ("AHero", "ACharacter"))


if __name__ == "__main__":
    unittest.main()
