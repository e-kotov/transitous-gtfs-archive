#!/bin/bash
set -e

# Zenodo Release Flow Test (Sandbox)
# ----------------------------------
# Usage: ./test_zenodo_flow.sh
# 
# Prerequisites:
#   - Export ZENODO_TOKEN with your Sandbox API Token
#   - Ensure 'uv' is installed

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}=== Zenodo Release Flow Test ===${NC}"

# Check Token (Optional, Python script will also check .env)
# if [ -z "$ZENODO_TOKEN" ]; then
#     echo "Note: Relying on .env or environment variable for ZENODO_TOKEN."
# fi

TEST_DIR="dist/zenodo_test"
V1_DIR="$TEST_DIR/v1"
V2_DIR="$TEST_DIR/v2"
COUNTRY="LI"

echo -e "${YELLOW}Step 1: Creating V1 Artifacts (Country: $COUNTRY)...${NC}"
rm -rf "$V1_DIR"
uv run python -m src.archive -o "$V1_DIR" --country "$COUNTRY" -q

echo -e "${YELLOW}Step 2: Uploading V1 to Zenodo Sandbox...${NC}"
# Logic to capture output and extract Concept ID
OUTPUT_V1=$(uv run python src/zenodo_upload.py "$V1_DIR" --sandbox --publish)
echo "$OUTPUT_V1"

# Extract Concept ID using grep/awk
# Expected output line: "Concept ID: 123456"
CONCEPT_ID=$(echo "$OUTPUT_V1" | grep "Concept ID:" | awk '{print $3}')

if [ -z "$CONCEPT_ID" ]; then
    echo -e "${RED}Failed to capture Concept ID from V1 upload.${NC}"
    exit 1
fi

echo -e "${GREEN}✓ V1 Uploaded. Concept ID: $CONCEPT_ID${NC}"
echo "Waiting 5 seconds..."
sleep 5

echo -e "${YELLOW}Step 3: Creating V2 Artifacts (Simulating Update)...${NC}"
rm -rf "$V2_DIR"
uv run python -m src.archive -o "$V2_DIR" --country "$COUNTRY" -q

# Simulate a change by adding a dummy file to the shard ZIP
# This forces the hash to change, which matters for file updates
echo "This is a V2 change" > "$V2_DIR/v2_change.txt"
# We need to add this to the shard zip or just leave it in the dir?
# The upload script uploads ALL files in the dir. 
# archive.py produces clean output.
# Let's simple append a text file to the directory, it will be uploaded as an extra file.
# This proves the record is updated.

echo -e "${YELLOW}Step 4: Uploading V2 (Update) to Zenodo Sandbox...${NC}"
uv run python src/zenodo_upload.py "$V2_DIR" --sandbox --publish --concept-id "$CONCEPT_ID"

echo -e "${BLUE}=== Test Complete ===${NC}"
echo -e "${GREEN}Please check the Sandbox URL printed above to verify the versions are linked.${NC}"
