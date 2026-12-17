#!/usr/bin/env bash
# One entry point for the game-dev-verify tools. Runs headless, one tool at a time, with a timeout.
#
# Usage: bin/gv.sh [--project DIR] <command> [args...]
#   import                 import assets (refreshes the class cache); run once after pulling
#   load                   load every script, scene and resource          (+ load_all options)
#   changed [REF]          only files changed since REF (default HEAD) and what uses them
#   test                   run test_*.gd under res://tests                (+ --dir, --only)
#   pieces CONFIG          kit piece check                                (+ --only, --out)
#   level CONFIG           level audit                                    (+ --scene, --out)
#   coop CONFIG            co-op smoke: real host + clients on this PC    (+ --clients, --out)
#   perf CONFIG            frame cost, toggles, per-script cost, hitches (+ --scene, --out)
#   scenarios              run scenario scenes with retry, record history (+ --dir, --repeat, --jobs)
#   flaky                  flakiness report from the scenario history     (+ --history, --only)
#   soak CONFIG            long run: leaks, orphans, late hitches         (+ --seconds, --out)
#   anim CONFIG            animation check: held items, feet, loops, pops, tree, rig (+ --only)
#                          (GV_WINDOWED=1 and --sheets: render sheets of each bad clip's worst frame)
#   sheet CONFIG           render sheets: front/side/top with bounds and points (opens a window)
#   map                    project map for agents -> PROJECT_MAP.md        (+ --root, --skip, --out)
#   health [CONFIG]        broken connections and node paths, unused files (+ --changed REF --owner NAME)
#   data CONFIG            data resources: ranges, required, unique, balance table
#   assets CONFIG          models and textures: size, pivot, axis, budgets, collision, credits + AI use
#   ui CONFIG              UI at several sizes: off-screen, cut text, overlap, font px, contrast, focus
#   audio CONFIG           loudness, peaks, missing/unused sounds, buses, 3D range, sounds on cue
#   rpc [CONFIG]           RPC trust audit: any_peer RPCs that never check the sender, object decoding
#   level2d CONFIG         2D level: reach (navmesh or jumps), doors, stuck spawns, budget (+ --scene)
#   tiles CONFIG           TileSets: collision vs what's drawn, invisible walls, bounds, grid
#   anim2d CONFIG          2D animation: sprite frames (sizes, jitter), Skeleton2D clips (feet, pops, loops, held items)
#   fit CONFIG             where each held item should sit in the hand (anim config); --write, --sheets
#   physics CONFIG         bodies falling out of the world, exploding, jittering; thin walls fast things pass
#   save CONFIG            save, reload, compare: values and nodes the game's save loses
#   input [CONFIG]         actions the code asks for but don't exist, unbound, shared keys, no gamepad, no rebinding
#   export [CONFIG]        presets, templates, files the export drops; --build PRESET does a real export
#   a11y CONFIG            colours colour-blind players can't tell apart, subtitle timing, colour-blind views
#   measure                find player bodies, rigs, levels, screens and settings, for setup
#   again [COMMAND]        run the last check (or COMMAND's last run) again, as it ran: fix, then again
#   demo                   (this repository) run every example check, one line each, then the dashboard
#   dashboard              build reports/gv/index.html from every check's last report and the run history
#   shots CONFIG           screenshot regression against baselines (windowed; --accept NAME|all)
#   replay CONFIG          replay recorded input; fail if the route changed (--record NAME, --update)
#   brief FILE             grade a design brief's tagged lines: built / broken / missing / unchecked
#   check                  import + load + test: the full self-check
#   init PRESET            write starting configs into verify/ from presets/PRESET.json (never overwrites;
#                          presets: action-3d, coop-3d, topdown-3d); then the gv-setup skill fills them in
#   install-hook           add a git pre-commit hook that runs the changed-only check (asks nothing)
#   install PROJECT_DIR    copy the addon, this wrapper (as tools/gv.sh) and the skills
#                          (.claude/skills/gv-*) into a Godot project
#
# Environment:
#   GODOT       Godot console executable (default: the 4.7.2 console build under C:/Tools/Godot)
#   GV_TIMEOUT  seconds before a run is stopped (default 600)
#   GV_WINDOWED set to 1 to run with a window (needed for images: sheets, screenshots)
# The addon must be at res://addons/godot_verify in the project.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# The project: --project DIR, else the current folder when it is a Godot project (so gv.sh works from
# PATH, e.g. as a Claude Code plugin's bin/), else the folder above this script (tools/gv.sh, bin/gv.sh).
PROJECT="$HERE"
[ -f "$PWD/project.godot" ] && PROJECT="$PWD"
if [ "${1:-}" = "--project" ]; then
	PROJECT="$(cd "$2" && pwd)"
	shift 2
fi
GODOT="${GODOT:-C:/Tools/Godot/Godot_v4.7.2-stable_win64_console.exe}"

# install needs no Godot: copy the addon, the wrapper and the skills into a project.
if [ "${1:-}" = "install" ]; then
	target="${2:-}"
	if [ -z "$target" ] || [ ! -f "$target/project.godot" ]; then
		echo "usage: bin/gv.sh install PROJECT_DIR   (a folder with a project.godot)" >&2
		exit 2
	fi
	target="$(cd "$target" && pwd)"
	src="$HERE"
	[ -d "$target/addons/godot_verify" ] && echo "replacing addons/godot_verify (was there)"
	rm -rf "$target/addons/godot_verify"
	mkdir -p "$target/addons" "$target/tools" "$target/.claude/skills"
	cp -r "$src/addons/godot_verify" "$target/addons/godot_verify"
	echo "copied addons/godot_verify"
	if [ -f "$target/tools/gv.sh" ] && ! cmp -s "$src/bin/gv.sh" "$target/tools/gv.sh"; then
		cp "$src/bin/gv.sh" "$target/tools/gv.sh.new"
		echo "tools/gv.sh exists and differs: wrote tools/gv.sh.new instead (compare and replace by hand)"
	else
		cp "$src/bin/gv.sh" "$target/tools/gv.sh"
		echo "copied tools/gv.sh"
	fi
	rm -rf "$target/tools/core"
	cp -r "$src/core" "$target/tools/core"
	echo "copied tools/core (dashboard, known findings, accessibility)"
	rm -rf "$target/tools/presets"
	cp -r "$src/presets" "$target/tools/presets"
	echo "copied tools/presets (for gv.sh init)"
	for skill in "$src"/skills/gv-*; do
		name="$(basename "$skill")"
		rm -rf "$target/.claude/skills/$name"
		cp -r "$skill" "$target/.claude/skills/$name"
		echo "copied .claude/skills/$name"
	done
	echo "next: tools/gv.sh import, then tools/gv.sh load --skip res://addons (see the gv-setup skill)"
	exit 0
fi
# init and install-hook need no Godot either.
if [ "${1:-}" = "init" ]; then
	preset="${2:-}"
	# In this repo the presets are in presets/; in a project, install put them next to this script.
	presets="$HERE/presets"
	[ -d "$presets" ] || presets="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/presets"
	file="$presets/$preset.json"
	if [ -z "$preset" ] || [ ! -f "$file" ]; then
		echo "usage: gv.sh init PRESET   (presets: $(cd "$presets" 2>/dev/null && ls *.json | sed 's/.json$//' | tr '\n' ' '))" >&2
		exit 2
	fi
	mkdir -p "$PROJECT/verify"
	python3 - "$file" "$PROJECT/verify" <<'PY' || python - "$file" "$PROJECT/verify" <<'PY2'
import json, os, sys
preset = json.load(open(sys.argv[1]))
for name, config in preset["configs"].items():
    out = os.path.join(sys.argv[2], name + ".json")
    if os.path.exists(out):
        print("kept verify/%s.json (exists)" % name)
        continue
    with open(out, "w", newline="\n") as fh:
        json.dump(config, fh, indent=2)
    print("wrote verify/%s.json" % name)
PY
import json, os, sys
preset = json.load(open(sys.argv[1]))
for name, config in preset["configs"].items():
    out = os.path.join(sys.argv[2], name + ".json")
    if os.path.exists(out):
        print("kept verify/%s.json (exists)" % name)
        continue
    with open(out, "w", newline="\n") as fh:
        json.dump(config, fh, indent=2)
    print("wrote verify/%s.json" % name)
PY2
	echo "next: fill in each file's _todo (the gv-setup skill asks and measures), then run the checks"
	exit 0
fi
if [ "${1:-}" = "install-hook" ]; then
	root="$(git -C "$PROJECT" rev-parse --show-toplevel 2>/dev/null)" || { echo "not a git repository: $PROJECT" >&2; exit 2; }
	hook="$root/.git/hooks/pre-commit"
	if [ -f "$hook" ] && ! cmp -s "$HERE/hooks/pre-commit" "$hook"; then
		cp "$HERE/hooks/pre-commit" "$hook.game-dev-verify"
		echo "a pre-commit hook exists: wrote $hook.game-dev-verify instead (merge by hand)"
	else
		cp "$HERE/hooks/pre-commit" "$hook" && chmod +x "$hook"
		echo "installed $hook (GV_SKIP=1 git commit ... skips it once)"
	fi
	exit 0
fi
TIMEOUT="${GV_TIMEOUT:-600}"
ADDON="res://addons/godot_verify"

if [ ! -f "$GODOT" ] && ! command -v "$GODOT" >/dev/null 2>&1; then
	echo "Godot not found: $GODOT (set GODOT to the console executable)" >&2
	exit 2
fi

# timeout SECONDS CMD...: coreutils timeout, or gtimeout, or perl's alarm (macOS has none of
# coreutils by default). A run stopped by the alarm exits 124 like coreutils.
run_timed() {
	if command -v timeout >/dev/null 2>&1; then timeout "$@"
	elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$@"
	else
		perl -e 'my $s = shift; my $pid = fork(); if ($pid == 0) { exec @ARGV or exit 127 }
			local $SIG{ALRM} = sub { kill "TERM", $pid; sleep 2; kill "KILL", $pid; exit 124 };
			alarm $s; waitpid($pid, 0); exit($? >> 8)' "$@"
	fi
}

# Runs Godot headless with a timeout; drops the engine banner line.
godot() {
	local mode=(--headless)
	[ -n "${GV_WINDOWED:-}" ] && mode=()
	run_timed "$TIMEOUT" "$GODOT" "${mode[@]}" --path "$PROJECT" "$@" 2>&1 | grep -v "^Godot Engine v"
	local status=${PIPESTATUS[0]}
	if [ "$status" -eq 124 ]; then
		echo "STOPPED: no result after ${TIMEOUT}s (GV_TIMEOUT)" >&2
	fi
	return "$status"
}

# need_config NAME ARGS...: stops with a usage line when the first argument (the config) is missing.
need_config() {
	local name="$1"; shift
	if [ $# -lt 1 ]; then
		echo "usage: bin/gv.sh $name CONFIG [options]" >&2
		exit 2
	fi
}

do_import() {
	echo "== Import =="
	local log
	log="$(run_timed "$TIMEOUT" "$GODOT" --headless --path "$PROJECT" --import 2>&1)"
	local status=$?
	if [ $status -ne 0 ] || grep -qE "(^|[^_])ERROR:|SCRIPT ERROR|Parse Error" <<<"$log"; then
		echo "$log"
		echo "IMPORT FAILED (exit $status)" >&2
		return 1
	fi
	echo "ok"
}

command="${1:-}"
[ $# -gt 0 ] && shift
ARGS_TEXT="$*"
# Every check run goes on one line of reports/gv/history.jsonl, for the dashboard's recent-runs strip.
record_history() {
	local rc=$1
	case "$command" in ""|dashboard|import|again|demo|help|-h|--help) return ;; esac
	mkdir -p "$PROJECT/reports/gv" 2>/dev/null || return
	local args_json
	args_json="$(printf '%s' "$ARGS_TEXT" | sed 's/\\/\\\\/g; s/"/\\"/g')"
	printf '{"time": "%s", "command": "%s", "args": "%s", "exit": %d}\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$command" "$args_json" "$rc" \
		>> "$PROJECT/reports/gv/history.jsonl" 2>/dev/null
}
trap 'record_history $?' EXIT
# After a check: known findings (--accept-known, --new) and the trend line, by core/postrun.py from the
# report the check names in reports/gv/.last. Without Python the check's own exit code stands.
CORE="$HERE/core"
[ -d "$CORE" ] || CORE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/core"
PY="$(command -v python3 || command -v python || true)"
rm -f "$PROJECT/reports/gv/.last" 2>/dev/null
postrun() {
	local rc=$1; shift
	case "$command" in test|check|changed|load|scenarios|flaky) rm -f "$PROJECT/reports/gv/.last"; return "$rc" ;; esac
	if [ -f "$PROJECT/reports/gv/.last" ]; then
		if [ -n "$PY" ] && [ -f "$CORE/postrun.py" ]; then
			"$PY" -I "$CORE/postrun.py" "$PROJECT" "$rc" "$@"; return $?
		fi
		case " $* " in *" --new "*|*" --accept-known "*) echo "--new and --accept-known need Python 3 (core/postrun.py)" >&2 ;; esac
		rm -f "$PROJECT/reports/gv/.last"
	fi
	return "$rc"
}
dispatch() {
case "$command" in
	import) do_import ;;
	load) godot "$ADDON/load_check/load_all.tscn" -- "$@" ;;
	changed)
		ref="${1:-HEAD}"
		[ $# -gt 0 ] && shift
		godot "$ADDON/load_check/load_all.tscn" -- --changed "$ref" "$@"
		;;
	test) godot "$ADDON/load_check/run_tests.tscn" -- "$@" ;;
	pieces)
		[ $# -ge 1 ] || { echo "usage: bin/gv.sh pieces CONFIG [--only NAME] [--out FILE]" >&2; exit 2; }
		config="$1"; shift
		godot "$ADDON/piece_check/piece_check.tscn" -- --config "$config" "$@"
		;;
	level)
		[ $# -ge 1 ] || { echo "usage: bin/gv.sh level CONFIG [--scene res://...] [--out FILE]" >&2; exit 2; }
		config="$1"; shift
		godot "$ADDON/level_audit/level_audit.tscn" -- --config "$config" "$@"
		;;
	coop)
		[ $# -ge 1 ] || { echo "usage: bin/gv.sh coop CONFIG [--clients N] [--out FILE]" >&2; exit 2; }
		config="$1"; shift
		godot "$ADDON/coop_smoke/coop_smoke.tscn" -- --config "$config" "$@"
		;;
	perf)
		[ $# -ge 1 ] || { echo "usage: bin/gv.sh perf CONFIG [--scene res://...] [--out FILE]" >&2; exit 2; }
		config="$1"; shift
		# --fixed-fps 60: every frame steps physics once, so frame times compare
		godot --fixed-fps 60 "$ADDON/perf/perf_probe.tscn" -- --config "$config" "$@"
		;;
	scenarios) godot "$ADDON/scenarios/scenarios.tscn" -- "$@" ;;
	flaky) godot "$ADDON/scenarios/flaky.tscn" -- "$@" ;;
	soak)
		[ $# -ge 1 ] || { echo "usage: bin/gv.sh soak CONFIG [--seconds N] [--out FILE]" >&2; exit 2; }
		config="$1"; shift
		godot "$ADDON/soak/soak_probe.tscn" -- --config "$config" "$@"
		;;
	anim) need_config anim "$@"; config="$1"; shift; godot "$ADDON/anim/anim_check.tscn" -- --config "$config" "$@" ;;
	sheet) need_config sheet "$@"; config="$1"; shift; GV_WINDOWED=1 godot "$ADDON/sheet/sheet.tscn" -- --config "$config" "$@" ;;
	map) godot "$ADDON/health/map.tscn" -- "$@" ;;
	health)
		if [ $# -ge 1 ] && [ "${1#-}" = "$1" ]; then config="$1"; shift; set -- --config "$config" "$@"; fi
		godot "$ADDON/health/health.tscn" -- "$@" ;;
	data) need_config data "$@"; config="$1"; shift; godot "$ADDON/health/data_check.tscn" -- --config "$config" "$@" ;;
	assets) need_config assets "$@"; config="$1"; shift; godot "$ADDON/assets/asset_audit.tscn" -- --config "$config" "$@" ;;
	ui) need_config ui "$@"; config="$1"; shift; godot "$ADDON/ui/ui_check.tscn" -- --config "$config" "$@" ;;
	audio) need_config audio "$@"; config="$1"; shift; godot "$ADDON/audio/audio_audit.tscn" -- --config "$config" "$@" ;;
	rpc)
		if [ $# -ge 1 ] && [ "${1#-}" = "$1" ]; then config="$1"; shift; set -- --config "$config" "$@"; fi
		godot "$ADDON/net/rpc_audit.tscn" -- "$@" ;;
	level2d) need_config level2d "$@"; config="$1"; shift; godot "$ADDON/level2d/level_audit_2d.tscn" -- --config "$config" "$@" ;;
	tiles) need_config tiles "$@"; config="$1"; shift; godot "$ADDON/tileset/tileset_check.tscn" -- --config "$config" "$@" ;;
	anim2d) need_config anim2d "$@"; config="$1"; shift; godot "$ADDON/anim2d/anim_check_2d.tscn" -- --config "$config" "$@" ;;
	fit) need_config fit "$@"; config="$1"; shift; godot "$ADDON/anim/grip_fit.tscn" -- --config "$config" "$@" ;;
	physics) need_config physics "$@"; config="$1"; shift; godot "$ADDON/physics/physics_check.tscn" -- --config "$config" "$@" ;;
	save) need_config save "$@"; config="$1"; shift; godot "$ADDON/saveload/save_check.tscn" -- --config "$config" "$@" ;;
	input) if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then c="$1"; shift; set -- --config "$c" "$@"; fi; godot "$ADDON/input/input_check.tscn" -- "$@" ;;
	export) if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then c="$1"; shift; set -- --config "$c" "$@"; fi; godot "$ADDON/export/export_check.tscn" -- "$@" ;;
	a11y) need_config a11y "$@"; config="$1"; shift; "$PY" -I "$CORE/a11y.py" "$PROJECT" "$config" "$@" ;;
	measure) godot "$ADDON/measure/measure.tscn" -- "$@" ;;
	again)
		# Re-run a check exactly as it last ran (from reports/gv/history.jsonl), plus any extra args:
		# the fix-and-recheck loop. "gv.sh again" repeats the last check; "gv.sh again level" the last level run.
		want="${1:-}"; [ $# -gt 0 ] && shift
		last="$(python3 -I - "$PROJECT/reports/gv/history.jsonl" "$want" 2>/dev/null <<'PY' || python -I - "$PROJECT/reports/gv/history.jsonl" "$want" <<'PY2'
import json, sys
want, found = sys.argv[2], None
try:
    for line in open(sys.argv[1], encoding="utf-8"):
        try:
            run = json.loads(line)
        except ValueError:
            continue
        if not want or run.get("command") == want:
            found = run
except OSError:
    pass
if found:
    print(found["command"] + " " + found.get("args", ""))
PY
import json, sys
want, found = sys.argv[2], None
try:
    for line in open(sys.argv[1], encoding="utf-8"):
        try:
            run = json.loads(line)
        except ValueError:
            continue
        if not want or run.get("command") == want:
            found = run
except OSError:
    pass
if found:
    print(found["command"] + " " + found.get("args", ""))
PY2
)"
		[ -n "$last" ] || { echo "nothing to run again${want:+ for $want} (no run in reports/gv/history.jsonl)" >&2; exit 2; }
		echo "again: gv.sh $last $*"
		# shellcheck disable=SC2086  # the stored arguments are space-separated
		exec "${BASH_SOURCE[0]}" --project "$PROJECT" $last "$@"
		;;
	demo)
		# Every example check, one line each, then the dashboard: the first five minutes.
		[ -d "$PROJECT/examples" ] || { echo "demo runs in the game-dev-verify repository (it uses examples/)" >&2; exit 2; }
		for spec in "load --skip res://addons" "level res://examples/level/level.json" "anim res://examples/anim/anim.json" \
			"fit res://examples/fit/fit.json" "ui res://examples/ui/ui.json" "assets res://examples/assets/assets.json" \
			"audio res://examples/audio/audio.json" "level2d res://examples/level2d/platformer.json" \
			"tiles res://examples/tileset/tiles.json" "physics res://examples/physics/physics.json" "save res://examples/save/save.json" \
			"input res://examples/input/input.json" "export res://examples/export/export.json" "a11y res://examples/a11y/a11y.json" "replay res://examples/replay/replay.json" "brief res://examples/brief/brief.md"; do
			out="$("${BASH_SOURCE[0]}" --project "$PROJECT" $spec 2>&1)"
			rc=$?
			first="$(grep -m1 -E '^ *(\[fail\]|fail |BROKEN)' <<<"$out" | sed -E 's/^ +//' | cut -c1-110)"
			case $rc in 0) verdict="pass" ;; 1) verdict="FAIL" ;; *) verdict="not run" ;; esac
			printf '%-8s %-8s %s\n' "${spec%% *}" "$verdict" "$first"
		done
		"${BASH_SOURCE[0]}" --project "$PROJECT" dashboard
		;;
	dashboard)
		core="$HERE/core"
		[ -d "$core" ] || core="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/core"
		python3 -I "$core/dashboard.py" "$PROJECT/reports/gv" 2>/dev/null || python -I "$core/dashboard.py" "$PROJECT/reports/gv" ;;
	shots) need_config shots "$@"; config="$1"; shift; GV_WINDOWED=1 godot "$ADDON/shots/shots.tscn" -- --config "$config" "$@" ;;
	replay) need_config replay "$@"; config="$1"; shift
		# Recording needs a window and a person playing.
		case " $* " in *" --record "*) GV_WINDOWED=1 ;; esac
		godot "$ADDON/replay/replay.tscn" -- --config "$config" "$@" ;;
	brief) [ -n "$1" ] || { echo "usage: gv.sh brief res://docs/brief.md" >&2; exit 2; }; file="$1"; shift; godot "$ADDON/brief/brief.tscn" -- --brief "$file" "$@" ;;
	check)
		do_import || exit 1
		echo "== Load everything =="
		godot "$ADDON/load_check/load_all.tscn" -- "$@" || exit 1
		echo "== Tests =="
		godot "$ADDON/load_check/run_tests.tscn" || exit 1
		for t in "$PROJECT"/tests/core/test_*.py; do
			[ -f "$t" ] || continue
			echo "== Core: $(basename "$t" .py) =="
			python3 -I "$t" 2>&1 | tail -3
			[ "${PIPESTATUS[0]}" -eq 0 ] || exit 1
		done
		if [ -f "$PROJECT/tests/skills/test_skills.py" ]; then
			echo "== Skills =="
			python3 -I "$PROJECT/tests/skills/test_skills.py" 2>&1 | tail -3
			[ "${PIPESTATUS[0]}" -eq 0 ] || exit 1
		fi
		if [ -f "$PROJECT/tests/mcp/test_mcp.py" ]; then
			echo "== MCP server =="
			GV_PROJECT="$PROJECT" GODOT="$GODOT" python3 -I "$PROJECT/tests/mcp/test_mcp.py" 2>&1 | tail -3
			[ "${PIPESTATUS[0]}" -eq 0 ] || exit 1
		fi
		;;
	*)
		sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | grep '^#' | sed 's/^# \{0,1\}//'
		exit 2
		;;
esac
}
dispatch "$@"
postrun $? $ARGS_TEXT
exit $?

