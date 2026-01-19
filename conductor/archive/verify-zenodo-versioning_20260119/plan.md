# Plan: Verify Zenodo Versioning Workflow

## Phase 1: Preparation
- [ ] Task: Audit `zen` library for `new_version_deposition` usage (Verified: exists).
- [ ] Task: Create verification script skeleton `tests/verify_zenodo_versioning.py` with logging and Sandbox auth.

## Phase 2: Implementation
- [ ] Task: Implement "Initial Deposit" logic (Create/Publish v1).
- [ ] Task: Implement "New Version" logic (Call `new_version_deposition`).
- [ ] Task: Implement "Update & Publish" logic (Payload upload, Metadata update v2).
- [ ] Task: Implement "Automated Validation" logic (Assert Concept DOI linkage).

## Phase 3: Execution
- [ ] Task: Run Verification Script against Zenodo Sandbox.
- [ ] Task: Conductor - User Manual Verification 'Verify Zenodo Versioning Workflow' (Protocol in workflow.md).
