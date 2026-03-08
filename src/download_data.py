#!/usr/bin/env python3
"""
Transitous GTFS Archive Downloader

This script helps you filter and download GTFS feeds from this Zenodo archive.
It uses '02_catalog.csv' to identify available feeds.

Usage:
    python download_data.py --country DE
    python download_data.py --all
    python download_data.py --list
    python download_data.py --download --record-id <zenodo_id>
"""

import argparse
import csv
import os
import sys
import requests
import zipfile
from pathlib import Path
from typing import List, Dict, Any

# Catalog filename (Standardized with prefix for Zenodo sorting)
CATALOG_FILENAME = "02_catalog.csv"

def load_catalog() -> List[Dict[str, Any]]:
    """Load the CSV catalog into a list of dictionaries."""
    if os.path.exists(CATALOG_FILENAME):
        with open(CATALOG_FILENAME, encoding='utf-8') as f:
            reader = csv.DictReader(f)
            return list(reader)
            
    print(f"❌ Error: {CATALOG_FILENAME} not found.")
    print("Please download it from the Zenodo record or run this script in the extracted archive folder.")
    sys.exit(1)

def filter_feeds(catalog: List[Dict[str, Any]], country: str = None, region: str = None) -> List[Dict[str, Any]]:
    """Filter feeds based on country code or name snippet."""
    filtered = []
    for feed in catalog:
        match = True
        # Filter by country code (exact) or country name (partial)
        if country:
            c_code = feed.get('country_code', '').upper()
            c_name = feed.get('country_name', '').upper()
            
            # If user provided a 2-letter string, assume it's a country code and match exactly
            if len(country) == 2:
                if country.upper() != c_code:
                    match = False
            # Otherwise, allow partial match on country name
            elif country.upper() not in c_name:
                match = False
                
        # Region filter (partial match on feed name or country name as fallback)
        if region:
            f_name = feed.get('feed_name', '').lower()
            if region.lower() not in f_name:
                match = False
        
        if match:
            filtered.append(feed)
    return filtered

def main():
    parser = argparse.ArgumentParser(description="Download Transitous GTFS feeds")
    parser.add_argument("--country", help="Filter by Country Code (e.g. DE) or Name (e.g. Germany)")
    parser.add_argument("--region", help="Filter by Region Name (partial match on feed title)")
    parser.add_argument("--list", action="store_true", help="List available feeds matching filters")
    parser.add_argument("--download", action="store_true", help="Download matching feeds")
    parser.add_argument("--record-id", help="Zenodo Record ID for remote download (constructs URL automatically)")
    parser.add_argument("--sandbox", action="store_true", help="Use Zenodo Sandbox instead of production")
    parser.add_argument("--output-dir", default="transitous_feeds", help="Directory to save feeds (default: transitous_feeds)")
    parser.add_argument("--keep-shards", action="store_true", help="Keep downloaded shard ZIPs after extraction")
    
    args = parser.parse_args()
    
    catalog = load_catalog()
    filtered = filter_feeds(catalog, args.country, args.region)
    
    if not filtered:
        print("No feeds found matching your criteria.")
        return

    print(f"Found {len(filtered)} feeds matching criteria.")
    
    if args.list:
        for feed in filtered:
            print(f" - {feed['feed_name']} ({feed.get('country_code')}) -> {feed.get('archive_filename')}")
            
    if args.download:
        output_dir = Path(args.output_dir)
        output_dir.mkdir(exist_ok=True)
        
        # Cache for downloaded shards to avoid re-downloading the same big ZIP multiple times
        downloaded_shards = set()
        
        for feed in filtered:
            filename = feed.get('archive_filename')
            shard_file = feed.get('shard_file')
            
            if not filename:
                continue
                
            dest = output_dir / filename
            if dest.exists():
                print(f"Skipping {filename} (already exists in {args.output_dir})")
                continue
            
            if args.record_id and shard_file:
                # 1. Remote download from Zenodo via record ID
                shard_path = Path(shard_file)
                
                if not shard_path.exists() and shard_file not in downloaded_shards:
                    domain = "sandbox.zenodo.org" if args.sandbox else "zenodo.org"
                    url = f"https://{domain}/records/{args.record_id}/files/{shard_file}?download=1"
                    
                    print(f"📥 Downloading shard {shard_file} from Zenodo...")
                    try:
                        r = requests.get(url, stream=True, timeout=60)
                        r.raise_for_status()
                        with open(shard_path, 'wb') as f:
                            for chunk in r.iter_content(chunk_size=1024*1024):
                                if chunk:
                                    f.write(chunk)
                        downloaded_shards.add(shard_file)
                    except Exception as e:
                        print(f"❌ Error downloading shard {shard_file}: {e}")
                        continue
                
                # 2. Extract specific feed from the downloaded shard
                if shard_path.exists():
                    print(f"📂 Extracting {filename} from {shard_file}...")
                    try:
                        with zipfile.ZipFile(shard_path, 'r') as zf:
                            zf.extract(filename, path=output_dir)
                    except Exception as e:
                        print(f"❌ Error extracting {filename}: {e}")
                    
                    # Optional: cleanup shard after processing all feeds in it? 
                    # Logic here is simple: we keep it until the end of the script unless we implement cleanup.
                else:
                    print(f"❌ Cannot extract {filename}: shard {shard_file} missing.")

            else:
                # Fallback: Download directly from original source URL (Transitous)
                url = feed.get('source_url')
                if not url:
                    print(f"⚠ No source URL or Record ID available for {filename}")
                    continue
                    
                print(f"🌐 Downloading {filename} from original source...")
                try:
                    r = requests.get(url, stream=True, timeout=60)
                    r.raise_for_status()
                    with open(dest, 'wb') as f:
                        for chunk in r.iter_content(chunk_size=8192):
                            if chunk:
                                f.write(chunk)
                except Exception as e:
                    print(f"❌ Error downloading {filename} from source: {e}")

        # Final cleanup of shards if not requested to keep them
        if not args.keep_shards and args.record_id:
            for shard in downloaded_shards:
                shard_p = Path(shard)
                if shard_p.exists():
                    print(f"🧹 Cleaning up shard {shard}...")
                    shard_p.unlink()

if __name__ == "__main__":
    main()
