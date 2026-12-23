"""What the Unreal checks take from names: looping animations (anim), markers (measure), names inside a saved package."""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class Hints(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "unreal/Plugins/GameDevVerify/Content/Python"))
        self.addCleanup(sys.path.pop, 0)
        modules = mock.patch.dict(sys.modules, {"unreal": mock.Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        for name in [m for m in sys.modules if m.startswith("gv_unreal")]:
            del sys.modules[name]
        from gv_unreal import anim, common, measure
        self.anim, self.common, self.measure = anim, common, measure

    def test_loops_by_name(self):
        loop = lambda name, plays=(): self.anim.should_loop("/Game/Anim/" + name, None, list(plays))  # noqa: E731
        for name in ("A_Bot_Idle", "A_Bot_Run_LeanLeft", "heroWalk", "MM_Run_Fwd", "A_Bot_Hover_Loop", "JumpLoop", "HERO_IDLE"):
            self.assertTrue(loop(name), name)
        for name in ("A_Bot_IdleJump", "A_Bot_LandRun", "Run_Start", "Walk_To_Idle", "Prune", "A_Bot_Attack"):
            self.assertFalse(loop(name), name)

    def test_how_it_is_played_and_the_config_come_first(self):
        path = "/Game/Anim/heroWalk"
        self.assertFalse(self.anim.should_loop(path, None, [False, False]), "never played looping")
        self.assertTrue(self.anim.should_loop(path, None, [False, True]))
        self.assertFalse(self.anim.should_loop("/Game/A_LandIdle", None, [True]), "looping is Unreal's default: it proves nothing")
        self.assertTrue(self.anim.should_loop("/Game/A_LandIdle", ["*LandIdle"], [False]))
        self.assertFalse(self.anim.should_loop(path, [], []))

    def test_markers(self):
        mark = self.measure.could_mark
        for label, cls in (("Goal_Exit", "StaticMeshActor"), ("Pickup_1", "TargetPoint"), ("Enemy_1", "BP_Goblin_C")):
            self.assertTrue(mark(label, cls), label)
        for label, cls in (("SM_Rock_1", "StaticMeshActor"), ("BP_Door_2", "BP_Door_C"), ("RockFlats_12", "StaticMeshActor"),
                           ("GroupActor_3", "GroupActor"), ("LandscapeStreamingProxy_0_1", "LandscapeStreamingProxy")):
            self.assertFalse(mark(label, cls), label)

    def test_contrast_through_see_through_layers(self):
        from gv_unreal import ui
        white, black = (1, 1, 1), (0, 0, 0)
        self.assertAlmostEqual(ui.contrast_range(white, [(black, 1.0)])[0], 21, 1)
        least, most = ui.contrast_range(white, [(white, 1.0)])
        self.assertAlmostEqual(most, 1.0, 3, "white on solid white can't be read whatever is behind")
        least, most = ui.contrast_range(white, [(white, 0.25)])
        self.assertAlmostEqual(least, 1.0, 3)
        self.assertGreater(most, 4.5, "white on faint white is fine over a dark scene")
        self.assertGreater(ui.contrast_range(white, [(white, 0.3), (black, 0.95)])[0], 4.5)
        grey = (0.18, 0.18, 0.18)
        self.assertAlmostEqual(ui.contrast_range(grey, [(white, 0.1)])[0], 1.0, 3, "some scene matches the text exactly")

    def test_a_name_inside_a_package_is_whole(self):
        with mock.patch.object(self.common, "package_bytes", return_value=b"\x05\x00\x00\x00Open\x00\x09\x00\x00\x00RingBells\x00"):
            self.assertTrue(self.common.package_names("/Game/Maps/Town", "Open"))
            self.assertFalse(self.common.package_names("/Game/Maps/Town", "Ring"))


if __name__ == "__main__":
    unittest.main()
