# Specification: Verify End-to-End Workflow with Real Data

## Overview
Perform a full lifecycle test of the archiving system using a small subset of real GTFS feeds from Transitous, uploading them to the Zenodo Sandbox as two consecutive versions.

## Goals
1. Verify `src/archive.py` can successfully download a limited set of real feeds.
2. Verify `src/zenodo_upload.py` correctly handles a directory of real GTFS files.
3. Validate the complete versioning chain (Download -> Upload v1 -> Modify -> Upload v2).

## Scope
- Modify `archive.py` to allow limiting the number of downloads.
- Create an orchestration script `tests/run_e2e_test.sh`.
- Execute against Zenodo Sandbox.

## Success Criteria
- Automated script completes without errors.
- Two versions of a record exist on Zenodo Sandbox with real GTFS files.
- Version 2 correctly reflects simulated updates.
