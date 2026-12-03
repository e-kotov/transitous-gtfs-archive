#!/bin/sh
# SPDX-License-Identifier: MIT
# Download and verify every file of one version of the Transitous GTFS and NeTEx Archive.
#   sh download_all.sh [RECORD_ID] [TARGET_DIR]
# Needs curl and sha256sum (Linux) or shasum (macOS). Re-running skips files
# that are already correct and re-downloads missing or damaged ones. For single
# feeds use transitous_archive.py, which downloads only their bytes.
set -u
RECORD_ID=""        # filled in at upload
ZENODO_URL="https://zenodo.org"
if [ $# -ge 1 ] && [ -n "$1" ]; then RECORD_ID="$1"; fi
TARGET="${2:-.}"
if [ -z "$RECORD_ID" ]; then echo "Usage: sh download_all.sh RECORD_ID [TARGET_DIR]" >&2; exit 2; fi
mkdir -p "$TARGET" && cd "$TARGET" || exit 1

if command -v sha256sum >/dev/null 2>&1; then SHA="sha256sum"
elif command -v shasum >/dev/null 2>&1; then SHA="shasum -a 256"
else echo "Need sha256sum or shasum." >&2; exit 1; fi

fetch() {  # fetch NAME: fresh download with retries
  curl -fsSL --retry 5 --retry-delay 10 -A "transitous-archive-download_all.sh" \
    -o "$1.part" "$ZENODO_URL/api/records/$RECORD_ID/files/$1/content" && mv "$1.part" "$1"
}
sum_ok() {  # sum_ok NAME HASH
  [ -f "$1" ] && [ "$($SHA "$1" | cut -d' ' -f1)" = "$2" ]
}

fetch sha256sums.txt || { echo "Could not download sha256sums.txt for record $RECORD_ID." >&2; exit 1; }

failed=0
while read -r hash name; do
  [ -z "$name" ] && continue
  if sum_ok "$name" "$hash"; then echo "ok (already here) $name"; continue; fi
  tries=0
  until sum_ok "$name" "$hash" || [ "$tries" -ge 2 ]; do
    fetch "$name"
    tries=$((tries + 1))
  done
  if sum_ok "$name" "$hash"; then echo "ok $name"; else echo "FAILED $name" >&2; failed=$((failed + 1)); fi
done < sha256sums.txt

if [ "$failed" -gt 0 ]; then echo "$failed file(s) failed verification." >&2; exit 1; fi
echo "All files downloaded and verified in $(pwd)."
