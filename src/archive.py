#!/usr/bin/env python3
"""
Archive module for Transitous GTFS feeds.

Downloads allowed GTFS feeds to a directory for Zenodo upload.
With the disk space cleanup hack, we have ~55GB available, so we can
download all feeds before uploading.
"""

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

import requests
from . import HTTP_HEADERS
from . import metadata
from .feedstats import gtfs_stats
import zipfile
import urllib.parse
import hashlib
import shutil
import struct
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

SOFTWARE_NOTE = (
    "These commits are the newest commits in each repository on the capture date. "
    "They show the latest software state that Transitous could have used. "
    "Transitous does not publish which build processed each feed. "
    "Transitous runs gtfsclean on a feed only when a new upstream download arrives. "
    "The Transitous import container installs the newest gtfsclean commit at image build time. "
    "Transitous therefore fetched each feed between its source_last_modified time and the capture date. "
    "For processed feeds, an earlier commit of Transitous or gtfsclean may have cleaned the feed."
)


def software_state(until: str, variant: str) -> Dict:
    """Newest commit of Transitous (and of gtfsclean for processed feeds) at `until`.

    Never fails the build: a lookup error is recorded instead of a commit.
    """
    repos = [("transitous", "public-transport/transitous")]
    if variant == "processed":
        repos.append(("gtfsclean", "public-transport/gtfsclean"))
    headers = {"Accept": "application/vnd.github+json", **HTTP_HEADERS}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    out = {"captured_before": until, "note": SOFTWARE_NOTE}
    for name, repo in repos:
        entry = {"repository": f"https://github.com/{repo}"}
        for attempt in range(3):   # a transient error would otherwise be frozen into the version
            try:
                r = requests.get(f"https://api.github.com/repos/{repo}/commits",
                                 params={"until": until, "per_page": 1}, headers=headers, timeout=30)
                r.raise_for_status()
                c = r.json()[0]
                entry.update(commit=c["sha"], date=c["commit"]["committer"]["date"])
                entry.pop("error", None)
                break
            except (requests.RequestException, ValueError, LookupError) as e:
                entry.update(commit=None, error=str(e)[:200])
                if attempt < 2:
                    time.sleep(10 * (attempt + 1))
        out[name] = entry
    return out


VARIANT_DESCRIPTIONS = {
    "processed": (
        "This snapshot contains processed feeds prepared by Transitous "
        "(https://github.com/public-transport/transitous). "
        "Transitous cleans most GTFS feeds with gtfsclean "
        "(https://github.com/public-transport/gtfsclean), a fork of gtfstidy. "
        "By default, Transitous runs gtfsclean to fix ZIP structure, check for (0, 0) coordinates, "
        "and drop trips with unrealistic speeds. "
        "Per-feed Transitous settings can also drop invalid entries, remove shapes, or remove agencies "
        "that another feed covers. "
        "NeTEx feeds and feeds with use-gtfsclean set to false skip gtfsclean. "
        "Transitous uses these feeds for routing with MOTIS (https://github.com/motis-project/motis) "
        "at https://api.transitous.org. MOTIS does not change the feed files; during the import it applies "
        "the config.yml settings and Lua scripts to its own copy of the data."
    ),
    "raw": (
        "This snapshot contains unprocessed source feeds as Transitous "
        "(https://github.com/public-transport/transitous) downloaded them from upstream publishers. "
        "Transitous saved these files before running gtfsclean "
        "(https://github.com/public-transport/gtfsclean) or per-feed CSV quote fixes."
    ),
}
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
CHUNK_SIZE = 8192  # 8KB chunks for streaming

def get_shard_name(country_code: str) -> str:
    """One shard per first letter of the country code: feeds_a.zip ... feeds_z.zip.

    Stable across versions (feeds_g.zip always holds GB) and small enough
    (largest about 2.8 GB in November 2026) for one upload per shard; at most
    26 shards plus about 13 other files, under Zenodo's 100 files per record.
    """
    if not country_code or country_code.lower() == "misc":
        return "feeds_misc.zip"
    char = country_code[0].lower()
    return f"feeds_{char}.zip" if "a" <= char <= "z" else "feeds_misc.zip"


def parse_http_date(date_str: str) -> Optional[tuple[int, int, int, int, int, int]]:
    """Parse HTTP date string (e.g. '30-Dec-2025 19:56') into a time tuple for zipfile."""
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str, "%d-%b-%Y %H:%M")
        if dt.year < 1980:          # ZIP timestamps start in 1980
            return None
        return (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)
    except ValueError:
        return None


def download_file(url: str, dest_path: Path, retries: int = 8, progress: bool = False) -> Optional[str]:
    """
    Download a file, resuming with HTTP Range requests after a broken
    connection, and return its SHA-256 (None if it never completes).

    Very large feeds (e.g. the 2 GB British feed) can lose the connection
    mid-transfer; restarting from zero would fail the same way each time.
    The hash is computed over the finished file.

    A resume sends If-Range with the validator (strong ETag, else
    Last-Modified) of the first response, so a file that changed on the
    server between attempts is downloaded again from the start (HTTP 200)
    instead of joining an old start to a new end.
    """
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists():
        dest_path.unlink()
    total = None
    validator = None
    for attempt in range(retries):
        have = dest_path.stat().st_size if dest_path.exists() else 0
        headers = dict(HTTP_HEADERS)
        if have and validator:
            headers["Range"] = f"bytes={have}-"
            headers["If-Range"] = validator
        elif have:                             # nothing to check a resume against
            dest_path.unlink()
            have = 0
        try:
            with requests.get(url, stream=True, timeout=60, headers=headers) as response:
                if response.status_code == 416:
                    dest_path.unlink(missing_ok=True)   # file shrank or changed: start over
                    total = validator = None
                    raise requests.RequestException("HTTP 416 on resume")
                response.raise_for_status()
                if response.status_code == 206:
                    unit, _, spec = response.headers.get("content-range", "").partition(" ")
                    span, _, size_text = spec.partition("/")
                    first = span.split("-", 1)[0]
                    if unit != "bytes" or not first.isdigit() or int(first) != have or not size_text.isdigit() \
                            or (total is not None and int(size_text) != total):
                        dest_path.unlink(missing_ok=True)
                        total = validator = None
                        raise requests.RequestException(f"unexpected Content-Range {spec!r}")
                    total = int(size_text)
                else:
                    have = 0                   # full response: changed file or Range ignored
                    total = int(response.headers.get("content-length", 0)) or None
                    etag = response.headers.get("etag", "")
                    validator = (etag if etag and not etag.startswith("W/")
                                 else response.headers.get("last-modified"))
                with open(dest_path, "ab" if have else "wb") as f:
                    for chunk in response.iter_content(chunk_size=1 << 16):
                        if chunk:
                            f.write(chunk)
            size = dest_path.stat().st_size
            if total is None or size == total:
                break
            raise requests.RequestException(f"incomplete: {size} of {total} bytes")
        except requests.RequestException as e:
            print(f"  ⚠ {dest_path.name}: attempt {attempt + 1}/{retries} failed ({e}); resuming")
            time.sleep(min(RETRY_DELAY * (attempt + 1), 60))
    else:
        return None
    if total is not None and dest_path.stat().st_size != total:
        return None
    h = hashlib.sha256()
    with open(dest_path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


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
        feed['source_redacted'] = metadata.redact_url(feed.get('source') or '')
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
    if response.status_code >= 500:
        response.raise_for_status()     # a server error is not "absent"
    if response.status_code == 200:
        (output_dir / "config.yml").write_bytes(response.content)
        if verbose:
            print("✓ Saved config.yml")
    elif verbose:
        print(f"ℹ No config.yml in source (HTTP {response.status_code})")

    response = requests.get(f"{base_url}scripts/", timeout=60, headers=HTTP_HEADERS)
    if response.status_code >= 500:
        response.raise_for_status()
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


def locate_members(shard_path: Path, metas: Dict[str, Dict]) -> None:
    """
    Record each member's data offset and length from the written shard and
    check that those bytes hash to the feed's SHA-256.

    The offset is read from the member's local header (name and extra-field
    lengths), not computed, because ZIP64 members carry an extra field.
    """
    with zipfile.ZipFile(shard_path) as zf, open(shard_path, 'rb') as raw:
        for info in zf.infolist():
            raw.seek(info.header_offset)
            header = raw.read(30)
            if header[:4] != b'PK\x03\x04':
                raise ValueError(f"{shard_path.name}: bad local header for {info.filename}")
            name_len, extra_len = struct.unpack('<HH', header[26:30])
            offset = info.header_offset + 30 + name_len + extra_len
            if info.compress_type != zipfile.ZIP_STORED or info.compress_size != info.file_size:
                raise ValueError(f"{shard_path.name}: {info.filename} is not stored uncompressed")
            raw.seek(offset)
            h = hashlib.sha256()
            left = info.file_size
            while left:
                block = raw.read(min(left, 1 << 20))
                h.update(block)
                left -= len(block)
            meta = metas[info.filename]
            if h.hexdigest() != meta['checksum']:
                raise ValueError(f"{shard_path.name}: byte range of {info.filename} does not match its SHA-256")
            meta['offset'], meta['length'] = offset, info.file_size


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
        url_filename = urllib.parse.unquote(feed.get('filename') or feed['url'].split('/')[-1])
        dest_path = temp_dir / url_filename

        checksum = download_file(feed['url'], dest_path)
        expected = feed.get('listing_size')
        if checksum and expected is not None and dest_path.stat().st_size != expected:
            # A truncated download would otherwise pass every later hash check
            if verbose:
                print(f"⚠ {url_filename}: got {dest_path.stat().st_size} bytes, listing says {expected}; retrying")
            checksum = download_file(feed['url'], dest_path)
            # Still different but complete per Content-Length: the file changed on the
            # server after the listing was read (happens on the live API); keep it
        if checksum:
            meta = feed.copy()
            meta['checksum'] = checksum
            meta['shard_file'] = shard_filename
            meta['archive_filename'] = url_filename
            meta.update(gtfs_stats(dest_path))
            downloaded_metadata.append(meta)
            current_shard_files.append((dest_path, url_filename, meta))
        elif verbose:
            print(f"❌ Failed to download: {feed_name}")

    if current_shard_files:
        if verbose:
            print(f"📝 Bundling {len(current_shard_files)} feeds into {shard_filename}...")
        # Sorted, uncompressed, fixed timestamps: identical inputs give identical bytes,
        # and each feed's bytes are contiguous in the shard (see catalog offset/length)
        current_shard_files.sort(key=lambda x: x[1])
        with zipfile.ZipFile(shard_path, 'w', zipfile.ZIP_STORED) as zf:
            for file_path, arcname, meta in current_shard_files:
                zip_info = zipfile.ZipInfo(arcname, date_time=parse_http_date(meta.get('source_last_modified'))
                                           or (1980, 1, 1, 0, 0, 0))
                zip_info.compress_type = zipfile.ZIP_STORED
                size = file_path.stat().st_size
                zip_info.file_size = size
                with open(file_path, 'rb') as src, zf.open(zip_info, 'w', force_zip64=size >= (1 << 31)) as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
        locate_members(shard_path, {m['archive_filename']: m for _, _, m in current_shard_files})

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
        shard_filter: Optional shard filename to filter (e.g. 'feeds_a.zip')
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
    if not license_source.startswith(("http://", "https://")) and not (license_origin or "").startswith(("http://", "https://")):
        raise ValueError(f"A local licence list ({license_source}) needs --license-origin: the URL it was copied "
                         "from and its Last-Modified time (see provenance/README.md)")
    if license_origin is None:
        license_origin = license_source
    provenance = {
        "snapshot_date": snapshot_date or datetime.now().strftime('%Y-%m-%d'),
        "source_url": base_url,
        "variant": variant,
        "variant_description": VARIANT_DESCRIPTIONS[variant],
        "license_source": license_origin,
        "archived_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        # "complete", or the filters of a partial test build; zenodo_upload.py
        # refuses to send a partial build to production Zenodo
        "scope": "complete" if not (country or shard_filter or limit) else
                 "partial: " + ", ".join(f"{k}={v}" for k, v in
                                         (("country", country), ("shard", shard_filter), ("limit", limit)) if v),
    }

    # Capture time: the end of the snapshot day for a dated snapshot, else now
    if snapshot_date and snapshot_date < datetime.now().strftime('%Y-%m-%d'):
        captured = f"{snapshot_date}T23:59:59Z"
    else:
        captured = datetime.now().astimezone().isoformat(timespec="seconds")
    provenance["software"] = software_state(captured, variant)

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
    
    # A fresh directory, so no file of an earlier build can end up in this version
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()):
        print(f"❌ Output directory {output_dir} is not empty; use a new one for each build.")
        return 0, 0
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Keep the exact licence-list bytes used for attribution
    (output_dir / "license.json").write_bytes(license_bytes)
    if verbose:
        print("✓ Saved license.json")

    # Transitous import configuration and Lua scripts, when the source has them
    # (processed mirror snapshots and the live API do; raw mirror snapshots do not)
    archive_transitous_config(config_base_url or base_url, output_dir, verbose=verbose)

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
    
    if fail_count:
        # Do not write metadata for an incomplete package
        return success_count, fail_count

    provenance["feeds_archived"] = success_count
    metadata.write_catalog(output_dir / "catalog.csv", downloaded_feeds_metadata)
    generate_license_md(output_dir / "01_LICENSE.md", downloaded_feeds_metadata, provenance=provenance)
    metadata.write_all(output_dir, provenance)
    if verbose:
        print("✓ Wrote catalog.csv, 01_LICENSE.md, README, Data Package, Croissant, CITATION.cff, scripts, sha256sums.txt")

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
        description="Build one dated snapshot version of Transitous timetable feeds for Zenodo."
    )
    parser.add_argument(
        "-o", "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="New, empty directory where the archiver writes the version files."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List the shards and feeds without downloading files."
    )
    parser.add_argument(
        "-l", "--limit",
        type=int,
        default=None,
        help="Stop after this maximum number of feeds (for small tests)."
    )
    parser.add_argument(
        "-c", "--country",
        type=str,
        default=None,
        help="Include only feeds for this ISO 3166-1 alpha-2 country code (for example, MD)."
    )
    
    parser.add_argument(
        "-s", "--shard",
        type=str,
        default=None,
        help="Include only feeds that belong to this shard file (for example, feeds_a.zip)."
    )
    
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Hide progress messages."
    )
    parser.add_argument(
        "--mirror-snapshot",
        metavar="YYYY-MM-DD",
        default=None,
        help=f"Archive a dated weekly snapshot from {MIRROR_BASE_URL} instead of the live Transitous server."
    )
    parser.add_argument(
        "--live-raw",
        action="store_true",
        help=f"Archive live unprocessed feeds from {RAW_DIRECTORY_URL} with the live licence list, config.yml, and Lua scripts."
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Archive feeds from a custom directory URL (overrides --mirror-snapshot)."
    )
    parser.add_argument(
        "--snapshot-date",
        default=None,
        help="Set the capture date recorded in the version metadata (default: mirror date or today)."
    )
    parser.add_argument(
        "--variant",
        choices=sorted(VARIANT_DESCRIPTIONS),
        default=None,
        help=f"Set the feed variant to processed or raw (default: processed; raw for mirror snapshots from {MIRROR_RAW_SINCE} onward)."
    )
    parser.add_argument(
        "--license-json",
        default=None,
        help="Local path or URL of the Transitous license.json file (required for raw mirror snapshots)."
    )
    parser.add_argument(
        "--license-origin",
        default=None,
        help="Original URL and Last-Modified time of a local --license-json file, for example 'https://api.transitous.org/gtfs/license.json (Last-Modified Mon, 30 Nov 2026 03:08:48 GMT)'."
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Number of shards to download in parallel (default: 4 for the live server, 1 for the mirror)."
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
