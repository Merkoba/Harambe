#!/usr/bin/env bash

# ==============================================================================
# Marked.js Local Updater
# ==============================================================================
# Queries the official npm registry for the latest release of `marked`,
# inspects your existing `marked.js` file to detect whether you are using the
# UMD/Global build or ES Module build (and whether it is minified), downloads
# the release, and updates your local file in place.
#
# Note on Marked v16+:
#   Upstream removed `marked.min.js` from the npm tarball in newer releases
#   (only shipping `lib/marked.umd.js` and `lib/marked.esm.js`). When a
#   minified build is detected, this script fetches the pre-minified UMD build
#   (`lib/marked.umd.min.js`) from jsDelivr for that exact npm release version,
#   falling back to `lib/marked.umd.js` from the tarball if needed.
#
# Usage:
#   ./update_marked.sh [path/to/marked.js]
#
# If no path is provided, it defaults to "./marked.js" in the current directory.
# ==============================================================================

set -euo pipefail

# 1. Configuration & Target File
# ------------------------------------------------------------------------------
if [[ -n "${1:-}" ]]; then
  TARGET_FILE="$1"
else
  TARGET_FILE=$(find ./static/js/libs -maxdepth 2 -type f -name 'marked*.js' 2>/dev/null | head -n 1 || true)
  TARGET_FILE="${TARGET_FILE:-./static/js/libs/marked.js}"
fi
NPM_REGISTRY_URL="https://registry.npmjs.org/marked/latest"
TEMP_DIR="$(mktemp -d -t marked-update-XXXXXX)"

cleanup() {
  rm -rf "$TEMP_DIR"
}
trap cleanup EXIT

echo "==> Starting Marked.js update for: $TARGET_FILE"

# 2. Dependency Checks
# ------------------------------------------------------------------------------
for cmd in curl tar grep sed wc head; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: Required command '$cmd' is not installed." >&2
    exit 1
  fi
done

# 3. Auto-Detect Current Build Variant & Version
# ------------------------------------------------------------------------------
VARIANT="umd-min"
CURRENT_VERSION="none"

if [[ -f "$TARGET_FILE" ]]; then
  echo "==> Inspecting existing '$TARGET_FILE'..."

  # Extract version from the header comment (e.g., "marked v15.0.7")
  detected_ver=$(grep -oE 'marked v[0-9]+\.[0-9]+\.[0-9]+' "$TARGET_FILE" | head -n 1 | cut -d ' ' -f 2 || true)
  if [[ -n "$detected_ver" ]]; then
    CURRENT_VERSION="$detected_ver"
  fi

  is_esm=false
  is_minified=false

  # Check if it's an ES Module build by looking for `export`
  if grep -qE "^export \{|export\{.*marked" "$TARGET_FILE"; then
    is_esm=true
  fi

  # Check line count; minified marked is < 50 lines, unminified is > 2,000 lines
  line_count=$(wc -l < "$TARGET_FILE")
  if [[ "$line_count" -lt 50 ]]; then
    is_minified=true
  fi

  if [[ "$is_esm" == true && "$is_minified" == true ]]; then
    VARIANT="esm-min"
  elif [[ "$is_esm" == true && "$is_minified" == false ]]; then
    VARIANT="esm"
  elif [[ "$is_esm" == false && "$is_minified" == true ]]; then
    VARIANT="umd-min"
  else
    VARIANT="umd"
  fi

  echo "==> Detected current version : $CURRENT_VERSION"
  echo "==> Detected build variant   : $VARIANT"
else
  echo "==> No existing '$TARGET_FILE' found. Defaulting to: $VARIANT"
fi

# 4. Fetch Latest Version & Tarball URL from npm Registry
# ------------------------------------------------------------------------------
echo "==> Checking npm registry for the latest release of marked..."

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

echo "==> Latest version available : v$LATEST_VERSION"

if [[ "$CURRENT_VERSION" == "v$LATEST_VERSION" ]]; then
  echo "==> '$TARGET_FILE' is already up to date (v$LATEST_VERSION). Nothing to do."
  exit 0
fi

# 5. Download & Prepare the Matching Build File
# ------------------------------------------------------------------------------
SOURCE_FILE="$TEMP_DIR/marked.out.js"

if [[ "$VARIANT" == "umd-min" || "$VARIANT" == "esm-min" ]]; then
  # Newer marked releases removed `marked.min.js` from the npm tarball.
  # Fetch the exact version's minified bundle directly via jsDelivr's npm mirror
  if [[ "$VARIANT" == "esm-min" ]]; then
    CDN_FILE="lib/marked.esm.min.js"
  else
    CDN_FILE="lib/marked.umd.min.js"
  fi

  MIN_URL="https://cdn.jsdelivr.net/npm/marked@${LATEST_VERSION}/${CDN_FILE}"
  echo "==> Downloading minified build ($CDN_FILE) for v$LATEST_VERSION..."
  curl -fL --silent --show-error "$MIN_URL" -o "$SOURCE_FILE"
else
  # Unminified builds live directly inside the npm tarball under `package/lib/`
  ARCHIVE_PATH="$TEMP_DIR/marked.tgz"
  EXTRACT_PATH="$TEMP_DIR/extracted"

  if [[ "$VARIANT" == "esm" ]]; then
    PACKAGE_FILE="lib/marked.esm.js"
  else
    PACKAGE_FILE="lib/marked.umd.js"
  fi

  echo "==> Downloading $TARBALL_URL..."
  curl -fL --silent --show-error "$TARBALL_URL" -o "$ARCHIVE_PATH"

  echo "==> Extracting $PACKAGE_FILE..."
  mkdir -p "$EXTRACT_PATH"
  tar -xzf "$ARCHIVE_PATH" -C "$EXTRACT_PATH" --strip-components=1 "package/$PACKAGE_FILE"
  cp "$EXTRACT_PATH/$PACKAGE_FILE" "$SOURCE_FILE"
fi

if [[ ! -s "$SOURCE_FILE" ]]; then
  echo "Error: Failed to retrieve updated marked build file." >&2
  exit 1
fi

# 6. Replace with New Version
# ------------------------------------------------------------------------------
mkdir -p "$(dirname "$TARGET_FILE")"

echo "==> Installing new build ($VARIANT) to '$TARGET_FILE'..."
cp -f "$SOURCE_FILE" "$TARGET_FILE"

echo "==> Update complete!"
echo "    Previous : $CURRENT_VERSION"
echo "    Updated  : v$LATEST_VERSION"
echo "    Variant  : $VARIANT"
if [[ -n "${BACKUP_FILE:-}" ]]; then
  echo "    Backup   : $BACKUP_FILE"
fi