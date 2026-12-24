"""The multiplayer and dedicated runner, played with real processes of a pretend game (net_fake_peer.py):
python tests/core/test_net_run.py"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "core"))
import net_run  # noqa: E402
import play_rules  # noqa: E402
import net_rules  # noqa: E402

BASE = {"scene": "Arena", "adapter": "A", "clients": 1, "frames": 5, "stable_frames": 2, "connect_timeout": 15, "step_timeout": 10}


class Played(unittest.TestCase):
    def play(self, check, steps, broken="", **more):
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "r.md")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = net_run.run(check, folder, dict(BASE, steps=steps, **more), lambda p: [
                    sys.executable, os.path.join(HERE, "net_fake_peer.py"), p["dir"], p["label"], str(p["first"]), broken or "-"], out)
            with open(out[:-3] + ".json", encoding="utf-8") as fh:
                return rc, [(f["check"], f["text"]) for f in json.load(fh)["findings"]]


class Net(Played):
    def test_multiplayer_healthy(self):
        rc, found = self.play("multiplayer", [
            {"name": "joined", "kind": "player_sync"}, {"name": "door", "kind": "replication", "do": {"host": "open"}, "key": "open", "value": True},
            {"name": "owner", "kind": "authority", "actor": "Door"}, {"name": "same", "kind": "desync", "key": "open"}], clients=2)
        self.assertEqual((rc, found), (0, []))

    def test_a_slow_computer_changes_nothing(self):
        door = {"name": "door", "kind": "replication", "do": {"host": "open"}, "key": "open", "value": True}
        self.assertEqual(self.play("multiplayer", [door], broken="slow", clients=2), (0, []))

    def test_multiplayer_bugs(self):
        rc, found = self.play("multiplayer", [
            {"name": "not replicated", "kind": "replication", "do": {"host": "open_own"}, "key": "open", "value": True},
            {"name": "cheat", "kind": "authority", "actor": "Door", "do": {"client1": "open_own"}, "key": "open"},
            {"name": "drift", "kind": "player_sync", "do": {"client1": "drift"}}])
        self.assertEqual((rc, [c for c, _ in found]), (1, ["multiplayer_replication", "multiplayer_authority", "multiplayer_player_sync"]))

    def test_a_peer_that_dies_or_refuses_fails(self):
        rc, found = self.play("multiplayer", [{"name": "boom", "kind": "player_sync", "do": {"client1": "crash"}}])
        self.assertEqual((rc, found[0][0]), (1, "multiplayer_peer"))
        self.assertIn("client1 stopped", found[0][1])
        rc, found = self.play("multiplayer", [{"name": "joined", "kind": "player_sync"}], broken="refuse")
        self.assertEqual(rc, 1)
        self.assertIn("the port is taken", found[0][1])

    def test_dedicated(self):
        late = {"name": "late", "kind": "late_join", "do": "open", "expect": {"open": True}}
        self.assertEqual(self.play("dedicated", [late]), (0, []))
        rc, found = self.play("dedicated", [dict(late, name="back", kind="reconnect", client="client1")], players="yes")
        self.assertEqual(rc, 1, "this pretend game counts the server as a player, which a dedicated server isn't")
        self.assertIn("roster", found[0][1])
        rc, found = self.play("dedicated", [dict(late, do="nothing")])
        self.assertEqual(rc, 1)
        self.assertIn("dedicated_late_join", [c for c, _ in found], "a server that didn't change proves nothing")

    def test_a_bad_config_starts_nothing(self):
        def never(peer):
            raise AssertionError("started a peer")
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            self.assertNotEqual(net_run.run("multiplayer", folder, dict(BASE, steps=[{"name": "x", "kind": "magic"}]), never, os.path.join(folder, "r.md")), 0)

    def test_config_rules(self):
        good = {"name": "door", "kind": "replication", "do": {"host": "open"}, "key": "open", "value": True}
        net_rules.validate_multiplayer(dict(BASE, steps=[good]))
        for bad in (dict(good, do={"client1": "open"}), dict(good, do={"client5": "open"}), dict(good, value=None), dict(good, key="players.client9.name"), dict(good, stable_frames=0)):
            with self.assertRaises(ValueError, msg=str(bad)):
                net_rules.validate_multiplayer(dict(BASE, steps=[bad]))


def told(to, start=1, until=None, value=1):
    return dict({"to": list(to), "from": start, "value": value}, **({} if until is None else {"until": until}))


class Exclusive(Played):
    """An RPC for one client. The peers it isn't for are watched on every frame, the one it is for at the end."""
    STEP = {"name": "notify", "kind": "rpc", "do": {"host": "send"}, "on": "client1", "key": "told", "value": 1, "exclusive": True}

    def send(self, *calls, clients=2, frames=40, broken="", **change):
        return self.play("multiplayer", [dict(self.STEP, args={"calls": list(calls)}, **change)], broken, clients=clients, frames=frames, stable_frames=5)

    def test_delivered(self):
        for start in (0, 1, 20, 36):
            self.assertEqual(self.send(told(["client1"], start)), (0, []), "from frame %d" % start)
        self.assertEqual(self.send(told(["client1"]), clients=4), (0, []))

    def test_too_late_or_never(self):
        for calls in ([], [told(["client1"], 38)], [told(["client1"], 1, 30)]):
            rc, found = self.send(*calls)
            self.assertEqual((rc, [c for c, _ in found]), (1, ["multiplayer_rpc"]), str(calls))
            self.assertIn("client1 has told=0, expected 1", found[0][1])

    def test_someone_else_heard_it(self):
        for start, until, frame in ((10, None, 10), (10, 20, 10), (17, 18, 17), (1, 2, 1), (0, 1, 0), (38, 39, 38), (40, None, 40)):
            rc, found = self.send(told(["client1"]), told(["client2"], start, until))
            self.assertEqual((rc, len(found)), (1, 1), "%s-%s" % (start, until))
            self.assertIn("at frame %d: client2 also changed told (0 -> 1)" % frame, found[0][1])
        self.assertIn("client2", self.send(told(["client2"]))[1][0][1], "the wrong client")
        self.assertIn("client3", self.send(told(["client1"]), told(["client3"], 9, 12), clients=3)[1][0][1])
        self.assertIn("host also changed", self.send(told(["client1"]), told(["host"], 9, 12))[1][0][1])

    def test_not_exclusive_may_reach_others(self):
        self.assertEqual(self.send(told(["client1"]), told(["client2"], 3, 9), exclusive=False), (0, []))

    def test_client_to_server(self):
        up = {"do": {"client1": "send"}, "on": "host"}
        self.assertEqual(self.send(told(["host"], 9), **up), (0, []))
        self.assertIn("client2 also changed", self.send(told(["host"], 9), told(["client2"], 9, 10), **up)[1][0][1])

    def test_tolerance(self):
        self.assertEqual(self.send(told(["client1"]), told(["client2"], 5, 9, 0.05), tolerance=0.1), (0, []))
        self.assertEqual(self.send(told(["client1"]), told(["client2"], 5, 9, 0.5), tolerance=0.1)[0], 1)

    def test_a_peer_nobody_can_read_proves_nothing(self):
        rc, found = self.send(told(["client1"]), broken="mute")
        self.assertEqual(rc, 1)
        rc, found = self.send(told(["client1"]), told(["client2"], 9, 10, None))
        self.assertIn("at frame 9: client2 has no usable value for told", found[0][1])

    def test_again_with_another_baseline(self):
        steps = [dict(self.STEP, name="to %d" % v, value=v, args={"calls": [told(["client1"], 5, value=v)]}) for v in (1, 2)]
        self.assertEqual(self.play("multiplayer", steps, clients=2, frames=20), (0, []))
        rc, found = self.play("multiplayer", steps + [dict(steps[1], name="again")], clients=2, frames=20)
        self.assertIn("client1 lacks a distinct baseline", found[0][1])

    def test_only_what_must_hold_throughout_is_judged_early(self):
        step, ids = dict(self.STEP), {"host": "1", "client1": "2", "client2": "3"}
        old = dict.fromkeys(ids, 0)
        self.assertEqual(net_rules.problem(step, old, old, ids, settled=False), "", "not there yet")
        self.assertIn("client1", net_rules.problem(step, old, old, ids))
        self.assertIn("client2", net_rules.problem(step, old, dict(old, client2=1), ids, settled=False))
        self.assertFalse(net_rules.whole_window(dict(step, exclusive=False)))


class BrokenPeers(Played):
    STEP = {"name": "door", "kind": "replication", "do": {"host": "open"}, "key": "open", "value": True}

    def test_what_a_peer_wrote_is_checked(self):
        for broken, words in (("short", "client1 wrote down 1 of the 2 frames"), ("hollow", "client1 wrote down an incomplete moment"), ("garbage", "can't be read"),
                              ("nameless", "client1 reported no network ID"), ("twins", "host and client1 have the same network ID"),
                              ("dies", "client1 stopped during step 'after the last one': exit code 5")):
            rc, found = self.play("multiplayer", [self.STEP], broken)
            self.assertEqual((rc, [c for c, _ in found]), (1, ["multiplayer_peer"]), broken)
            self.assertIn(words, found[0][1])

    def test_a_player_that_is_not_there(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tempfile, "tempdir", folder), contextlib.redirect_stdout(io.StringIO()) as said:
            rc = net_run.run("multiplayer", folder, dict(BASE, steps=[self.STEP]), lambda p: [os.path.join(folder, "gone.exe")], os.path.join(folder, "r.md"))
            self.assertEqual(len([n for n in os.listdir(folder) if n.startswith("gv-net-")]), 1, "its logs only")
        self.assertEqual(rc, 1)
        self.assertIn("host can't be started", said.getvalue())

    def test_no_peer_outlives_a_failure(self):
        started = []

        def launch(p):
            cmd = [sys.executable, os.path.join(HERE, "net_fake_peer.py"), p["dir"], p["label"], str(p["first"]), "dies"]
            started.append(p["label"])
            return cmd
        sessions, make = [], net_run.Session

        def session(*a):
            sessions.append(make(*a))
            return sessions[-1]
        net_run.Session = session
        try:
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                net_run.run("multiplayer", folder, dict(BASE, steps=[self.STEP]), launch, os.path.join(folder, "r.md"))
        finally:
            net_run.Session = make
        self.assertEqual(started, ["host", "client1"])
        self.assertTrue(all(p.poll() is not None for p in sessions[0].procs.values()))


class Clients(unittest.TestCase):
    LATE = {"name": "late", "kind": "late_join", "do": "open", "expect": {"open": True}}
    MAX = net_rules.MAX_CLIENTS

    def multi(self, clients):
        net_rules.validate_multiplayer({"scene": "A", "clients": clients, "steps": [{"name": "x", "kind": "player_sync"}]})

    def late(self, clients, *kinds):
        steps = [dict(self.LATE, name="s%d" % i, **({"kind": "reconnect", "client": k} if k else {})) for i, k in enumerate(kinds)]
        net_rules.validate_dedicated({"scene": "A", "adapter": "X", "clients": clients, "steps": steps})

    def test_counts(self):
        for good in (1, 2, self.MAX):
            self.multi(good)
        for bad in (0, -1, True, False, 1.0, 2.5, "2", None, [2], self.MAX + 1):
            with self.assertRaises(ValueError, msg=repr(bad)) as caught:
                self.multi(bad)
            self.assertIn("clients", str(caught.exception))

    def test_an_absurd_count_costs_nothing(self):
        done = []

        def ask():
            with self.assertRaises(ValueError) as caught:
                self.multi(10 ** 15)
            done.append(str(caught.exception))
        t = threading.Thread(target=ask, daemon=True)
        t.start()
        t.join(5)
        self.assertTrue(done, "it built a list of every client")
        self.assertIn(str(10 ** 15), done[0])
        self.assertIn(str(self.MAX), done[0])

    def test_late_joins_count(self):
        self.late(self.MAX - 1, None)
        self.late(self.MAX - 1, None, "client1", "client%d" % self.MAX, "client1")
        for steps in ((None, None), (None, "client2", None)):
            with self.assertRaises(ValueError) as caught:
                self.late(self.MAX - 1, *steps)
            self.assertIn("%d connected at once after the late join" % (self.MAX + 1), str(caught.exception))
        with self.assertRaises(ValueError):
            self.late(self.MAX, None)

    def test_reconnect_needs_a_client_that_is_there(self):
        self.late(1, None, "client2")
        for who in ("client2", "client0", "client01", "host", "client", "client-1", "client1 ", 1, ["client1"], "client99999999999"):
            with self.assertRaises(ValueError, msg=repr(who)):
                self.late(1, who)

    def test_labels(self):
        self.assertEqual([net_rules.index_of(l) for l in net_rules.labels(self.MAX)], list(range(self.MAX + 1)))
        self.assertEqual(net_rules.index_of("client250"), 250)

    def test_a_full_house(self):
        """Every client there may be, one of them late and one coming back, with pretend peers in threads."""
        folder_of, started = {}, []

        class Pretend(net_run.Session):
            def start(self, label):
                started.append((label, net_rules.index_of(label)))
                folder_of[label] = True

            def join(self, label):
                self.start(label)
                self.ids[label] = "%s-%d" % (label, len(started))

            def open(self, clients):
                for l in net_rules.labels(clients)[1:]:
                    self.join(l)

            def connected(self):
                pass

            def watch(self, peers, frames=1, keep=1, name="", do=None, args=None, keys=(), actor=None, roster=False):
                before = {p: {"values": dict(world), "peers": [], "roster": None} for p in peers}
                if do and "host" in do:
                    world["n"] += 1
                self.procs.update({p: Gone() for p in peers})
                return before, {p: [{"values": dict(world), "peers": [], "roster": None}] * keep for p in peers}, {}

        class Gone:
            def wait(self, timeout=None):
                return 0
        world, records = {"n": 0}, []
        cfg = {"clients": self.MAX - 1, "frames": 3, "stable_frames": 1, "steps": [
            {"name": "late", "kind": "late_join", "do": "count", "expect": {"n": 1}},
            {"name": "back", "kind": "reconnect", "client": "client3", "do": "count", "expect": {"n": 2}},
            {"name": "back again", "kind": "reconnect", "client": "client3", "do": "count", "expect": {"n": 3}}]}
        net_rules.validate_dedicated(dict(cfg, scene="A", adapter="X"))
        s = Pretend(cfg, None, True)
        self.addCleanup(os.rmdir, s.dir)
        net_run.play_dedicated(s, cfg, records)
        self.assertEqual([r["errors"] for r in records], [{}, {}, {}])
        self.assertEqual([r["client"] for r in records], ["client%d" % self.MAX, "client3", "client3"])
        self.assertEqual(started[-3:], [("client%d" % self.MAX, self.MAX), ("client3", 3), ("client3", 3)])
        self.assertEqual(len(s.ids), self.MAX)


class Configs(unittest.TestCase):
    """Any wrong value anywhere gives a ValueError: never a traceback, never a peer."""
    GOOD = {
        "multiplayer": {"scene": "A", "scenes": ["A"], "adapter": "X", "clients": 2, "players": "group:p", "player_name": "n", "player_owner": "o", "port": 7000,
                        "connect_timeout": 5, "step_timeout": 5, "total_timeout": 50, "frames": 9, "stable_frames": 2, "network": {"latency_ms": 5, "jitter_ms": 1, "loss": 0.1},
                        "steps": [{"name": "a", "kind": "rpc", "do": {"host": "x"}, "args": {"n": 1}, "on": "client1", "key": "k", "value": 1, "exclusive": True, "frames": 5, "stable_frames": 1, "tolerance": 0.1},
                                  {"name": "b", "kind": "authority", "actor": "players.client1", "key": "players.client1.name"}, {"name": "c", "kind": "desync", "key": "A:b"},
                                  {"name": "d", "kind": "replication", "do": {"host": "x"}, "key": "k", "value": [1]}, {"name": "e", "kind": "player_sync"}]},
        "dedicated": {"scene": "A", "adapter": "X", "clients": 1, "frames": 9, "stable_frames": 2, "port": 0, "steps": [
            {"name": "a", "kind": "late_join", "do": "x", "args": {"n": 1}, "expect": {"k": 1}, "tolerance": 0.1},
            {"name": "b", "kind": "reconnect", "client": "client2", "do": "x", "expect": {"k": 2}}]}}
    BAD = [None, [], {}, "", 0, -1, 1.5, True, 70000, float("nan"), float("inf"), "x", [None], {"x": None}, [[]], 10 ** 400]

    def places(self, value, at=()):
        yield at
        for k in list(value) if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ():
            yield from self.places(value[k], at + (k,))

    @staticmethod
    def validate(check, cfg):
        (net_rules.validate_multiplayer if check == "multiplayer" else net_rules.validate_dedicated)(cfg)

    def test_every_wrong_value_is_a_config_error(self):
        for check, good in self.GOOD.items():
            self.validate(check, good)
            refused = 0
            for at in self.places(good):
                for bad in self.BAD:
                    cfg = copy.deepcopy(good) if at else bad
                    if at:
                        spot = cfg
                        for k in at[:-1]:
                            spot = spot[k]
                        spot[at[-1]] = bad
                    try:
                        self.validate(check, cfg)
                    except ValueError as exc:
                        self.assertTrue(str(exc))
                        refused += 1
            self.assertGreater(refused, 150)

    def test_errors_name_the_setting(self):
        multi = self.GOOD["multiplayer"]
        for change, word in (({"port": 70000}, "port"), ({"port": "7000"}, "port"), ({"step_timeout": 0}, "step_timeout"), ({"scenes": "A"}, "scenes"), ({"adapter": 5}, "adapter"),
                             ({"steps": []}, "steps"), ({"steps": [7]}, "steps[0]"), ({"steps": multi["steps"][:1] * 2}, "unique name"), ({"network": {"ping": 5}}, "network"),
                             ({"network": {"latency_ms": float("nan")}}, "network.latency_ms"), ({"frames": 0}, "frames"), ({"scene": None}, "scene")):
            with self.assertRaises(ValueError, msg=str(change)) as caught:
                self.validate("multiplayer", dict(multi, **change))
            self.assertIn(word, str(caught.exception))

    def test_nothing_starts_or_is_built_and_nothing_passes(self):
        def never(*_):
            raise AssertionError("started")
        for check in self.GOOD:
            for cfg in (None, [], "x", 3, {}, dict(self.GOOD[check], clients=99)):
                with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
                    out = os.path.join(folder, "r.md")
                    self.assertEqual(net_run.run(check, folder, cfg, never, out, ready=never), 2)
                    with open(out[:-3] + ".json", encoding="utf-8") as fh:
                        self.assertEqual([f["check"] for f in json.load(fh)["findings"]], [check + "_config"])
                self.assertIn("NOT RUN", said.getvalue())

    def test_missing_files_and_failed_builds(self):
        cfg, asked = self.GOOD["multiplayer"], []
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            out = os.path.join(folder, "r.md")
            self.assertEqual(net_run.run("multiplayer", folder, cfg, None, out, missing=lambda c, scenes: asked.extend(scenes) or "no scene A"), 2)
            self.assertEqual(asked, play_rules.scenes(cfg))
            self.assertEqual(net_run.run("multiplayer", folder, cfg, None, out, ready=lambda: False), 2)


if __name__ == "__main__":
    unittest.main()
