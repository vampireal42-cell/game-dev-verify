"""Multiplayer contracts on a listen server and its PIE clients. See docs/unreal.md."""
import json

import unreal

from gv_unreal import common, coop, play, save

# The config rules and the judging are core/net_rules.py's, the same for Godot and Unity.
def validate(cfg):
    common.core("net_rules").validate_multiplayer(cfg)


def matches(actual, expected, tolerance):
    return common.core("play_rules").same(actual, expected, tolerance)


def player_problem(states, ids, tolerance):
    """Match pawns by replicated PlayerState ID. PlayerArray order differs between worlds."""
    return common.core("net_rules").player_problem(states, ids, tolerance)


def problem(step, before, states, ids, settled=True):
    return common.core("net_rules").problem(step, before, states, ids, settled)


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
        # Some things must hold throughout (net_rules.whole_window). Other changes may take time to reach clients.
        settled = self.frame > frames - stable
        if not settled and not common.core("net_rules").whole_window(step):
            return
        states = self.sample(worlds, step)
        reason = problem(step, self.before, states, self.ids, settled)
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
