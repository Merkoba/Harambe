#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
server_dir="$root_dir/server"

if command -v pytest >/dev/null 2>&1; then
    cd "$server_dir"
    exec pytest -v "$@"
elif [ -x "$server_dir/venv/bin/pytest" ]; then
    cd "$server_dir"
    exec "$server_dir/venv/bin/pytest" -v "$@"
elif command -v nix >/dev/null 2>&1; then
    exec nix develop "$root_dir" --command bash -c 'cd "$1" && shift && exec pytest -v "$@"' _ "$server_dir" "$@"
else
    echo "Error: pytest not found. Enter 'nix develop' or install pytest in server/venv." >&2
    exit 1
fi

