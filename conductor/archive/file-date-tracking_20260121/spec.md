# Track: File Date Tracking & Discovery

## Overview
Switch from `license.json` to directory-based discovery to ensure 100% feed coverage (~2,000 files vs 1,943), while simultaneously capturing `Last-Modified` dates for historical accuracy.

## Functional Requirements
1.  **Discovery:** Parse `https://api.transitous.org/gtfs/` HTML to extract all `*.gtfs.zip` filenames and their `Last-Modified` dates.
2.  **Metadata Enrichment:** Match discovered files against `license.json` using the **filename** as the key.
    *   Match Logic: `html_filename == license_filename`
    *   Fallback: Files `missing` from `license.json` will be archived with `metadata_source: directory_only`.
3.  **Parallel Execution:** Use `ThreadPoolExecutor` (Shard-Level parallelism) to download, checksum, and zip.
4.  **Preservation:** Set ZIP member timestamps to the discovered `Last-Modified` dates.
5.  **Compression:** strict usage of `zipfile.ZIP_STORED` (zero compression).
6.  **Catalog:** Update `catalog.csv` with `source_last_modified` column.
7.  **Verification:** Implement a targeted verification mode (`--shard`) to test small shards without downloading the full dataset.

## Tech Stack Changes
*   **New Dependency:** Add `beautifulsoup4` for robust HTML parsing.
*   **Architecture:** Two-phase pipeline (Discover -> Parallel Shard Processing).

## Out of Scope
*   Using `wget` (Python script handles metadata better).
