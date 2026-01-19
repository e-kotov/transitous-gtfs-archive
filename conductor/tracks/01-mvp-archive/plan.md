# Plan: MVP Archive Script & Automation

## User Review Required
> [!IMPORTANT]
> The GitHub Actions workflow determines the success of this project. Review the "Disk Space Cleanup" step carefully to ensure it aligns with the [referenced guide](https://www.geraldonit.com/mastering-disk-space-on-github-actions-runners-a-deep-dive-into-cleanup-strategies-for-x64-and-arm64-runners/).

## Proposed Changes

### Project Structure
#### [x] [src/__init__.py](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/src/__init__.py)
*   Initialize Python package.

#### [x] [requirements.txt](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/requirements.txt)
*   Converted to `pyproject.toml` for `uv` support.

### Source Code
#### [x] [src/audit.py](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/src/audit.py)
*   **Function:** `get_allowed_feeds()`
*   **Logic:** Download `license.json`, filter out "no redistribution" feeds, return list of safe URLs.

#### [x] [src/archive.py](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/src/archive.py)
*   **Logic:**
    1. Call `get_allowed_feeds()` from `audit.py`.
    2. Download feeds to output directory.
    3. No zip creation needed (switched to individual file uploads).

### Automation
#### [x] [.github/workflows/archive.yml](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/.github/workflows/archive.yml)
*   **Job:** `archive`
*   **Step 1:** Checkout.
*   **Step 2:** **Disk Space Cleanup** (sudo rm -rf /usr/lib/jvm etc...).
*   **Step 3:** Install Dependencies (uv).
*   **Step 4:** Run `python src/archive.py`.

## Verification Plan
### Automated Tests
*   [x] **Unit Tests:** Created `tests/test_audit.py` to mock `license.json` responses and verify filtering logic.
*   [x] **Dry Run:** Verified `src/archive.py --dry-run` locally.

### Manual Verification
*   [x] **Local Sandbox Test:** Verified `test_sandbox.sh` against Zenodo Sandbox.
