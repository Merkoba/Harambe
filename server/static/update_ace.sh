#!/usr/bin/env bash

# ==============================================================================
# Ace Editor Local Updater
# ==============================================================================
# Downloads the latest release from the official `ajaxorg/ace-builds` GitHub
# repository, detects which build variant you are currently using (minified,
# noconflict, etc.), and replaces your local `ace/` directory with the updated
# files and language modes/snippets.
#
# Usage:
#   ./update-ace.sh [path/to/ace]
#
# If no path is provided, it defaults to "./ace" in the current directory.
# ==============================================================================

set -euo pipefail

# 1. Configuration & Target Directory
# ------------------------------------------------------------------------------
TARGET_DIR="${1:-./ace}"
REPO="ajaxorg/ace-builds"
TEMP_DIR="$(mktemp -d -t ace-update-XXXXXX)"

# Clean up the temporary directory automatically on exit or error
cleanup() {
  rm -rf "$TEMP_DIR"
}
trap cleanup EXIT

echo "==> Starting Ace Editor update for: $TARGET_DIR"

# 2. Dependency Checks
# ------------------------------------------------------------------------------
for cmd in curl tar grep head wc; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: Required command '$cmd' is not installed." >&2
    exit 1
  fi
done

# 3. Auto-Detect Current Build Variant
# ------------------------------------------------------------------------------
# Ace ships 4 build variants inside `ace-builds`:
#   - src-min-noconflict : Minified, uses `ace.define` (most common for web)
#   - src-noconflict     : Unminified, uses `ace.define`
#   - src-min            : Minified, uses global `define`
#   - src                : Unminified, uses global `define`
VARIANT="src-min-noconflict"

if [[ -f "$TARGET_DIR/ace.js" ]]; then
  echo "==> Inspecting existing '$TARGET_DIR/ace.js' to match build variant..."

  is_noconflict=false
  is_minified=false

  # Check if the file uses the `ace.define` namespace wrapper
  if grep -q "ace\.define" "$TARGET_DIR/ace.js"; then
    is_noconflict=true
  fi

  # Check line count; minified ace.js is under 50 lines, unminified is > 15,000
  line_count=$(wc -l < "$TARGET_DIR/ace.js")
  if [[ "$line_count" -lt 500 ]]; then
    is_minified=true
  fi

  if [[ "$is_minified" == true && "$is_noconflict" == true ]]; then
    VARIANT="src-min-noconflict"
  elif [[ "$is_minified" == false && "$is_noconflict" == true ]]; then
    VARIANT="src-noconflict"
  elif [[ "$is_minified" == true && "$is_noconflict" == false ]]; then
    VARIANT="src-min"
  else
    VARIANT="src"
  fi

  echo "==> Detected variant: $VARIANT"
else
  echo "==> No existing '$TARGET_DIR/ace.js' found. Defaulting to: $VARIANT"
fi

# 4. Fetch Latest Version Tag from GitHub API
# ------------------------------------------------------------------------------
echo "==> Checking GitHub for the latest release of $REPO..."

LATEST_TAG=$(curl -s "https://api.github.com/repos/$REPO/releases/latest" \
  | grep '"tag_name":' \
  | head -n 1 \
  | cut -d '"' -f 4)

# Fallback to tags endpoint if the releases endpoint doesn't return a tag
if [[ -z "$LATEST_TAG" ]]; then
  LATEST_TAG=$(curl -s "https://api.github.com/repos/$REPO/tags" \
    | grep '"name":' \
    | head -n 1 \
    | cut -d '"' -f 4)
fi

if [[ -z "$LATEST_TAG" ]]; then
  echo "Error: Could not determine the latest release tag from GitHub." >&2
  exit 1
fi

echo "==> Latest version available: $LATEST_TAG"

# 5. Download & Extract the Release Tarball
# ------------------------------------------------------------------------------
TARBALL_URL="https://github.com/$REPO/archive/refs/tags/${LATEST_TAG}.tar.gz"
ARCHIVE_PATH="$TEMP_DIR/ace-builds.tar.gz"
EXTRACT_PATH="$TEMP_DIR/extracted"

echo "==> Downloading $TARBALL_URL..."
curl -L --silent --show-error "$TARBALL_URL" -o "$ARCHIVE_PATH"

echo "==> Extracting archive..."
mkdir -p "$EXTRACT_PATH"
tar -xzf "$ARCHIVE_PATH" -C "$EXTRACT_PATH" --strip-components=1

SOURCE_VARIANT_DIR="$EXTRACT_PATH/$VARIANT"

if [[ ! -d "$SOURCE_VARIANT_DIR" ]]; then
  echo "Error: Variant folder '$VARIANT' not found in the downloaded archive." >&2
  exit 1
fi

# 6. Replace with New Files
# ------------------------------------------------------------------------------

echo "==> Installing new files from '$VARIANT' into '$TARGET_DIR'..."
mkdir -p "$TARGET_DIR"
cp -R "$SOURCE_VARIANT_DIR/"* "$TARGET_DIR/"

# Record the installed version and variant for future reference
echo "$LATEST_TAG ($VARIANT)" > "$TARGET_DIR/.ace-version"

# Count how many language modes and snippets are now available
mode_count=$(find "$TARGET_DIR" -maxdepth 1 -name "mode-*.js" | wc -l)
snippet_count=$(find "$TARGET_DIR/snippets" -maxdepth 1 -name "*.js" 2>/dev/null | wc -l)

echo "==> Update complete!"
echo "    Version  : $LATEST_TAG"
echo "    Variant  : $VARIANT"
echo "    Modes    : $mode_count"
echo "    Snippets : $snippet_count"
if [[ -n "${BACKUP_DIR:-}" ]]; then
  echo "    Backup   : $BACKUP_DIR (delete once you verify everything works)"
fi