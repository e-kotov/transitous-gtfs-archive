#!/usr/bin/env python3
"""
License audit module for Transitous GTFS feeds.

Parses the Transitous license.json to determine which feeds
can be redistributed in our archive.
"""

import requests
from typing import Optional, List, Dict, Any

# Transitous API endpoints
TRANSITOUS_BASE_URL = "https://api.transitous.org"
LICENSE_JSON_URL = f"{TRANSITOUS_BASE_URL}/gtfs/license.json"
GTFS_BASE_URL = f"{TRANSITOUS_BASE_URL}/gtfs/"

# Allow-list of SPDX identifiers for redistribution
# These are strictly open licenses that permit redistribution
ALLOWED_LICENSES = {
    "CC0-1.0",
    "CC-BY-1.0",
    "CC-BY-2.5",
    "CC-BY-3.0",
    "CC-BY-4.0",
    "CC-BY-SA-4.0",
    "ODbL-1.0",
    "ODC-By-1.0",
    "OGL-UK-3.0",
    "MIT",
    "etalab-2.0",
    "NLOD-1.0"
}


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
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    # The API returns a list of feeds directly
    return response.json()


def get_allowed_feeds(
    license_data: Optional[List[Dict[str, Any]]] = None,
    exclude_restricted: bool = True
) -> List[Dict[str, Any]]:
    """
    Get list of feeds that are allowed for redistribution.
    
    Filters feeds based on license terms.
    
    Args:
        license_data: Pre-fetched license.json list, or None to fetch
        exclude_restricted: If True, only include feeds with allow-listed licenses
        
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
        
        # Determine if redistribution is allowed
        can_redistribute = True
        
        if exclude_restricted:
            if spdx_id not in ALLOWED_LICENSES:
                can_redistribute = False
        
        # Ensure we have a valid URL
        if can_redistribute and feed_url:
            feed_data = {
                "name": feed_name,
                "url": feed_url,
                "license": {"type": spdx_id},
                # Extra metadata for easier filtering
                "country_code": feed.get("country_code"),
                "region_name": feed.get("region_name"),
                "filename": feed.get("filename"), # Preferred filename from Transitous
                "operators": feed.get("operators", [])
            }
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
        "TRANSITOUS GTFS FEED LICENSE REPORT",
        "=" * 60,
        f"Total feeds: {len(license_data)}",
        f"Allowed for redistribution: {len(allowed)}",
        f"Restricted/Unknown: {len(license_data) - len(allowed)}",
        "=" * 60,
        "",
        "ALLOWED FEEDS:",
        "-" * 40,
    ]
    
    for feed in allowed:
        report.append(f"  • {feed['name']} ({feed['license']['type']})")
    
    return "\n".join(report)


if __name__ == "__main__":
    # When run directly, print the feed report
    print(generate_feed_report())
