#!/usr/bin/env bash
# Verify only the files for this join, including the stock run's inert package.
set -euo pipefail
pins="$(dirname "$0")/timing.sha256"
for file in "$@"; do
  expected=$(awk -v name="${file##*/}" '$2 == name {print $1}' "$pins")
  actual=$(sha256sum "$file")
  [[ "$expected" =~ ^[0-9a-f]{64}$ && "${actual%% *}" == "$expected" ]] || {
    echo "Missing or mismatched timing pin: ${file##*/}" >&2; exit 1;
  }
  printf 'PIN %s %s\n' "$expected" "${file##*/}"
done
