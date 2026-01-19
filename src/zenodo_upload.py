#!/usr/bin/env python3
"""
Zenodo upload module for Transitous GTFS archive.

Uploads archive files to Zenodo with versioning support.
Uses the same concept DOI for all uploads, creating new versions.
"""

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

# Import zen package for Zenodo API interaction
from zen import Zenodo


# Configuration
DEFAULT_METADATA = {
    "title": "Transitous GTFS Archive - {date}",
    "description": (
        "A snapshot of GTFS (General Transit Feed Specification) data from "
        "Transitous (https://transitous.org/). This archive contains public transit "
        "schedule data from multiple transit agencies worldwide, filtered to include "
        "only feeds with open licenses that permit redistribution.\n\n"
        "This dataset is automatically generated and published for research purposes, "
        "enabling longitudinal accessibility analysis of public transit systems."
    ),
    "upload_type": "dataset",
    "creators": [{"name": "Transitous GTFS Archive Contributors"}],
    "keywords": ["GTFS", "public transit", "transportation", "open data", "transit schedules"],
    "license": "cc-by-4.0",
    "access_right": "open",
}


def get_zenodo_client(sandbox: bool = False, token: Optional[str] = None) -> Zenodo:
    """
    Create a Zenodo API client.
    
    Args:
        sandbox: If True, use sandbox.zenodo.org for testing
        token: API token (or reads from ZENODO_TOKEN env var)
        
    Returns:
        Configured Zenodo client
    """
    if token is None:
        token = os.environ.get("ZENODO_TOKEN")
    
    if not token:
        raise ValueError(
            "Zenodo API token required. Set ZENODO_TOKEN environment variable "
            "or pass --token argument."
        )
    
    url = Zenodo.sandbox_url if sandbox else Zenodo.url
    return Zenodo(url=url, token=token)


def get_or_create_deposition(
    zen: Zenodo,
    concept_id: Optional[int] = None,
    verbose: bool = True
):
    """
    Get an existing deposition for a new version, or create a new one.
    
    Args:
        zen: Zenodo client
        concept_id: Existing concept DOI ID for versioning (or None for new)
        verbose: Print status messages
        
    Returns:
        Deposition object ready for upload
    """
    if concept_id:
        if verbose:
            print(f"Creating new version of existing deposition (concept: {concept_id})...")
        
        # Find the latest published version
        depositions = zen.depositions.list()
        existing_dep = None
        
        for dep in depositions:
            if dep.concept_id == concept_id:
                existing_dep = dep
                break
        
        if existing_dep is None:
            raise ValueError(f"No deposition found with concept ID: {concept_id}")
        
        # Create new version
        new_dep = existing_dep.new_version()
        
        # Clear existing files from the new version draft
        for f in list(new_dep.files.data):
            new_dep.files.delete(f.filename)
        
        if verbose:
            print(f"Created new version draft: {new_dep.id}")
        
        return new_dep
    else:
        if verbose:
            print("Creating new deposition...")
        
        dep = zen.depositions.create()
        
        if verbose:
            print(f"Created deposition: {dep.id}")
        
        return dep


def upload_to_zenodo(
    archive_path: Path,
    license_path: Optional[Path] = None,
    concept_id: Optional[int] = None,
    sandbox: bool = False,
    token: Optional[str] = None,
    publish: bool = False,
    verbose: bool = True
) -> dict:
    """
    Upload an archive to Zenodo.
    
    Args:
        archive_path: Path to the archive zip file
        license_path: Optional path to license.json file
        concept_id: Existing concept DOI ID for versioning
        sandbox: Use sandbox.zenodo.org for testing
        token: Zenodo API token
        publish: If True, publish the deposition immediately
        verbose: Print status messages
        
    Returns:
        Dictionary with upload results (id, doi, concept_id, etc.)
    """
    archive_path = Path(archive_path)
    if not archive_path.exists():
        raise FileNotFoundError(f"Archive not found: {archive_path}")
    
    # Create Zenodo client
    zen = get_zenodo_client(sandbox=sandbox, token=token)
    
    # Get or create deposition
    dep = get_or_create_deposition(zen, concept_id=concept_id, verbose=verbose)
    
    # Upload archive file
    if verbose:
        print(f"Uploading archive: {archive_path.name}")
    
    dep.files.create(str(archive_path))
    
    # Upload license.json if provided
    if license_path and Path(license_path).exists():
        if verbose:
            print(f"Uploading license file: {license_path}")
        dep.files.create(str(license_path))
    
    # Extract date from archive name for metadata
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d")
    
    # Set metadata
    if verbose:
        print("Setting metadata...")
    
    dep.metadata.title = DEFAULT_METADATA["title"].format(date=date_str)
    dep.metadata.description = DEFAULT_METADATA["description"]
    dep.metadata.upload_type = DEFAULT_METADATA["upload_type"]
    dep.metadata.access_right.set_open()
    dep.metadata.license = DEFAULT_METADATA["license"]
    
    # Set creators
    dep.metadata.creators.clear()
    for creator in DEFAULT_METADATA["creators"]:
        dep.metadata.creators.add(creator["name"])
    
    # Set keywords
    for kw in DEFAULT_METADATA["keywords"]:
        dep.metadata.keywords.add(kw)
    
    # Update the deposition with metadata
    dep.update()
    
    if verbose:
        print(f"✓ Metadata updated")
    
    result = {
        "id": dep.id,
        "concept_id": dep.concept_id,
        "doi": dep.doi if dep.is_published else f"(draft) {dep.data.get('prereserve_doi', {}).get('doi', 'N/A')}",
        "published": False,
    }
    
    # Publish if requested
    if publish:
        if verbose:
            print("Publishing deposition...")
        
        dep.publish()
        result["published"] = True
        result["doi"] = dep.doi
        
        if verbose:
            print(f"✓ Published! DOI: {dep.doi}")
    else:
        if verbose:
            print(f"Deposition saved as draft (ID: {dep.id})")
            print("Use --publish to publish, or visit Zenodo to review and publish.")
    
    return result


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Upload GTFS archive to Zenodo"
    )
    parser.add_argument(
        "archive",
        type=Path,
        help="Path to the archive zip file to upload"
    )
    parser.add_argument(
        "--license-file",
        type=Path,
        default=None,
        help="Path to license.json file (optional)"
    )
    parser.add_argument(
        "--concept-id",
        type=int,
        default=None,
        help="Existing concept DOI ID for versioning"
    )
    parser.add_argument(
        "--sandbox",
        action="store_true",
        default=os.environ.get("ZENODO_SANDBOX", "").lower() == "true",
        help="Use sandbox.zenodo.org for testing"
    )
    parser.add_argument(
        "--token",
        type=str,
        default=None,
        help="Zenodo API token (or set ZENODO_TOKEN env var)"
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish the deposition immediately"
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress progress output"
    )
    
    args = parser.parse_args()
    
    # Read concept_id from environment if not provided
    concept_id = args.concept_id
    if concept_id is None:
        env_concept_id = os.environ.get("ZENODO_CONCEPT_ID")
        if env_concept_id:
            concept_id = int(env_concept_id)
    
    try:
        result = upload_to_zenodo(
            archive_path=args.archive,
            license_path=args.license_file,
            concept_id=concept_id,
            sandbox=args.sandbox,
            token=args.token,
            publish=args.publish,
            verbose=not args.quiet
        )
        
        print(f"\n{'=' * 40}")
        print(f"Upload complete!")
        print(f"Deposition ID: {result['id']}")
        print(f"Concept ID: {result['concept_id']}")
        print(f"DOI: {result['doi']}")
        print(f"Published: {result['published']}")
        
        # Output concept_id for subsequent runs
        if concept_id is None and result['concept_id']:
            print(f"\nFor future versioned uploads, set:")
            print(f"  export ZENODO_CONCEPT_ID={result['concept_id']}")
        
    except Exception as e:
        print(f"❌ Upload failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
