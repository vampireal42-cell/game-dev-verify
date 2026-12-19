"""The co-op smoke test with each player its own process (Unity's built player; see CoopPeer.cs): starts a host and N
clients, lets each client reach the host through a lag relay when "network" is set, hands each step to the peers as
files in a run folder, waits for every peer's report and judges it with core/coop_steps.py (Godot's config).
  coop_peer     a peer didn't start, connect or finish a step; or had engine errors       FAIL
  coop_expect   a step's expectation not met                                              FAIL
  coop_desync   a client's copy of a "same" key differs from the host's                   FAIL
"""
import json
import os
import random
import shutil
import socket
import subprocess
import tempfile
import time

import coop_steps
import report as core_report
import udp_relay

F = core_report.finding


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run(project, cfg, exe, extra_args=(), out_md=None):
    clients = int(cfg.get("clients", 1))
    labels = ["host"] + ["client%d" % (i + 1) for i in range(clients)]
    run_dir = tempfile.mkdtemp(prefix="gv-coop-")
    port = int(cfg.get("port", 0)) or free_port()
    net = cfg.get("network")
    relays, procs, problems, lines = [], {}, [], []
    started = time.time()
    total = float(cfg.get("total_timeout", 120))

    def launch(label, index, connect):
        log = os.path.join(run_dir, "%s.log" % label)
        cmd = [exe, "-batchmode", "-nographics", "-logFile", log, "-gv-coop", run_dir, "-gv-role", "host" if index == 0 else "client",
               "-gv-index", str(index), "-gv-clients", str(clients), "-gv-port", str(port), "-gv-connect-port", str(connect)] + list(extra_args)
        procs[label] = subprocess.Popen(cmd, cwd=os.path.dirname(exe), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def wait_for(names, limit):
        end = min(time.time() + limit, started + total)
        while time.time() < end:
            missing = [n for n in names if not os.path.exists(os.path.join(run_dir, n))]
            if not missing:
                return []
            dead = [l for l, p in procs.items() if p.poll() is not None and l not in stopped]
            if dead and all(not os.path.exists(os.path.join(run_dir, "state_%d_%s.json" % (step_i, l))) for l in dead):
                for l in dead:
                    err = os.path.join(run_dir, "error_%s.txt" % l)
                    if os.path.exists(err):
                        problems.append("%s stopped: %s" % (l, open(err, encoding="utf-8").read().strip()))
                if any(n.endswith("_%s.json" % l) or n == "ready_%s" % l for n in missing for l in dead):
                    return missing
            time.sleep(0.05)
        return [n for n in names if not os.path.exists(os.path.join(run_dir, n))]

    stopped, step_i, i = set(), -1, 0
    try:
        launch("host", 0, port)
        for k in range(1, clients + 1):
            connect = port
            if net:
                r = udp_relay.Relay(port, net.get("latency_ms", 0), net.get("jitter_ms", 0), net.get("loss", 0.0), seed=k).start()
                relays.append(r)
                connect = r.port
            launch("client%d" % k, k, connect)
        missing = wait_for(["ready_%s" % l for l in labels], float(cfg.get("connect_timeout", 30)))
        if missing:
            problems.append("not connected in %s s: %s" % (cfg.get("connect_timeout", 30), ", ".join(m[6:] for m in missing)))
        else:
            lines.append("connected: host + %d client(s) in %.1f s%s" % (clients, time.time() - started, " through lag relays" if net else ""))
            for i, step in enumerate(cfg.get("steps", [])):
                step_i = i
                todo = coop_steps.actions(step, labels)
                text = "".join("%s=%s\n" % (l, a) for l, a in todo.items()) + "wait=%s\n" % step.get("wait", 0.5)
                with open(os.path.join(run_dir, "step_%d.txt.tmp" % i), "w", encoding="utf-8") as fh:
                    fh.write(text)
                os.replace(os.path.join(run_dir, "step_%d.txt.tmp" % i), os.path.join(run_dir, "step_%d.txt" % i))
                live = [l for l in labels if l not in stopped]
                wait_for(["state_%d_%s.json" % (i, l) for l in live], float(step.get("wait", 0.5)) + float(cfg.get("step_timeout", 15)))
                states = {}
                for l in live:
                    path = os.path.join(run_dir, "state_%d_%s.json" % (i, l))
                    if os.path.exists(path):
                        with open(path, encoding="utf-8") as fh:
                            states[l] = json.load(fh)
                for l, a in todo.items():
                    if a == "_gv_leave":
                        stopped.add(l)
                judged = coop_steps.judge(step, states, [l for l in live])
                name = step.get("name", "step %d" % (i + 1))
                problems += ["step '%s': %s" % (name, p) for p in judged["problems"]]
                rtt = [s.get("net", {}).get("rtt_ms") for l, s in states.items() if l != "host" and isinstance(s.get("net"), dict)]
                rtt = [r for r in rtt if r is not None]
                lines.append("%-24s %s%s" % (name, "ok" if not judged["problems"] else "%d problem(s)" % len(judged["problems"]),
                                                "  (rtt %.0f-%.0f ms)" % (min(rtt), max(rtt)) if rtt else ""))
                if time.time() - started > total:
                    problems.append("the smoke ran past total_timeout (%s s)" % total)
                    break
    finally:
        open(os.path.join(run_dir, "stop"), "w").close()
        end = time.time() + 10
        for p in procs.values():
            try:
                p.wait(timeout=max(0.1, end - time.time()))
            except subprocess.TimeoutExpired:
                p.kill()
        for r in relays:
            r.stop()
    keep = bool(cfg.get("keep_logs")) or bool(problems)
    found = [F(coop_steps.finding(p) if not p.startswith("not connected") and " stopped:" not in p else "coop_peer", "fail", "network", p) for p in problems]
    lines.append("%d step(s), %.1f s; peer logs: %s" % (step_i + 1, time.time() - started, run_dir if keep else "(removed: it passed)"))
    if not keep:
        shutil.rmtree(run_dir, ignore_errors=True)
    res = {"count": max(1, step_i + 1), "findings": found, "lines": lines,
           "looked_at": "Looked at %d peer(s) (host + %d client(s)) over %d step(s)." % (clients + 1, clients, step_i + 1)}
    return core_report.finish("coop", res, cfg, out_md or os.path.join(project, "reports", "gv", "coop.md"))
