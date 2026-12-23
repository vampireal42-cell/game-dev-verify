"""The rules of the multiplayer and dedicated checks, the same for every engine: what a config may say, and what the
peers' observations mean. core/net_run.py plays them with real processes (Godot, Unity); Unreal plays them in the
editor and shares the config rules and the judging.
"""
import math
import re

import report as core_report
from play_rules import check_shape, finite, number, objects, same, text_setting, whole_setting

F = core_report.finding
KINDS = ("replication", "authority", "rpc", "player_sync", "desync")


# The most clients connected at once, on every engine. Each is a whole copy of the game on this PC, and it's what the
# server Godot's check starts has room for.
MAX_CLIENTS = 32


def labels(clients):
    return ["host"] + ["client%d" % i for i in range(1, clients + 1)]


def index_of(label):
    """0 for the host, N for clientN, or None when that's no peer's label."""
    if label == "host":
        return 0
    found = re.fullmatch(r"client([1-9][0-9]{0,5})", label) if isinstance(label, str) else None
    return int(found.group(1)) if found else None


def room_for(clients, why=""):
    if clients > MAX_CLIENTS:
        raise ValueError("clients: %d connected at once%s, but at most %d are supported" % (clients, why, MAX_CLIENTS))


def validate_session(cfg):
    """What multiplayer and dedicated both need. Returns the number of clients that start."""
    check_shape(cfg)
    clients = cfg.get("clients", 1)
    if type(clients) is not int or clients < 1:
        raise ValueError("clients must be a whole number from 1 to %d, not %r" % (MAX_CLIENTS, clients))
    room_for(clients)
    text_setting(cfg, "scene", needed=True)
    for key in ("adapter", "player_name", "player_owner"):
        text_setting(cfg, key)
    if not isinstance(cfg.get("scenes", []), list) or not all(isinstance(x, str) and x.strip() for x in cfg.get("scenes", [])):
        raise ValueError("scenes must be a list of scene paths")
    if not isinstance(cfg.get("players", True), (str, bool)) or cfg.get("players") == "":
        raise ValueError("players must say where the players are, not %r" % (cfg["players"],))
    port = cfg.get("port", 0)
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("port must be a whole number from 1 to 65535 (or 0 for any free one), not %r" % (port,))
    for key in ("connect_timeout", "step_timeout", "total_timeout"):
        if key in cfg and (not number(cfg[key]) or cfg[key] <= 0):
            raise ValueError("%s must be a positive number of seconds, not %r" % (key, cfg[key]))
    for key in ("frames", "stable_frames"):
        whole_setting(cfg, key, 1)
    objects(cfg.get("steps"), "steps")
    return clients


def validate_multiplayer(cfg):
    peers = set(labels(validate_session(cfg)))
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
            raise ValueError("%s: do must name one action for one of %s" % (name, ", ".join(sorted(peers, key=index_of))))
        if not isinstance(step.get("args", {}), dict):
            raise ValueError("%s: args must be an object" % name)
        sender = next(iter(actions), None)
        if actions and not cfg.get("adapter"):
            raise ValueError("%s needs an adapter to do %r" % (name, actions[sender]))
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
            if not sender or not isinstance(receiver, str) or receiver not in peers or (sender == "host") == (receiver == "host"):
                raise ValueError("%s needs one client and the host as opposite RPC endpoints" % name)
            if type(step.get("exclusive", False)) is not bool:
                raise ValueError("%s needs a boolean exclusive" % name)


PLAYER = {"name", "local", "pawn", "position"}


def place(at):
    return isinstance(at, (list, tuple)) and bool(at) and all(number(x) for x in at)


def player_problem(states, ids, tolerance):
    """Every peer must see every player, each owned by the right peer, where the host sees it. STATES: {peer: {player
    ID: {"name", "local", "pawn", "position"}}}; IDS: {peer: its player ID}."""
    for peer, players in states.items():
        if not isinstance(players, dict):
            return "%s has no list of players" % peer
        if set(players) != set(ids.values()):
            return "%s roster %s differs from connected IDs %s" % (peer, sorted(players), sorted(ids.values()))
        for owner, key in ids.items():
            copy = players[key]
            if not isinstance(copy, dict) or not PLAYER <= set(copy):
                return "%s has an incomplete record of %s (ID %s)" % (peer, owner, key)
            if not copy["pawn"] or copy["local"] != (owner == peer):
                return "%s has missing pawn or wrong ownership for %s (ID %s)" % (peer, owner, key)
            host = states["host"].get(key)
            if host and not (place(copy["position"]) and place(host["position"]) and len(copy["position"]) == len(host["position"])):
                return "%s or the host has no usable position for %s (ID %s)" % (peer, owner, key)
            if not host or not host["pawn"] or (copy["name"], copy["pawn"]) != (host["name"], host["pawn"]):
                return "%s disagrees with host on name or pawn class for %s (ID %s)" % (peer, owner, key)
            distance = math.dist(copy["position"], host["position"])
            if distance > tolerance:
                return "%s sees %s (ID %s) %.3f m from the host position (limit %g m)" % (
                    peer, owner, key, distance, tolerance)
    return ""


def whole_window(step):
    """Whether something in this step must hold on every frame, not only at the end: authority, and in an exclusive RPC
    the peers it isn't for. Anything else may take time to reach the others."""
    return step["kind"] == "authority" or (step["kind"] == "rpc" and step.get("exclusive", False))


def problem(step, before, states, ids, settled=True):
    """What's wrong with one moment of a step, or "". SETTLED: among the last stable_frames, when what the step sent
    must have arrived. Before that, only what must hold throughout (whole_window) is judged."""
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
            if key and (not same(actual["value"], old["value"], tol)
                        or not same(old["value"], before["host"]["value"], tol)):
                return "%s protected %s changed or disagreed with the host (%r -> %r)" % (peer, key, old["value"], actual["value"])
        elif kind == "desync":
            if actual is None:
                return "%s has no value for %s" % (peer, key)
            if not same(actual, states["host"], tol):
                return "%s has %s=%r, host has %r" % (peer, key, actual, states["host"])
        elif kind == "rpc" and peer != step["on"]:
            if not step.get("exclusive"):
                continue
            if any(v is None or not finite(v) for v in (old, actual)):
                return "%s has no usable value for %s (%r, then %r), so nothing shows the RPC didn't reach it" % (peer, key, old, actual)
            if not same(actual, old, tol):
                return "%s also changed %s (%r -> %r)" % (peer, key, old, actual)
        elif settled:
            if old is None or same(old, step["value"], tol):
                return "%s lacks a distinct baseline for %s (was %r)" % (peer, key, old)
            if not same(actual, step["value"], tol):
                return "%s has %s=%r, expected %r after %r" % (peer, key, actual, step["value"], old)
    return ""


def validate_dedicated(cfg):
    clients = validate_session(cfg)
    text_setting(cfg, "adapter", needed=True)
    if cfg.get("network"):
        raise ValueError("network: dedicated does not support network emulation")
    if cfg.get("stable_frames", 5) > cfg.get("frames", 90):
        raise ValueError("frames must be at least stable_frames")
    names = set()
    for step in cfg["steps"]:
        name = step.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("each step needs a unique name")
        names.add(name)
        if set(step) - {"kind", "name", "client", "do", "args", "expect", "tolerance"}:
            raise ValueError("unknown step setting in " + name)
        if step.get("kind") == "late_join" and "client" not in step:
            clients += 1
            room_for(clients, " after the late join '%s'" % name)
        elif step.get("kind") != "reconnect" or not 1 <= (index_of(step.get("client")) or 0) <= clients:
            raise ValueError("%s: kind must be late_join (without a client), or reconnect with a client that is connected by then (client1 to client%d)" % (name, clients))
        if not isinstance(step.get("do"), str) or not step["do"].strip() or not isinstance(step.get("args", {}), dict):
            raise ValueError("%s: do must name a server action, and args must be an object" % name)
        expected = step.get("expect")
        if not isinstance(expected, dict) or not expected or any(not k or v is None for k, v in expected.items()):
            raise ValueError("%s: expect must map changed state keys to non-null values" % name)
        if not number(step.get("tolerance", 0)) or step.get("tolerance", 0) < 0:
            raise ValueError("%s: tolerance must be a number of at least 0" % name)


def check_values(step, before, observed):
    """(key, what's wrong) for each expected value that a peer doesn't have, or that didn't change on the server."""
    for key, value in step["expect"].items():
        tol = step.get("tolerance", 0)
        if before.get(key) is None or same(before[key], value, tol):
            yield key, "missing or unchanged server baseline for %s" % key
            continue
        bad = ["%s saw %r" % (peer, state.get(key)) for peer, state in observed.items()
               if not same(state.get(key), value, tol)]
        if bad:
            yield key, "%s expected %r, %s" % (key, value, ", ".join(bad))


def report_multiplayer(records, ids, lines, found):
    for record in records:
        if not record["passed"]:
            step = record["step"]
            found.append(F("multiplayer_" + step["kind"], "fail", "network", "%s at frame %d: %s" % (step["name"], record["frame"], record["reason"]), step["name"]))
    looked = "Checked %d multiplayer step(s) across %d peer(s)." % (len(records), len(ids))
    return {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
            "data": {"steps": records, "player_ids": ids, "lines": lines, "looked_at": looked}}


def report_dedicated(records, lines, found):
    for record in records:
        for reason in record["errors"].values():
            step = record["step"]
            found.append(F("dedicated_" + step["kind"], "fail", "network", step["name"] + " / " + reason, record["client"]))
    looked = "Checked %d dedicated server transition(s)." % len(records)
    return {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
            "data": {"steps": records, "lines": lines, "looked_at": looked}}
