#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/../server"
TMPDIR=/tmp python -m flask run --debug --port 4040
