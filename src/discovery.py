#!/usr/bin/env python3
"""
Discovery module for Transitous GTFS feeds.
Parses the directory listing to find all available feeds and their timestamps.
"""

import requests
from . import HTTP_HEADERS
import urllib.parse
import re
from bs4 import BeautifulSoup
from datetime import datetime
from typing import List, Dict, Optional

DIRECTORY_URL = "https://api.transitous.org/gtfs/"

def fetch_directory_index(url: str = DIRECTORY_URL) -> str:
    """
    Fetch the directory listing HTML.
    
    Args:
        url: URL of the directory listing
        
    Returns:
        HTML content as string
    """
    response = requests.get(url, timeout=60, headers=HTTP_HEADERS)
    response.raise_for_status()
    return response.text

def parse_directory_listing(html: str) -> List[Dict]:
    """
    Parse HTML to extract filenames and Last-Modified dates.
    
    Args:
        html: HTML content of the directory listing
        
    Returns:
        List of dictionaries containing 'filename' and 'last_modified' string
    """
    soup = BeautifulSoup(html, 'html.parser')
    pre = soup.find('pre')
    if not pre:
        return []

    results = []
    # Nginx/Apache directory listing typically uses a <pre> block
    # Each entry is an <a> tag followed by text containing date and size
    for a in pre.find_all('a'):
        href = a.get('href')
        # Skip directories and parent directory link
        if not href or href == '../' or href.endswith('/'):
            continue
            
        # Feed archives: GTFS, plus the few NeTEx feeds Transitous serves
        # (e.g. fr_horaires-sncf.netex.zip). Other ZIPs in the folder, such as
        # land-polygons-complete-4326.zip (OSM map data), are not timetables.
        if not href.endswith(('.gtfs.zip', '.netex.zip')):
            continue

        filename = urllib.parse.unquote(href)
        
        # The text following the <a> tag contains the date
        # Example: 30-Dec-2025 19:56
        next_sibling = a.next_sibling
        last_modified = None
        
        size = None
        if next_sibling and isinstance(next_sibling, str):
            # "30-Dec-2025 19:56            14481006" (nginx autoindex: date, then bytes)
            match = re.search(r'(\d{2}-[a-zA-Z]{3}-\d{4}\s\d{2}:\d{2})\s+(\d+)?', next_sibling)
            if match:
                last_modified = match.group(1)
                if match.group(2):
                    size = int(match.group(2))

        results.append({
            'filename': filename,
            'last_modified': last_modified,
            'listing_size': size,
        })
        
    return results

def list_subdirectory_files(html: str, suffix: str) -> List[str]:
    """
    Return file names in a directory listing that end with `suffix`.

    Used for the Transitous `scripts/` folder (Lua preprocessing scripts).
    """
    soup = BeautifulSoup(html, 'html.parser')
    pre = soup.find('pre')
    if not pre:
        return []
    names = []
    for a in pre.find_all('a'):
        href = a.get('href')
        if href and not href.endswith('/') and href.endswith(suffix):
            names.append(urllib.parse.unquote(href))
    return sorted(names)


def enrich_file_metadata(
    discovered_files: List[Dict],
    license_data: List[Dict],
    base_url: str = DIRECTORY_URL,
) -> List[Dict]:
    """
    Join discovered files with license.json metadata.
    
    Args:
        discovered_files: List of discovered file dicts from parse_directory_listing
        license_data: List of feed dicts from license.json
        base_url: Directory the files are downloaded from (Transitous API or a
            dated mirror snapshot); must end with '/'
        
    Returns:
        Enriched list of feed metadata dictionaries. `in_license_list` records
        whether the snapshot's license.json lists the file; files it does not
        list are kept but carry no attribution metadata.
    """
    # Create a lookup for license data by filename
    license_lookup = {f.get('filename'): f for f in license_data if f.get('filename')}
    
    enriched_results = []
    for discovered in discovered_files:
        filename = discovered['filename']
        last_modified = discovered['last_modified']
        
        if filename in license_lookup:
            # Merge discovered date into license metadata
            meta = license_lookup[filename].copy()
            meta['source_last_modified'] = last_modified
            meta['listing_size'] = discovered.get('listing_size')
            meta['metadata_source'] = 'license_and_directory'
            
            # CRITICAL: Always use the Transitous mirror URL for the download phase
            # Preserve the original source URL in another field if needed for cataloging
            meta['source_url'] = meta.get('url') # Keep the original for catalog
            meta['url'] = f"{base_url}{urllib.parse.quote(filename)}"
            meta['in_license_list'] = True
            
            enriched_results.append(meta)
        else:
            # File exists in directory but not in license.json
            # Create a minimal entry
            mirror_url = f"{base_url}{urllib.parse.quote(filename)}"
            meta = {
                'name': filename.replace('.gtfs.zip', ''),
                'filename': filename,
                'url': mirror_url,
                'source_url': mirror_url, # Fallback if no license data
                'source_last_modified': last_modified,
                'listing_size': discovered.get('listing_size'),
                'metadata_source': 'directory_only',
                'in_license_list': False,
                # Basic country code extraction from filename (e.g. 'at_Linz' -> 'at')
                'country_code': filename.split('_')[0].split('-')[0] if '_' in filename else 'misc'
            }
            enriched_results.append(meta)
            
    return enriched_results

if __name__ == "__main__":
    # Simple test
    print("Fetching directory index...")
    html = fetch_directory_index()
    print("Parsing directory listing...")
    files = parse_directory_listing(html)
    print(f"Found {len(files)} files.")
    for f in files[:5]:
        print(f"  {f['filename']}: {f['last_modified']}")
