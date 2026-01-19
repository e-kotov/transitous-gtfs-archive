# Specification: Verify Zenodo Versioning Workflow

## Overview
Develop a standalone verification script to validate the "Create New Version" workflow using the local `zen` library against the Zenodo Sandbox. This ensures the automated archiving system can correctly handle the complete lifecycle of a record: creation, publication, and subsequent versioning.

## Goals
1.  **End-to-End Verification:** Specific test of the Create -> Publish -> New Version -> Update -> Publish cycle.
2.  **Automated Success Validation:** The script must programmatically confirm the parent-child relationship between versions (Concept DOI) without relying on manual UI checks.
3.  **Idempotency & Error Handling:** Verify behavior when attempting invalid operations (e.g., versioning a draft) to ensure CI robustness.

## Scope
### In Scope
*   **Verification Script:** `tests/verify_zenodo_versioning.py`
*   **Workflow Steps to Verify:**
    1.  **Initial Deposit:** Create and publish Record A (v1).
    2.  **Versioning:** Create a new version draft (Record B) from Record A.
    3.  **Metadata Update:** Modify Record B's metadata (update version string, publication date).
    4.  **File Sync:** Upload a new file payload to Record B.
    5.  **Publication:** Publish Record B.
    6.  **Validation:** Query Record B via API to assert`concept_doi` matches Record A and `metadata.version` is updated.

### Out of Scope
*   Modifying `archive.py` (integration happens in a later track).
*   Production Zenodo interactions.

## Success Criteria
*   The verification script runs successfully against the Sandbox.
*   The script produces a clear log of actions: "Created Record A", "Published Record A", "Created New Version B of Record A", "Published Record B".
*   Manual verification on the Zenodo Sandbox web UI confirms the linkage between versions.
