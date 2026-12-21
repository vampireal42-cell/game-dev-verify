"""Multiplayer contracts on a listen server and its PIE clients. See docs/unreal.md."""
import json
import math

import unreal

from gv_unreal import common, coop, play, save
from gv_unreal.gameplay import number

KINDS = ("replication", "authority", "rpc", "player_sync", "desync")


def validate(cfg):
    clients = cfg.get("clients", 1)
    if type(clients) is not int or clients < 1:
        raise ValueError("clients must be a positive integer")
    peers = {"host"} | {"client%d" % i for i in range(1, clients + 1)}
    if not cfg.get("scene") or not isinstance(cfg.get("steps"), list) or not cfg["steps"]:
        raise ValueError("provide a scene and nonempty steps")
    for option in ("connect_timeout", "total_timeout"):
        if not number(cfg.get(option, 1)) or cfg.get(option, 1) <= 0:
            raise ValueError("%s must be positive" % option)
    network = cfg.get("network", {})
    if not isinstance(network, dict) or any(k not in ("latency_ms", "jitter_ms", "loss") or
                                            not number(v) or v < 0 or (k == "loss" and v > 1)
                                            for k, v in network.items()):
        raise ValueError("network expects nonnegative latency_ms, jitter_ms and loss between 0 and 1")
    names = set()
    for step in cfg["steps"]:
        name, kind = step.get("name"), step.get("kind")
        if not isinstance(name, str) or not name.strip() or name in names or kind not in KINDS:
            raise ValueError("each step needs a unique name and a kind from %s" % ", ".join(KINDS))
        names.add(name)
        options = {"authority": {"actor", "key"}, "replication": {"key", "value"},
                   "rpc": {"key", "on", "value", "exclusive"}, "desync": {"key"}, "player_sync": set()}
        unknown = set(step) - {"name", "kind", "frames", "stable_frames", "tolerance", "do", "args"} - options[kind]
        if unknown:
            raise ValueError("%s has unknown settings %s" % (name, sorted(unknown)))
        frames = step.get("frames", cfg.get("frames", 90))
        stable = step.get("stable_frames", cfg.get("stable_frames", 5))
        tol = step.get("tolerance", 0)
        if type(frames) is not int or type(stable) is not int or not 1 <= stable <= frames:
            raise ValueError("%s needs integer frames >= stable_frames >= 1" % name)
        if not number(tol) or tol < 0:
            raise ValueError("%s needs a nonnegative tolerance" % name)
        actions = step.get("do", {})
        if (not isinstance(actions, dict) or len(actions) > 1 or set(actions) - peers
                or any(not isinstance(a, str) or not a.strip() for a in actions.values())):
            raise ValueError("%s needs one known action peer" % name)
        sender = next(iter(actions), None)
        if actions and (not cfg.get("adapter") or not isinstance(step.get("args", {}), dict)):
            raise ValueError("%s needs an adapter and optional args object" % name)
        if kind != "player_sync" and (kind != "authority" or actions or "key" in step):
            key = step.get("key")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("%s needs a state key" % name)
            if key.startswith("players.") and (len(key.split(".")) < 3 or key.split(".")[1] not in peers):
                raise ValueError("%s needs players.PEER.FIELD" % name)
            if ":" not in key and not key.startswith("players.") and not cfg.get("adapter"):
                raise ValueError("%s needs an adapter for %s" % (name, key))
        if kind == "authority":
            actor = step.get("actor")
            if not isinstance(actor, str) or not actor.strip() or sender == "host":
                raise ValueError("%s needs an actor and only clients may attempt a guarded action" % name)
            if actor.startswith("players.") and actor[8:] not in peers:
                raise ValueError("%s needs a connected player label" % name)
        if kind == "replication" and sender != "host":
            raise ValueError("%s needs a host action" % name)
        if kind in ("rpc", "replication") and step.get("value") is None:
            raise ValueError("%s needs a new expected value" % name)
        if kind == "rpc":
            receiver = step.get("on")
            if not sender or receiver not in peers or (sender == "host") == (receiver == "host"):
                raise ValueError("%s needs one client and the host as opposite RPC endpoints" % name)
            if type(step.get("exclusive", False)) is not bool:
                raise ValueError("%s needs a boolean exclusive" % name)


def player_id(state):
    return str(state.get_editor_property("player_id"))


def local_id(world):
    controller = unreal.GameplayStatics.get_player_controller(world, 0)
    state = controller.get_editor_property("player_state") if controller else None
    return player_id(state) if state else None


def roster(world):
    players = {}
    for state in unreal.GameplayStatics.get_game_state(world).get_editor_property("player_array"):
        key = player_id(state)
        if key in players:
            raise ValueError("duplicate player ID " + key)
        pawn = state.get_pawn()
        players[key] = {"name": state.get_player_name(), "local": bool(pawn and pawn.is_locally_controlled()),
                        "pawn": pawn.get_class().get_path_name() if pawn else None,
                        "position": play.metres(pawn.get_actor_location()) if pawn else None}
    return players


def player_problem(states, ids, tolerance):
    """Match pawns by replicated PlayerState ID. PlayerArray order differs between worlds."""
    for peer, players in states.items():
        if set(players) != set(ids.values()):
            return "%s roster %s differs from connected IDs %s" % (peer, sorted(players), sorted(ids.values()))
        for owner, key in ids.items():
            copy = players[key]
            if not copy["pawn"] or copy["local"] != (owner == peer):
                return "%s has missing pawn or wrong ownership for %s (ID %s)" % (peer, owner, key)
            host = states["host"].get(key)
            if not host or not host["pawn"] or (copy["name"], copy["pawn"]) != (host["name"], host["pawn"]):
                return "%s disagrees with host on name or pawn class for %s (ID %s)" % (peer, owner, key)
            distance = math.dist(copy["position"], host["position"])
            if not math.isfinite(distance) or distance > tolerance:
                return "%s sees %s (ID %s) %.3f m from the host position (limit %g m)" % (
                    peer, owner, key, distance, tolerance)
    return ""


def matches(actual, expected, tolerance):
    if actual is None or expected is None:
        return False
    if number(actual) and number(expected):
        return abs(actual - expected) <= tolerance
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(matches(actual[k], v, tolerance) for k, v in expected.items())
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(matches(a, b, tolerance) for a, b in zip(actual, expected))
    return actual == expected


def problem(step, before, states, ids):
    kind = step["kind"]
    if set(states) != set(ids) or set(before) != set(ids):
        return "missing peer observation"
    if kind == "player_sync":
        return player_problem(states, ids, step.get("tolerance", 0.1))
    tol = step.get("tolerance", 0)
    key = step.get("key")
    for peer, actual in states.items():
        old = before[peer]
        if kind == "authority":
            if any(not s["replicates"] or s["authority"] != (peer == "host") for s in (old, actual)):
                return "%s has incorrect authority or replication on %s" % (peer, step["actor"])
            if key and (not matches(actual["value"], old["value"], tol)
                        or not matches(old["value"], before["host"]["value"], tol)):
                return "%s protected %s changed or disagreed with the host (%r -> %r)" % (peer, key, old["value"], actual["value"])
        elif kind == "desync":
            if actual is None:
                return "%s has no value for %s" % (peer, key)
            if not matches(actual, states["host"], tol):
                return "%s has %s=%r, host has %r" % (peer, key, actual, states["host"])
        elif kind == "rpc" and peer != step["on"]:
            if step.get("exclusive") and not matches(actual, old, tol):
                return "%s also changed %s (%r -> %r)" % (peer, key, old, actual)
        else:
            if old is None or matches(old, step["value"], tol):
                return "%s lacks a distinct baseline for %s (was %r)" % (peer, key, old)
            if not matches(actual, step["value"], tol):
                return "%s has %s=%r, expected %r after %r" % (peer, key, actual, step["value"], old)
    return ""


def role(peer):
    return ("host", 0) if peer == "host" else ("client", int(peer[6:]))


class Multiplayer(coop.Session):
    check = "multiplayer"

    def __init__(self, cfg):
        validate(cfg)
        super().__init__(cfg)
        self.adapter = common.load_adapter(cfg["adapter"], "gv_multiplayer_adapter") if cfg.get("adapter") else None
        self.records, self.ids = [], {}

    def connected(self, worlds):
        if set(worlds) != set(self.labels) or not super().connected(worlds):
            return False
        ids = {peer: local_id(worlds[peer]) for peer in self.labels}
        if None in ids.values() or len(set(ids.values())) != len(ids):
            return False
        self.ids = ids
        return True

    def observe(self, world, peer, step):
        kind, key = step["kind"], step.get("key")
        if kind == "player_sync":
            return roster(world)
        value = None
        if key:
            if ":" in key:
                actor, prop = key.split(":", 1)
                value = play.watch(world, {"actor": actor, "property": prop})
            elif key.startswith("players."):
                players = roster(world)
                by_peer = {label: players.get(pid) for label, pid in self.ids.items()}
                value = common.core("coop_steps").dig({"players": by_peer}, key)
            else:
                value = common.core("coop_steps").dig(self.adapter.state(world, *role(peer)), key)
        if kind == "authority":
            label = step["actor"]
            if label.startswith("players."):
                people = unreal.GameplayStatics.get_game_state(world).get_editor_property("player_array")
                actor = next((p for p in people if player_id(p) == self.ids[label[8:]]), None)
            else:
                actor = save.find(world, label)
            if not actor:
                raise ValueError("%s cannot find %s" % (peer, step["actor"]))
            return {"authority": actor.has_authority(), "replicates": actor.get_editor_property("replicates"), "value": value}
        return value

    def sample(self, worlds, step):
        # Freeze mutable adapter state before subsequent actions and ensure JSON-safe evidence.
        return json.loads(json.dumps({p: self.observe(worlds[p], p, step) for p in self.labels}, allow_nan=False))

    def advance(self, worlds, now):
        if set(worlds) != set(self.ids) or any(local_id(worlds[p]) != pid for p, pid in self.ids.items()):
            return self.end("peer disconnected or changed player ID")
        if self.i == len(self.steps):
            return self.end(None)
        step = self.steps[self.i]
        frames = step.get("frames", self.cfg.get("frames", 90))
        stable = step.get("stable_frames", self.cfg.get("stable_frames", 5))
        if self.stage == "do":
            self.before = self.sample(worlds, step)
            self.frame, self.failure = 0, None
            for peer, action in step.get("do", {}).items():
                self.adapter.step(worlds[peer], *role(peer), action, step.get("args", {}))
            self.stage = "observe"
        else:
            self.frame += 1
        # Authority must hold throughout. Other changes may take time to reach clients.
        if step["kind"] != "authority" and self.frame <= frames - stable:
            return
        states = self.sample(worlds, step)
        reason = problem(step, self.before, states, self.ids)
        if reason and self.failure is None:
            self.failure = (self.frame, reason, states)
        if self.frame < frames:
            return
        frame, reason, states = self.failure or (self.frame, "", states)
        self.records.append(dict(step=step, before=self.before, observed=states, frame=frame, passed=not reason, reason=reason))
        self.lines.append("%s / %s: %s" % (step["name"], step["kind"], reason or "ok"))
        self.i += 1
        self.stage = "do"

    def report(self, code):
        if hasattr(self, "handle"):
            self.run.read_log()
        errors = play.errors_to_findings("multiplayer_peer", self.run, "multiplayer")
        errors.extend(common.finding("multiplayer_peer", "fail", "network", p) for p in self.problems)
        finish(self.cfg, self.records, self.ids, self.lines, errors)


def finish(cfg, records, ids, lines, found):
    for record in records:
        if not record["passed"]:
            step = record["step"]
            text = "%s at frame %d: %s" % (step["name"], record["frame"], record["reason"])
            found.append(common.finding("multiplayer_" + step["kind"], "fail", "network", text, step["name"]))
    looked = "Checked %d multiplayer step(s) across %d peer(s)." % (len(records), len(ids))
    common.finish("multiplayer", {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
                                  "data": {"steps": records, "player_ids": ids, "lines": lines, "looked_at": looked}}, cfg)
    common.done()


def run(argv):
    try:
        session = Multiplayer(common.config(argv))
    except Exception as exc:
        return finish({}, [], {}, [], [common.finding("multiplayer_config", "fail", "code", str(exc))])
    try:
        session.start()
    except Exception as exc:
        session.end("could not start multiplayer session: %s" % exc)
