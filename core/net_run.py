"""Plays the multiplayer and dedicated configs with every peer its own process, and judges what they saw
(core/net_rules.py). An engine supplies LAUNCH(peer) -> command line, and a peer that speaks this protocol through
files in the run folder (Godot: net/net_observe.gd; Unity: Runtime/Netcode/NetObserve.cs):
  ready_LABEL.json    {"id": "..."}   written once: the server listens, or the client is connected; its network ID
  error_LABEL.txt     why the peer gave up
  do_N.json           {"peers", "frames", "keep", "do": {LABEL: action}, "args", "keys", "actor", "roster"}
  before_N_LABEL.json one sample, taken before the action
  go_N                every peer has its before: act now
  state_N_LABEL.json  {"samples": the last KEEP of FRAMES samples, "early": the samples taken while waiting for go_N that
                      differ from the before (another peer may have acted already), "errors": [...], "problem": ""}
  stop                end
A sample is {"values": {key: value}, "actor": {"authority", "replicates"}, "roster": {ID: {"name", "local", "pawn",
"position"}}, "peers": [connected client IDs, on the server]}. The action "_gv_leave" disconnects a client for good.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time

import coop_steps
import net_rules
import play_rules
import report as core_report
import udp_relay
from coop_run import free_port

F = core_report.finding


class Stopped(Exception):
    """The session can't go on (a peer died, never connected, or time ran out)."""


class Session:
    def __init__(self, cfg, launch, dedicated):
        self.cfg, self.launch, self.dedicated = cfg, launch, dedicated
        self.dir = tempfile.mkdtemp(prefix="gv-net-")
        self.port = int(cfg.get("port", 0)) or free_port()
        self.procs, self.ids, self.relays, self.n = {}, {}, [], 0
        self.errors, self.lines = [], []
        self.end = time.time() + float(cfg.get("total_timeout", 180))
        self.connect = float(cfg.get("connect_timeout", 30))

    def path(self, name):
        return os.path.join(self.dir, name)

    def read(self, name):
        """A peer's file: a JSON object. Windows can refuse one for a moment after it's written (a virus scanner looks at
        it first)."""
        end = time.time() + 5
        while True:
            try:
                with open(self.path(name), encoding="utf-8") as fh:
                    data = json.load(fh)
                if not isinstance(data, dict):
                    raise ValueError("not an object")
                return data
            except ValueError as exc:  # peers put a file in place whole, so waiting wouldn't help
                raise Stopped("%s can't be read: %s" % (name, exc))
            except PermissionError:
                if time.time() > end:
                    raise
                time.sleep(0.01)

    def write(self, name, data):
        with open(self.path(name + ".tmp"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh)
        os.replace(self.path(name + ".tmp"), self.path(name))

    def start(self, label):
        """Starts one peer. A client that comes back is a new process that remembers nothing."""
        index = net_rules.index_of(label)
        connect = self.port
        if index and self.cfg.get("network"):
            net = self.cfg["network"]
            relay = udp_relay.Relay(self.port, net.get("latency_ms", 0), net.get("jitter_ms", 0), net.get("loss", 0.0), seed=index).start()
            self.relays.append(relay)
            connect = relay.port
        if os.path.exists(self.path("ready_%s.json" % label)):
            os.remove(self.path("ready_%s.json" % label))
        log = self.path("%s_%d.log" % (label, self.n))
        cmd = self.launch({"label": label, "role": "host" if index == 0 else "client", "index": index, "port": self.port, "connect_port": connect,
                           "dir": self.dir, "first": self.n, "log": log, "dedicated": self.dedicated, "room": net_rules.MAX_CLIENTS})
        try:
            self.procs[label] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=os.path.dirname(cmd[0]) or None)
        except OSError as exc:
            raise Stopped("%s can't be started (%s): %s" % (label, cmd[0], exc))

    def wait(self, files, limit, what):
        """Waits until every {label: file} exists, watching that the peers they come from are alive."""
        end = min(time.time() + limit, self.end)
        while True:
            missing = {l: f for l, f in files.items() if not os.path.exists(self.path(f))}
            if not missing:
                return
            for l in missing:
                if self.procs[l].poll() is not None and not os.path.exists(self.path(files[l])):
                    why = "exit code %s" % self.procs[l].returncode
                    if os.path.exists(self.path("error_%s.txt" % l)):
                        with open(self.path("error_%s.txt" % l), encoding="utf-8", errors="replace") as fh:
                            why = fh.read().strip()
                    raise Stopped("%s stopped during %s: %s" % (l, what, why))
            if time.time() > end:
                raise Stopped("%s didn't finish %s in time" % (", ".join(sorted(missing)), what))
            time.sleep(0.01)

    def join(self, label):
        self.start(label)
        self.wait({label: "ready_%s.json" % label}, self.connect, "connecting")
        self.identify(label)

    def identify(self, label):
        key = self.read("ready_%s.json" % label).get("id")
        if not isinstance(key, str) or not key:
            raise Stopped("%s reported no network ID (%r)" % (label, key))
        twin = next((l for l, other in self.ids.items() if other == key and l != label), None)
        if twin:
            raise Stopped("%s and %s have the same network ID: %s" % (twin, label, key))
        self.ids[label] = key

    def watch(self, peers, frames=1, keep=1, name="", do=None, args=None, keys=(), actor=None, roster=False):
        """One command: sample, act, sample every frame. ({label: before}, {label: [the last KEEP samples]}, {label:
        [early samples]})."""
        n, self.n = self.n, self.n + 1
        self.write("do_%d.json" % n, {"peers": list(peers), "frames": frames, "keep": keep, "do": do or {}, "args": args or {}, "keys": sorted(set(keys)),
                                      "actor": actor, "roster": roster})
        what = "step '%s'" % name if name else "connecting"
        limit = frames / 60.0 + float(self.cfg.get("step_timeout", 15))
        self.wait({p: "before_%d_%s.json" % (n, p) for p in peers}, limit, what)
        before = {p: self.sample(p, self.read("before_%d_%s.json" % (n, p)), actor, roster) for p in peers}
        self.write("go_%d" % n, {})
        self.wait({p: "state_%d_%s.json" % (n, p) for p in peers}, limit, what)
        states = {p: self.read("state_%d_%s.json" % (n, p)) for p in peers}
        seen, early = {}, {}
        for p, s in states.items():
            self.errors += ["%s: %s" % (p, e) for e in s.get("errors", [])]
            if s.get("problem"):
                raise Stopped("%s, %s: %s" % (name, p, s["problem"]))
            rows = s.get("samples")
            if not isinstance(rows, list) or len(rows) != keep:
                raise Stopped("%s wrote down %s of the %d frames asked for in %s" % (p, len(rows) if isinstance(rows, list) else "none", keep, what))
            seen[p] = [self.sample(p, row, actor, roster) for row in rows]
            early[p] = [self.sample(p, row, actor, roster) for row in s.get("early") or []]
        return before, seen, early

    @staticmethod
    def sample(peer, row, actor, roster):
        """A sample has every part that was asked for. A key without a value is the rules' business, not this one's."""
        ok = (isinstance(row, dict) and isinstance(row.get("values"), dict) and isinstance(row.get("peers"), list)
              and (not actor or isinstance(row.get("actor"), dict) and {"authority", "replicates"} <= set(row["actor"]))
              and (not roster or isinstance(row.get("roster"), dict)))
        if not ok:
            raise Stopped("%s wrote down an incomplete moment: %.200r" % (peer, row))
        return row

    def until(self, peers, good, what, **watch):
        """Watches a few frames at a time until GOOD(last samples), or connect_timeout."""
        end = min(time.time() + self.connect, self.end)
        while True:
            _, seen, _ = self.watch(peers, frames=3, name=what, **watch)
            last = {p: s[-1] for p, s in seen.items()}
            if good(last):
                return last
            if time.time() > end:
                raise Stopped("%s didn't happen within %g s" % (what, self.connect))

    def open(self, clients):
        self.join("host")
        # All at once: each is a separate program that takes a moment to start.
        names = net_rules.labels(clients)[1:]
        for label in names:
            self.start(label)
        self.wait({l: "ready_%s.json" % l for l in names}, self.connect, "connecting")
        for label in names:
            self.identify(label)
        if self.dedicated:
            self.ids.pop("host")
        self.connected()

    def connected(self):
        want = {self.ids[l] for l in self.ids if l != "host"}
        self.until(["host"], lambda s: set(s["host"]["peers"]) == want, "every client connecting to the host")

    def still_there(self):
        """After the last step nobody waits for a peer any more, so one that died from it would go unnoticed: everyone
        answers once more."""
        self.watch(["host"] + [l for l in self.ids if l != "host"], name="after the last one")

    def close(self, keep):
        open(self.path("stop"), "w").close()
        end = time.time() + 10
        for p in self.procs.values():
            try:
                p.wait(timeout=max(0.1, end - time.time()))
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        for r in self.relays:
            r.stop()
        if not keep:
            shutil.rmtree(self.dir, ignore_errors=True)


def observation(step, sample, ids):
    """What net_rules.problem judges, from a peer's sample."""
    if step["kind"] == "player_sync":
        return sample["roster"]
    key, value = step.get("key"), None
    if key and key.startswith("players."):
        value = coop_steps.dig({"players": {label: (sample["roster"] or {}).get(i) for label, i in ids.items()}}, key)
    elif key:
        value = sample["values"].get(key)
    if step["kind"] == "authority":
        return dict(sample["actor"], value=value)
    return value


def play_multiplayer(s, cfg, records):
    peers = net_rules.labels(cfg.get("clients", 1))
    s.open(len(peers) - 1)
    for step in cfg["steps"]:
        frames, stable = step.get("frames", cfg.get("frames", 90)), step.get("stable_frames", cfg.get("stable_frames", 5))
        key, actor = step.get("key", ""), step.get("actor")
        if actor and actor.startswith("players."):
            actor = "player:" + s.ids[actor[8:]]
        always = net_rules.whole_window(step)
        keep = frames if always else stable
        before, seen, early = s.watch(peers, frames, keep, step["name"], step.get("do"), step.get("args"), [key] if key and not key.startswith("players.") else [],
                                      actor, step["kind"] == "player_sync" or key.startswith("players."))
        before = {p: observation(step, b, s.ids) for p, b in before.items()}
        reason, states, frame = "", {}, 0
        for p, rows in early.items() if always else ():  # frame 0: this peer hadn't been told to go yet
            for row in rows:
                states = dict(before, **{p: observation(step, row, s.ids)})
                reason = reason or net_rules.problem(step, before, states, s.ids, settled=False)
            if reason:
                break
        for k in range(keep if not reason else 0):
            states = {p: observation(step, rows[k], s.ids) for p, rows in seen.items()}
            frame = frames - keep + k + 1
            reason = net_rules.problem(step, before, states, s.ids, settled=frame > frames - stable)
            if reason:
                break
        records.append(dict(step=step, before=before, observed=states, frame=frame, passed=not reason, reason=reason))
        s.lines.append("%s / %s: %s" % (step["name"], step["kind"], reason or "ok"))


def play_dedicated(s, cfg, records):
    s.open(cfg.get("clients", 1))
    frames, stable, players = cfg.get("frames", 90), cfg.get("stable_frames", 5), bool(cfg.get("players"))
    for step in cfg["steps"]:
        name, keys = step["name"], list(step["expect"])
        target = step.get("client", "client%d" % (len(s.ids) + 1))
        record = {"step": step, "client": target, "previous_ids": dict(s.ids)}
        if step["kind"] == "reconnect":
            s.watch([target], name=name, do={target: "_gv_leave"})
            s.ids.pop(target)
            s.connected()
            try:
                s.procs[target].wait(timeout=10)
            except subprocess.TimeoutExpired:
                raise Stopped("%s never closed after leaving" % target)
        record["absent_ids"] = dict(s.ids)
        before, _, _ = s.watch(["host"], name=name, do={"host": step["do"]}, args=step.get("args"), keys=keys)
        record["before"] = before["host"]["values"]
        # The server must have changed before the client joins, or arriving with the right state proves nothing.
        errors, wait = {}, 0
        while True:
            _, now, _ = s.watch(["host"], frames=3, name=name, keys=keys)
            record["before_join"], wait = now["host"][-1]["values"], wait + 3
            errors = dict(net_rules.check_values(step, record["before"], {"host": record["before_join"]}))
            if not errors or wait >= frames:
                break
        observed, rosters = {"host": record["before_join"]}, {}
        if not errors:
            s.join(target)
            s.connected()
            peers = ["host"] + sorted(s.ids)
            _, seen, _ = s.watch(peers, frames, stable, name, keys=keys, roster=players)
            for k in range(stable):
                observed = {p: rows[k]["values"] for p, rows in seen.items()}
                rosters = {p: rows[k]["roster"] for p, rows in seen.items()}
                errors = dict(net_rules.check_values(step, record["before"], observed))
                issue = net_rules.player_problem(rosters, s.ids, 0.1) if players else ""
                if issue:
                    errors["players"] = issue
                if errors:
                    break
        record.update(player_ids=dict(s.ids), rosters=rosters, observed=observed, errors=errors, passed=not errors)
        records.append(record)
        s.lines.append("%s (%s): %s" % (name, target, "; ".join(errors.values()) or "ok"))
        if target not in s.ids:
            raise Stopped("the server didn't change, so %s never joined" % target)


def run(check, project, cfg, launch, out, missing=None, ready=None):
    """CHECK is "multiplayer" or "dedicated". MISSING(cfg, scenes) says which file of the config's isn't there, or "".
    READY() prepares what LAUNCH starts, once the config is known to be good; False when it can't, after saying why.
    Returns the exit code."""
    try:
        (net_rules.validate_multiplayer if check == "multiplayer" else net_rules.validate_dedicated)(cfg)
        why = missing(cfg, play_rules.scenes(cfg)) if missing else ""
        if why:
            raise ValueError(why)
    except ValueError as exc:
        res = {"count": 0, "findings": [F(check + "_config", "fail", "code", str(exc))], "lines": [], "looked_at": "Nothing was played."}
        return core_report.finish(check, res, {}, out)
    if ready and not ready():
        print("%s NOT RUN" % check.upper())
        return 2
    s = Session(cfg, launch, check == "dedicated")
    records, found, t = [], [], time.time()
    try:
        (play_multiplayer if check == "multiplayer" else play_dedicated)(s, cfg, records)
        s.still_there()
    except Stopped as exc:
        found.append(F(check + "_peer", "fail", "network", str(exc)))
    finally:
        failed = bool(found or s.errors or len(records) < len(cfg["steps"]) or any(not r["passed"] for r in records))
        s.close(failed or bool(cfg.get("keep_logs")))
    for text in dict.fromkeys(s.errors):
        found.append(F(check + "_peer", "fail", "network", "%s%s" % (text, " (%d times)" % s.errors.count(text) if s.errors.count(text) > 1 else "")))
    s.lines.append("%.1f s; peer logs: %s" % (time.time() - t, s.dir if failed or cfg.get("keep_logs") else "(removed: it passed)"))
    res = net_rules.report_multiplayer(records, s.ids, s.lines, found) if check == "multiplayer" else net_rules.report_dedicated(records, s.lines, found)
    if not records and found:
        res["count"] = 1  # it ran, and failed: not "nothing checked"
    return core_report.finish(check, res, cfg, out)
