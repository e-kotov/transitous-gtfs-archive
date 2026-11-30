#!/usr/bin/env python3
"""
License audit module for Transitous GTFS feeds.

Parses the Transitous license.json to determine which feeds
can be redistributed in our archive.
"""

import requests
from . import HTTP_HEADERS
from typing import Optional, List, Dict, Any

# Transitous API endpoints
TRANSITOUS_BASE_URL = "https://api.transitous.org"
LICENSE_JSON_URL = f"{TRANSITOUS_BASE_URL}/gtfs/license.json"
GTFS_BASE_URL = f"{TRANSITOUS_BASE_URL}/gtfs/"

# We no longer filter by license for archival. 
# All feeds found in Transitous are archived to preserve historical data.
# License information is preserved for attribution.



def fetch_license_json(url: str = LICENSE_JSON_URL) -> List[Dict[str, Any]]:
    """
    Fetch the license.json from Transitous API.
    
    Args:
        url: URL to fetch license.json from
        
    Returns:
        Parsed JSON as list of feed dictionaries
        
    Raises:
        requests.RequestException: If the request fails
    """
    response = requests.get(url, timeout=30, headers=HTTP_HEADERS)
    response.raise_for_status()
    # The API returns a list of feeds directly
    return response.json()


def get_allowed_feeds(
    license_data: Optional[List[Dict[str, Any]]] = None,
    exclude_restricted: bool = False
) -> List[Dict[str, Any]]:
    """
    Get list of feeds from Transitous.
    
    Args:
        license_data: Pre-fetched license.json list, or None to fetch
        exclude_restricted: [DEPRECATED] No longer used as we archive all feeds.
        
    Returns:
        List of feed dictionaries with 'name', 'url', and 'license' keys
    """
    if license_data is None:
        license_data = fetch_license_json()
    
    allowed_feeds = []
    
    for feed in license_data:
        # Map fields from the new schema
        # schema: human_name, source, spdx_license_identifier
        feed_name = feed.get("human_name") or feed.get("name") or "unknown"
        feed_url = feed.get("source") or feed.get("url") or ""
        spdx_id = feed.get("spdx_license_identifier", "")
        
        # We archive all feeds regardless of license
        can_redistribute = True
        
        # Ensure we have a valid URL
        if can_redistribute and feed_url:
            # Start with all original data to preserve metadata for templates
            feed_data = feed.copy()
            
            # Add/Overwrite normalized fields used by archive script
            feed_data.update({
                "name": feed_name,
                "url": feed_url, # Normalized URL for downloader
                "license": {"type": spdx_id}, # Normalized license object for report
                # Ensure filename is preserved if present
                "filename": feed.get("filename"),
            })
            
            allowed_feeds.append(feed_data)
    
    return allowed_feeds


def generate_feed_report(license_data: Optional[List[Dict[str, Any]]] = None) -> str:
    """
    Generate a human-readable report of feed license status.
    
    Args:
        license_data: Pre-fetched license.json data, or None to fetch
        
    Returns:
        Formatted string report
    """
    if license_data is None:
        license_data = fetch_license_json()
    
    allowed = get_allowed_feeds(license_data, exclude_restricted=True)
    
    report = [
        "=" * 60,
        "TRANSITOUS GTFS FEED ARCHIVE REPORT",
        "=" * 60,
        f"Total feeds discovered: {len(license_data)}",
        f"Feeds prepared for archival: {len(allowed)}",
        "=" * 60,
        "",
        "FEEDS LIST:",
        "-" * 40,
    ]
    
    for feed in allowed:
        report.append(f"  • {feed['name']} ({feed['license']['type']})")
    
    return "\n".join(report)


if __name__ == "__main__":
    # When run directly, print the feed report
    print(generate_feed_report())
