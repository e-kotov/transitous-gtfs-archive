#!/usr/bin/env python3
"""
Zenodo upload module for Transitous GTFS archive.

Uploads individual GTFS feed files to Zenodo with versioning support.
Uses the same concept DOI for all uploads, creating new versions.
"""

import argparse
import html
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml

# Import zen package for Zenodo API interaction
from zen import Zenodo


def load_metadata(metadata_file: Optional[Path] = None) -> dict:
    """
    Load metadata configuration from YAML file.
    
    Args:
        metadata_file: Path to metadata YAML file. If None, uses metadata.yaml in repo root.
        
    Returns:
        Dictionary with metadata configuration
    """
    if metadata_file is None:
        # Default to zenodo_metadata.yaml in repository root
        repo_root = Path(__file__).parent.parent
        metadata_file = repo_root / "zenodo_metadata.yaml"
    
    if not metadata_file.exists():
        raise FileNotFoundError(
            f"Metadata file not found: {metadata_file}\n"
            f"Please create zenodo_metadata.yaml with Zenodo metadata configuration."
        )
    
    with open(metadata_file, 'r') as f:
        metadata = yaml.safe_load(f)
    
    return metadata


def read_snapshot_provenance(directory_path: Path) -> dict:
    """Return the `transitous_snapshot` block archive.py wrote to datapackage.json."""
    dp = Path(directory_path) / "datapackage.json"
    if not dp.exists():
        return {}
    return json.loads(dp.read_text()).get("transitous_snapshot", {})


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
            # dep.concept_id might be string or int, ensure safe comparison
            current_concept_id = str(dep.concept_id)
            target_concept_id = str(concept_id)
            
            if verbose:
                print(f"  Checking dep {dep.id} (concept: {current_concept_id})")
            
            if current_concept_id == target_concept_id:
                existing_dep = dep
                break
        
        if existing_dep is None:
            raise ValueError(f"No deposition found with concept ID: {concept_id}")
        
        # Create new version
        new_dep = existing_dep.new_version()
        
        # Clear existing files from the new version draft
        # Zenodo copies files from previous version by default
        if new_dep.files:
            if verbose:
                print("Clearing files from previous version...")
            for f in list(new_dep.files):
                f.delete()
        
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


def upload_directory(
    directory_path: Path,
    concept_id: Optional[int] = None,
    sandbox: bool = False,
    token: Optional[str] = None,
    publish: bool = False,
    verbose: bool = True
) -> dict:
    """
    Upload all files in a directory to Zenodo.
    
    Args:
        directory_path: Directory containing files to upload
        concept_id: Existing concept DOI ID for versioning
        sandbox: Use sandbox.zenodo.org for testing
        token: Zenodo API token
        publish: If True, publish the deposition immediately
        verbose: Print status messages
        
    Returns:
        Dictionary with upload results (id, doi, concept_id, etc.)
    """
    directory_path = Path(directory_path)
    if not directory_path.is_dir():
        raise NotADirectoryError(f"Directory not found: {directory_path}")
    
    # Create Zenodo client
    zen = get_zenodo_client(sandbox=sandbox, token=token)
    
    # Get or create deposition
    dep = get_or_create_deposition(zen, concept_id=concept_id, verbose=verbose)
    
    # Get all files to verify we have something to upload
    files_to_upload = [f for f in directory_path.iterdir() if f.is_file() and not f.name.startswith('.')]
    
    if not files_to_upload:
        print("⚠ No files found to upload in directory")
    else:
        # Upload each file
        if verbose:
            print(f"Found {len(files_to_upload)} files to upload")
            
        for file_path in files_to_upload:
            if verbose:
                print(f"Uploading: {file_path.name}")
            try:
                dep.files.create(str(file_path))
            except Exception as e:
                print(f"❌ Failed to upload {file_path.name}: {e}")
                # We might want to abort or continue depending on strictness
                # For now, let's propagate error to ensure we don't publish partial datasets
                raise
    
    # Load metadata configuration
    metadata = load_metadata()
    
    # Version = snapshot capture date (YYYY-MM-DD) recorded by archive.py in
    # datapackage.json; this differs from the upload date for mirror backfills.
    snapshot = read_snapshot_provenance(directory_path)
    version = snapshot.get("snapshot_date") or datetime.now().strftime("%Y-%m-%d")

    # Set metadata
    if verbose:
        print("Setting metadata...")
    
    # Title with version substitution
    variant = snapshot.get("variant", "processed")
    variant_meta = metadata.get("variants", {}).get(variant, {})
    title = metadata["title"].format(version=version, variant_title=variant_meta.get("title", variant))
    dep.metadata.title = title
    description = variant_meta.get("intro", "") + metadata["description"]
    if snapshot:
        description += (
            f"<h3>This version</h3><p>Feeds captured on {html.escape(version)} from "
            f"<code>{html.escape(snapshot.get('source_url', ''))}</code>. "
            f"{html.escape(snapshot.get('variant_description', ''))} "
            f"Licence list: <code>{html.escape(snapshot.get('license_source', ''))}</code>, "
            f"included unchanged as <code>license.json</code>.</p>"
        )
    dep.metadata.description = description
    dep.metadata.upload_type = metadata["upload_type"]
    dep.metadata.access_right.set_open(metadata["license"])
    dep.metadata.version = version  # Set version field for Zenodo
    # Publication date is the upload date, not the capture date
    # (UTC date, so a run just after local midnight is not ahead of Zenodo)
    dep.metadata.publication_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Set creators
    dep.metadata.creators.clear()
    for creator in metadata.get("creators", []):
        dep.metadata.creators.add(
            name=creator["name"],
            affiliation=creator.get("affiliation"),
            orcid=creator.get("orcid"),
            gnd=creator.get("gnd")
        )
    
    # Set contributors
    if "contributors" in metadata:
        dep.metadata.contributors.clear()
        for contributor in metadata["contributors"]:
            # Map YAML 'role' to Zenodo 'type'
            # YAML 'type' (Person/Organization) is currently unused by Zenodo API v1
            dep.metadata.contributors.add(
                type=contributor["role"],
                name=contributor["name"],
                affiliation=contributor.get("affiliation"),
                orcid=contributor.get("orcid"),
                gnd=contributor.get("gnd")
            )

    # Set related identifiers
    if "related_identifiers" in metadata:
        dep.metadata.related_identifiers.clear()
        for related in metadata["related_identifiers"]:
            dep.metadata.related_identifiers.add(
                identifier=related["identifier"],
                relation=related["relation"],
                resource_type=related["resource_type"]
            )

    # Set keywords
    dep.metadata.keywords.clear()
    for kw in metadata.get("keywords", []):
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
    from dotenv import load_dotenv
    load_dotenv()
    
    parser = argparse.ArgumentParser(
        description="Upload GTFS files directory to Zenodo"
    )
    parser.add_argument(
        "directory",
        type=Path,
        help="Directory containing files to upload"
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
        # One record per feed variant, never shared: a missing variable starts
        # a new record instead of mixing processed and raw versions
        variant = read_snapshot_provenance(args.directory).get("variant", "processed")
        env_concept_id = os.environ.get(f"ZENODO_CONCEPT_ID_{variant.upper()}")
        if env_concept_id:
            concept_id = int(env_concept_id)
            
    if not args.quiet:
        pass
    
    try:
        result = upload_directory(
            directory_path=args.directory,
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
            print(f"  export ZENODO_CONCEPT_ID_{read_snapshot_provenance(args.directory).get('variant', 'processed').upper()}={result['concept_id']}")
        
    except Exception as e:
        print(f"❌ Upload failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
