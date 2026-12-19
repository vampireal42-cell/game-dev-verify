"""The RPC audit for Unity and Unreal (Godot's is net/ in the addon): network trust mistakes, read from the code
as text (nothing runs).

Unity (Netcode for GameObjects, Mirror)
  rpc_sender   an RPC any client may call ([Rpc] with the default InvokePermission.Everyone,
               [ServerRpc(RequireOwnership = false)], Mirror's [Command(requiresAuthority = false)]) that never
               asks who sent it (SenderClientId, Mirror's sender connection): a cheat can call it for anyone   WARN
  rpc_param    an RPC taking a GameObject, Component or other object: data a client picks; send an id         WARN
  rpc_objects  BinaryFormatter, or Json.NET TypeNameHandling other than None: the sender picks the types the
               host builds (remote code risk)                                                                FAIL
Unreal (C++)
  rpc_validate a Server RPC without WithValidation: the owning client's values are used as sent               WARN
  rpc_param    a Server RPC taking a UObject or actor pointer, or a class: a client picks which one           WARN
  Blueprint events set to Run on Server are not read (they're binary): check them in the editor.
Config (verify/rpc.json, all optional): {"skip": ["Assets/ThirdParty"], "trusted": ["PingRpc"]}.
"""
import glob
import os
import re

import report as core_report

F = core_report.finding

OBJECT_TYPES = {"GameObject", "Transform", "Component", "MonoBehaviour", "Object", "UnityEngine.Object", "object",
                "NetworkIdentity", "NetworkBehaviour", "ScriptableObject", "Rigidbody"}


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def rel(project, path):
    return os.path.relpath(path, project).replace(os.sep, "/")


def strip_comments(code):
    """Comments and string contents blanked, keeping line numbers and offsets."""
    def blank(m):
        return re.sub(r"[^\n]", " ", m.group(0))
    code = re.sub(r"/\*.*?\*/", blank, code, flags=re.S)
    code = re.sub(r"//[^\n]*", blank, code)
    return code


def body_after(code, at):
    """The method body starting at or after offset `at`: the text inside its braces, or an => expression."""
    brace, arrow, semi = code.find("{", at), code.find("=>", at), code.find(";", at)
    if arrow >= 0 and (brace < 0 or arrow < brace) and (semi < 0 or arrow < semi):
        end = code.find(";", arrow)
        return code[arrow:end if end >= 0 else len(code)]
    if brace < 0 or (0 <= semi < brace):
        return ""
    depth = 0
    for i in range(brace, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return code[brace:i + 1]
    return code[brace:]


def params(sig):
    """[(type, name)] of a parameter list."""
    out = []
    depth, cur = 0, ""
    for ch in sig:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    result = []
    for p in out:
        p = p.split("=")[0].strip()
        p = re.sub(r"^(in|ref|out|params|const)\s+", "", p)
        words = p.rsplit(None, 1)
        if len(words) == 2:
            result.append((words[0].strip(), words[1].strip()))
    return result


# ---------------------------------------------------------------- Unity

ATTR = re.compile(r"\[\s*(Rpc|ServerRpc|Command)\b\s*(\([^\]]*\))?\s*\]")
METHOD = re.compile(r"\s*(?:\[[^\]]*\]\s*)*(?:(?:public|private|protected|internal|static|virtual|override|async)\s+)*"
                    r"[\w<>\[\],.? ]+?\s+(\w+)\s*\(([^)]*)\)")


def any_peer(kind, args):
    a = re.sub(r"\s", "", args or "")
    if kind == "Rpc":
        return not re.search(r"InvokePermission=RpcInvokePermission\.(Owner|Server)|RequireOwnership=true", a)
    if kind == "ServerRpc":
        return "RequireOwnership=false" in a
    return "requiresAuthority=false" in a  # Mirror Command


def unity(project, config):
    skip = [s.rstrip("/") for s in config.get("skip", [])]
    trusted = set(config.get("trusted", []))
    files = sorted(f for f in glob.glob(os.path.join(project, "Assets", "**", "*.cs"), recursive=True)
                   if not any(rel(project, f).startswith(s) for s in skip))
    found, rpcs, open_ = [], 0, 0
    for f in files:
        path = rel(project, f)
        code = strip_comments(read(f))
        for m in re.finditer(r"\bBinaryFormatter\b|TypeNameHandling\s*\.\s*(All|Auto|Objects|Arrays)\b", code):
            line = code.count("\n", 0, m.start()) + 1
            what = "BinaryFormatter" if m.group(0).startswith("Binary") else "TypeNameHandling." + m.group(1)
            found.append(F("rpc_objects", "fail", "network",
                           "%s:%d uses %s: whoever wrote the data picks the types it builds (remote code risk); use a plain serializer with fixed types" % (path, line, what), path))
        for m in ATTR.finditer(code):
            mm = METHOD.match(code, m.end())
            if not mm:
                continue
            rpcs += 1
            kind, name, sig = m.group(1), mm.group(1), mm.group(2)
            if not any_peer(kind, m.group(2)):
                continue
            open_ += 1
            line = code.count("\n", 0, mm.start(1)) + 1
            where = "%s:%d %s()" % (path, line, name)
            body = body_after(code, mm.end())
            if name not in trusted and not re.search(r"SenderClientId|connectionToClient|NetworkConnection", sig + body):
                ask = "rpcParams.Receive.SenderClientId" if kind != "Command" else "a NetworkConnectionToClient sender parameter"
                found.append(F("rpc_sender", "warn", "network", "%s: any client can call it and it never checks who sent it (%s)" % (where, ask), path))
            for typ, pname in params(sig):
                if typ.split(".")[-1] in OBJECT_TYPES or typ in OBJECT_TYPES:
                    found.append(F("rpc_param", "warn", "network",
                                   "%s takes %s %s from any client: send an id or plain data, and look the object up on the receiver" % (where, typ, pname), path))
    lines = ["%d script(s), %d RPC(s), %d callable by any client" % (len(files), rpcs, open_)]
    return {"count": len(files), "findings": found, "lines": lines,
            "looked_at": "Looked at %d script(s): %d RPC(s), %d callable by any client." % (len(files), rpcs, open_)}


# ---------------------------------------------------------------- Unreal

UFUNC = re.compile(r"UFUNCTION\s*\(([^)]*)\)\s*(?:virtual\s+)?[\w:<>*&\s]+?\s+(\w+)\s*\(([^)]*)\)")
UE_OBJECT = re.compile(r"\b(U\w+|A\w+)\s*\*|TSubclassOf\s*<|TSoftObjectPtr\s*<|TObjectPtr\s*<|TWeakObjectPtr\s*<|UClass\b")


def unreal(project, config):
    skip = [s.rstrip("/") for s in config.get("skip", [])]
    trusted = set(config.get("trusted", []))
    files = sorted(f for f in glob.glob(os.path.join(project, "Source", "**", "*.h"), recursive=True)
                   if not any(rel(project, f).startswith(s) for s in skip))
    found, rpcs, server = [], 0, 0
    for f in files:
        path = rel(project, f)
        code = strip_comments(read(f))
        for m in UFUNC.finditer(code):
            spec = [w.strip() for w in m.group(1).split(",")]
            if not any(w in ("Server", "Client", "NetMulticast") for w in spec):
                continue
            rpcs += 1
            if "Server" not in spec:
                continue
            server += 1
            name, sig = m.group(2), m.group(3)
            line = code.count("\n", 0, m.start(2)) + 1
            where = "%s:%d %s()" % (path, line, name)
            if "WithValidation" not in spec and name not in trusted:
                found.append(F("rpc_validate", "warn", "network",
                               "%s: a Server RPC without WithValidation: the owning client's values are used as sent; add WithValidation and a %s_Validate that rejects bad input" % (where, name), path))
            for p in [s.strip() for s in sig.split(",") if s.strip()]:
                if UE_OBJECT.search(p):
                    found.append(F("rpc_param", "warn", "network",
                                   "%s takes %s from the client: it picks which object; check it on the server (owned by this player? in reach?) or send an id" % (where, p.split("=")[0].strip()), path))
    lines = ["%d header(s), %d RPC(s), %d Server RPC(s); Blueprint Run on Server events are not read" % (len(files), rpcs, server)]
    return {"count": len(files), "findings": found, "lines": lines,
            "looked_at": "Looked at %d C++ header(s): %d RPC(s), %d run on the server. Blueprint events are not read." % (len(files), rpcs, server)}


def main(project, engine, config_path=None):
    import json
    config = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    res = unity(project, config) if engine == "unity" else unreal(project, config)
    return core_report.finish("rpc", res, config, os.path.join(project, "reports", "gv", "rpc.md"))
