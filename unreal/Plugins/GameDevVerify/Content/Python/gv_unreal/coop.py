"""coop CONFIG: the co-op smoke test. The map is played in the editor as a listen server and N clients in one
process, over Unreal's real net driver; the steps of the config (the same format as Godot's) run an action on each
peer through the project's adapter, wait, and check what every peer reports, and that each client's copy matches
the host's.
Config (verify/coop.json):
  {"scene": "/Game/Maps/L_Play", "adapter": "verify/coop_adapter.py", "clients": 2,
   "connect_timeout": 20, "step_timeout": 15, "total_timeout": 120,
   "network": {"latency_ms": 120, "jitter_ms": 20, "loss": 0.02},
   "steps": [{"name": "spawn", "do": {"host": "spawn"}, "wait": 0.5,
              "expect": [{"on": "all", "key": "boxes", "op": "==", "value": 1}], "same": ["box_x"]}]}
The adapter is a Python file in the project with
  def step(world, role, index, action, args)   do one thing on this peer ("host"/"client", 0 = host, 1..N clients)
  def state(world, role, index) -> dict         what this peer sees now (JSON-friendly)
Each client's state also gets "net": {"rtt_ms"} from its PlayerState's ping.
  coop_peer      a peer never connected or never finished a step, or had engine errors       FAIL
  coop_expect    a step's expectation not met                                               FAIL
  coop_desync    a client's copy of a "same" key differs from the host's                    FAIL
Bandwidth budgets ("max_kbps") are Godot's only: Unreal's Python can't read a net connection's traffic.
"""
import time

import unreal

from gv_unreal import common, play


def pie_worlds():
    try:
        return list(unreal.EditorLevelLibrary.get_pie_worlds(False))
    except Exception:  # noqa: BLE001
        return []


def label_worlds(worlds):
    """{label: world}: the listen server is the host; clients in the order the editor made them."""
    host = [w for w in worlds if unreal.SystemLibrary.is_server(w)]
    clients = sorted([w for w in worlds if w not in host], key=lambda w: w.get_path_name())
    out = {}
    if host:
        out["host"] = host[0]
    for i, w in enumerate(clients):
        out["client%d" % (i + 1)] = w
    return out


SETTLE = 5.0  # seconds a client's player list may take after everyone joined; a game that never fills it goes on


def ping(world):
    try:
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        ps = pc.get_editor_property("player_state") if pc else None
        return round(float(ps.get_ping_in_milliseconds()), 1) if ps else None
    except Exception:  # noqa: BLE001
        return None


class Session:
    """Shared network play lifecycle. Subclasses advance their own checks after connection."""

    check = "coop"
    server = "listen server"

    def __init__(self, cfg):
        self.cfg = cfg
        self.clients = int(cfg.get("clients", 1))
        self.labels = ["host"] + ["client%d" % (i + 1) for i in range(self.clients)]
        self.steps = list(cfg.get("steps", []))
        self.problems, self.lines = [], []
        self.stage, self.i, self.until = "start", 0, 0.0
        self.started = time.time()
        self.settings = unreal.get_default_object(unreal.LevelEditorPlaySettings)
        self.saved = {}
        self.run = play.Run(cfg.get("scene", ""), 1, [])
        self.errors_seen = 0
        self.joined = 0.0

    def set_play(self, **values):
        for k, v in values.items():
            try:
                self.saved.setdefault(k, self.settings.get_editor_property(k))
                self.settings.set_editor_property(k, v)
            except Exception as e:  # noqa: BLE001
                unreal.log_warning("GV| play setting %s: %s" % (k, e))

    def configure(self):
        self.set_play(play_net_mode=unreal.PlayNetMode.PIE_LISTEN_SERVER, play_number_of_clients=self.clients + 1,
                      run_under_one_process=True)

    def start(self):
        scene = self.cfg.get("scene", "")
        if not unreal.EditorAssetLibrary.does_asset_exist(scene):
            return self.end("map not found: %s" % scene)
        if not play.editor().load_level(scene):
            return self.end("could not open map: %s" % scene)
        self.configure()

        net = self.cfg.get("network", {})
        for cmd, v in (("NetEmulation.PktLag", net.get("latency_ms")), ("NetEmulation.PktLagVariance", net.get("jitter_ms")),
                       ("NetEmulation.PktLoss", None if net.get("loss") is None else round(float(net["loss"]) * 100))):
            if v is not None:
                unreal.SystemLibrary.execute_console_command(unreal.EditorLevelLibrary.get_editor_world(), "%s %s" % (cmd, v))
        self.run.mark_log()
        play.editor().editor_request_begin_play()
        self.stage, self.until = "connect", time.time() + float(self.cfg.get("connect_timeout", 20))
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def peers(self):
        return label_worlds(pie_worlds())

    def connected(self, worlds):
        if len(worlds) < self.clients + 1:
            return False
        for label, w in worlds.items():
            if unreal.GameplayStatics.get_player_controller(w, 0) is None:
                return False
        gs = unreal.GameplayStatics.get_game_state(worlds["host"]) if "host" in worlds else None
        return gs is not None and len(list(gs.get_editor_property("player_array"))) >= self.clients + 1

    def settled(self, worlds):
        """Whether every client's own list of players is complete. It arrives after the host's, later still on a
        network that loses packets, so a first step judged before it would blame the game for our haste."""
        def players(world):
            gs = unreal.GameplayStatics.get_game_state(world)
            return len(list(gs.get_editor_property("player_array"))) if gs else 0

        everyone = players(worlds["host"])  # a dedicated server has no player of its own
        return all(players(w) >= everyone for label, w in worlds.items() if label != "host")

    def tick(self, _dt):
        try:
            now = time.time()
            if now - self.started > float(self.cfg.get("total_timeout", 120)):
                return self.end("the session ran past total_timeout (%s s)" % self.cfg.get("total_timeout", 120))
            worlds = self.peers()
            if self.stage == "connect":
                if self.connected(worlds):
                    self.joined = self.joined or now
                    if not self.settled(worlds) and now < self.joined + SETTLE:
                        return
                    self.lines.append("connected: %s + %d client(s) in %.1f s" % (self.server, self.clients, now - self.started))
                    self.stage = "do"
                elif now > self.until:
                    have = len(worlds)
                    return self.end("%d of %d worlds present but %s failed to connect in %s s" % (
                        have, self.clients + 1, self.server, self.cfg.get("connect_timeout", 20)), code=self.check + "_peer")
                return
            self.advance(worlds, now)
        except Exception as e:  # noqa: BLE001 - reported, and the editor still stops
            self.end("the session stopped: %s" % e)

    def end(self, problem, code=None):
        if getattr(self, "ended", False):
            return
        self.ended = True
        if problem:
            self.problems.append(problem)
            unreal.log_warning("GV| %s: %s" % (self.check, problem))
        try:
            unreal.unregister_slate_post_tick_callback(self.handle)
        except Exception:  # noqa: BLE001
            pass
        if self.cfg.get("network"):  # back to no emulation, while the play worlds still stand
            host = self.peers().get("host")
            for cmd in ("NetEmulation.PktLag 0", "NetEmulation.PktLagVariance 0", "NetEmulation.PktLoss 0"):
                try:
                    unreal.SystemLibrary.execute_console_command(host, cmd)
                except Exception:  # noqa: BLE001
                    pass
        try:
            play.editor().editor_request_end_play()
        except Exception:  # noqa: BLE001
            pass
        for k, v in self.saved.items():
            try:
                self.settings.set_editor_property(k, v)
            except Exception:  # noqa: BLE001
                pass
        self.report(code)


class Coop(Session):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.adapter = common.load_adapter(cfg.get("adapter", "verify/coop_adapter.py"), "gv_coop_adapter")

    def states(self, worlds):
        out = {}
        self.run.read_log()
        new = len(self.run.errors) - self.errors_seen
        self.errors_seen = len(self.run.errors)
        for label, w in worlds.items():
            index = 0 if label == "host" else int(label[6:])
            try:
                s = dict(self.adapter.state(w, "host" if label == "host" else "client", index) or {})
            except Exception as e:  # noqa: BLE001
                self.problems.append("%s: the adapter's state() failed: %s" % (label, e))
                continue
            if label != "host":
                s.setdefault("net", {})["rtt_ms"] = ping(w)
            if label == "host" and new > 0:
                s["engine_errors"] = new
            out[label] = s
        return out

    def advance(self, worlds, now):
        if self.stage == "do":
            if self.i >= len(self.steps):
                return self.end(None)
            step = self.steps[self.i]
            todo = common.core("coop_steps").actions(step, self.labels)
            for label in self.labels:  # the host first, as on Godot
                if label in todo and label in worlds:
                    index = 0 if label == "host" else int(label[6:])
                    try:
                        self.adapter.step(worlds[label], "host" if label == "host" else "client", index, todo[label], step.get("args", {}))
                    except Exception as e:  # noqa: BLE001
                        self.problems.append("step '%s': %s's action '%s' failed: %s" % (step.get("name", self.i), label, todo[label], e))
            self.stage, self.until = "wait", now + float(step.get("wait", 0.5))
            return
        if self.stage == "wait" and now >= self.until:
            step = self.steps[self.i]
            states = self.states(worlds)
            judged = common.core("coop_steps").judge(step, states, self.labels)
            name = step.get("name", "step %d" % (self.i + 1))
            for p in judged["problems"]:
                self.problems.append("step '%s': %s" % (name, p))
            rtts = [states[l].get("net", {}).get("rtt_ms") for l in states if l != "host"]
            rtt = [r for r in rtts if r is not None]
            self.lines.append("%-24s %s%s" % (name, "ok" if not judged["problems"] else "%d problem(s)" % len(judged["problems"]),
                                              "  (rtt %.0f-%.0f ms)" % (min(rtt), max(rtt)) if rtt else ""))
            self.i += 1
            self.stage = "do"

    def report(self, code):
        steps = common.core("coop_steps")
        found = [common.finding(code or steps.finding(p), "fail", "network", p) for p in self.problems]
        self.lines.append("%d step(s), %.1f s" % (self.i, time.time() - self.started))
        play.finish("coop", max(1, self.i), found, self.lines,
                    "Looked at %d peer(s) (host + %d client(s)) over %d step(s)." % (self.clients + 1, self.clients, self.i), self.cfg)


def run(argv):
    Coop(common.config(argv)).start()
