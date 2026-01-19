#!/bin/bash
# Transitous GTFS Archive Downloader (Bash)
# Usage: ./download_data.sh --country DE --record-id 12345
#        ./download_data.sh --all --record-id 12345

CATALOG="01_catalog.json"
RECORD_ID=""
COUNTRY=""
REGION=""
DO_DOWNLOAD=0

help() {
    echo "Usage: ./download_data.sh [OPTIONS]"
    echo "Options:"
    echo "  --record-id ID    Zenodo Record ID (required for download)"
    echo "  --country CODE    Filter by Country Code (e.g. DE)"
    echo "  --region NAME     Filter by Region Name"
    echo "  --all             Download all feeds"
    exit 1
}

while [[ "$#" -gt 0 ]]; do
    case $1 in
        --record-id) RECORD_ID="$2"; shift ;;
        --country) COUNTRY="$2"; shift ;;
        --region) REGION="$2"; shift ;;
        --all) DO_DOWNLOAD=1 ;;
        *) echo "Unknown parameter: $1"; help ;;
    esac
    shift
done

if [ ! -f "$CATALOG" ]; then
    echo "Error: $CATALOG not found."
    exit 1
fi

# Use jq to filter if available, or python one-liner?
# Assuming jq is common, but basic bash is safer?
# Let's use grep/sed for simplest 'no dependency' approach or python inline?
# But user wanted "simple bash".
# We'll use a python one-liner to parse JSON because parsing JSON in bash is pain without jq.
# Users almost certainly have python (if they have bash? macOS/Linux).

# Actually, let's use jq if available, else warn.
if ! command -v jq &> /dev/null; then
    echo "This script requires 'jq' installed to parse JSON."
    echo "Please install jq or use the Python version of this script."
    exit 1
fi

echo "Filtering feeds..."
# Filter logic
FILTER=".[]"
if [ -n "$COUNTRY" ]; then
    FILTER="$FILTER | select(.country_code == \"$COUNTRY\")"
fi
if [ -n "$REGION" ]; then
    FILTER="$FILTER | select(.region_name | contains(\"$REGION\"))"
fi

# Extract filenames
FILES=$(jq -r "$FILTER | .archive_filename" "$CATALOG")

count=$(echo "$FILES" | wc -w)
echo "Found matching feeds: $count"

if [ -z "$RECORD_ID" ]; then
    echo "No --record-id provided. Listing files only:"
    echo "$FILES"
    echo ""
    echo "To download, provide --record-id <ID>"
    exit 0
fi

mkdir -p transitous_feeds

for file in $FILES; do
    if [ "$file" == "null" ]; then continue; fi
    url="https://zenodo.org/records/$RECORD_ID/files/$file?download=1"
    echo "Downloading $file..."
    curl -L -o "transitous_feeds/$file" "$url"
done
