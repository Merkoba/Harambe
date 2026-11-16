#!/usr/bin/env bash
set -e

RUFFLE_DIR="./static/ruffle"

if [ ! -d "$RUFFLE_DIR" ]; then
    echo "Error: Directory $RUFFLE_DIR does not exist."
    exit 1
fi

echo "Querying GitHub API for the latest stable release..."
DOWNLOAD_URL=$(curl -s https://api.github.com/repos/ruffle-rs/ruffle/releases/latest | jq -r '.assets[] | select(.name | endswith("-web-selfhosted.zip")) | .browser_download_url')

if [ -z "$DOWNLOAD_URL" ] || [ "$DOWNLOAD_URL" == "null" ]; then
    echo "Error: Could not determine the download URL."
    exit 1
fi

echo "Downloading $DOWNLOAD_URL..."
TMP_ZIP=$(mktemp)
curl -L -s -o "$TMP_ZIP" "$DOWNLOAD_URL"

echo "Wiping existing Ruffle directory..."
rm -rf "${RUFFLE_DIR:?}"/*

echo "Extracting new files..."
unzip -q "$TMP_ZIP" -d "$RUFFLE_DIR"

echo "Cleaning up..."
rm "$TMP_ZIP"

echo "Ruffle update complete."