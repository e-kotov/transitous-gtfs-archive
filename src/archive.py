#!/usr/bin/env python3
"""
Archive module for Transitous GTFS feeds.

Downloads allowed GTFS feeds using a stream-and-delete strategy
to minimize disk usage on constrained environments like GitHub Actions.
"""

import argparse
import os
import shutil
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from tqdm import tqdm

from .audit import get_allowed_feeds, fetch_license_json, LICENSE_JSON_URL


# Configuration
DEFAULT_OUTPUT_DIR = Path("./output")
DEFAULT_ARCHIVE_NAME = "transitous-gtfs-{date}.zip"
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
CHUNK_SIZE = 8192  # 8KB chunks for streaming


def download_file(url: str, dest_path: Path, retries: int = MAX_RETRIES) -> bool:
    """
    Download a file with retry logic.
    
    Args:
        url: URL to download from
        dest_path: Local path to save file
        retries: Number of retry attempts
        
    Returns:
        True if successful, False otherwise
    """
    for attempt in range(retries):
        try:
            response = requests.get(url, stream=True, timeout=60)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            
            with open(dest_path, 'wb') as f:
                if total_size > 0:
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        if chunk:
                            f.write(chunk)
                else:
                    # No content-length header, just write
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        if chunk:
                            f.write(chunk)
            
            return True
            
        except requests.RequestException as e:
            print(f"  ⚠ Attempt {attempt + 1}/{retries} failed: {e}")
            if attempt < retries - 1:
                time.sleep(RETRY_DELAY)
    
    return False


def create_archive(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    archive_name: Optional[str] = None,
    dry_run: bool = False,
    verbose: bool = True
) -> Optional[Path]:
    """
    Create a GTFS archive using stream-and-delete strategy.
    
    Downloads feeds one-by-one, adds them to a zip archive,
    and immediately deletes the temporary file to minimize disk usage.
    
    Args:
        output_dir: Directory to save the archive
        archive_name: Name of the output zip file (or None for auto-generated)
        dry_run: If True, only print what would be done without downloading
        verbose: If True, print progress information
        
    Returns:
        Path to the created archive, or None if dry_run
    """
    # Generate archive name with date
    date_str = datetime.now().strftime("%Y%m%d")
    if archive_name is None:
        archive_name = DEFAULT_ARCHIVE_NAME.format(date=date_str)
    
    # Ensure output directory exists
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / archive_name
    
    # Fetch license data and allowed feeds
    if verbose:
        print("Fetching license information...")
    
    try:
        license_data = fetch_license_json()
    except requests.RequestException as e:
        print(f"❌ Failed to fetch license.json: {e}")
        return None
    
    allowed_feeds = get_allowed_feeds(license_data)
    
    if verbose:
        print(f"Found {len(allowed_feeds)} feeds allowed for redistribution")
    
    if dry_run:
        print("\n[DRY RUN] Would download the following feeds:")
        for feed in allowed_feeds:
            print(f"  • {feed['name']}: {feed['url']}")
        print(f"\n[DRY RUN] Would create archive: {archive_path}")
        return None
    
    # Create temporary directory for downloads
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # First, save the license.json for attribution
        license_path = temp_path / "license.json"
        try:
            response = requests.get(LICENSE_JSON_URL, timeout=30)
            response.raise_for_status()
            license_path.write_text(response.text)
        except requests.RequestException as e:
            print(f"⚠ Warning: Could not save license.json: {e}")
        
        # Create the zip archive
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            # Add license.json first
            if license_path.exists():
                zf.write(license_path, "license.json")
                if verbose:
                    print("✓ Added license.json to archive")
            
            # Download and add each feed
            success_count = 0
            fail_count = 0
            
            feed_iterator = tqdm(allowed_feeds, desc="Downloading feeds") if verbose else allowed_feeds
            
            for feed in feed_iterator:
                feed_name = feed['name']
                feed_url = feed['url']
                
                # Determine filename from URL
                url_filename = feed_url.split('/')[-1]
                if not url_filename.endswith('.zip'):
                    url_filename = f"{feed_name}.zip"
                
                temp_file = temp_path / url_filename
                
                # Download the feed
                if download_file(feed_url, temp_file):
                    # Add to archive
                    archive_filename = f"feeds/{url_filename}"
                    zf.write(temp_file, archive_filename)
                    
                    # Immediately delete to save space
                    temp_file.unlink()
                    
                    success_count += 1
                else:
                    print(f"❌ Failed to download: {feed_name}")
                    fail_count += 1
        
        if verbose:
            print(f"\n{'=' * 40}")
            print(f"Archive created: {archive_path}")
            print(f"Successfully archived: {success_count} feeds")
            if fail_count > 0:
                print(f"Failed to download: {fail_count} feeds")
            print(f"Archive size: {archive_path.stat().st_size / (1024*1024):.2f} MB")
    
    return archive_path


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Create a GTFS archive from Transitous feeds"
    )
    parser.add_argument(
        "-o", "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Output directory for the archive"
    )
    parser.add_argument(
        "-n", "--name",
        type=str,
        default=None,
        help="Archive filename (default: auto-generated with date)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be done without downloading"
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress progress output"
    )
    
    args = parser.parse_args()
    
    result = create_archive(
        output_dir=args.output_dir,
        archive_name=args.name,
        dry_run=args.dry_run,
        verbose=not args.quiet
    )
    
    if result is None and not args.dry_run:
        sys.exit(1)


if __name__ == "__main__":
    main()
