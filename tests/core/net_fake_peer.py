"""A pretend game for test_net_run.py: speaks core/net_run.py's protocol. The "world" is a file every peer reads, which
only the host writes; what a peer changes itself stays its own. "tell" is an RPC that sets "told" on the clients in
args["to"], from frame args["from"] until just before frame args["until"] (frame 0: before they were told to go)."""
import json
import os
import sys
import time

folder, label, step, broken = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
world, own = os.path.join(folder, "world.json"), {}
me = "1" if label == "host" or broken == "twins" else str(int(label[6:]) + 1 + 100 * step)


def put(name, data):
    with open(os.path.join(folder, name + ".new"), "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    for _ in range(100):
        try:
            return os.replace(os.path.join(folder, name + ".new"), os.path.join(folder, name))
        except PermissionError:  # Windows: someone is reading it
            time.sleep(0.005)


def get(path, fallback=None):
    for _ in range(100):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except PermissionError:
            time.sleep(0.005)
        except FileNotFoundError:
            return fallback
    return fallback


def gone():
    if os.path.exists(os.path.join(folder, "stop")):
        sys.exit(0)
    time.sleep(0.003)


def sample(todo):
    state = dict(get(world, {"open": False, "peers": []}), **dict({"told": 0}, **own))
    if broken == "mute" and label != "host":
        state.pop("told")
    ids = ["1"] + state["peers"]
    return {"values": {k: state.get(k) for k in todo["keys"]}, "peers": state["peers"] if label == "host" else [],
            "actor": todo["actor"] and {"authority": label == "host", "replicates": True},
            "roster": {i: {"name": "p", "local": i == me, "pawn": "Hero", "position": [own.get("drift", 0), 0, 0]} for i in ids} if todo["roster"] else None}


if broken == "refuse" and label != "host":
    with open(os.path.join(folder, "error_%s.txt" % label), "w") as fh:
        fh.write("the port is taken")
    sys.exit(2)
if label == "host":
    put("world.json", {"open": False, "peers": []})
else:
    put("hello_" + me, 1)
put("ready_%s.json" % label, {} if broken == "nameless" and label != "host" else {"id": me})
while True:
    if label == "host":  # connections
        now = get(world)
        peers = sorted(n[6:] for n in os.listdir(folder) if n.startswith("hello_") and not n.endswith(".new"))
        if peers != now["peers"]:
            put("world.json", dict(now, peers=peers))
    todo = get(os.path.join(folder, "do_%d.json" % step))
    if todo is None:
        gone()
        continue
    if label in todo["peers"]:
        first = sample(todo)
        put("before_%d_%s.json" % (step, label), first)
        while not os.path.exists(os.path.join(folder, "go_%d" % step)):
            gone()
        action = todo["do"].get(label)
        if broken == "slow" and action:
            time.sleep(0.4)
        if action == "crash":
            sys.exit(3)
        if action == "open":
            put("world.json", dict(get(world), open=True, peers=get(world)["peers"]))
        elif action == "open_own":
            own["open"] = True
        elif action == "drift":
            own["drift"] = 9
        if action:
            put("acted_%d_%s" % (step, label), 1)
        while not all(os.path.exists(os.path.join(folder, "acted_%d_%s" % (step, l))) for l in todo["do"]):
            gone()  # the others hear of it, however slow this computer is
        rows, early = [], []
        for frame in range(todo["frames"] + 1):
            hits = [c for c in todo["args"].get("calls", []) if label in c["to"] and c["from"] <= frame < c.get("until", 10 ** 9)]
            row = sample(todo)
            if hits and "told" in row["values"]:
                row["values"]["told"] = hits[-1]["value"]
            if frame:
                rows.append(row)
            elif row != first:
                early.append(row)
        for call in todo["args"].get("calls", []):
            if label in call["to"] and "until" not in call:
                own["told"] = call["value"]
        out = {"samples": rows[-todo["keep"]:], "early": early, "errors": [], "problem": ""}
        if broken == "short" and label != "host" and todo["do"]:
            out["samples"] = out["samples"][1:]
        if broken == "hollow" and label != "host" and todo["do"]:
            out["samples"][0].pop("values")
        if broken == "garbage" and label != "host" and todo["do"]:
            with open(os.path.join(folder, "state_%d_%s.json" % (step, label)), "w") as fh:
                fh.write('{"samples": [')
        else:
            put("state_%d_%s.json" % (step, label), out)
        if broken == "dies" and label != "host" and todo["do"]:
            sys.exit(5)
        if action == "_gv_leave":
            os.remove(os.path.join(folder, "hello_" + me))
            sys.exit(0)
    step += 1
