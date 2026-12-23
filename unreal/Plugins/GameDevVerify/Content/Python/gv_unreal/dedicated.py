"""Dedicated PIE sessions with server-side changes before a join and during a client's absence."""
import json

import unreal

from gv_unreal import common, coop, multiplayer, play


def validate(cfg):
    common.core("net_rules").validate_dedicated(cfg)


def check_values(step, before, observed):
    return common.core("net_rules").check_values(step, before, observed)


class Dedicated(coop.Session):
    check = "dedicated"
    server = "dedicated server"

    def __init__(self, cfg):
        validate(cfg)
        super().__init__(cfg)
        self.lib = getattr(unreal, "GVDedicatedLibrary", None)
        if self.lib is None:
            raise ValueError("run gv-unreal dedicated to build and load the GameDevVerifyNetwork editor module")
        self.adapter = common.load_adapter(cfg["adapter"], "gv_dedicated_adapter")
        self.slots, self.ids, self.records = {}, {}, []
        self.timeout = cfg.get("connect_timeout", 20)
        self.authority = None

    def configure(self):
        self.set_play(play_net_mode=unreal.PlayNetMode.PIE_CLIENT, play_number_of_clients=self.clients,
                      run_under_one_process=True)

    def peers(self):
        worlds = {}
        for world in unreal.EditorLevelLibrary.get_pie_worlds(True):
            slot = self.lib.get_world_slot(world)
            if slot < 0:
                continue
            if unreal.SystemLibrary.is_dedicated_server(world):
                if "host" in worlds or self.authority is not None and world != self.authority:
                    raise ValueError("dedicated server changed during the session")
                self.authority = worlds["host"] = world
            else:
                worlds[slot] = world
        return worlds

    def snapshot(self, worlds, slots):
        peers = {"host": worlds.get("host")}
        peers.update({name: worlds.get(slot) for name, slot in slots.items()})
        if any(not w or not unreal.GameplayStatics.get_game_state(w) for w in peers.values()):
            return None
        if any(not self.lib.is_connected_client(peers[name]) for name in slots):
            return None
        ids = {name: multiplayer.local_id(peers[name]) for name in slots}
        if None in ids.values() or len(set(ids.values())) != len(ids):
            return None
        if any(name in self.ids and self.ids[name] != key for name, key in ids.items()):
            raise ValueError("an existing client changed player ID")
        states = {name: multiplayer.roster(w) for name, w in peers.items()}
        issue = multiplayer.player_problem(states, ids, 0.1)
        if issue:
            self.issue = issue
            return None
        return ids, states

    def connected(self, worlds):
        if "host" not in worlds or len(worlds) != self.clients + 1:
            return False
        self.slots = dict(zip(self.labels[1:], sorted(set(worlds) - {"host"})))
        ready = self.snapshot(worlds, self.slots)
        if ready:
            self.ids = ready[0]
            return True
        return False

    def state(self, w, peer):
        host = peer == "host"
        values = self.adapter.state(w, "host" if host else "client", 0 if host else int(peer[6:]))
        return json.loads(json.dumps({key: values.get(key) for key in self.step["expect"]}, allow_nan=False))

    def advance(self, worlds, now):
        server = worlds.get("host")
        if server is None:
            return self.end("dedicated server disappeared")
        if self.stage == "do":
            self.step = self.steps[self.i]
            self.target = self.step.get("client", "client%d" % (len(self.slots) + 1))
            self.record = {"step": self.step, "client": self.target, "previous_ids": dict(self.ids)}
            self.until, self.issue = now + self.timeout, ""
            if self.step["kind"] == "reconnect":
                self.ids.pop(self.target)
                unreal.GameplayStatics.open_level(worlds[self.slots[self.target]], self.cfg["scene"], True, "")
            self.stage = "absent"
            return
        if now > self.until:
            return self.end("%s timed out during %s. %s" % (self.step["name"], self.stage, self.issue))
        retained = {name: slot for name, slot in self.slots.items() if name != self.target}
        if any(slot not in worlds or not self.lib.is_connected_client(worlds[slot]) for slot in retained.values()):
            return self.end("an existing client disconnected during " + self.step["name"])
        if self.stage in ("absent", "change"):
            returning = worlds.get(self.slots.get(self.target))
            if self.target in self.slots and (not returning or self.lib.is_connected_client(returning)):
                return
            if set(worlds) != {"host", *self.slots.values()} or not self.snapshot(worlds, retained):
                return
            if self.stage == "absent":
                self.record["absent_ids"] = dict(self.ids)
                self.record["before"] = self.state(server, "host")
                self.adapter.step(server, "host", 0, self.step["do"], self.step.get("args", {}))
                self.stage = "change"
                return
            updated = self.state(server, "host")
            errors = dict(check_values(self.step, self.record["before"], {"host": updated}))
            if errors:
                self.issue = str(errors)
                return
            self.record["before_join"] = updated
            ok = self.lib.reconnect(returning, server) if returning else self.lib.request_late_join(server)
            if not ok:
                return self.end("Unreal rejected " + self.step["name"])
            self.stage, self.until, self.issue = "join", now + self.timeout, ""
            self.frame, self.stable = 0, 0
            return
        if self.target not in self.slots:
            new = set(worlds) - {"host", *self.slots.values()}
            if len(new) != 1:
                return
            self.slots[self.target] = new.pop()
        if set(worlds) != {"host", *self.slots.values()}:
            return
        ready = self.snapshot(worlds, self.slots)
        if not ready:
            self.stable = 0
            return
        self.ids, states = ready
        observed = {"host": self.state(server, "host")}
        observed.update({name: self.state(worlds[slot], name) for name, slot in self.slots.items()})
        errors = dict(check_values(self.step, self.record["before"], observed))
        self.frame += 1
        self.stable = 0 if errors else self.stable + 1
        if self.stable < self.cfg.get("stable_frames", 5):
            if self.frame < self.cfg.get("frames", 90):
                return
            if not errors:
                errors["stability"] = "values did not stay correct for stable_frames"
        self.record.update(player_ids=dict(self.ids), slots=dict(self.slots), rosters=states, observed=observed,
                           errors=errors, frame=self.frame, passed=not errors)
        self.records.append(self.record)
        self.lines.append("%s (%s) at frame %d: %s" % (self.step["name"], self.target, self.frame, errors or "passed"))
        self.i += 1
        self.stage = "do"
        if self.i == len(self.steps):
            self.end(None)

    def report(self, code):
        if hasattr(self, "handle"):
            self.run.read_log()
        found = play.errors_to_findings("dedicated_peer", self.run, self.check)
        found.extend(common.finding("dedicated_peer", "fail", "network", p) for p in self.problems)
        for record in self.records:
            for reason in record["errors"].values():
                step = record["step"]
                found.append(common.finding("dedicated_" + step["kind"], "fail", "network",
                                            step["name"] + " / " + reason, record["client"]))
        finish(self.cfg, self.records, self.lines, found)


def finish(cfg, records, lines, found):
    looked = "Checked %d dedicated server transition(s)." % len(records)
    common.finish("dedicated", {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
                                "data": {"steps": records, "lines": lines, "looked_at": looked}}, cfg)
    common.done()


def run(argv):
    try:
        session = Dedicated(common.config(argv))
    except Exception as exc:
        return finish({}, [], [], [common.finding("dedicated_config", "fail", "code", str(exc))])
    try:
        session.start()
    except Exception as exc:
        session.end("could not start dedicated server: %s" % exc)
