#!/bin/sh
# End-to-end test on sandbox.zenodo.org (needs a sandbox ZENODO_TOKEN in .env).
# Builds two small raw versions (Moldova), publishes them as a NEW sandbox
# record with the older snapshot created second, then checks that:
#  - the download client picks versions by snapshot date, not creation order;
#  - range downloads return byte-identical, checksum-verified feeds;
#  - download_all.sh fetches and verifies a whole version;
#  - every uploaded file names the record's own DOI.
# Usage: sh tests/sandbox_e2e.sh WORK_DIR
set -eu
WORK="${1:?usage: sh tests/sandbox_e2e.sh WORK_DIR}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p "$WORK"
LIC="$ROOT/provenance/license-api-gtfs-20261130.json"
ORIGIN="https://api.transitous.org/gtfs/license.json (Last-Modified Mon, 30 Nov 2026 03:08:48 GMT)"

echo "== build"
uv run python -m src.archive -q -o "$WORK/new" --live-raw --country MD
uv run python -m src.archive -q -o "$WORK/old" --mirror-snapshot 2026-11-30 --country MD \
  --license-json "$LIC" --license-origin "$ORIGIN"
NEW_V=$(python3 -c "import json;print(json.load(open('$WORK/new/datapackage.json'))['version'])")

echo "== upload (newer snapshot first, older second)"
if uv run python -m src.zenodo_upload "$WORK/new" --sandbox > "$WORK/neg1.log" 2>&1; then
  echo "FAIL: upload without concept ID and without --new-record was accepted"; exit 1; fi
uv run python -m src.zenodo_upload "$WORK/new" --sandbox --publish --new-record > "$WORK/up1.log"
CONCEPT=$(sed -n "s/.*'concept_id': '\([0-9]*\)'.*/\1/p" "$WORK/up1.log")
if uv run python -m src.zenodo_upload "$WORK/old" --sandbox --concept-id "$CONCEPT" > "$WORK/neg2.log" 2>&1; then
  echo "FAIL: an older snapshot was accepted as a new version"; exit 1; fi
grep -q "not newer than" "$WORK/neg2.log"
# deliberately out of order, to test that the client selects by date
uv run python -m src.zenodo_upload "$WORK/old" --sandbox --publish --concept-id "$CONCEPT" --allow-older > "$WORK/up2.log"
OLD_REC=$(sed -n "s/.*'record_id': '\([0-9]*\)'.*/\1/p" "$WORK/up2.log")
OLD_DOI=$(sed -n "s/.*'doi': '\([^']*\)'.*/\1/p" "$WORK/up2.log")
echo "concept $CONCEPT, older version record $OLD_REC ($OLD_DOI)"
sleep 20   # let the search index catch up

echo "== client"
C="python3 $WORK/old/transitous_archive.py"   # the copy stamped into the record
$C versions --sandbox --concept "$CONCEPT" | tee "$WORK/versions.txt"
$C get --sandbox --concept "$CONCEPT" --date 2026-11-30 --country MD --out "$WORK/got" | tee "$WORK/get-old.log"
grep -q "^Snapshot 2026-11-30 " "$WORK/get-old.log"
$C get --sandbox --concept "$CONCEPT" --country MD --out "$WORK/got" | tee "$WORK/get-latest.log"
grep -q "^Snapshot $NEW_V " "$WORK/get-latest.log"
python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$WORK/old/feeds_mno.zip" "$WORK/unzipped"
for f in "$WORK/unzipped"/*; do cmp "$f" "$WORK/got/2026-11-30/$(basename "$f")"; done
echo "range downloads byte-identical to shard members"

echo "== download_all.sh"
sh "$WORK/old/download_all.sh" "" "$WORK/all-old" | tail -1
for f in $(cut -d' ' -f3 "$WORK/old/sha256sums.txt"); do cmp "$WORK/old/$f" "$WORK/all-old/$f"; done

echo "== README quick start, verbatim"
QS=$(grep -m1 "^python3 transitous_archive.py get --date" "$WORK/all-old/00_README.md" | sed 's/--country DE/--country MD/')
(cd "$WORK/all-old" && $QS | tail -1)

echo "== DOI stamped"
grep -q "$OLD_DOI" "$WORK/all-old/CITATION.cff"
grep -q "$OLD_DOI" "$WORK/all-old/00_README.md"
grep -q "$OLD_DOI" "$WORK/all-old/datapackage.json"
grep -q "$OLD_DOI" "$WORK/all-old/croissant.json"
grep -q "RECORD_ID = \"$OLD_REC\"" "$WORK/all-old/transitous_archive.py"
echo "PASS: sandbox end-to-end (concept $CONCEPT)"
