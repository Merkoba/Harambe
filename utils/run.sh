#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/../server"
venv/bin/python -m flask run --debug --port 4040
