# Specification: Individual Feed Checksums

## 1. Overview
Implement data integrity verification by calculating and storing checksums for every individual GTFS feed downloaded. This ensures that researchers can verify the integrity of specific feeds extracted from the archival shards.

## 2. Functional Requirements
### 2.1 Checksum Calculation
*   Calculate a cryptographic hash for each downloaded feed file (e.g., `us-ny_mta.gtfs.zip`) *before* it is bundled into a shard.
*   **Algorithm Selection:** Determine the optimal algorithm (MD5 vs SHA-256) via benchmarking.
    *   **CONSTRAINT:** Must be efficient enough to handle ~2000 files within GitHub Actions time limits.

### 2.2 Metadata Storage
*   Embed the checksum value directly in the `02_catalog.json` metadata file for each feed entry.
*   **Format:** Add a `checksum` field (and potentially `checksum_type`) to the feed object.

### 2.3 Exclusions
*   Do **NOT** calculate checksums for the final shard files (`feeds_xx.zip`). Zenodo provides this automatically.

## 3. Non-Functional Requirements
*   **Performance:** Checksum calculation must not significantly degrade the archival process speed.
*   **Storage:** Minimal increase in `02_catalog.json` file size.

## 4. Acceptance Criteria
*   [ ] Benchmarking results documented, justifying the choice of algorithm.
*   [ ] `src/archive.py` updated to calculate hashes during the download loop.
*   [ ] `02_catalog.json` contains a valid hash for every successfully downloaded feed.
*   [ ] E2E test passes with checksums verified in the generated catalog.
