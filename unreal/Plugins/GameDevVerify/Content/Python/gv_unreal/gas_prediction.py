"""Exercise LocalPredicted GAS abilities on the owning client of a listen-server PIE session."""
import unreal

from gv_unreal import common, coop, gas, multiplayer, play
from gv_unreal.gameplay import number

EVENTS = ("client_key", "server_key", "server_commits", "caught_up", "rejected")


def validate(cfg):
    if not cfg.get("scene") or not isinstance(cfg.get("steps"), list) or not cfg["steps"]:
        raise ValueError("provide a scene and nonempty steps")
    if set(cfg) - {"scene", "steps", "network", "adapter", "connect_timeout", "total_timeout",
                   "frames", "stable_frames", "fail_on"}:
        raise ValueError("unknown prediction config setting")
    for option in ("connect_timeout", "total_timeout"):
        if not number(cfg.get(option, 1)) or cfg.get(option, 1) <= 0:
            raise ValueError(option + " must be positive")
    net = cfg.get("network", {})
    if not isinstance(net, dict) or any(k not in ("latency_ms", "jitter_ms", "loss") or not number(v)
                                        or v < 0 or (k == "loss" and v > 1) for k, v in net.items()):
        raise ValueError("invalid network settings")
    frames, stable = cfg.get("frames", 90), cfg.get("stable_frames", 5)
    if type(frames) is not int or type(stable) is not int or not 1 <= stable <= frames:
        raise ValueError("require integer frames >= stable_frames >= 1")
    names = set()
    for step in cfg["steps"]:
        name = step.get("name") if isinstance(step, dict) else None
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("each cast needs a unique name")
        names.add(name)
        if set(step) - {"name", "ability", "outcome", "predict", "settle", "tolerance"}:
            raise ValueError("unknown setting in " + name)
        if not isinstance(step.get("ability"), str) or not step["ability"].startswith("/"):
            raise ValueError("ability requires a full class path")
        if step.get("outcome") not in ("accept", "reject"):
            raise ValueError("outcome must be accept or reject")
        predict, tol = step.get("predict"), step.get("tolerance", 0.0001)
        if not number(tol) or tol < 0 or not isinstance(predict, dict) or not predict:
            raise ValueError("expected nonempty predict and nonnegative tolerance")
        for key, delta in predict.items():
            field, _, path = key.partition(":")
            if field not in gas.FIELDS or not path.strip() or not number(delta):
                raise ValueError("predict needs numeric attribute, tag or stacks deltas")
            if field == "attribute" and (path.count(".") != 1 or not all(path.split("."))):
                raise ValueError("use attribute:SetClass.Property")
        if not any(abs(v) > tol for v in predict.values()):
            raise ValueError("at least one prediction must change beyond tolerance")
        if "settle" in step:
            final = step["settle"]
            if (step["outcome"] != "accept" or not isinstance(final, dict) or final.keys() != predict.keys()
                    or not all(number(v) for v in final.values())):
                raise ValueError("settle requires an accepted cast and the same keys as predict")


def compare(before, observed, expected, tolerance):
    problems = []
    for key, delta in expected.items():
        a, b = before.get(key), observed.get(key)
        if not number(a) or not number(b):
            problems.append("missing " + key)
        elif abs((b - a) - delta) > tolerance:
            problems.append("%s changed by %g, expected %g" % (key, b - a, delta))
    return ", ".join(problems)


def prediction_problem(step, before, immediate, events):
    if not events["client_key"]:
        return "no client prediction key for this activation"
    if events["rejected"] or events["caught_up"] or events["server_commits"]:
        return "server decision preceded prediction sample"
    tol = step.get("tolerance", 0.0001)
    unchanged = dict.fromkeys(step["predict"], 0)
    problem = compare(before["host"], immediate["host"], unchanged, tol)
    if problem:
        return "server changed during client activation: " + problem
    return compare(before["client"], immediate["client"], step["predict"], tol)


def decision_problem(step, events):
    if step["outcome"] == "reject":
        if events["server_commits"] or not events["rejected"]:
            return "expected an explicit rejection without a server commit"
    elif (events["rejected"] or not events["caught_up"] or events["server_commits"] != 1
          or not events["client_key"] or events["server_key"] != events["client_key"]):
        return "expected one matching server commit and client catch-up"
    return ""


def settlement_problem(step, before, observed):
    tol = step.get("tolerance", 0.0001)
    zeros = dict.fromkeys(step["predict"], 0)
    final = zeros if step["outcome"] == "reject" else step.get("settle", step["predict"])
    for peer in ("host", "client"):
        issue = compare(before[peer], observed[peer], final, tol)
        if issue:
            return peer + " " + issue
    return compare(observed["host"], observed["client"], zeros, tol)


class Prediction(coop.Session):
    check = "gas_prediction"

    def __init__(self, cfg):
        validate(cfg)
        super().__init__(cfg)
        self.lib = getattr(unreal, "GVAbilityLibrary", None)
        if not self.lib or not hasattr(unreal, "GVPredictionTrace"):
            raise ValueError("run gv-unreal gas_prediction to build and load the GAS editor module")
        self.adapter = common.load_adapter(cfg["adapter"], "gv_prediction_adapter") if cfg.get("adapter") else None
        self.records, self.trace, self.systems = [], None, None
        self.frames = cfg.get("frames", 90)
        self.stable = cfg.get("stable_frames", 5)

    def connected(self, worlds):
        if set(worlds) != set(self.labels) or not super().connected(worlds):
            return False
        self.pid = multiplayer.local_id(worlds["client1"])
        return self.pid is not None and self.pid != multiplayer.local_id(worlds["host"])

    def pawns(self, worlds):
        if set(worlds) != set(self.labels) or multiplayer.local_id(worlds["client1"]) != self.pid:
            raise ValueError("client disconnected or changed player ID")
        gs = unreal.GameplayStatics
        states = gs.get_game_state(worlds["host"]).get_editor_property("player_array")
        server = next((p.get_pawn() for p in states if multiplayer.player_id(p) == self.pid), None)
        client = gs.get_player_pawn(worlds["client1"], 0)
        if not server or not client or server.is_locally_controlled() or not client.is_locally_controlled():
            return None
        return {"host": server, "client": client}

    def sample(self):
        return {peer: {key: gas.read_field(self.lib, system, key) for key in self.step["predict"]}
                for peer, system in self.systems.items()}

    def events(self):
        return {key: self.trace.get_editor_property(key) for key in EVENTS}

    def begin(self, systems):
        self.systems = systems
        before = self.sample()
        tol = self.step.get("tolerance", 0.0001)
        self.waiting = compare(before["host"], before["client"], dict.fromkeys(self.step["predict"], 0), tol)
        if self.waiting:
            return
        self.trace = unreal.GVPredictionTrace.start_cast(systems["client"], systems["host"], self.cls)
        if not self.trace:
            raise ValueError("requires matching replicated LocalPredicted grants on the owning client and server")
        immediate, events = self.sample(), self.events()
        self.frame, self.failure = 0, None
        self.record = {"step": self.step, "before": before, "immediate": immediate, "initial_events": events,
                       "event_frames": {}, "player_id": self.pid,
                       "prediction": prediction_problem(self.step, before, immediate, events)}
        self.stage = "observe"

    def advance(self, worlds, now):
        pawns = self.pawns(worlds)
        if self.stage == "do":
            self.step = self.steps[self.i]
            self.cls = gas.load_class(self.step["ability"])
            self.until = now + self.cfg.get("connect_timeout", 20)
            self.stage, self.waiting = "prepare", "waiting for the owning pawn"
        if self.stage == "prepare":
            if now > self.until:
                return self.end(self.step["name"] + ": " + self.waiting)
            if not pawns:
                return
            if self.adapter:
                self.adapter.setup(pawns["host"])
                self.adapter = None
            self.waiting = "waiting for the replicated ability grant"
        if not pawns:
            return self.end("lost player possession during " + self.step["name"])
        systems = {peer: self.lib.find_system(pawn) for peer, pawn in pawns.items()}
        if self.stage == "prepare":
            if all(system and self.lib.has_ability(system, self.cls) for system in systems.values()):
                self.begin(systems)
            return
        if systems != self.systems:
            return self.end("Ability System Component changed during " + self.step["name"])
        self.frame += 1
        events = self.events()
        for key in ("server_commits", "caught_up", "rejected"):
            if events[key]:
                self.record["event_frames"].setdefault(key, self.frame)
        if self.frame <= self.frames - self.stable:
            return
        observed = self.sample()
        decision = decision_problem(self.step, events)
        issue = settlement_problem(self.step, self.record["before"], observed)
        if self.failure is None and (decision or issue):
            self.failure = (self.frame, decision, issue, observed, events)
        if self.frame < self.frames:
            return
        frame, decision, issue, observed, evidence = self.failure or (self.frame, "", "", observed, events)
        self.record.update(frame=frame, observed=observed, events=evidence)
        outcome = self.step["outcome"]
        if self.record["prediction"]:
            code, reason = "prediction", self.record["prediction"]
        elif decision:
            code, reason = "decision", decision
        elif issue:
            code, reason = ("rollback" if outcome == "reject" else "reconciliation"), issue
        else:
            code, reason = "", ""
        self.record.update(passed=not code, failure=code, reason=reason)
        self.records.append(self.record)
        self.lines.append("%s / key %s: %s" % (self.step["name"], events["client_key"], reason or "passed"))
        self.trace.stop_trace()
        self.trace = None
        self.i += 1
        if self.i == len(self.steps):
            return self.end(None)
        self.stage = "do"

    def report(self, code):
        if self.trace:
            self.trace.stop_trace()
        if hasattr(self, "handle"):
            self.run.read_log()
        found = play.errors_to_findings("gas_prediction_peer", self.run, self.check)
        found.extend(common.finding("gas_prediction_peer", "fail", "network", p) for p in self.problems)
        for record in self.records:
            if not record["passed"]:
                name = record["step"]["name"]
                found.append(common.finding("gas_" + record["failure"], "fail", "network",
                                            name + ": " + record["reason"], name))
        finish(self.cfg, self.records, self.lines, found)


def finish(cfg, records, lines, found):
    looked = "Checked %d predicted cast(s) against the server." % len(records)
    common.finish("gas_prediction", {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
                                     "data": {"steps": records, "lines": lines, "looked_at": looked}}, cfg)
    common.done()


def run(argv):
    try:
        session = Prediction(common.config(argv))
    except Exception as exc:
        return finish({}, [], [], [common.finding("gas_prediction_config", "fail", "code", str(exc))])
    try:
        session.start()
    except Exception as exc:
        session.end("could not start prediction session: %s" % exc)
