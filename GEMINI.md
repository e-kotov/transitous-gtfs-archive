# Conductor Context

If a user mentions a "plan" or asks about the plan, and they have used the conductor extension in the current session, they are likely referring to the `conductor/tracks.md` file or one of the track plans (`conductor/tracks/<track_id>/plan.md`).

## Universal File Resolution Protocol

**PROTOCOL: How to locate files.**
To find a file (e.g., "**Product Definition**") within a specific context (Project Root or a specific Track):

1.  **Identify Index:** Determine the relevant index file:
    -   **Project Context:** `conductor/index.md`
    -   **Track Context:**
        a. Resolve and read the **Tracks Registry** (via Project Context).
        b. Find the entry for the specific `<track_id>`.
        c. Follow the link provided in the registry to locate the track's folder. The index file is `<track_folder>/index.md`.
        d. **Fallback:** If the track is not yet registered (e.g., during creation) or the link is broken:
            1. Resolve the **Tracks Directory** (via Project Context).
            2. The index file is `<Tracks Directory>/<track_id>/index.md`.

2.  **Check Index:** Read the index file and look for a link with a matching or semantically similar label.

3.  **Resolve Path:** If a link is found, resolve its path **relative to the directory containing the `index.md` file**.
    -   *Example:* If `conductor/index.md` links to `./workflow.md`, the full path is `conductor/workflow.md`.

4.  **Fallback:** If the index file is missing or the link is absent, use the **Default Path** keys below.

5.  **Verify:** You MUST verify the resolved file actually exists on the disk.

**Standard Default Paths (Project):**
- **Product Definition**: `conductor/product.md`
- **Tech Stack**: `conductor/tech-stack.md`
- **Workflow**: `conductor/workflow.md`
- **Product Guidelines**: `conductor/product-guidelines.md`
- **Tracks Registry**: `conductor/tracks.md`
- **Tracks Directory**: `conductor/tracks/`

**Standard Default Paths (Track):**
- **Specification**: `conductor/tracks/<track_id>/spec.md`
- **Implementation Plan**: `conductor/tracks/<track_id>/plan.md`
- **Metadata**: `conductor/tracks/<track_id>/metadata.json`

---

## Repository Scripts Reference

This section documents all scripts in the repository. Use this as a quick reference when the user asks about running, modifying, or debugging any part of the pipeline.

### Core Pipeline (`src/`)

| Script | Purpose | Entry Point |
|--------|---------|-------------|
| `archive.py` | Downloads GTFS feeds, bundles into shards, generates catalog | `uv run python -m src.archive` |
| `audit.py` | Parses `license.json`, filters allowed feeds | Imported by `archive.py` |
| `zenodo_upload.py` | Uploads a directory to Zenodo (w/ versioning) | `uv run python src/zenodo_upload.py <dir>` |

### Download Scripts (Bundled with Archive)

These scripts are **copied into the archive output** for end-users to download specific feeds from Zenodo:

| Script | Language | Purpose |
|--------|----------|---------|
| `download_data.py` | Python | Cross-platform downloader with progress bar |
| `download_data.sh` | Bash | Unix shell script for quick downloads |
| `download_data.ps1` | PowerShell | Windows-native downloader |
| `download_data.R` | R | For researchers using R |

### Experiments (`experiments/`)

| Script | Purpose |
|--------|---------|
| `benchmark_hashing.py` | Benchmarks MD5 vs SHA-256 performance |
| `test_zenodo_flow.sh` | End-to-end test of Zenodo versioning (uses Sandbox) |

### Common CLI Arguments

**`src/archive.py`:**
```
-o, --output-dir  Output directory (default: dist/archive)
-l, --limit       Limit number of feeds (for testing)
-c, --country     Filter by country code (e.g. LI)
-s, --shard       Filter by shard filename (e.g. feeds_abc.zip)
--dry-run         Print what would be done without downloading
-q, --quiet       Suppress progress output
```

**`src/zenodo_upload.py`:**
```
<directory>       Directory containing files to upload
--concept-id      Existing concept ID for versioning
--sandbox         Use sandbox.zenodo.org
--publish         Publish immediately (else draft)
-q, --quiet       Suppress progress output
```

### Environment Variables

| Variable | Purpose |
|----------|---------|
| `ZENODO_TOKEN` | API token (loaded from `.env` automatically) |
| `ZENODO_SANDBOX` | Set to `"true"` to use Sandbox by default |
| `ZENODO_CONCEPT_ID` | Default concept ID for versioned uploads |
