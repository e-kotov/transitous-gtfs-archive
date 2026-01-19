#!/usr/bin/env python3
"""
Verification script for Zenodo versioning workflow.

This script tests the complete Create -> Publish -> New Version -> Publish cycle
to ensure the zen library properly handles record versioning via the Zenodo API.

Tests against Zenodo Sandbox only.
"""

import logging
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from zen import Zenodo

# Load environment variables from .env file if it exists
env_file = Path(__file__).parent.parent / ".env"
if env_file.exists():
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ.setdefault(key, value)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_zenodo_sandbox_client(token: Optional[str] = None) -> Zenodo:
    """
    Create a Zenodo Sandbox API client.
    
    Args:
        token: API token (or reads from ZENODO_TOKEN env var)
        
    Returns:
        Configured Zenodo client for Sandbox
    """
    if token is None:
        token = os.environ.get("ZENODO_TOKEN")
    
    if not token:
        raise ValueError(
            "Zenodo API token required. Set ZENODO_TOKEN environment variable."
        )
    
    return Zenodo(url=Zenodo.sandbox_url, token=token)


def create_test_files(test_dir: Path) -> list[Path]:
    """
    Create dummy test files for upload.
    
    Args:
        test_dir: Directory to create files in
        
    Returns:
        List of created file paths
    """
    test_dir.mkdir(parents=True, exist_ok=True)
    
    files = []
    
    # Create v1 test file
    v1_file = test_dir / "test_data_v1.txt"
    v1_file.write_text("This is version 1 of the test data\n")
    files.append(v1_file)
    
    # Create metadata file
    metadata_file = test_dir / "metadata.json"
    metadata_file.write_text('{"version": "v1", "created": "2026-01-19"}\n')
    files.append(metadata_file)
    
    logger.info(f"Created {len(files)} test files in {test_dir}")
    return files


def create_and_publish_initial_record(zen: Zenodo, files: list[Path]) -> dict:
    """
    Step 1: Create and publish Record A (v1).
    
    Args:
        zen: Zenodo client
        files: List of files to upload
        
    Returns:
        Dictionary with record information
    """
    logger.info("=" * 60)
    logger.info("STEP 1: Creating and publishing initial record (v1)")
    logger.info("=" * 60)
    
    # Create new deposition
    dep = zen.depositions.create()
    logger.info(f"✓ Created deposition: {dep.id}")
    
    # Upload files
    for file_path in files:
        logger.info(f"  Uploading: {file_path.name}")
        dep.files.create(str(file_path))
    logger.info(f"✓ Uploaded {len(files)} files")
    
    # Set metadata with ISO-8601 versioning
    version_1 = datetime.now().strftime("%Y-%m-%d")
    dep.metadata.title = f"Zenodo Versioning Test - {version_1}"
    dep.metadata.description = (
        "Test record for verifying Zenodo versioning workflow. "
        "This is version 1 of the test dataset."
    )
    dep.metadata.upload_type = "dataset"
    dep.metadata.access_right.set_open("cc-by-4.0")
    dep.metadata.creators.add("Test User")
    dep.metadata.keywords.add("test")
    dep.metadata.keywords.add("versioning")
    dep.metadata.version = version_1  # ISO date format
    
    # Update with metadata
    dep.update()
    logger.info("✓ Metadata set")
    
    # Publish
    dep.publish()
    logger.info(f"✓ Published record v1")
    logger.info(f"  Record ID: {dep.id}")
    logger.info(f"  DOI: {dep.doi}")
    logger.info(f"  Concept ID: {dep.concept_id}")
    
    return {
        "id": dep.id,
        "doi": dep.doi,
        "concept_id": dep.concept_id,
        "version": version_1
    }


def create_new_version(zen: Zenodo, record_a: dict, test_dir: Path) -> dict:
    """
    Step 2-5: Create new version, update metadata, upload files, and publish.
    
    Args:
        zen: Zenodo client
        record_a: Information about the original record
        test_dir: Directory for test files
        
    Returns:
        Dictionary with new version information
    """
    logger.info("=" * 60)
    logger.info("STEP 2: Creating new version from Record A")
    logger.info("=" * 60)
    
    # Get the published record
    depositions = zen.depositions.list()
    record_a_dep = None
    
    for dep in depositions:
        if dep.id == record_a["id"]:
            record_a_dep = dep
            break
    
    if record_a_dep is None:
        raise ValueError(f"Could not find Record A (ID: {record_a['id']})")
    
    # Create new version
    record_b_dep = record_a_dep.new_version()
    logger.info(f"✓ Created new version draft: {record_b_dep.id}")
    logger.info(f"  Concept ID: {record_b_dep.concept_id}")
    
    # Clear existing files (Zenodo copies them from v1)
    logger.info("STEP 3: Clearing old files from new version")
    if record_b_dep.files:
        for f in list(record_b_dep.files):
            logger.info(f"  Removing: {f.filename}")
            f.delete()
        logger.info(f"✓ Cleared {len(list(record_b_dep.files))} files")
    
    # Upload new files
    logger.info("STEP 4: Uploading new files to version 2")
    v2_file = test_dir / "test_data_v2.txt"
    v2_file.write_text("This is version 2 of the test data - updated content\n")
    
    metadata_file = test_dir / "metadata.json"
    metadata_file.write_text('{"version": "v2", "created": "2026-01-19", "updated": true}\n')
    
    record_b_dep.files.create(str(v2_file))
    logger.info(f"  Uploaded: {v2_file.name}")
    record_b_dep.files.create(str(metadata_file))
    logger.info(f"  Uploaded: {metadata_file.name}")
    logger.info("✓ Uploaded new version files")
    
    # Update metadata with new ISO date version
    logger.info("STEP 5: Updating metadata for version 2")
    # Simulate a different date for v2 (add 1 day for testing)
    from datetime import timedelta
    version_2 = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    
    record_b_dep.metadata.title = f"Zenodo Versioning Test - {version_2}"
    record_b_dep.metadata.description = (
        "Test record for verifying Zenodo versioning workflow. "
        "This is version 2 of the test dataset, created from version 1."
    )
    record_b_dep.metadata.version = version_2  # ISO date format
    
    record_b_dep.update()
    logger.info("✓ Metadata updated")
    
    # Publish v2
    logger.info("Publishing version 2...")
    record_b_dep.publish()
    logger.info(f"✓ Published record v2")
    logger.info(f"  Record ID: {record_b_dep.id}")
    logger.info(f"  DOI: {record_b_dep.doi}")
    logger.info(f"  Concept ID: {record_b_dep.concept_id}")
    
    return {
        "id": record_b_dep.id,
        "doi": record_b_dep.doi,
        "concept_id": record_b_dep.concept_id,
        "version": version_2
    }


def validate_versioning(record_a: dict, record_b: dict) -> bool:
    """
    Step 6: Validate the versioning relationship.
    
    Args:
        record_a: Information about version 1
        record_b: Information about version 2
        
    Returns:
        True if validation passes
    """
    logger.info("=" * 60)
    logger.info("STEP 6: Validating versioning relationship")
    logger.info("=" * 60)
    
    all_checks_passed = True
    
    # Check 1: Concept IDs must match
    logger.info(f"Check 1: Concept ID linkage")
    logger.info(f"  Record A concept_id: {record_a['concept_id']}")
    logger.info(f"  Record B concept_id: {record_b['concept_id']}")
    
    if record_a["concept_id"] == record_b["concept_id"]:
        logger.info("  ✓ PASS: Concept IDs match")
    else:
        logger.error("  ✗ FAIL: Concept IDs do not match!")
        all_checks_passed = False
    
    # Check 2: Record DOIs must be different
    logger.info(f"Check 3: Version DOIs are unique")
    logger.info(f"  Record A DOI: {record_a['doi']}")
    logger.info(f"  Record B DOI: {record_b['doi']}")
    
    if record_a["doi"] != record_b["doi"]:
        logger.info("  ✓ PASS: Version DOIs are different")
    else:
        logger.error("  ✗ FAIL: Version DOIs are identical!")
        all_checks_passed = False
    
    # Check 3: Version strings updated
    logger.info(f"Check 3: Version metadata updated")
    logger.info(f"  Record A version: {record_a['version']}")
    logger.info(f"  Record B version: {record_b['version']}")
    
    if record_a["version"] != record_b["version"]:
        logger.info("  ✓ PASS: Version strings are different")
    else:
        logger.warning("  ⚠ WARNING: Version strings are identical")
    
    return all_checks_passed


def main():
    """Main verification workflow."""
    logger.info("Starting Zenodo Versioning Verification Script")
    logger.info(f"Target: Zenodo Sandbox ({Zenodo.sandbox_url})")
    logger.info("")
    
    try:
        # Initialize Zenodo client
        zen = get_zenodo_sandbox_client()
        logger.info("✓ Connected to Zenodo Sandbox")
        logger.info("")
        
        # Create test environment
        with tempfile.TemporaryDirectory() as tmpdir:
            test_dir = Path(tmpdir)
            files = create_test_files(test_dir)
            logger.info("")
            
            # Execute versioning workflow
            record_a = create_and_publish_initial_record(zen, files)
            logger.info("")
            
            record_b = create_new_version(zen, record_a, test_dir)
            logger.info("")
            
            # Validate
            validation_passed = validate_versioning(record_a, record_b)
            logger.info("")
            
            # Summary
            logger.info("=" * 60)
            logger.info("VERIFICATION SUMMARY")
            logger.info("=" * 60)
            logger.info(f"Record A (v1):")
            logger.info(f"  ID: {record_a['id']}")
            logger.info(f"  DOI: {record_a['doi']}")
            logger.info(f"  Concept ID: {record_a['concept_id']}")
            logger.info("")
            logger.info(f"Record B (v2):")
            logger.info(f"  ID: {record_b['id']}")
            logger.info(f"  DOI: {record_b['doi']}")
            logger.info(f"  Concept ID: {record_b['concept_id']}")
            logger.info("")
            
            if validation_passed:
                logger.info("✓ ALL VALIDATION CHECKS PASSED")
                logger.info("")
                logger.info(f"View records at:")
                logger.info(f"  v1: https://sandbox.zenodo.org/records/{record_a['id']}")
                logger.info(f"  v2: https://sandbox.zenodo.org/records/{record_b['id']}")
                logger.info(f"  Concept: https://sandbox.zenodo.org/records/{record_b['concept_id']}")
                return 0
            else:
                logger.error("✗ VALIDATION FAILED")
                return 1
    
    except Exception as e:
        logger.error(f"❌ Verification failed with error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
