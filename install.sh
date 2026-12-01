#!/usr/bin/env bash
# gitward bootstrap installer.
#
# Copies the single-file CLI into place and verifies it runs:
#
#   curl -fsSL https://raw.githubusercontent.com/tim4087/gitward/main/install.sh | bash
#
# Or, from a checkout of this repository:
#
#   bash install.sh
set -euo pipefail

SOURCE_URL="https://raw.githubusercontent.com/tim4087/gitward/main/gitward"

if [[ ${EUID} -eq 0 ]]; then
  DEST="/usr/local/bin"
else
  DEST="${HOME}/.local/bin"
fi

tmp=""
cleanup() { [[ -n $tmp ]] && rm -f "$tmp"; }
trap cleanup EXIT

if [[ -f ./gitward && -d ./tests ]]; then
  # running from a checkout
  src="./gitward"
else
  src=""
  tmp="$(mktemp /tmp/gitward.XXXXXX)"
  curl -fsSL "$SOURCE_URL" -o "$tmp"
  src="$tmp"
fi

mkdir -p "$DEST"
install -m 0755 "$src" "$DEST/gitward"

if ! "$DEST/gitward" version >/dev/null 2>&1; then
  echo "warning: installed, but 'gitward version' failed — check python3" >&2
  exit 1
fi

echo "installed: $DEST/gitward ($("$DEST/gitward" version))"
case ":$PATH:" in
  *":$DEST:"*) ;;
  *) echo "note: $DEST is not in your PATH" ;;
esac
