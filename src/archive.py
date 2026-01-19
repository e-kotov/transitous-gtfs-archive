#!/usr/bin/env python3
"""
Archive module for Transitous GTFS feeds.

Downloads allowed GTFS feeds and creates a zip archive for Zenodo upload.
With the disk space cleanup hack, we have ~55GB available, so we can
download all feeds before archiving.
"""

import argparse
import os
import sys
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
DEFAULT_FEEDS_DIR = Path("./output/feeds")
DEFAULT_ARCHIVE_NAME = "transitous-gtfs-{date}.zip"
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
CHUNK_SIZE = 8192  # 8KB chunks for streaming


def download_file(url: str, dest_path: Path, retries: int = MAX_RETRIES, progress: bool = False) -> bool:
    """
    Download a file with retry logic.
    
    Args:
        url: URL to download from
        dest_path: Local path to save file
        retries: Number of retry attempts
        progress: Show progress bar
        
    Returns:
        True if successful, False otherwise
    """
    for attempt in range(retries):
        try:
            response = requests.get(url, stream=True, timeout=60)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            
            # Ensure parent directory exists
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(dest_path, 'wb') as f:
                if progress and total_size > 0:
                    with tqdm(total=total_size, unit='B', unit_scale=True, desc=dest_path.name) as pbar:
                        for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                            if chunk:
                                f.write(chunk)
                                pbar.update(len(chunk))
                else:
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        if chunk:
                            f.write(chunk)
            
            return True
            
        except requests.RequestException as e:
            print(f"  ⚠ Attempt {attempt + 1}/{retries} failed: {e}")
            if attempt < retries - 1:
                time.sleep(RETRY_DELAY)
    
    return False


def download_all_feeds(
    feeds_dir: Path = DEFAULT_FEEDS_DIR,
    dry_run: bool = False,
    verbose: bool = True
) -> tuple[list[Path], list[str]]:
    """
    Download all allowed GTFS feeds to a local directory.
    
    Args:
        feeds_dir: Directory to save feeds
        dry_run: If True, only print what would be done
        verbose: If True, print progress information
        
    Returns:
        Tuple of (list of downloaded file paths, list of failed feed names)
    """
    if verbose:
        print("Fetching license information...")
    
    try:
        license_data = fetch_license_json()
    except requests.RequestException as e:
        print(f"❌ Failed to fetch license.json: {e}")
        return [], []
    
    allowed_feeds = get_allowed_feeds(license_data)
    
    if verbose:
        print(f"Found {len(allowed_feeds)} feeds allowed for redistribution")
    
    if dry_run:
        print("\n[DRY RUN] Would download the following feeds:")
        for feed in allowed_feeds:
            print(f"  • {feed['name']}: {feed['url']}")
        return [], []
    
    # Create feeds directory
    feeds_dir = Path(feeds_dir)
    feeds_dir.mkdir(parents=True, exist_ok=True)
    
    downloaded_files = []
    failed_feeds = []
    
    feed_iterator = tqdm(allowed_feeds, desc="Downloading feeds") if verbose else allowed_feeds
    
    for feed in feed_iterator:
        feed_name = feed['name']
        feed_url = feed['url']
        
        # Determine filename from URL
        url_filename = feed_url.split('/')[-1]
        if not url_filename.endswith('.zip'):
            # Sanitize feed name for filename
            safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in feed_name)
            url_filename = f"{safe_name}.zip"
        
        dest_path = feeds_dir / url_filename
        
        if download_file(feed_url, dest_path):
            downloaded_files.append(dest_path)
        else:
            print(f"❌ Failed to download: {feed_name}")
            failed_feeds.append(feed_name)
    
    return downloaded_files, failed_feeds


def create_archive(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    feeds_dir: Path = DEFAULT_FEEDS_DIR,
    archive_name: Optional[str] = None,
    dry_run: bool = False,
    verbose: bool = True
) -> Optional[Path]:
    """
    Create a GTFS archive from downloaded feeds.
    
    Downloads all feeds first, then creates a single zip archive.
    
    Args:
        output_dir: Directory to save the archive
        feeds_dir: Directory containing downloaded feeds
        archive_name: Name of the output zip file (or None for auto-generated)
        dry_run: If True, only print what would be done without downloading
        verbose: If True, print progress information
        
    Returns:
        Path to the created archive, or None if dry_run or failure
    """
    # Generate archive name with date
    date_str = datetime.now().strftime("%Y%m%d")
    if archive_name is None:
        archive_name = DEFAULT_ARCHIVE_NAME.format(date=date_str)
    
    # Ensure output directory exists
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / archive_name
    
    if dry_run:
        # Just show what feeds would be downloaded
        downloaded_files, _ = download_all_feeds(feeds_dir, dry_run=True, verbose=verbose)
        print(f"\n[DRY RUN] Would create archive: {archive_path}")
        return None
    
    # Download all feeds
    downloaded_files, failed_feeds = download_all_feeds(feeds_dir, dry_run=False, verbose=verbose)
    
    if not downloaded_files:
        print("❌ No feeds were downloaded successfully")
        return None
    
    # Download license.json for attribution
    license_path = feeds_dir / "license.json"
    try:
        response = requests.get(LICENSE_JSON_URL, timeout=30)
        response.raise_for_status()
        license_path.write_text(response.text)
        if verbose:
            print("✓ Downloaded license.json")
    except requests.RequestException as e:
        print(f"⚠ Warning: Could not download license.json: {e}")
    
    # Create the zip archive
    if verbose:
        print(f"\nCreating archive: {archive_path}")
    
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        # Add license.json first
        if license_path.exists():
            zf.write(license_path, "license.json")
        
        # Add all downloaded feeds
        for feed_path in tqdm(downloaded_files, desc="Adding to archive") if verbose else downloaded_files:
            zf.write(feed_path, f"feeds/{feed_path.name}")
    
    if verbose:
        print(f"\n{'=' * 40}")
        print(f"Archive created: {archive_path}")
        print(f"Successfully archived: {len(downloaded_files)} feeds")
        if failed_feeds:
            print(f"Failed to download: {len(failed_feeds)} feeds")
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
        "-f", "--feeds-dir",
        type=Path,
        default=DEFAULT_FEEDS_DIR,
        help="Directory to store downloaded feeds"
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
        feeds_dir=args.feeds_dir,
        archive_name=args.name,
        dry_run=args.dry_run,
        verbose=not args.quiet
    )
    
    if result is None and not args.dry_run:
        sys.exit(1)


if __name__ == "__main__":
    main()
