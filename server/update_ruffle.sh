#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUFFLE_DIR="$SCRIPT_DIR/static/ruffle"

if [ ! -d "$RUFFLE_DIR" ]; then
    echo "Error: Directory $RUFFLE_DIR does not exist." >&2
    exit 1
fi

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT
TMP_ZIP="$TMP_DIR/ruffle.zip"
EXTRACT_DIR="$TMP_DIR/extracted"
mkdir -p "$EXTRACT_DIR"

echo "Querying GitHub API for the latest stable release..."
DOWNLOAD_URL=$(curl -fsSL https://api.github.com/repos/ruffle-rs/ruffle/releases/latest | jq -r '.assets[] | select(.name | endswith("-web-selfhosted.zip")) | .browser_download_url')

if [ -z "$DOWNLOAD_URL" ] || [ "$DOWNLOAD_URL" = "null" ]; then
    echo "Error: Could not determine the download URL." >&2
    exit 1
fi

echo "Downloading $DOWNLOAD_URL..."
curl -fsSL -o "$TMP_ZIP" "$DOWNLOAD_URL"

echo "Validating and extracting archive..."
unzip -q "$TMP_ZIP" -d "$EXTRACT_DIR"

if [ ! -f "$EXTRACT_DIR/ruffle.js" ]; then
    echo "Error: Downloaded archive did not contain ruffle.js; existing install left untouched." >&2
    exit 1
fi

echo "Replacing existing Ruffle directory..."
rm -rf "${RUFFLE_DIR:?}"/*
cp -a "$EXTRACT_DIR"/. "$RUFFLE_DIR"/
echo "Ruffle update complete."
