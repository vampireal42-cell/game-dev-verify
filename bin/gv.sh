#!/usr/bin/env bash
# Game-Dev-Verify for Godot, from bash or zsh: runs gv.py beside this file (Python 3.8+).
# See gv.py (or "gv.sh help") for the commands.
dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for py in python3 python; do
	if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
		exec "$py" -I "$dir/gv.py" "$@"
	fi
done
echo "Game-Dev-Verify needs Python 3.8 or newer on the PATH" >&2
exit 2
