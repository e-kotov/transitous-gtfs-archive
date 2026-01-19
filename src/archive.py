#!/usr/bin/env python3
"""
Archive module for Transitous GTFS feeds.

Downloads allowed GTFS feeds to a directory for Zenodo upload.
With the disk space cleanup hack, we have ~55GB available, so we can
download all feeds before uploading.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Optional

import requests
from tqdm import tqdm

from .audit import get_allowed_feeds, fetch_license_json, LICENSE_JSON_URL


# Configuration
DEFAULT_OUTPUT_DIR = Path("./output/feeds")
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


def generate_readme(path: Path, feed_count: int):
    """
    Generate a README file to serve as the default preview on Zenodo.
    
    Args:
        path: Path to save the README
        feed_count: Total number of feeds available in this snapshot
    """
    # Load template
    from jinja2 import Environment, FileSystemLoader
    
    # Assuming templates are in 'templates' dir relative to root or we find them relative to script
    # This script is in src/, so templates is ../templates
    template_dir = Path(__file__).parent.parent / "templates"
    env = Environment(loader=FileSystemLoader(template_dir))
    template = env.get_template("README.md.jinja2")
    
    content = template.render(
        snapshot_date=time.strftime('%Y-%m-%d'),
        feed_count=feed_count
    )

    with open(path, "w") as f:
        f.write(content)



def download_all_feeds(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    limit: Optional[int] = None,
    dry_run: bool = False,
    verbose: bool = True
) -> tuple[int, int]:
    """
    Download all allowed GTFS feeds to a local directory.
    
    Args:
        output_dir: Directory to save feeds
        dry_run: If True, only print what would be done
        verbose: If True, print progress information
        
    Returns:
        Tuple of (count_success, count_failed)
    """
    if verbose:
        print("Fetching license information...")
    
    try:
        license_data = fetch_license_json()
    except requests.RequestException as e:
        print(f"❌ Failed to fetch license.json: {e}")
        return 0, 0
    
    allowed_feeds = get_allowed_feeds(license_data)
    
    if verbose:
        print(f"Found {len(allowed_feeds)} feeds allowed for redistribution")
    
    if dry_run:
        print("\n[DRY RUN] Would download the following feeds:")
        for feed in allowed_feeds:
            print(f"  • {feed['name']}: {feed['url']}")
        return len(allowed_feeds), 0
    
    # Create output directory
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Download raw license.json for attribution
    license_path = output_dir / "license.json"
    try:
        download_file(LICENSE_JSON_URL, license_path, progress=False)
        if verbose:
            print("✓ Downloaded license.json")
    except Exception as e:
        print(f"⚠ Warning: Could not download license.json: {e}")
    
    # Generate README for default preview
    readme_path = output_dir / "00_README.md"
    try:
        generate_readme(readme_path, len(allowed_feeds))
        if verbose:
            print("✓ Generated 00_README.md")
    except Exception as e:
        print(f"⚠ Warning: Could not generate README: {e}")
        
    # Copy download scripts
    import shutil
    scripts = ["download_data.py", "download_data.sh", "download_data.ps1", "download_data.R"]
    for script in scripts:
        try:
            src_script = Path(__file__).parent / script
            dst_script = output_dir / script
            shutil.copy(src_script, dst_script)
            if verbose:
                print(f"✓ Copied {script}")
        except Exception as e:
             print(f"⚠ Warning: Could not copy {script}: {e}")

    
    success_count = 0
    fail_count = 0
    downloaded_feeds_metadata = []
    
    feed_iterator = tqdm(allowed_feeds, desc="Downloading feeds") if verbose else allowed_feeds
    
    for feed in feed_iterator:
        feed_name = feed['name']
        feed_url = feed['url']
        
        # Determine filename: prefer 'filename' from metadata, then URL, then sanitized name
        if feed.get('filename'):
             url_filename = feed['filename']
        else:
            url_filename = feed_url.split('/')[-1]
            if not url_filename.endswith('.zip'):
                # Sanitize feed name for filename
                safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in feed_name)
                url_filename = f"{safe_name}.zip"
        
        dest_path = output_dir / url_filename
        
        if download_file(feed_url, dest_path):
            success_count += 1
            # Record metadata with the confirmed filename
            meta = feed.copy()
            meta['archive_filename'] = url_filename
            downloaded_feeds_metadata.append(meta)
        else:
            print(f"❌ Failed to download: {feed_name}")
            fail_count += 1
            
        if limit is not None and success_count >= limit:
            if verbose:
                print(f"\nReached download limit ({limit}). Stopping.")
            break
    
    # Save catalog.json with actual downloaded feeds and filenames
    import json
    catalog_path = output_dir / "01_catalog.json"
    try:
        with open(catalog_path, "w") as f:
            json.dump(downloaded_feeds_metadata, f, indent=2)
        if verbose:
            print("✓ Generated 01_catalog.json")
    except Exception as e:
         print(f"⚠ Warning: Could not generate catalog.json: {e}")
            
    if verbose:
        print(f"\n{'=' * 40}")
        print(f"Download complete!")
        print(f"Target directory: {output_dir}")
        print(f"Successfully downloaded: {success_count} feeds")
        if fail_count > 0:
            print(f"Failed to download: {fail_count} feeds")
            
    return success_count, fail_count


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Download allowed Transitous GTFS feeds"
    )
    parser.add_argument(
        "-o", "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to store downloaded feeds"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be done without downloading"
    )
    parser.add_argument(
        "-l", "--limit",
        type=int,
        default=None,
        help="Limit the number of feeds to download"
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress progress output"
    )
    
    args = parser.parse_args()
    
    success, failed = download_all_feeds(
        output_dir=args.output_dir,
        limit=args.limit,
        dry_run=args.dry_run,
        verbose=not args.quiet
    )
    
    if success == 0 and not args.dry_run:
        # If we expected downloads but got none, that might be an error
        # But if total feeds was 0, that's just empty state. 
        # For CI, we generally want to know if it worked.
        # Let's consider 0 success as failure if dry_run was false.
        pass


if __name__ == "__main__":
    main()
