"""The co-op session waits for every client's own player list, not just the host's."""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class Settled(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "unreal/Plugins/GameDevVerify/Content/Python"))
        self.addCleanup(sys.path.pop, 0)
        self.unreal = mock.Mock()
        modules = mock.patch.dict(sys.modules, {"unreal": self.unreal})
        modules.start()
        self.addCleanup(modules.stop)
        for name in [m for m in sys.modules if m.startswith("gv_unreal")]:
            del sys.modules[name]
        from gv_unreal import coop
        self.session = coop.Session.__new__(coop.Session)

    def settled(self, **players):
        def state(world):
            return None if world is None else mock.Mock(get_editor_property=lambda _: list(range(world)))
        self.unreal.GameplayStatics.get_game_state.side_effect = state
        return self.session.settled(players)

    def test_every_client_must_know_everyone(self):
        self.assertFalse(self.settled(host=3, client1=3, client2=1))
        self.assertFalse(self.settled(host=3, client1=3, client2=None))
        self.assertTrue(self.settled(host=3, client1=3, client2=3))

    def test_a_dedicated_server_is_not_a_player(self):
        self.assertTrue(self.settled(host=2, client1=2, client2=2))


if __name__ == "__main__":
    unittest.main()
