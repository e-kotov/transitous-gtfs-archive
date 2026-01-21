#!/usr/bin/env python3
"""
Transitous GTFS Archive Downloader

This script helps you filter and download GTFS feeds from this Zenodo archive.
It uses 'catalog.json' to identify available feeds.

Usage:
    python download_data.py --country DE
    python download_data.py --all
    python download_data.py --list
"""

import argparse
import json
import os
import sys
import requests
import zipfile
from pathlib import Path
from typing import List, Dict, Any

# Checks for catalog.json in current directory or tries to fetch it?
# For now, assumes script is downloaded alongside catalog.json or from same URL base.
CATALOG_FILENAME = "01_catalog.json"

def load_catalog() -> List[Dict[str, Any]]:
    if os.path.exists(CATALOG_FILENAME):
        with open(CATALOG_FILENAME) as f:
            return json.load(f)
    print(f"❌ Error: {CATALOG_FILENAME} not found.")
    print("Please download it from the Zenodo record or run this script in the extracted archive folder.")
    sys.exit(1)

def filter_feeds(catalog: List[Dict[str, Any]], country: str = None, region: str = None) -> List[Dict[str, Any]]:
    filtered = []
    for feed in catalog:
        match = True
        if country and feed.get('country_code', '').upper() != country.upper():
            match = False
        if region and region.lower() not in feed.get('region_name', '').lower():
            match = False
        
        if match:
            filtered.append(feed)
    return filtered

def download_feed(feed: Dict[str, Any], output_dir: Path):
    filename = feed.get('archive_filename')
    if not filename:
        print(f"⚠ Skipping {feed['name']} (no filename)")
        return

    # If running from Zenodo context, we might need the base URL.
    # But simplifying: assumes user has 'catalog.json' which means they likely have access to files
    # OR this script is meant to download FROM Zenodo?
    # If downloading FROM Zenodo, we need the Record ID.
    
    # Let's assume this script is for users who have the *metadata* but want to fetch files *remotely*?
    # OR users who have downloaded the ZIP?
    # User asked: "provide a simple download script ... to get only the data they need from our zenodo record"
    # This implies remote download.
    
    # We need the Zenodo Record ID to construct URLs.
    # https://zenodo.org/record/<id>/files/<filename>
    # We can ask user for ID or try to find it?
    pass 

def main():
    parser = argparse.ArgumentParser(description="Download Transitous GTFS feeds")
    parser.add_argument("--country", help="Filter by Country Code (e.g. DE, US)")
    parser.add_argument("--region", help="Filter by Region Name")
    parser.add_argument("--list", action="store_true", help="List available feeds matching filters")
    parser.add_argument("--download", action="store_true", help="Download matching feeds")
    parser.add_argument("--record-id", help="Zenodo Record ID (optional, for remote download)")
    parser.add_argument("--sandbox", action="store_true", help="Use Zenodo Sandbox instead of production")
    
    args = parser.parse_args()
    
    catalog = load_catalog()
    filtered = filter_feeds(catalog, args.country, args.region)
    
    print(f"Found {len(filtered)} feeds matching criteria.")
    
    if args.list:
        for feed in filtered:
            print(f" - {feed['name']} ({feed.get('country_code')}) -> {feed.get('archive_filename')}")
            
    if args.download:
        if not args.record_id:
            print("No Zenodo Record ID provided. Using original source URLs from Transitous.")
            print("To download from Zenodo Archive, provide --record-id <ID>")
        
        output_dir = Path("transitous_feeds")
        output_dir.mkdir(exist_ok=True)
        
        # Cache for downloaded shards to avoid re-downloading
        downloaded_shards = set()
        
        for feed in filtered:
            filename = feed.get('archive_filename')
            shard_file = feed.get('shard_file')
            
            if not filename:
                continue
                
            dest = output_dir / filename
            if dest.exists():
                print(f"Skipping {filename} (exists)")
                continue
            
            if args.record_id and shard_file:
                # 1. Download shard from Zenodo if needed
                shard_dest = Path(shard_file)
                if not shard_dest.exists() and shard_file not in downloaded_shards:
                    base = "https://sandbox.zenodo.org" if args.sandbox else "https://zenodo.org"
                    url = f"{base}/records/{args.record_id}/files/{shard_file}?download=1"
                    
                    print(f"📥 Downloading shard {shard_file} from Zenodo...")
                    try:
                        r = requests.get(url, stream=True)
                        r.raise_for_status()
                        with open(shard_dest, 'wb') as f:
                            for chunk in r.iter_content(chunk_size=1024*1024):
                                f.write(chunk)
                        downloaded_shards.add(shard_file)
                    except Exception as e:
                        print(f"❌ Error downloading shard {shard_file}: {e}")
                        continue
                
                # 2. Extract feed from shard
                if shard_dest.exists():
                    print(f"📂 Extracting {filename} from {shard_file}...")
                    try:
                        with zipfile.ZipFile(shard_dest, 'r') as zf:
                            zf.extract(filename, path=output_dir)
                    except Exception as e:
                        print(f"❌ Error extracting {filename}: {e}")
                else:
                    print(f"❌ Cannot extract {filename}: shard {shard_file} missing.")

            else:
                # Download directly from source
                url = feed['url']
                print(f"🌐 Downloading {filename} from source...")
                try:
                    r = requests.get(url, stream=True)
                    r.raise_for_status()
                    with open(dest, 'wb') as f:
                        for chunk in r.iter_content(chunk_size=8192):
                            f.write(chunk)
                except Exception as e:
                    print(f"❌ Error downloading {filename}: {e}")


if __name__ == "__main__":
    main()
