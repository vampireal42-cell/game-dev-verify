"""Shared validation and scoring for GAS prediction batches in PIE and packaged Development games."""
import json
import math
from pathlib import Path
import re


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def prepare(cfg, folder):
    casts = cfg.get("casts")
    if set(cfg) - {"scene", "casts", "sample", "frames", "stable_frames", "tolerance",
                   "connect_timeout", "total_timeout", "fail_on"}:
        raise ValueError("unknown batch option")
    if not re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", cfg.get("scene", "")):
        raise ValueError("scene needs a /Game/ map package")
    if not isinstance(casts, list) or not casts or type(cfg.get("sample", False)) is not bool:
        raise ValueError("expected nonempty casts and optional boolean sample")
    frames, stable = cfg.get("frames", 180), cfg.get("stable_frames", 5)
    if type(frames) is not int or type(stable) is not int or not 1 <= stable <= frames:
        raise ValueError("require integer frames >= stable_frames >= 1")
    tol = cfg.get("tolerance", 0.0001)
    if not number(tol) or tol < 0:
        raise ValueError("invalid tolerance")
    for option in ("connect_timeout", "total_timeout"):
        if not number(cfg.get(option, 1)) or cfg.get(option, 1) <= 0:
            raise ValueError("invalid " + option)
    names, roots, fields, branch = {}, [], set(), []
    for cast in casts:
        name, ability = cast.get("name"), cast.get("ability")
        if set(cast) - {"name", "ability", "parent", "outcome", "predict", "settle"}:
            raise ValueError("unknown cast setting")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("each cast needs a unique name")
        if not isinstance(ability, str) or not ability.startswith("/") or cast.get("outcome") not in ("accept", "reject"):
            raise ValueError("each cast needs a class path and accept or reject")
        if "parent" in cast:
            parent = names.get(cast["parent"])
            if not parent or cast["parent"] not in branch:
                raise ValueError("a child must follow its parent in the current branch")
            branch = branch[:branch.index(cast["parent"]) + 1]
            if parent["outcome"] == "reject" and cast["outcome"] != "reject":
                raise ValueError("a rejected root cannot have accepted children")
        else:
            roots.append(name)
            branch = []
        branch.append(name)
        names[name] = cast
        predict = cast.get("predict")
        if not isinstance(predict, dict) or not predict:
            raise ValueError("predict needs numeric deltas")
        for key, delta in predict.items():
            kind, _, path = key.partition(":")
            if not number(delta) or kind not in ("attribute", "tag", "stacks") or not path.strip():
                raise ValueError("bad field " + key)
            if kind == "attribute" and (path.count(".") != 1 or not all(path.split("."))):
                raise ValueError("use attribute:SetClass.Property")
        if not any(abs(n) > tol for n in predict.values()):
            raise ValueError("a cast must predict a measurable change")
        if "settle" in cast:
            settle = cast["settle"]
            if (cast["outcome"] != "accept" or not isinstance(settle, dict) or settle.keys() != predict.keys()
                    or not all(number(v) for v in settle.values())):
                raise ValueError("settle needs an accepted cast and matching numeric keys")
        fields.update(predict)
    request = {"roots": [names[k]["ability"] for k in roots], "fields": sorted(fields),
               "frames": frames, "stable_frames": stable, "sample": cfg.get("sample", False)}
    (folder / "batch.json").write_text(json.dumps(request), encoding="utf-8")


def complete(folder):
    return all((folder / (peer + ".json.done")).is_file() for peer in ("client", "host"))


def read(folder):
    return {peer: json.loads((folder / (peer + ".json")).read_text(encoding="utf-8")) for peer in ("host", "client")}


def finding(check, reason, node=""):
    return {"check": "gas_batch_" + check, "level": "fail", "fixer": "network", "text": reason, "node": node}

def discrepancy(before, after, deltas, tol):
    for key, delta in deltas.items():
        a, b = before.get(key), after.get(key)
        if not number(a) or not number(b):
            return "missing " + key
        if abs(b - a - delta) > tol:
            return "%s changed by %g, expected %g" % (key, b - a, delta)
    return ""


def judge(cfg, host, client, packaged):
    """Match client activation groups in input order and authoritative commits by key, never by order."""
    if ((host["pid"] != client["pid"]) != packaged or host["player"] != client["player"]
            or not all(type(p["pid"]) is int and p["pid"] > 0 for p in (host, client))):
        return [finding("peer", "process or player identity mismatch")]
    for role, peer in (("host", host), ("client", client)):
        scene = re.sub(r"/UEDPIE_\d+_([^/]+)$", r"/\1", peer["map"])
        if peer["role"] != role or peer["cooked"] != packaged or scene != cfg["scene"]:
            return [finding("peer", role + " reported the wrong role, runtime or level")]
        if len(peer["history"]) != cfg.get("stable_frames", 5):
            return [finding("peer", role + " missing final observations")]
    tol = cfg.get("tolerance", 0.0001)
    zeros = dict.fromkeys((k for cast in cfg["casts"] for k in cast["predict"]), 0)
    problem = discrepancy(host["before"], client["before"], zeros, tol)
    if problem:
        return [finding("baseline", "peers started apart: " + problem)]
    errors, keys, matched = [], {}, set()
    if client.get("early_decision"):
        errors.append(finding("overlap", "a prediction resolved before all inputs were issued"))
    launch, root_key = -1, None
    predicted, final = zeros.copy(), zeros.copy()
    for cast in cfg["casts"]:
        name, ability = cast["name"], cast["ability"]
        child = "parent" in cast
        if not child:
            launch += 1
            root_key = None
        for key, delta in cast["predict"].items():
            predicted[key] += delta
            if cast["outcome"] == "accept":
                final[key] += cast.get("settle", cast["predict"])[key]
        pair = next(((i, e) for i, e in enumerate(client["events"]) if i not in matched
                     and e["launch"] == launch and e["ability"] == ability), None)
        if not pair:
            errors.append(finding("chain" if child else "overlap", name + " did not activate inside its input", name))
            continue
        index, event = pair
        matched.add(index)
        key = event["key"]
        if not number(key) or key <= 0 or key in keys.values():
            errors.append(finding("overlap", name + " has a missing or reused key", name))
            continue
        keys[name] = key
        if not child:
            root_key = key
        if (event["base"] != (root_key if child else 0)
                or event["parent"] != (keys.get(cast["parent"]) if child else 0)):
            errors.append(finding("chain", name + " has the wrong parent or base key", name))
        problem = discrepancy(event["before"], event.get("after", {}), cast["predict"], tol)
        if event["commits"] != 1 or problem:
            errors.append(finding("prediction", name + ": " + (problem or "expected one local commit"), name))
        server = [e for e in host["events"] if e["key"] == key]
        if cast["outcome"] == "reject":
            if server or "rejected" not in event:
                errors.append(finding("rejection", name + " needs explicit rejection and no server activation", name))
        elif ("rejected" in event or "caught_up" not in event or len(server) != 1 or
              server[0]["ability"] != ability or server[0]["commits"] != 1):
            errors.append(finding("decision", name + " needs one matching authoritative commit and catch-up", name))
        else:
            issue = discrepancy(server[0]["before"], server[0].get("after", {}),
                                cast.get("settle", cast["predict"]), tol)
            if issue:
                errors.append(finding("cost", name + ": " + issue, name))
    if len(matched) != len(client["events"]) or any(e["key"] not in keys.values() for e in host["events"]):
        errors.append(finding("unexpected", "unmatched predicted activation"))
    # Avoid reporting the absence of one predicted cost twice.
    if not errors:
        problem = discrepancy(client["before"], client["immediate"], predicted, tol)
        if problem:
            errors.append(finding("overlap", "combined predictions: " + problem))
    for role, peer in (("host", host), ("client", client)):
        for observed in peer["history"]:
            problem = discrepancy(peer["before"], observed, final, tol)
            if problem:
                errors.append(finding("reconciliation", role + ": " + problem, role))
                break
    return errors


def result(cfg, evidence, packaged, errors):
    mode = "packaged" if packaged else "PIE"
    lines, count = [], 0
    if evidence:
        try:
            host, client = evidence["host"], evidence["client"]
            errors.extend(judge(cfg, host, client, packaged))
            for event in client["events"]:
                lines.append("%s key %d, parent %d, base %d, %s" % (
                    event["ability"], event["key"], event["parent"], event["base"],
                    "rejected" if "rejected" in event else "caught up" if "caught_up" in event else "pending"))
            count = len(cfg["casts"])
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            errors.append(finding("peer", "incomplete network evidence: %s" % exc))
    looked = "Checked %d GAS cast(s) in a %s network session." % (count, mode)
    return {"count": count, "findings": errors, "lines": lines, "looked_at": looked,
            "data": {"mode": mode, "evidence": evidence, "casts": cfg.get("casts", []), "lines": lines, "looked_at": looked}}

def run_processes(exe, cfg, folder, logs):
    """Run the actual game binary directly so both child lifetimes belong to this check."""
    import os
    import socket
    import subprocess
    import time

    if not exe.is_file():
        raise ValueError("packaged game executable missing: " + str(exe))
    # Windows staging also provides an outer launcher that would leave the game running on timeout.
    inner = exe.parent / exe.stem / "Binaries" / "Win64" / exe.name
    if inner.is_file():
        exe = inner
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    deadline = time.monotonic() + cfg.get("total_timeout", 120)
    children = {}

    def launch(role, url):
        args = [str(exe), url, "-GVGasBatch", "-unattended", "-nullrhi", "-nosound", "-nosplash",
                "-NoSteam", "-MULTIHOME=127.0.0.1", "-ExecCmds=t.MaxFPS 60",
                "-abslog=" + str(logs / ("gas-batch-" + role + ".log")), "-UserDir=" + str(folder / role)]
        if role == "host":
            args.append("-port=%d" % port)
        children[role] = subprocess.Popen(args, cwd=exe.parent, env=dict(os.environ, GV_GAS_BATCH_DIR=str(folder)),
                                          stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def wait_for(ready, description):
        while not ready():
            for peer, proc in children.items():
                if proc.poll() is not None:
                    raise RuntimeError("%s exited with %d before %s" % (peer, proc.returncode, description))
            if time.monotonic() > deadline:
                raise RuntimeError("timed out waiting for %s. Check Development plugin and %s" % (description, logs))
            time.sleep(0.05)

    try:
        launch("host", cfg["scene"] + "?listen")
        wait_for(lambda: (folder / "listening").exists(), "listen server")
        launch("client", "127.0.0.1:%d" % port)
        wait_for(lambda: complete(folder), "both GAS results")
        evidence = read(folder)
        for peer, proc in children.items():
            if evidence[peer]["pid"] != proc.pid:
                raise RuntimeError("use the game binary in Binaries, not the bootstrap launcher")
        return evidence
    finally:
        for proc in children.values():
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def packaged(project, args):
    import tempfile
    import report

    project = Path(project).resolve()
    logs = project / "Saved" / "Logs"
    logs.mkdir(parents=True, exist_ok=True)
    cfg, evidence, errors = {}, None, []
    try:
        exe = (project / args[args.index("--exe") + 1]).resolve()
        cfg = json.loads((project / args[0]).read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="gv-gas-") as temp:
            path = Path(temp)
            prepare(cfg, path)
            evidence = run_processes(exe, cfg, path, logs)
    except (OSError, ValueError, RuntimeError, IndexError, KeyError, TypeError, AttributeError) as exc:
        errors.append(finding("peer", str(exc)))
        cfg = {}
    return report.finish("gas_batch", result(cfg, evidence, True, errors), cfg,
                         str(project / "reports" / "gv" / "gas_batch.md"))
