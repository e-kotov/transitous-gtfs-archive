# Implementation Plan - Individual Feed Checksums

This plan outlines the steps to implement and verify checksum calculation for individual GTFS feeds.

## Phase 1: Benchmarking & Selection
- [x] Task: Benchmark Checksum Performance
    - [x] Create a script `experiments/benchmark_hashing.py` to compare MD5 vs SHA-256.
    - [x] Test on a sample of small (1MB) and large (50MB) random files.
    - [x] Document results in `conductor/tracks/feed-checksums_20260120/benchmark_results.md`.
    - [x] Select the algorithm based on trade-off (Performance vs Security).

## Phase 2: Implementation
    - [x] Implement Checksum Logic in `src/archive.py`
    - [x] Update `download_feed` function to calculate the selected hash while streaming.
    - [x] Store the hash in the feed metadata dictionary.
    - [x] **Refactor:** Adopt [Frictionless Data Package](https://specs.frictionlessdata.io/data-package/) standard.
        - [x] Replace `02_catalog.json` with `datapackage.json` (Standard Descriptor).
        - [x] Replace `03_checksums.csv` with `catalog.csv` (Rich Table: ID, Checksum, Path, License, Country).
        - [x] Ensure `datapackage.json` formally describes the schema of `catalog.csv`.

## Phase 3: Verification
- [x] Task: Verify Checksums
    - [x] Update `tests/run_e2e_test.sh` to fail if checksums are missing in the catalog.
    - [x] Run E2E test and manual verify `dist/e2e_test/v1/02_catalog.json`.
    - [x] Verify that a calculated checksum matches the actual file content (using `shasum` or `md5` on CLI).

- [x] Task: Conductor - User Manual Verification 'Implementation' (Protocol in workflow.md)
