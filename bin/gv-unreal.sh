#!/usr/bin/env bash
# gv-unreal for bash: runs gv-unreal.py with Python 3.8+.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c "import sys; sys.exit(sys.version_info < (3, 8))" 2>/dev/null; then
    exec "$py" -I "$here/gv-unreal.py" "$@"
  fi
done
echo "gv-unreal needs Python 3.8 or newer" >&2
exit 2
