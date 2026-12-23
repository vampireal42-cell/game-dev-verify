"""Tests for the agent skills themselves (skills/*/SKILL.md), not the tools: what a skill tells an agent
to run, read or write must exist, or the agent is sent after something that isn't there.
Runs with the standard library only: python3 tests/skills/test_skills.py (gv.sh check runs it too)."""
import json, os, re, subprocess, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.join(ROOT, "skills")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def skills():
    out = {}
    for name in sorted(os.listdir(SKILLS)):
        path = os.path.join(SKILLS, name, "SKILL.md")
        if os.path.isfile(path):
            out[name] = read(path)
    return out


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    fields = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    return fields


def gv_commands():
    """The commands gv accepts: the tool table and the other commands bin/gv.py handles."""
    text = read(os.path.join(ROOT, "bin", "gv.py"))
    table = text[text.index("TOOLS = {"):text.index("}", text.index("TOOLS = {"))]
    core = text[text.index("CORE_TOOLS = {"):text.index("}", text.index("CORE_TOOLS = {"))]
    return (set(re.findall(r'^    "([a-z0-9-]+)": \(', table, re.M)) | set(re.findall(r'command == "([a-z0-9-]+)"', text))
            | set(re.findall(r'"([a-z0-9]+)": "(?:required|optional)"', core))
            | {c for table in re.findall(r"^(?:PLAYED|NETWORKED) = \{(.*)\}", text, re.M) for c in re.findall(r'"([a-z]+)"', table)})


def addon_source():
    parts = []
    for base, _, files in os.walk(os.path.join(ROOT, "addons", "game_dev_verify")):
        for f in files:
            if f.endswith(".gd"):
                parts.append(read(os.path.join(base, f)))
    for f in os.listdir(os.path.join(ROOT, "mcp")):
        if f.endswith(".py"):
            parts.append(read(os.path.join(ROOT, "mcp", f)))
    # The Unity and Unreal skills' keys are read by their own code and the shared core.
    for folder, ext in (("unity/Packages", ".cs"), ("unreal/Plugins", ".py"), ("core", ".py")):
        for base, _, files in os.walk(os.path.join(ROOT, folder)):
            for f in files:
                if f.endswith(ext):
                    parts.append(read(os.path.join(base, f)))
    return "\n".join(parts)


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.skills = skills()

    def test_there_are_skills(self):
        self.assertGreaterEqual(len(self.skills), 10)

    def test_frontmatter(self):
        for name, text in self.skills.items():
            fm = frontmatter(text)
            self.assertIsNotNone(fm, "%s: no --- frontmatter ---" % name)
            self.assertEqual(fm.get("name"), name, "%s: name in frontmatter must match its folder" % name)
            desc = fm.get("description", "")
            self.assertTrue(40 <= len(desc) <= 1024, "%s: description should say what and when, 40-1024 chars (%d)" % (name, len(desc)))
            self.assertRegex(desc, r"\bUse (when|after|before|to|at|for|whenever)\b", "%s: description should say when to use it" % name)

    def test_gv_commands_exist(self):
        known = gv_commands()
        for name, text in self.skills.items():
            for cmd in re.findall(r"(?:tools|bin)/gv\.sh\s+([a-z0-9-]+)", text):
                self.assertIn(cmd, known, "%s tells the agent to run 'gv.sh %s', which gv.sh doesn't have" % (name, cmd))

    def test_gv_unity_commands_exist(self):
        text = read(os.path.join(ROOT, "bin", "gv-unity.py"))
        usage = text[:text.index('"""', 3)]
        known = set(re.findall(r"^  ([a-z0-9-]+)\b", usage, re.M))
        for name, body in self.skills.items():
            for cmd in re.findall(r"(?:tools|bin)[/\\]gv-unity\.(?:sh|cmd)\s+([a-z0-9-]+)", body):
                self.assertIn(cmd, known, "%s tells the agent to run 'gv-unity %s', which gv-unity doesn't have" % (name, cmd))

    def test_gv_unreal_commands_exist(self):
        text = read(os.path.join(ROOT, "bin", "gv-unreal.py"))
        usage = text[:text.index('"""', 3)]
        known = set(re.findall(r"^  ([a-z0-9-]+)\b", usage, re.M))
        for name, body in self.skills.items():
            for cmd in re.findall(r"(?:tools|bin)[/\\]gv-unreal\.(?:sh|cmd)\s+([a-z0-9-]+)", body):
                self.assertIn(cmd, known, "%s tells the agent to run 'gv-unreal %s', which gv-unreal doesn't have" % (name, cmd))

    def test_referenced_skills_exist(self):
        for name, text in self.skills.items():
            for ref in re.findall(r"(?<![\w/])/(gv[ux]?-[a-z0-9-]+)", text):
                self.assertIn(ref, self.skills, "%s refers to /%s, which isn't a skill" % (name, ref))

    def test_paths_exist(self):
        for name, text in self.skills.items():
            for path in re.findall(r"`(res://(?:examples|addons|tests)/[^`\s|]+)`", text):
                rel = path[len("res://"):].split("::")[0]
                self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), "%s mentions %s, which doesn't exist" % (name, path))
            for path in re.findall(r"`((?:examples|ci|presets|hooks|mcp|docs)/[^`\s]+)`", text):
                self.assertTrue(os.path.exists(os.path.join(ROOT, path)), "%s mentions %s, which doesn't exist" % (name, path))

    def test_config_keys_are_read(self):
        """A key a skill tells the agent to write ("radii": ..., `baseline_clips`) is read by some tool."""
        source = addon_source()
        for name, text in self.skills.items():
            for key in set(re.findall(r'"([a-z][a-z0-9_]{2,})"\s*:', text)):
                self.assertIn('"%s"' % key, source, "%s tells the agent to set \"%s\", which no tool reads" % (name, key))

    def test_presets_mentioned_exist(self):
        presets = {f[:-5] for f in os.listdir(os.path.join(ROOT, "presets")) if f.endswith(".json")}
        for name, text in self.skills.items():
            for preset in re.findall(r"`((?:action|coop|topdown|platformer)-[23]d)`", text):
                self.assertIn(preset, presets, "%s mentions preset %s" % (name, preset))

    def test_every_skill_is_listed_and_routed(self):
        readme = read(os.path.join(ROOT, "docs", "skills.md")) + read(os.path.join(ROOT, "docs", "unity.md")) + read(os.path.join(ROOT, "docs", "unreal.md"))
        for name in self.skills:
            self.assertIn("`%s`" % name, readme, "docs/skills.md (or unity.md, unreal.md) doesn't list %s" % name)
            # Each engine's skills are routed by its own verify skill.
            router = self.skills[name[:4] + "verify" if name.startswith(("gvu-", "gvx-")) else "gv-verify"]
            if name not in ("gv-verify", "gv-setup", "gv-flaky", "gvu-verify", "gvx-verify"):
                self.assertIn("/" + name, router, "the verify skill never sends the agent to /%s" % name)

    def test_no_game_specific_names(self):
        banned = re.compile(r"\b(zoo|zookeeper|keeper|mapblock|tranq)\b", re.I)
        for name, text in self.skills.items():
            self.assertIsNone(banned.search(text), "%s names a specific game: %s" % (name, banned.search(text)))

    def test_rules_every_skill_keeps(self):
        """The two promises that make the checks worth anything: never relax a limit to pass, and a run
        that looked at nothing is not a pass. Every skill that runs a check says so (or defers to gv-verify)."""
        missing = []
        for name, text in self.skills.items():
            if name in ("gv-setup",):
                continue
            runs_checks = re.search(r"(tools|bin)/gv(-unity|-unreal)?\.sh\s+\w+", text) is not None
            if not runs_checks:
                continue
            says_limits = re.search(r"(never|don't|do not)[^.\n]{0,60}(loosen|relax|edit|raise|change)[^.\n]{0,60}(limit|config|threshold|budget)", text, re.I) \
                or re.search(r"(limit|limits)[^.\n]{0,60}(user's call|user's decision|the user decides)", text, re.I)
            if not says_limits:
                missing.append(name)
        self.assertEqual(missing, [], "these skills run checks but never say not to relax limits to pass")

    def test_plugin_manifest_lists_what_exists(self):
        manifest = json.loads(read(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        self.assertEqual(manifest.get("name"), "game-dev-verify")
        hooks = json.loads(read(os.path.join(ROOT, "hooks", "hooks.json")))
        for cmd in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\s\\\\]+)", json.dumps(hooks)):
            self.assertTrue(os.path.exists(os.path.join(ROOT, cmd)), "hooks.json runs %s, which doesn't exist" % cmd)

    def test_mcp_server_starts_from_the_plugin_and_from_a_checkout(self):
        """CLAUDE_PLUGIN_ROOT is only filled in for plugins, so the plugin declares its server in plugin.json and
        .mcp.json (used when the repo itself is open) has a path relative to the repo."""
        manifest = json.loads(read(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        self.assertEqual(manifest["mcpServers"]["game-dev-verify"]["args"], ["${CLAUDE_PLUGIN_ROOT}/mcp/gv_mcp.py"])
        project = json.loads(read(os.path.join(ROOT, ".mcp.json")))["mcpServers"]["game-dev-verify"]
        self.assertNotIn("${", json.dumps(project), ".mcp.json uses a variable that may not be set")
        hello = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
        out = subprocess.run([sys.executable] + project["args"], input=hello, cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(out.stdout)["result"]["serverInfo"]["version"], manifest["version"], out.stderr)

    def test_evals_name_real_skills(self):
        evals = os.path.join(ROOT, "evals")
        cases = [c for c in os.listdir(evals) if os.path.isdir(os.path.join(evals, c)) and c not in ("results", "mocks")]
        self.assertGreaterEqual(len(cases), 5)
        for case in cases:
            self.assertTrue(os.path.isfile(os.path.join(evals, case, "prompt.md")), "%s has no prompt.md" % case)
            graders = os.path.join(evals, case, "graders")
            self.assertTrue(os.listdir(graders), "%s has no graders" % case)
            for g in os.listdir(graders):
                text = read(os.path.join(graders, g))
                self.assertRegex(text, r"^---\ntype: (llm|tool_used|regex|tool_order|file_exists|baseline)\n", "%s/%s" % (case, g))
                for ref in re.findall(r"\)\?(gv-[a-z0-9-]+)", text):
                    self.assertIn(ref, self.skills, "%s/%s expects skill %s" % (case, g, ref))


if __name__ == "__main__":
    unittest.main(verbosity=1)
