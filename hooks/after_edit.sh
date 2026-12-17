#!/usr/bin/env bash
# Claude Code PostToolUse hook: after an agent edits a .gd/.tscn/.tres/.gdshader file in a Godot project
# that has game-dev-verify installed, run the fast changed-only load check (time-boxed) and, if it fails,
# tell the agent what broke (exit 2 shows stderr to it). Quiet when it passes or can't run.
# Off switches: GV_HOOK=off, or a .gv-no-hook file in the project.
[ "${GV_HOOK:-}" = "off" ] && exit 0
input="$(cat)"
file="$(printf '%s' "$input" | sed -n 's/.*"file_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1 | sed 's#\\\\#/#g')"
case "$file" in
	*.gd|*.tscn|*.tres|*.gdshader) ;;
	*) exit 0 ;;
esac
case "$file" in
	*/.godot/*|*/addons/game_dev_verify/*) exit 0 ;;
esac
dir="$(dirname "$file")"
while [ -n "$dir" ] && [ "$dir" != "/" ] && [ "$dir" != "." ] && [ ! -f "$dir/project.godot" ]; do
	parent="$(dirname "$dir")"
	[ "$parent" = "$dir" ] && break
	dir="$parent"
done
[ -f "$dir/project.godot" ] || exit 0
[ -d "$dir/addons/game_dev_verify" ] || exit 0
[ -f "$dir/.gv-no-hook" ] && exit 0
gv="$dir/tools/gv.sh"
[ -f "$gv" ] || gv="$(dirname "$0")/../bin/gv.sh"
out="$(cd "$dir" && GV_TIMEOUT="${GV_HOOK_TIMEOUT:-60}" bash "$gv" changed 2>&1)"
code=$?
if [ "$code" -eq 1 ]; then
	{
		echo "game-dev-verify: the changed-files load check failed after editing $(basename "$file"):"
		printf '%s\n' "$out" | grep -E "FAIL|ERROR|error|Looked at" | head -25
		echo "(fix it before going on; GV_HOOK=off turns this check off)"
	} >&2
	exit 2
fi
exit 0
