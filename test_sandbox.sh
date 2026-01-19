#!/bin/bash
set -e

# Load environment variables from .env
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

# Check for token
if [ -z "$ZENODO_TOKEN" ]; then
    echo "❌ Error: ZENODO_TOKEN not set."
    echo "Create a .env file with ZENODO_TOKEN=your_token or export it."
    exit 1
fi

echo "Ensuring zen library is patched..."
uv run python src/patch_zen.py

echo "Environment:"
echo "  Token: ${ZENODO_TOKEN:0:5}..."
echo "  Sandbox: ${ZENODO_SANDBOX:-false}"

# Setup test directory
TEST_DIR="output/test_feeds"
mkdir -p "$TEST_DIR"

echo "Creating dummy test files..."
echo "This is a test GTFS file 1" > "$TEST_DIR/test_feed_1.txt"
echo "This is a test GTFS file 2" > "$TEST_DIR/test_feed_2.txt"

# Download real license.json
echo "Downloading license.json..."
uv run python -c "import requests; open('$TEST_DIR/license.json', 'wb').write(requests.get('https://api.transitous.org/gtfs/license.json').content)"

echo "Files to upload:"
ls -lh "$TEST_DIR"

echo "Running upload..."
# Add --publish if you want to verify publishing too. 
# For safety, defaults to draft. Uncomment to auto-publish.
# ARGS="--publish"

uv run python -m src.zenodo_upload "$TEST_DIR" --sandbox $ARGS

echo "Done!"
