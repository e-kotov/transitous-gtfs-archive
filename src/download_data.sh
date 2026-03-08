#!/bin/bash
# Transitous GTFS Archive Downloader (Bash)
# This script filters and downloads GTFS feeds using '02_catalog.csv'.

CATALOG="02_catalog.csv"
RECORD_ID=""
COUNTRY=""
REGION=""
SANDBOX=0

usage() {
    echo "Usage: ./download_data.sh [OPTIONS]"
    echo "Options:"
    echo "  --record-id ID    Zenodo Record ID (required for download)"
    echo "  --country CODE    Filter by Country Code (e.g. DE)"
    echo "  --region NAME     Filter by Region Name (partial match)"
    echo "  --sandbox         Use Zenodo Sandbox"
    echo "  --list            List matching feeds only"
    exit 1
}

LIST_ONLY=0
while [[ "$#" -gt 0 ]]; do
    case $1 in
        --record-id) RECORD_ID="$2"; shift ;;
        --country) COUNTRY=$(echo "$2" | tr '[:lower:]' '[:upper:]'); shift ;;
        --region) REGION=$(echo "$2" | tr '[:upper:]' '[:lower:]'); shift ;;
        --sandbox) SANDBOX=1 ;;
        --list) LIST_ONLY=1 ;;
        -h|--help) usage ;;
        *) echo "Unknown parameter: $1"; usage ;;
    esac
    shift
done

if [ ! -f "$CATALOG" ]; then
    echo "❌ Error: $CATALOG not found."
    echo "Please download it from the Zenodo record first."
    exit 1
fi

# AWK script to filter and extract shard_file (Col 3) and archive_filename (Col 1)
# 1:archive_filename, 2:sha256, 3:shard_file, 4:feed_name, 5:country_code, 6:country_name
# Note: This simple parser assumes no commas inside quoted fields for simplicity in bash.
# For more complex CSVs, the Python version is recommended.

echo "🔍 Filtering feeds..."

# We use awk with comma separator. 
# We skip header (NR > 1).
FILTER_CMD="awk -F',' -v country=\"$COUNTRY\" -v region=\"$REGION\" '
NR > 1 {
    if (length(country) == 2) {
        match_country = (toupper(\$5) == country);
    } else {
        match_country = (country == \"\" || toupper(\$6) ~ country);
    }
    
    match_region = (region == \"\" || tolower(\$4) ~ region);
    
    if (match_country && match_region) {
        print \$3 \"\t\" \$1 \"\t\" \$4 \"\t\" \$5
    }
}' \"$CATALOG\""

RESULTS=$(eval "$FILTER_CMD")

if [ -z "$RESULTS" ]; then
    echo "No feeds found matching your criteria."
    exit 0
fi

COUNT=$(echo "$RESULTS" | wc -l)
echo "Found $COUNT feeds."

if [ "$LIST_ONLY" -eq 1 ] || [ -z "$RECORD_ID" ]; then
    echo "$RESULTS" | while IFS=$'\t' read -r shard file name cc; do
        echo " - $name ($cc) -> $file"
    done
    
    if [ -z "$RECORD_ID" ] && [ "$LIST_ONLY" -eq 0 ]; then
        echo ""
        echo "💡 To download these feeds, provide --record-id <ID>"
    fi
    exit 0
fi

# Download logic
BASE_URL="https://zenodo.org"
[ "$SANDBOX" -eq 1 ] && BASE_URL="https://sandbox.zenodo.org"

mkdir -p transitous_feeds

# Track downloaded shards to avoid duplicates
DOWNLOADED_SHARDS=""

while IFS=$'\t' read -r shard file name cc; do
    # Download shard if needed
    if [[ ! "$DOWNLOADED_SHARDS" =~ "$shard" ]] && [ ! -f "$shard" ]; then
        echo "📥 Downloading shard $shard from Zenodo..."
        url="$BASE_URL/records/$RECORD_ID/files/$shard?download=1"
        if ! curl -L -f -o "$shard" "$url"; then
            echo "❌ Failed to download shard $shard"
            continue
        fi
        DOWNLOADED_SHARDS="$DOWNLOADED_SHARDS $shard"
    fi
    
    # Extract file
    if [ -f "$shard" ]; then
        echo "📂 Extracting $file from $shard..."
        unzip -o -j "$shard" "$file" -d transitous_feeds > /dev/null
    else
        echo "❌ Shard $shard missing, skipping $file"
    fi
done <<< "$RESULTS"

# Cleanup shards
for s in $DOWNLOADED_SHARDS; do
    if [ -f "$s" ]; then
        echo "🧹 Cleaning up $s..."
        rm "$s"
    fi
done

echo "✅ Done! Feeds are in 'transitous_feeds/' directory."
