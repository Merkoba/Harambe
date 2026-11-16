#!/usr/bin/env bash
clear &&
cd server &&
ruff format && ruff check &&
mypy --strict app.py &&
pyright