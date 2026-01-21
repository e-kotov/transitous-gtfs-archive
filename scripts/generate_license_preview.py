#!/usr/bin/env python3
"""
Generate a preview of 01_LICENSE.md using the current template and live data.
Does NOT download the actual feeds, just fetches metadata.
"""
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.resolve()))

from src.audit import fetch_license_json, get_allowed_feeds
from src.archive import generate_license_md

def main():
    output_dir = Path("dist/preview")
    output_dir.mkdir(parents=True, exist_ok=True)
    license_file = output_dir / "01_LICENSE.md"
    
    print("Fetching license data from Transitous...")
    data = fetch_license_json()
    print(f"Fetched {len(data)} records.")
    
    print("Processing feeds...")
    feeds = get_allowed_feeds(data)
    print(f"Processed {len(feeds)} allowed feeds.")
    
    print(f"Generating {license_file}...")
    generate_license_md(license_file, feeds)
    print("Done!")
    print(f"File created at: {license_file.absolute()}")

if __name__ == "__main__":
    main()
