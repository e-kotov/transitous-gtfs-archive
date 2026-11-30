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
from typing import Optional, List, Dict
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

import requests
from . import HTTP_HEADERS
import zipfile
import urllib.parse
import hashlib
from tqdm import tqdm

from .audit import get_allowed_feeds, LICENSE_JSON_URL
from .discovery import (
    fetch_directory_index,
    parse_directory_listing,
    enrich_file_metadata,
    list_subdirectory_files,
    DIRECTORY_URL,
)


# Configuration
DEFAULT_OUTPUT_DIR = Path("./output/feeds")

# Weekly snapshots of the Transitous GTFS folder kept by a Transitous maintainer
# (https://github.com/public-transport/transitous/issues/1617).
MIRROR_BASE_URL = "https://mirror.traines.eu/transitous-gtfs/"
# Unprocessed feeds as Transitous downloaded them (nginx: /source-data/raw/ ->
# downloads/; /gtfs/ and /source-data/processed/ both serve out/). This folder
# has no license.json, config.yml or scripts/; those come from DIRECTORY_URL.
RAW_DIRECTORY_URL = "https://api.transitous.org/source-data/raw/"
# The mirror's _README.txt: "starting 2026-10-07, archive of
# https://api.transitous.org/source-data/raw/ (unprocessed feeds), before,
# archive of https://api.transitous.org/source-data/processed/ (feeds
# processed by gtfsclean)".
MIRROR_RAW_SINCE = "2026-10-07"

VARIANT_DESCRIPTIONS = {
    "processed": (
        "Feeds as processed by Transitous (cleaned with gtfsclean/gtfstidy; "
        "invalid trips or agencies and parts duplicated in other feeds may be "
        "removed, so a file need not cover its source's full area)."
    ),
    "raw": (
        "Feeds as downloaded by Transitous from their sources, before "
        "Transitous processing."
    ),
}
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
CHUNK_SIZE = 8192  # 8KB chunks for streaming

# Alphabetical buckets for stable sharding
SHARD_BUCKETS = {
    'abc': 'abc', 'def': 'def', 'ghi': 'ghi', 'jkl': 'jkl',
    'mno': 'mno', 'pqr': 'pqr', 'stu': 'stu', 'vwx': 'vwx', 'yz': 'yz'
}

def get_shard_name(country_code: str) -> str:
    """Determine the shard name based on the first character of country code."""
    if not country_code:
        return "misc"
    char = country_code[0].lower()
    for bucket in SHARD_BUCKETS:
        if char in bucket:
            return f"feeds_{bucket}.zip"
    return "feeds_misc.zip"


def parse_http_date(date_str: str) -> Optional[tuple[int, int, int, int, int, int]]:
    """Parse HTTP date string (e.g. '30-Dec-2025 19:56') into a time tuple for zipfile."""
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str, "%d-%b-%Y %H:%M")
        return (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)
    except ValueError:
        return None


def download_file(url: str, dest_path: Path, retries: int = MAX_RETRIES, progress: bool = False) -> Optional[str]:
    """
    Download a file with retry logic and calculate SHA-256 checksum.
    
    Args:
        url: URL to download from
        dest_path: Local path to save file
        retries: Number of retry attempts
        progress: Show progress bar
        
    Returns:
        SHA-256 hex string if successful, None otherwise
    """
    for attempt in range(retries):
        try:
            response = requests.get(url, stream=True, timeout=60, headers=HTTP_HEADERS)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            
            # Ensure parent directory exists
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            
            sha256_hash = hashlib.sha256()
            
            with open(dest_path, 'wb') as f:
                if progress and total_size > 0:
                    with tqdm(total=total_size, unit='B', unit_scale=True, desc=dest_path.name) as pbar:
                        for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                            if chunk:
                                f.write(chunk)
                                sha256_hash.update(chunk)
                                pbar.update(len(chunk))
                else:
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        if chunk:
                            f.write(chunk)
                            sha256_hash.update(chunk)
            
            return sha256_hash.hexdigest()
            
        except requests.RequestException as e:
            print(f"  ⚠ Attempt {attempt + 1}/{retries} failed: {e}")
            if attempt < retries - 1:
                time.sleep(RETRY_DELAY)
    
    return None


def generate_readme(path: Path, feed_count: int, total_size: str, provenance: Optional[Dict] = None):
    """
    Generate a README file to serve as the default preview on Zenodo.

    Args:
        path: Path to save the README
        feed_count: Total number of feeds available in this snapshot
        total_size: Human-readable total size of all downloaded files
        provenance: Snapshot date, source, variant and licence-list source
    """
    provenance = provenance or {}
    # Load template
    from jinja2 import Environment, FileSystemLoader
    
    # Assuming templates are in 'templates' dir relative to root or we find them relative to script
    # This script is in src/, so templates is ../templates
    template_dir = Path(__file__).parent.parent / "templates"
    env = Environment(loader=FileSystemLoader(template_dir))
    template = env.get_template("README.md.jinja2")
    
    content = template.render(
        snapshot_date=provenance.get("snapshot_date") or time.strftime('%Y-%m-%d'),
        feed_count=feed_count,
        total_size=total_size,
        p=provenance,
    )

    with open(path, "w") as f:
        f.write(content)


def generate_catalog_csv(path: Path, feeds: list):
    """
    Generate a CSV catalog file with rich metadata for all downloaded feeds.
    Follows Frictionless Tabular Data Resource conventions.
    
    Args:
        path: Path to save the CSV file
        feeds: List of feed dictionaries (from downloaded_feeds_metadata)
    """
    import csv
    
    # Sort by archive_filename for deterministic output
    sorted_feeds = sorted(feeds, key=lambda x: x.get('archive_filename', ''))
    
    fieldnames = [
        'archive_filename',
        'sha256_checksum', 
        'shard_file',
        'feed_name',
        'country_code',
        'country_name',
        'license_spdx',
        'source_url',
        'source_last_modified',
        'in_license_list'
    ]
    
    with open(path, "w", newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        
        for feed in sorted_feeds:
            # Only include feeds that were successfully downloaded
            if feed.get('checksum') and feed.get('archive_filename'):
                writer.writerow({
                    'archive_filename': feed.get('archive_filename', ''),
                    'sha256_checksum': feed.get('checksum', ''),
                    'shard_file': feed.get('shard_file', ''),
                    'feed_name': feed.get('human_name') or feed.get('name', ''),
                    'country_code': feed.get('country_code', ''),
                    'country_name': feed.get('country_name', ''),
                    'license_spdx': feed.get('spdx_license_identifier', ''),
                    'source_url': feed.get('source', ''),
                    'source_last_modified': feed.get('source_last_modified', ''),
                    'in_license_list': 'true' if feed.get('in_license_list') else 'false'
                })


def calculate_file_hash(path: Path) -> str:
    """Calculate SHA-256 hash of a file."""
    sha256_hash = hashlib.sha256()
    with open(path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def generate_datapackage_json(path: Path, feeds: list, shards: list, base_dir: Path,
                              provenance: Optional[Dict] = None):
    """
    Generate a Frictionless Data Package descriptor (datapackage.json).

    Args:
        path: Path to save the datapackage.json
        feeds: List of feed dictionaries (for metadata)
        shards: List of shard filenames present in the archive
        base_dir: Directory containing the shard files
        provenance: Snapshot date, source, variant and licence-list source
    """
    import json
    provenance = provenance or {}

    # Define the schema for catalog.csv
    catalog_schema = {
        "fields": [
            {"name": "archive_filename", "type": "string", "description": "Filename of the feed within its shard"},
            {"name": "sha256_checksum", "type": "string", "description": "SHA-256 hash of the feed file"},
            {"name": "shard_file", "type": "string", "description": "Name of the shard ZIP containing this feed"},
            {"name": "feed_name", "type": "string", "description": "Human-readable name of the feed/agency"},
            {"name": "country_code", "type": "string", "description": "ISO country code"},
            {"name": "country_name", "type": "string", "description": "Full country name"},
            {"name": "license_spdx", "type": "string", "description": "SPDX license identifier if known"},
            {"name": "source_url", "type": "string", "format": "uri", "description": "Original source URL of the feed"},
            {"name": "source_last_modified", "type": "string", "description": "Last-Modified time of the file in the source directory listing (dd-Mon-yyyy HH:MM, server time)"},
            {"name": "in_license_list", "type": "boolean", "description": "Whether the snapshot's license.json lists this file; unlisted files carry no attribution metadata and may be stale leftovers on the Transitous server"}
        ],
        "primaryKey": ["archive_filename"]
    }
    
    # Build resources list (v2.0 uses 'type' instead of deprecated 'profile')
    catalog_path = base_dir / "catalog.csv"
    resources = [
        {
            "name": "catalog",
            "path": "catalog.csv",
            "type": "table",
            "schema": catalog_schema,
            "description": "Index of all GTFS feeds in this archive with checksums and metadata",
            "hash": f"sha256:{calculate_file_hash(catalog_path)}" if catalog_path.exists() else None,
            "bytes": catalog_path.stat().st_size if catalog_path.exists() else None
        }
    ]

    # Add shard files as data resources
    for shard in sorted(shards):
        shard_path = base_dir / shard
        resources.append({
            "name": shard.replace('.zip', '').replace('_', '-'),
            "path": shard,
            "mediatype": "application/zip",
            "description": "Shard containing bundled GTFS feeds",
            "hash": f"sha256:{calculate_file_hash(shard_path)}" if shard_path.exists() else None,
            "bytes": shard_path.stat().st_size if shard_path.exists() else None
        })

    # Other files (licence list, Transitous config and scripts) as plain resources
    for extra in ("license.json", "config.yml", "transitous_scripts.zip"):
        extra_path = base_dir / extra
        if extra_path.exists():
            resources.append({
                "name": extra.replace('.', '-').replace('_', '-'),
                "path": extra,
                "description": {
                    "license.json": "Transitous licence and attribution list for the feeds in this snapshot",
                    "config.yml": "Transitous/MOTIS import configuration at the time of the snapshot",
                    "transitous_scripts.zip": "Transitous Lua preprocessing scripts at the time of the snapshot",
                }[extra],
                "hash": f"sha256:{calculate_file_hash(extra_path)}",
                "bytes": extra_path.stat().st_size,
            })

    snapshot_date = provenance.get("snapshot_date") or datetime.now().strftime('%Y-%m-%d')
    variant = provenance.get("variant", "processed")
    sources = [{"title": f"Transitous GTFS feeds ({variant})", "path": provenance.get("source_url", DIRECTORY_URL)}]
    if provenance.get("license_source"):
        sources.append({"title": "Licence list", "path": provenance["license_source"]})
    datapackage = {
        "$schema": "https://datapackage.org/profiles/2.0/datapackage.json",
        "name": "transitous-gtfs-archive",
        "title": f"Transitous GTFS Archive {snapshot_date}",
        "description": (
            f"Snapshot of the GTFS feeds published by Transitous, captured on {snapshot_date}. "
            + VARIANT_DESCRIPTIONS[variant]
        ),
        "homepage": "https://github.com/e-kotov/transitous-gtfs-archive",
        "version": snapshot_date,
        "created": datetime.now().isoformat() + "Z",
        "sources": sources,
        "transitous_snapshot": provenance,
        "licenses": [
            {
                "name": "various",
                "title": "Various - See catalog.csv and 01_LICENSE.md for details",
                "path": "01_LICENSE.md"
            }
        ],
        "resources": resources
    }
    
    with open(path, "w") as f:
        json.dump(datapackage, f, indent=2)


def generate_license_md(path: Path, feeds: list, provenance: Optional[Dict] = None):
    """
    Generate a visual license snapshot file (LICENSE.md).

    Args:
        path: Path to save the LICENSE.md
        feeds: List of feed dictionaries (from license.json)
        provenance: Snapshot date, source, variant and licence-list source
    """
    provenance = provenance or {}
    # Files without a license.json entry carry no attribution; they are
    # listed separately instead of under "Unknown Country".
    unlisted = sorted(f.get('filename') or '' for f in feeds if f.get('in_license_list') is False)
    feeds = [f for f in feeds if f.get('in_license_list') is not False]
    # Load template
    from jinja2 import Environment, FileSystemLoader
    
    template_dir = Path(__file__).parent.parent / "templates"
    env = Environment(loader=FileSystemLoader(template_dir))
    template = env.get_template("LICENSE.md.jinja2")
    
    # 1. Group feeds by Country -> Subdivision -> Feed Name
    countries = {} 
    
    for feed in feeds:
        c_name = feed.get('country_name') or "Unknown Country"
        s_name = feed.get('subdivision_name') or "" 
        f_name = feed.get('human_name') or feed.get('name') or "Unknown Feed"
        
        if c_name not in countries:
            countries[c_name] = {}
        if s_name not in countries[c_name]:
            countries[c_name][s_name] = {}
        if f_name not in countries[c_name][s_name]:
            countries[c_name][s_name][f_name] = []
            
        # Parse host for display
        if 'source' in feed and feed['source']:
            try:
                feed['source_host'] = urllib.parse.urlparse(feed['source']).hostname
            except:
                feed['source_host'] = "unknown-host"
        else:
            feed['source_host'] = "unknown"
            
        countries[c_name][s_name][f_name].append(feed)
        
    # 2. Sort keys to create structured list for Jinja2
    sorted_countries = []
    
    # Sort countries alphabetically
    for c_name in sorted(countries.keys()):
        all_subs = countries[c_name]
        sorted_subs = []
        
        # Sort subdivisions alphabetically
        for s_name in sorted(all_subs.keys()):
            all_feed_names = all_subs[s_name]
            sorted_feed_groups = []
            
            # Sort feed names alphabetically
            for f_name in sorted(all_feed_names.keys()):
                feeds_list = all_feed_names[f_name]
                # No internal sorting needed if they are identical sources, 
                # but maybe sort by separate filename to be deterministic
                feeds_list.sort(key=lambda f: f.get('filename') or "")
                
                sorted_feed_groups.append({
                    'name': f_name,
                    'feeds': feeds_list
                })
            
            sorted_subs.append({
                'name': s_name,
                'feed_groups': sorted_feed_groups
            })
            
        sorted_countries.append({
            'name': c_name,
            'subdivisions': sorted_subs
        })
            
    content = template.render(countries=sorted_countries, p=provenance, unlisted=unlisted)

    with open(path, "w") as f:
        f.write(content)




def write_sha256sums(output_dir: Path) -> None:
    """Write sha256sums.txt for all top-level files except itself."""
    lines = [
        f"{calculate_file_hash(f)}  {f.name}"
        for f in sorted(output_dir.iterdir())
        if f.is_file() and not f.name.startswith('.') and f.name != "sha256sums.txt"
    ]
    (output_dir / "sha256sums.txt").write_text("\n".join(lines) + "\n")


def read_bytes(source: str) -> bytes:
    """Read a local path or an http(s) URL."""
    if source.startswith(("http://", "https://")):
        response = requests.get(source, timeout=120, headers=HTTP_HEADERS)
        response.raise_for_status()
        return response.content
    return Path(source).read_bytes()


def archive_transitous_config(base_url: str, output_dir: Path, verbose: bool = True) -> None:
    """
    Save Transitous' config.yml and bundle its scripts/*.lua into
    transitous_scripts.zip, if the source directory has them.
    """
    response = requests.get(f"{base_url}config.yml", timeout=60, headers=HTTP_HEADERS)
    if response.status_code == 200:
        (output_dir / "config.yml").write_bytes(response.content)
        if verbose:
            print("✓ Saved config.yml")
    elif verbose:
        print(f"ℹ No config.yml in source (HTTP {response.status_code})")

    response = requests.get(f"{base_url}scripts/", timeout=60, headers=HTTP_HEADERS)
    if response.status_code != 200:
        if verbose:
            print(f"ℹ No scripts/ folder in source (HTTP {response.status_code})")
        return
    names = list_subdirectory_files(response.text, ".lua")
    if not names:
        return
    with zipfile.ZipFile(output_dir / "transitous_scripts.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            r = requests.get(f"{base_url}scripts/{urllib.parse.quote(name)}", timeout=60, headers=HTTP_HEADERS)
            r.raise_for_status()
            # Fixed timestamp keeps the ZIP reproducible
            zf.writestr(zipfile.ZipInfo(f"scripts/{name}"), r.content, compress_type=zipfile.ZIP_DEFLATED)
    if verbose:
        print(f"✓ Bundled {len(names)} Lua scripts into transitous_scripts.zip")


def process_shard(
    shard_filename: str, 
    shard_feeds: List[Dict], 
    output_dir: Path, 
    verbose: bool = True
) -> List[Dict]:
    """
    Process a single shard: download feeds, bundle into zip, and cleanup.
    
    Returns:
        List of metadata for successfully downloaded feeds in this shard.
    """
    if verbose:
        print(f"\n📦 Processing shard: {shard_filename} ({len(shard_feeds)} feeds)")
    
    shard_path = output_dir / shard_filename
    temp_dir = output_dir / f"temp_{shard_filename.replace('.zip', '').replace('_', '-')}"
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    downloaded_metadata = []
    current_shard_files = []

    for feed in shard_feeds:
        feed_name = feed.get('human_name') or feed.get('name')
        feed_url = feed['url']
        
        # Determine filename: prefer 'filename' from metadata
        url_filename = feed.get('filename')
        if not url_filename:
            url_filename = feed_url.split('/')[-1]
            if not url_filename.endswith('.zip'):
                safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in feed_name)
                url_filename = f"{safe_name}.zip"
        
        url_filename = urllib.parse.unquote(url_filename)
        dest_path = temp_dir / url_filename
        
        checksum = download_file(feed_url, dest_path)
        if checksum:
            meta = feed.copy()
            meta['checksum'] = checksum
            meta['checksum_type'] = "sha256"
            meta['shard_file'] = shard_filename
            meta['archive_filename'] = url_filename
            downloaded_metadata.append(meta)
            current_shard_files.append((dest_path, url_filename, meta))
        else:
            if verbose:
                print(f"❌ Failed to download: {feed_name}")

    # Zip the shard using ZIP_STORED (0 compression)
    if current_shard_files:
        if verbose:
            print(f"📝 Bundling {len(current_shard_files)} feeds into {shard_filename}...")
        
        # Sort files for deterministic zip
        current_shard_files.sort(key=lambda x: x[1])
        
        # If shard zip already exists, we might want to overwrite or append.
        # specification says "a" (append) but maybe "w" is better for fresh start per run.
        # But sharding is stable, so "w" is likely better to avoid duplicates if re-run.
        with zipfile.ZipFile(shard_path, 'w', zipfile.ZIP_STORED) as zf:
            for file_path, arcname, meta in current_shard_files:
                # Use source_last_modified if available
                zip_info = zipfile.ZipInfo(arcname)
                date_tuple = parse_http_date(meta.get('source_last_modified'))
                if date_tuple:
                    zip_info.date_time = date_tuple
                else:
                    # Fallback to current time if discovery failed to get date
                    now = datetime.now()
                    zip_info.date_time = (now.year, now.month, now.day, now.hour, now.minute, now.second)
                
                zip_info.compress_type = zipfile.ZIP_STORED
                
                with open(file_path, 'rb') as f:
                    # writestr allows us to provide ZipInfo with explicit timestamp
                    zf.writestr(zip_info, f.read())
        
        # Cleanup temp files
        import shutil
        shutil.rmtree(temp_dir)
        
    return downloaded_metadata


def download_all_feeds(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    limit: Optional[int] = None,
    country: Optional[str] = None,
    shard_filter: Optional[str] = None,
    dry_run: bool = False,
    verbose: bool = True,
    base_url: str = DIRECTORY_URL,
    snapshot_date: Optional[str] = None,
    variant: str = "processed",
    license_source: Optional[str] = None,
    max_workers: int = 4,
    license_origin: Optional[str] = None,
    config_base_url: Optional[str] = None,
) -> tuple[int, int]:
    """
    Download all allowed GTFS feeds to a local directory.

    Args:
        output_dir: Directory to save feeds
        limit: Total limit on number of feeds to download
        country: Optional country code to filter (e.g. 'LI')
        shard_filter: Optional shard filename to filter (e.g. 'feeds_abc.zip')
        dry_run: If True, only print what would be done
        verbose: If True, print progress information
        base_url: Directory listing to archive (Transitous API or a dated
            mirror snapshot); must end with '/'
        snapshot_date: Date the feeds were captured (YYYY-MM-DD); defaults to today
        variant: 'processed' or 'raw' feeds (see VARIANT_DESCRIPTIONS)
        license_source: Path or URL of the licence list; defaults to
            `<base_url>license.json`
        max_workers: Number of shards downloaded in parallel
        license_origin: Where a local licence-list copy came from (URL and
            date); recorded instead of the local path
        config_base_url: Where to take config.yml and scripts/ from
            (default: base_url)

    Returns:
        Tuple of (count_success, count_failed)
    """
    if variant not in VARIANT_DESCRIPTIONS:
        raise ValueError(f"variant must be one of {sorted(VARIANT_DESCRIPTIONS)}")
    if not base_url.endswith('/'):
        base_url += '/'
    license_source = license_source or f"{base_url}license.json"
    # A local copy is recorded by its origin, never by its local path
    if license_origin is None:
        license_origin = license_source if license_source.startswith(("http://", "https://")) else Path(license_source).name
    provenance = {
        "snapshot_date": snapshot_date or datetime.now().strftime('%Y-%m-%d'),
        "source_url": base_url,
        "variant": variant,
        "variant_description": VARIANT_DESCRIPTIONS[variant],
        "license_source": license_origin,
        "archived_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }

    if verbose:
        print(f"Discovering feeds in {base_url} ({variant}); licence list: {license_source}")

    try:
        # Phase 1: Discovery & Enrichment
        html = fetch_directory_index(base_url)
        discovered_files = parse_directory_listing(html)
        license_bytes = read_bytes(license_source)
        import json
        license_data = json.loads(license_bytes)
        provenance["license_sha256"] = hashlib.sha256(license_bytes).hexdigest()

        # Get allowed feeds from license.json as baseline
        allowed_feeds_baseline = get_allowed_feeds(license_data)

        # Enrich discovered files with baseline metadata
        all_feeds = enrich_file_metadata(discovered_files, allowed_feeds_baseline, base_url=base_url)

    except (requests.RequestException, OSError, ValueError) as e:
        print(f"❌ Failed to fetch discovery or license data: {e}")
        return 0, 0

    provenance["files_in_listing"] = len(discovered_files)
    provenance["files_not_in_license_list"] = sum(1 for f in all_feeds if not f.get("in_license_list"))
    
    # Filter by country if specified
    if country:
        country = country.upper()
        if verbose:
            print(f"Filtering feeds for country code: {country}")
        all_feeds = [
            f for f in all_feeds 
            if f.get('country_code', '').upper() == country or 
               f.get('country_code', '').upper().startswith(f"{country}-")
        ]
    
    if verbose:
        print(f"Found {len(all_feeds)} feeds discovered for archival")
    
    # Group feeds by shard
    shards = {}
    for feed in all_feeds:
        iso = feed.get('country_code', 'misc')
        country_part = iso.split('-')[0] if iso else 'misc'
        shard = get_shard_name(country_part)
        
        # Filter by shard if requested
        if shard_filter and shard != shard_filter:
            continue
            
        if shard not in shards:
            shards[shard] = []
        shards[shard].append(feed)

    if verbose:
        print(f"Grouped into {len(shards)} shards")

    if dry_run:
        print("\n[DRY RUN] Would process the following shards and feeds:")
        for shard, feeds in shards.items():
            print(f"  📦 {shard}: {len(feeds)} feeds")
            if verbose and len(feeds) < 10:  # Don't spam if many
                for f in feeds:
                    print(f"    • {f.get('name')}: {f['url']}")
        return len(all_feeds), 0
    
    # Create output directory
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Keep the exact licence-list bytes used for attribution
    (output_dir / "license.json").write_bytes(license_bytes)
    if verbose:
        print("✓ Saved license.json")

    # Transitous import configuration and Lua scripts, when the source has them
    # (processed mirror snapshots and the live API do; raw mirror snapshots do not)
    archive_transitous_config(config_base_url or base_url, output_dir, verbose=verbose)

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

    # Process shards in parallel
    downloaded_feeds_metadata = []
    
    # Apply limit globally if needed
    if limit:
        count = 0
        limited_shards = {}
        for shard, feeds in shards.items():
            shard_feeds = []
            for f in feeds:
                if count < limit:
                    shard_feeds.append(f)
                    count += 1
                else:
                    break
            if shard_feeds:
                limited_shards[shard] = shard_feeds
            if count >= limit:
                break
        shards = limited_shards

    # Using ThreadPoolExecutor for shard-level parallelism
    # Max workers set to 4 to avoid overwhelming the server/disk
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(process_shard, shard, feeds, output_dir, verbose): shard 
            for shard, feeds in shards.items()
        }
        
        for future in futures:
            try:
                shard_metadata = future.result()
                downloaded_feeds_metadata.extend(shard_metadata)
            except Exception as e:
                shard_name = futures[future]
                print(f"❌ Error processing shard {shard_name}: {e}")

    success_count = len(downloaded_feeds_metadata)
    fail_count = sum(len(feeds) for feeds in shards.values()) - success_count
    
    # Save catalog.csv
    catalog_csv_path = output_dir / "catalog.csv"
    try:
        generate_catalog_csv(catalog_csv_path, downloaded_feeds_metadata)
        if verbose:
            print("✓ Generated catalog.csv")
    except Exception as e:
        print(f"⚠ Warning: Could not generate catalog.csv: {e}")
    
    # Collect shard filenames for datapackage.json
    shard_files = list(shards.keys())
    
    # Save datapackage.json
    datapackage_path = output_dir / "datapackage.json"
    try:
        generate_datapackage_json(datapackage_path, downloaded_feeds_metadata, shard_files, output_dir,
                                  provenance=provenance)
        if verbose:
            print("✓ Generated datapackage.json")
    except Exception as e:
        print(f"⚠ Warning: Could not generate datapackage.json: {e}")
    
    # Calculate total size
    total_bytes = sum(p.stat().st_size for p in output_dir.glob("feeds_*.zip"))
    if total_bytes >= 1024**3:
        total_size = f"{total_bytes / 1024**3:.2f} GB"
    elif total_bytes >= 1024**2:
        total_size = f"{total_bytes / 1024**2:.2f} MB"
    else:
        total_size = f"{total_bytes / 1024:.2f} KB"
    
    # Generate README 
    readme_path = output_dir / "00_README.md"
    try:
        generate_readme(readme_path, success_count, total_size, provenance=provenance)
        if verbose:
            print("✓ Generated 00_README.md")
    except Exception as e:
        print(f"⚠ Warning: Could not generate README: {e}")
        
    # Generate LICENSE.md snapshot
    license_md_path = output_dir / "01_LICENSE.md"
    try:
        generate_license_md(license_md_path, all_feeds, provenance=provenance)
        if verbose:
            print("✓ Generated 01_LICENSE.md")
    except Exception as e:
        print(f"⚠ Warning: Could not generate LICENSE.md: {e}")

    # Checksums of every published file (verify with `sha256sum -c sha256sums.txt`)
    write_sha256sums(output_dir)
    if verbose:
        print("✓ Generated sha256sums.txt")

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
        "-c", "--country",
        type=str,
        default=None,
        help="Filter by country code (e.g. LI)"
    )
    
    parser.add_argument(
        "-s", "--shard",
        type=str,
        default=None,
        help="Filter by shard filename (e.g. feeds_abc.zip)"
    )
    
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress progress output"
    )
    parser.add_argument(
        "--mirror-snapshot",
        metavar="YYYY-MM-DD",
        default=None,
        help=f"Archive a dated weekly snapshot from {MIRROR_BASE_URL} instead of the live Transitous API"
    )
    parser.add_argument(
        "--live-raw",
        action="store_true",
        help=f"Archive the live unprocessed feeds ({RAW_DIRECTORY_URL}) with the live licence list, config and scripts"
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Archive another directory listing (advanced; overrides --mirror-snapshot)"
    )
    parser.add_argument(
        "--snapshot-date",
        default=None,
        help="Capture date recorded in the package (default: mirror date or today)"
    )
    parser.add_argument(
        "--variant",
        choices=sorted(VARIANT_DESCRIPTIONS),
        default=None,
        help=f"Processed or raw feeds (default: processed; for mirror snapshots raw from {MIRROR_RAW_SINCE})"
    )
    parser.add_argument(
        "--license-json",
        default=None,
        help="Path or URL of the licence list (required for raw mirror snapshots, which have none)"
    )
    parser.add_argument(
        "--license-origin",
        default=None,
        help="Where a local --license-json copy came from, e.g. 'https://api.transitous.org/gtfs/license.json (Last-Modified 2026-11-30 03:08:48 GMT)'"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Shards downloaded in parallel (default: 4 for the API, 1 for the mirror)"
    )

    args = parser.parse_args()

    base_url = DIRECTORY_URL
    snapshot_date = args.snapshot_date
    variant = args.variant or "processed"
    workers = args.workers or 4
    if args.mirror_snapshot:
        datetime.strptime(args.mirror_snapshot, "%Y-%m-%d")  # validate
        base_url = f"{MIRROR_BASE_URL}{args.mirror_snapshot}/"
        snapshot_date = snapshot_date or args.mirror_snapshot
        variant = args.variant or ("raw" if args.mirror_snapshot >= MIRROR_RAW_SINCE else "processed")
        workers = args.workers or 1  # a volunteer's server: one stream at a time
    license_json = args.license_json
    config_base_url = None
    if args.live_raw:
        if args.mirror_snapshot:
            parser.error("--live-raw and --mirror-snapshot are mutually exclusive")
        base_url = RAW_DIRECTORY_URL
        variant = "raw"
        license_json = license_json or f"{DIRECTORY_URL}license.json"
        config_base_url = DIRECTORY_URL
    if args.base_url:
        base_url = args.base_url

    success, failed = download_all_feeds(
        output_dir=args.output_dir,
        limit=args.limit,
        country=args.country,
        shard_filter=args.shard,
        dry_run=args.dry_run,
        verbose=not args.quiet,
        base_url=base_url,
        snapshot_date=snapshot_date,
        variant=variant,
        license_source=license_json,
        max_workers=workers,
        license_origin=args.license_origin,
        config_base_url=config_base_url,
    )
    if failed:
        print(f"❌ {failed} feeds failed to download; the package is incomplete.")
        sys.exit(1)
    
    if success == 0 and not args.dry_run:
        print("❌ No feeds were archived (discovery failed or the filters matched nothing).")
        sys.exit(1)


if __name__ == "__main__":
    main()
