"""End-to-end test of mcp/gv_mcp.py: speaks MCP over stdio to the server, which starts the eyes demo
headless and runs a gv command. Run: python -I tests/mcp/test_mcp.py (needs GODOT, or the default path)."""
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class McpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, GV_PROJECT=ROOT, GV_TIMEOUT="120")
        cls.proc = subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "mcp", "gv_mcp.py")], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, text=True, env=env, cwd=ROOT)
        cls.next = 1

    @classmethod
    def tearDownClass(cls):
        cls.proc.stdin.close()
        cls.proc.wait(timeout=30)

    def rpc(self, method, params=None):
        msg = {"jsonrpc": "2.0", "id": McpTest.next, "method": method, "params": params or {}}
        McpTest.next += 1
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        reply = json.loads(self.proc.stdout.readline())
        self.assertEqual(reply["id"], msg["id"])
        return reply

    def call(self, name, arguments):
        return self.rpc("tools/call", {"name": name, "arguments": arguments})["result"]

    def test_1_handshake_and_tools(self):
        init = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test"}})["result"]
        self.assertEqual(init["serverInfo"]["name"], "game-dev-verify")
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        names = [t["name"] for t in self.rpc("tools/list")["result"]["tools"]]
        for expected in ["gv", "eyes_start", "eyes", "eyes_screenshot", "eyes_stop"]:
            self.assertIn(expected, names)
        self.assertIn("error", self.rpc("no/such/method"))

    def test_2_eyes_drive_the_demo(self):
        started = self.call("eyes_start", {"scene": "res://examples/eyes/eyes_demo.tscn"})
        self.assertFalse(started["isError"], started)
        ping = json.loads(self.call("eyes", {"cmd": "ping"})["content"][0]["text"])
        self.assertTrue(ping["scene"].endswith("eyes_demo.tscn"))
        self.assertFalse(self.call("eyes", {"cmd": "hold", "params": {"action": "ui_right", "seconds": 0.4}})["isError"])
        snap = json.loads(self.call("eyes", {"cmd": "snapshot", "params": {"paths": ["Mover"]}})["content"][0]["text"])
        self.assertGreater(snap["Mover"]["position"][0], 0.5, snap)
        shot = self.call("eyes_screenshot", {})
        self.assertTrue(shot["isError"])
        self.assertIn("headless", shot["content"][0]["text"])
        bad = self.call("eyes", {"cmd": "get", "params": {"path": "Nope", "props": ["position"]}})
        self.assertTrue(bad["isError"])
        self.assertFalse(self.call("eyes_stop", {})["isError"])

    def test_3_gv_command(self):
        result = self.call("gv", {"command": "rpc", "args": ["--out", "res://reports/mcp_rpc.md"]})
        text = result["content"][0]["text"]
        self.assertIn("Looked at", text)
        self.assertTrue(text.startswith("exit 0") or text.startswith("exit 1"), text[:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
