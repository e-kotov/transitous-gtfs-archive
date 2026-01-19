# Track 01: MVP Archive Script & Automation

## Goal
Implement the core functionality to mirror Transitous GTFS feeds to Zenodo, strictly adhering to the "Stream-and-Delete" strategy to minimize disk usage, and ensuring license compliance.

## Scope
1.  **Archive Script (`src/archive.py`):**
    *   Fetch feed list from Transitous API.
    *   Filter feeds based on `license.json` (allow-list approach).
    *   Download feeds one-by-one, add to a streamed Zip, and delete immediately.
2.  **GitHub Actions (`.github/workflows/archive.yml`):**
    *   Implement the "Disk Space Hack" to reclaim ~28GB on x64 runners (or ~10GB on arm64).
    *   Run the archive script.
    *   (Placeholder) Zenodo Upload logic (Python script stub).
3.  **License Audit (`src/audit.py`):**
    *   Standalone script to parse `license.json` and generate an allowed feed list.

## Context & Constraints
*   **Disk Space:** Critical. We must implement the cleanup steps from `github-runners-disk-space.md`.
*   **Time:** The process might take hours. We need `timeout-minutes: 360` in the workflow.
*   **Resilience:** The script should handle transient network failures (retries).

## References
*   [GitHub Runners Disk Space Hack](https://www.geraldonit.com/mastering-disk-space-on-github-actions-runners-a-deep-dive-into-cleanup-strategies-for-x64-and-arm64-runners/)
