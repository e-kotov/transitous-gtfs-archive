# Implementation Plan - File Date Tracking & Discovery

## Phase 1: Dependencies & Environment
- [x] Task: Add `beautifulsoup4` to dependencies
    - [x] Update `pyproject.toml`
    - [x] Run `uv sync` to update lockfile
    - [x] Verify import works in a test script

## Phase 2: Directory Discovery Logic
- [x] Task: Create `src/discovery.py` module
    - [x] Implement `fetch_directory_index()` to download HTML
    - [x] Implement `parse_directory_listing()` using BeautifulSoup to extract filenames and dates
    - [x] Create unit tests for parsing logic (mock HTML response)
- [x] Task: Metadata Enrichment Logic
    - [x] Implement `enrich_file_metadata(file_list, license_data)`
    - [x] Handle "directory_only" files (defaults for unknown metadata)
    - [x] Verify matching logic with the `test_matching.py` experiment

## Phase 3: Parallel Archiver Refactor
- [x] Task: Refactor `src/archive.py` for Parallelism
    - [x] Create `process_shard(shard_name, feed_list)` function
    - [x] Implement `ThreadPoolExecutor` in `download_all_feeds` to run shards in parallel
    - [x] Update `download_file` to return `Last-Modified` header + checksum
    - [x] Add CLI argument `--shard` to filter processing for specific shards
- [x] Task: Implement Timestamp Preservation
    - [x] Update zip creation to set `ZipInfo.date_time` from captured `Last-Modified`
    - [x] Ensure `zipfile.ZIP_STORED` is strictly used
- [x] Task: Catalog Updates
    - [x] Update `generate_catalog_csv` to include `source_last_modified` column
    - [x] Update `generate_datapackage_json` schema

## Phase 4: Verification
- [x] Task: Targeted Verification
    - [x] **Identify 3 smallest shards** 
    - [x] Run `archive.py` targeting only those shards (using `--shard`)
    - [x] Verify generated ZIPs have correct timestamps and zero compression
    - [x] Verify `catalog.csv` contains dates
    - [x] Task: Conductor - User Manual Verification 'End-to-End Verification' (Protocol in workflow.md)
