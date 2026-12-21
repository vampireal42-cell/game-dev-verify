"""The GameDevVerify toolset: game-dev-verify's checks as tools on Unreal's toolset registry, which Unreal's MCP
server (Unreal MCP, ModelContextProtocol) offers to AI agents. Registered by init_unreal.py when the editor starts."""
import glob
import json
import os

import toolset_registry
import unreal

from gv_unreal import common, dispatch, live

ABOUT = {
    "load": "every asset loads, every Blueprint compiles, every map opens (no config)",
    "input": "Enhanced Input: unmapped actions, shared keys, no gamepad, no rebinding (config optional)",
    "assets": "meshes and textures: size, made in metres, lying down, pivot, pixel art, credits",
    "level": "navigation reach to each goal, doors each body fits through, stuck markers, budgets",
    "audio": "loudness, clipping, sound classes, sounds heard everywhere",
    "physics": "bodies falling out of the world, starting overlapped, never resting; thin walls fast bodies pass",
    "shots": "screenshots from each camera against their baselines (options: --accept NAME)",
    "anim": "sequences on the wrong or a missing skeleton, loops that jump",
    "ui": "UMG widgets at several screen sizes: off screen, text cut, overlap, font size, contrast, focus",
    "save": "the game's save and load, round trip: values that don't come back",
    "measure": "what setup needs: maps, characters (size, speeds), markers, cameras, rigs, widgets, input, saves",
    "monkey": "random presses of the project's input actions: Blueprint runtime errors, falling out",
    "determinism": "the same inputs twice: the first frame and actor where the runs differ",
    "replay": "recorded inputs again: errors, actors that end somewhere else (config: a replay file or a list)",
    "bot": "walks to each goal with the real move action: reached, stuck",
    "blueprint": "disconnected execution paths, unreachable custom events and broken Blueprint Interface handlers",
    "ai": "check behavior tree tasks and observe enemy detection, pathfinding, chasing and attacks in PIE",
    "gameplay": "play configured actions and check combat, damage, inventory, interactions and objectives in PIE",
    "startup": "each map opened after an empty one: load time, memory, ~texture memory, the biggest files",
    "perf": "time per frame in play (offscreen rendering included) with random inputs: budget, hitches",
    "soak": "a long play: actors that keep climbing (spawned, never destroyed), memory or frame time growing late",
    "pieces": "kit meshes and Blueprints alone: collision box vs mesh, z-fighting, who fits through, walls, tops, climbs",
    "fit": "where each held item should sit in the hand, searched over every sampled frame (the anim config's characters)",
    "multiplayer": "measure replication, server authority, RPC effects, player synchronisation and desync in PIE",
    "dedicated": "check late joins and reconnects against a live dedicated PIE server",
    "gas": "verify ability activation, costs, cooldowns, effects and gameplay tags",
    "travel": "check map transitions, player possession and persistent state",
    "gas_prediction": "verify client prediction, server confirmation, correction and rollback",
    "gas_batch": "check overlapping GAS casts and prediction chains in PIE or a packaged game",
    "coop": "a listen server and N clients played in the editor: the config's steps, expectations and desync between peers",
    "sheet": "front, side and top views of meshes with bounds, size, bones and named points, in one picture",
}


@unreal.uclass()
class GameDevVerifyToolset(unreal.ToolsetDefinition):
    """game-dev-verify: checks for AI-assisted game development, run inside this editor. Run them after changing
    the project and before saying the work is done. Each returns JSON: exit (0 passed, 1 failed, 2 not run: not a
    pass), findings ({check, level, fixer, text, node}), lines, looked_at, and the report's path. Configs live in
    the project's verify/ folder (list_checks shows them). Never loosen a config limit to make a check pass."""

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)
    @staticmethod
    def list_checks() -> str:
        """The checks run_check takes, what each finds, and the config files in the project's verify/ folder."""
        project = common.project()
        configs = sorted(os.path.relpath(p, project).replace("\\", "/") for p in glob.glob(os.path.join(project, "verify", "**", "*.json"), recursive=True))
        return json.dumps({"checks": [{"check": c, "finds": ABOUT.get(c, "")} for c in dispatch.ALL], "configs": configs,
                           "project": project})

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.EXECUTE)
    @staticmethod
    async def run_check(check: str, config: str = "", options: str = "") -> str:
        """Runs one game-dev-verify check inside this editor and returns its findings as JSON. check: a name from
        list_checks. config: the check's config, a path in the project (e.g. verify/level.json); load and input
        need none. options: extra arguments, e.g. "--accept yard" for shots or "--skip /Game/ThirdParty" for load.
        Refuses while play in editor runs, and for checks that open maps while a map has unsaved changes. The map
        that was open is opened again afterwards. Takes from seconds to a few minutes."""
        return json.dumps(await live.run(check, config, options))

    @toolset_registry.tool_call(mode=unreal.ToolAccessMode.READ)
    @staticmethod
    def read_report(check: str) -> str:
        """The last report a check wrote (reports/gv/CHECK.md), from this editor or from gv-unreal."""
        path = os.path.join(common.project(), "reports", "gv", check + ".md")
        if not os.path.exists(path):
            return "no report yet: run_check %s first" % check
        with open(path, encoding="utf-8") as fh:
            return fh.read()
