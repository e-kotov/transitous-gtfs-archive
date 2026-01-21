set -e

# Configuration
TEST_DIR="dist/e2e_test"
LIMIT=10
# Set ZENODO_TOKEN in your environment or .env file
# Source .env if it exists
if [ -f .env ]; then
    # Improved env loading
    export $(grep -v '^#' .env | xargs)
fi

if [ -z "$ZENODO_TOKEN" ]; then
    echo "❌ Error: ZENODO_TOKEN not set."
    exit 1
fi

echo "============================================================"
echo "STEP 0: Cleanup & Setup"
echo "============================================================"
rm -rf "$TEST_DIR"
mkdir -p "$TEST_DIR/v1"
mkdir -p "$TEST_DIR/v2"

echo ""
echo "============================================================"
echo "STEP 1: Downloading $LIMIT real feeds (v1)"
echo "============================================================"
uv run python -m src.archive --output-dir "$TEST_DIR/v1" --limit $LIMIT

echo ""
echo "============================================================"
echo "STEP 2: Uploading v1 to Zenodo Sandbox"
echo "============================================================"
# We use --publish to get a real DOI and enable versioning
# Redirect stdout to temp file so we can see stderr (progress) and capture output
uv run python -m src.zenodo_upload "$TEST_DIR/v1" --sandbox --publish > /tmp/upload_v1.out
if [ $? -ne 0 ]; then
    echo "❌ Upload v1 Failed!"
    cat /tmp/upload_v1.out
    exit 1
fi
UPLOAD_OUT_V1=$(cat /tmp/upload_v1.out)
echo "$UPLOAD_OUT_V1"

# Extract Concept ID
CONCEPT_ID=$(echo "$UPLOAD_OUT_V1" | grep "Concept ID:" | awk '{print $3}')

if [ -z "$CONCEPT_ID" ]; then
    echo "❌ Error: Could not extract Concept ID from upload output."
    exit 1
fi

echo "✓ Record v1 published. Concept ID: $CONCEPT_ID"

echo ""
echo "============================================================"
echo "STEP 3: Preparing v2 (simulating data update)"
echo "============================================================"
cp -r "$TEST_DIR/v1/." "$TEST_DIR/v2/"
# Modify one file to ensure v2 is different
FIRST_ZIP=$(ls "$TEST_DIR/v2"/*.zip | head -n 1)
if [ -n "$FIRST_ZIP" ]; then
    echo "Appending timestamp to $FIRST_ZIP to simulate update"
    echo "Update timestamp: $(date)" >> "$FIRST_ZIP"
else
    echo "⚠ No zip files found to modify, creating a dummy file"
    echo "Update timestamp: $(date)" > "$TEST_DIR/v2/update_marker.txt"
fi

echo ""
echo "============================================================"
echo "STEP 4: Uploading v2 to Zenodo Sandbox"
echo "============================================================"
uv run python -m src.zenodo_upload "$TEST_DIR/v2" --sandbox --publish --concept-id "$CONCEPT_ID" > /tmp/upload_v2.out
if [ $? -ne 0 ]; then
    echo "❌ Upload v2 Failed!"
    cat /tmp/upload_v2.out
    exit 1
fi
UPLOAD_OUT_V2=$(cat /tmp/upload_v2.out)
echo "$UPLOAD_OUT_V2"

echo ""
echo "============================================================"
echo "E2E TEST COMPLETE"
echo "============================================================"
echo "Please verify the records on Zenodo Sandbox UI:"
V1_ID=$(echo "$UPLOAD_OUT_V1" | grep "Deposition ID:" | awk '{print $3}')
V2_ID=$(echo "$UPLOAD_OUT_V2" | grep "Deposition ID:" | awk '{print $3}')
echo "v1: https://sandbox.zenodo.org/records/$V1_ID"
echo "v2: https://sandbox.zenodo.org/records/$V2_ID"
echo "Concept: https://sandbox.zenodo.org/records/$CONCEPT_ID"

# Save to result file for verification
echo "v1: https://sandbox.zenodo.org/records/$V1_ID" > e2e_result.txt
echo "v2: https://sandbox.zenodo.org/records/$V2_ID" >> e2e_result.txt
echo "Concept: https://sandbox.zenodo.org/records/$CONCEPT_ID" >> e2e_result.txt
echo "--- LICENSE HEAD ---" >> e2e_result.txt
head -n 20 "$TEST_DIR/v1/01_LICENSE.md" >> e2e_result.txt
