#!/usr/bin/env bash

# ==============================================================================
# Ace Editor Local Updater (via npm Registry)
# ==============================================================================
# Queries the official npm registry for the latest release of `ace-builds`,
# detects which build variant you are currently using (minified, noconflict,
# etc.), and updates your local `ace/` directory with all current modes,
# themes, workers, and snippets (including zig, prql, odin, etc.).
#
# Usage:
#   ./update-ace.sh [path/to/ace]
#
# If no path is provided, it defaults to "./static/ace" in the current directory.
# ==============================================================================

set -euo pipefail

# 1. Configuration & Target Directory
# ------------------------------------------------------------------------------
TARGET_DIR="${1:-./static/ace}"
NPM_REGISTRY_URL="https://registry.npmjs.org/ace-builds/latest"
TEMP_DIR="$(mktemp -d -t ace-update-XXXXXX)"

cleanup() {
  rm -rf "$TEMP_DIR"
}
trap cleanup EXIT

echo "==> Starting Ace Editor update for: $TARGET_DIR"

# 2. Dependency Checks
# ------------------------------------------------------------------------------
for cmd in curl tar grep sed head wc; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: Required command '$cmd' is not installed." >&2
    exit 1
  fi
done

# 3. Auto-Detect Current Build Variant
# ------------------------------------------------------------------------------
# If you just ran the broken script, check `ace.bak/ace.js` first so we don't
# lose detection accuracy, otherwise inspect `$TARGET_DIR/ace.js`.
VARIANT="src-min-noconflict"
INSPECT_FILE="$TARGET_DIR/ace.js"

if [[ -f "${TARGET_DIR}.bak/ace.js" ]]; then
  INSPECT_FILE="${TARGET_DIR}.bak/ace.js"
fi

if [[ -f "$INSPECT_FILE" ]]; then
  echo "==> Inspecting '$INSPECT_FILE' to match build variant..."

  is_noconflict=false
  is_minified=false

  if grep -q "ace\.define" "$INSPECT_FILE"; then
    is_noconflict=true
  fi

  line_count=$(wc -l < "$INSPECT_FILE")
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
  echo "==> No existing ace.js found. Defaulting to: $VARIANT"
fi

# 4. Fetch Latest Version & Tarball URL from npm Registry
# ------------------------------------------------------------------------------
echo "==> Checking npm registry for the latest release of ace-builds..."

NPM_JSON=$(curl -sL "$NPM_REGISTRY_URL")

LATEST_VERSION=$(echo "$NPM_JSON" \
  | grep -oE '"version"\s*:\s*"[^"]+"' \
  | head -n 1 \
  | sed -E 's/.*"([^"]+)"$/\1/')

TARBALL_URL=$(echo "$NPM_JSON" \
  | grep -oE '"tarball"\s*:\s*"[^"]+"' \
  | head -n 1 \
  | sed -E 's/.*"([^"]+)"$/\1/')

if [[ -z "$LATEST_VERSION" || -z "$TARBALL_URL" ]]; then
  echo "Error: Could not parse latest version or tarball URL from npm registry." >&2
  exit 1
fi

echo "==> Latest version available: v$LATEST_VERSION"

# 5. Download & Extract Only the Target Variant from the npm Tarball
# ------------------------------------------------------------------------------
ARCHIVE_PATH="$TEMP_DIR/ace-builds.tgz"
EXTRACT_PATH="$TEMP_DIR/extracted"

echo "==> Downloading $TARBALL_URL..."
curl -fL --silent --show-error "$TARBALL_URL" -o "$ARCHIVE_PATH"

echo "==> Extracting '$VARIANT' from archive..."
mkdir -p "$EXTRACT_PATH"
tar -xzf "$ARCHIVE_PATH" -C "$EXTRACT_PATH" --strip-components=1 "package/$VARIANT"

SOURCE_VARIANT_DIR="$EXTRACT_PATH/$VARIANT"

if [[ ! -d "$SOURCE_VARIANT_DIR" ]]; then
  echo "Error: Variant folder '$VARIANT' not found in downloaded archive." >&2
  exit 1
fi

# 6. Install New Files
# ------------------------------------------------------------------------------
echo "==> Installing new files from '$VARIANT' into '$TARGET_DIR'..."
mkdir -p "$TARGET_DIR"
cp -R "$SOURCE_VARIANT_DIR/"* "$TARGET_DIR/"

echo "v$LATEST_VERSION ($VARIANT)" > "$TARGET_DIR/.ace-version"

mode_count=$(find "$TARGET_DIR" -maxdepth 1 -name "mode-*.js" | wc -l)
snippet_count=$(find "$TARGET_DIR/snippets" -maxdepth 1 -name "*.js" 2>/dev/null | wc -l)

echo "==> Update complete!"
echo "    Version  : v$LATEST_VERSION"
echo "    Variant  : $VARIANT"
echo "    Modes    : $mode_count"
echo "    Snippets : $snippet_count"