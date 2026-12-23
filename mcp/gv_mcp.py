#!/usr/bin/env python3
"""game-dev-verify MCP server (stdio, Python standard library only).

Gives any MCP client (Claude Code, other agents) the game-dev-verify checks and eyes on a running game:
  gv               run a game-dev-verify command (load, changed, test, level, anim, ui, audio, ...)
  eyes_start       start a scene with the eyes bridge (headless, or windowed for screenshots)
  eyes             send one command to the running game (tree, get, set, call, input, hold, wait,
                   snapshot, record_start, record_stop, replay)
  eyes_screenshot  a PNG of the main view or a given camera (windowed only)
  eyes_stop        stop the game

Environment: GV_PROJECT (the Godot project folder, default: the current folder), GODOT (the Godot
console executable), GV_TIMEOUT (seconds per gv command, default 600).
Register in Claude Code:  claude mcp add game-dev-verify -- python /path/to/mcp/gv_mcp.py
"""
import base64
import shutil
import json
import os
import socket
import subprocess
import sys
import tempfile
import time


def version():
    """The release this server came with, from the plugin manifest beside it."""
    manifest = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".claude-plugin", "plugin.json")
    try:
        with open(manifest, encoding="utf-8") as fh:
            return json.load(fh)["version"]
    except (OSError, ValueError, KeyError):
        return "unknown"


VERSION = version()
PROJECT = os.path.abspath(os.environ.get("GV_PROJECT", os.getcwd()))
GODOT = os.environ.get("GODOT", "C:/Tools/Godot/Godot_v4.7.2-stable_win64_console.exe")
TIMEOUT = int(os.environ.get("GV_TIMEOUT", "600"))
GV_COMMANDS = ["import", "gameplay", "travel", "ai", "multiplayer", "dedicated", "load", "changed", "test", "pieces", "level", "coop", "perf", "scenarios", "flaky", "soak",
               "anim", "sheet", "map", "health", "data", "assets", "ui", "audio", "rpc", "check"]
EYES_COMMANDS = ["ping", "tree", "get", "set", "call", "input", "hold", "wait", "snapshot", "record_start", "record_stop", "replay"]

TOOLS = [
    {"name": "gv", "description": "Run a game-dev-verify command in the project and return its output (findings, the 'Looked at' line, "
     "and the verdict). Commands: " + ", ".join(GV_COMMANDS) + ". Exit code 0 = passed, 1 = failed, 2 = could not run or nothing checked.",
     "inputSchema": {"type": "object", "properties": {
         "command": {"type": "string", "enum": GV_COMMANDS},
         "args": {"type": "array", "items": {"type": "string"}, "description": "e.g. [\"res://verify/level.json\", \"--out\", \"res://reports/level.md\"]"}},
         "required": ["command"]}},
    {"name": "eyes_start", "description": "Start a scene of the game with the eyes bridge, so you can look at it and drive it. "
     "windowed=true opens a window (needed for screenshots); otherwise it runs headless. Stops any game already started.",
     "inputSchema": {"type": "object", "properties": {
         "scene": {"type": "string", "description": "res:// path; default the main scene"},
         "windowed": {"type": "boolean", "default": False}}}},
    {"name": "eyes", "description": "Send one command to the running game. cmd: " + ", ".join(EYES_COMMANDS) + ". Params by cmd: "
     "tree {path, depth}; get {path, props}; set {path, prop, value}; call {path, method, args}; input {action, pressed} | {key, pressed} | "
     "{mouse_button, pressed, position} | {mouse_motion: [dx, dy]}; hold {action, seconds}; wait {frames|seconds}; snapshot {paths, props}; "
     "record_start {file}; record_stop; replay {file}. Paths are relative to the current scene, or /root/...",
     "inputSchema": {"type": "object", "properties": {
         "cmd": {"type": "string", "enum": EYES_COMMANDS},
         "params": {"type": "object"}}, "required": ["cmd"]}},
    {"name": "eyes_screenshot", "description": "A screenshot of the running game (main view, or the Camera3D or Camera2D at 'camera'). Needs eyes_start with windowed=true.",
     "inputSchema": {"type": "object", "properties": {"camera": {"type": "string"}}}},
    {"name": "eyes_stop", "description": "Stop the game started with eyes_start.", "inputSchema": {"type": "object", "properties": {}}},
]


class Eyes:
    def __init__(self):
        self.proc = None
        self.sock = None
        self.token = ""
        self.buffer = b""
        self.next_id = 1

    def start(self, scene, windowed):
        self.stop()
        info = os.path.join(tempfile.mkdtemp(prefix="gv_eyes_"), "eyes.json")
        args = [GODOT] + ([] if windowed else ["--headless"]) + ["--path", PROJECT, "res://addons/game_dev_verify/eyes/eyes_host.tscn", "--", "--info", info]
        if scene:
            args += ["--scene", scene]
        log = open(info + ".log", "w")
        self.proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        deadline = time.time() + 60
        while time.time() < deadline:
            if os.path.exists(info):
                try:
                    with open(info) as fh:
                        data = json.load(fh)
                    break
                except (OSError, ValueError):
                    pass
            if self.proc.poll() is not None:
                return "the game exited (code %s) before listening; log: %s\n%s" % (self.proc.returncode, info + ".log", _tail(info + ".log"))
            time.sleep(0.2)
        else:
            self.stop()
            return "the game didn't start listening within 60 s; log: " + info + ".log"
        self.token = data["token"]
        self.sock = socket.create_connection(("127.0.0.1", int(data["port"])), timeout=120)
        return "started %s (%s) on port %s; log: %s" % (data.get("scene"), "windowed" if windowed else "headless", data["port"], info + ".log")

    def send(self, cmd, params, timeout=120):
        if self.sock is None:
            raise RuntimeError("no game running: call eyes_start first")
        req = dict(params or {})
        req.update({"token": self.token, "id": self.next_id, "cmd": cmd})
        self.next_id += 1
        self.sock.settimeout(timeout)
        self.sock.sendall((json.dumps(req) + "\n").encode())
        while b"\n" not in self.buffer:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("the game closed the connection")
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        return json.loads(line.decode())

    def stop(self):
        if self.sock is not None:
            try:
                self.send("quit", {}, timeout=5)
            except Exception:
                pass
            self.sock.close()
            self.sock = None
        if self.proc is not None:
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None
        self.buffer = b""


def _tail(path, lines=20):
    try:
        with open(path, errors="replace") as fh:
            return "".join(fh.readlines()[-lines:])
    except OSError:
        return ""


def find_bash():
    """GV_BASH, else a bash that isn't WSL's (on Windows, Git Bash)."""
    if os.environ.get("GV_BASH"):
        return os.environ["GV_BASH"]
    found = shutil.which("bash")
    if os.name != "nt":
        return found or "bash"
    for candidate in [found, r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"]:
        if candidate and os.path.exists(candidate) and "system32" not in candidate.lower() and "windowsapps" not in candidate.lower():
            return candidate
    return "bash"


def wrapper():
    for rel in ("tools/gv.py", "bin/gv.py", "tools/gv.sh", "bin/gv.sh"):
        path = os.path.join(PROJECT, rel)
        if os.path.exists(path):
            return path
    return None


def run_gv(command, args):
    if command not in GV_COMMANDS:
        return "unknown command %s" % command, True
    script = wrapper()
    if script is None:
        return "no tools/gv.py or tools/gv.sh in %s (run gv install first)" % PROJECT, True
    env = dict(os.environ, GODOT=GODOT)
    try:
        # gv.py needs only Python (this one); an older install has just gv.sh, which needs bash.
        launch = [sys.executable, "-I", script] if script.endswith(".py") else [find_bash(), script.replace("\\", "/")]
        done = subprocess.run(launch + [command] + list(args or []), cwd=PROJECT, env=env, capture_output=True,
                              text=True, errors="replace", timeout=TIMEOUT + 30)
    except subprocess.TimeoutExpired:
        return "stopped after %d s" % (TIMEOUT + 30), True
    out = (done.stdout + done.stderr).strip().splitlines()
    text = "\n".join(out[-300:])
    return "exit %d\n%s" % (done.returncode, text), done.returncode not in (0, 1)


EYES = Eyes()


def call_tool(name, args):
    if name == "gv":
        text, error = run_gv(args.get("command", ""), args.get("args", []))
        return {"content": [{"type": "text", "text": text}], "isError": error}
    if name == "eyes_start":
        text = EYES.start(args.get("scene", ""), bool(args.get("windowed", False)))
        return {"content": [{"type": "text", "text": text}], "isError": EYES.sock is None}
    if name == "eyes_stop":
        EYES.stop()
        return {"content": [{"type": "text", "text": "stopped"}], "isError": False}
    try:
        if name == "eyes":
            reply = EYES.send(args.get("cmd", ""), args.get("params", {}))
            return {"content": [{"type": "text", "text": json.dumps(reply.get("result") if reply.get("ok") else reply, indent=1)}],
                    "isError": not reply.get("ok")}
        if name == "eyes_screenshot":
            reply = EYES.send("screenshot", {"camera": args.get("camera", "")})
            if not reply.get("ok"):
                return {"content": [{"type": "text", "text": reply.get("error", "failed")}], "isError": True}
            path = reply["result"]["file"]
            with open(path, "rb") as fh:
                data = base64.b64encode(fh.read()).decode()
            return {"content": [{"type": "image", "data": data, "mimeType": "image/png"},
                                {"type": "text", "text": "saved %s (%sx%s)" % (path, *reply["result"]["size"])}], "isError": False}
    except Exception as exc:  # the game went away, timed out, ...
        return {"content": [{"type": "text", "text": "eyes: %s" % exc}], "isError": True}
    return {"content": [{"type": "text", "text": "unknown tool %s" % name}], "isError": True}


def handle(msg):
    method = msg.get("method")
    if method == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
        return {"protocolVersion": version, "capabilities": {"tools": {}},
                "serverInfo": {"name": "game-dev-verify", "version": VERSION},
                "instructions": "Checks for Godot 4 projects, and eyes on the running game. Every gv result ends with a verdict; "
                                "'nothing checked' is never a pass."}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        params = msg.get("params") or {}
        return call_tool(params.get("name", ""), params.get("arguments") or {})
    if method == "ping":
        return {}
    raise KeyError(method)


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:  # a notification (initialized, cancelled): nothing to answer
            continue
        try:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
        except KeyError:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "method not found: %s" % msg.get("method")}}
        except Exception as exc:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32603, "message": str(exc)}}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()
    EYES.stop()


if __name__ == "__main__":
    main()
