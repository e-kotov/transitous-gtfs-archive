# Plan: MVP Archive Script & Automation

## User Review Required
> [!IMPORTANT]
> The GitHub Actions workflow determines the success of this project. Review the "Disk Space Cleanup" step carefully to ensure it aligns with the [referenced guide](https://www.geraldonit.com/mastering-disk-space-on-github-actions-runners-a-deep-dive-into-cleanup-strategies-for-x64-and-arm64-runners/).

## Proposed Changes

### Project Structure
#### [NEW] [src/__init__.py](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/src/__init__.py)
*   Initialize Python package.

#### [NEW] [requirements.txt](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/requirements.txt)
*   Add `requests`, `tqdm`.

### Source Code
#### [NEW] [src/audit.py](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/src/audit.py)
*   **Function:** `get_allowed_feeds()`
*   **Logic:** Download `license.json`, filter out "no redistribution" feeds, return list of safe URLs.

#### [NEW] [src/archive.py](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/src/archive.py)
*   **Logic:**
    1. Call `get_allowed_feeds()` from `audit.py`.
    2. Initialize `zipfile.ZipFile` in append mode.
    3. Loop through feeds:
       - `wget` to temp path.
       - `zip.write(temp_path)`.
       - `os.remove(temp_path)`.

### Automation
#### [NEW] [.github/workflows/archive.yml](file:///Users/ek/home/sync/personal/code_repository/pet_projects/transitous-gtfs-archive/.github/workflows/archive.yml)
*   **Job:** `archive`
*   **Step 1:** Checkout.
*   **Step 2:** **Disk Space Cleanup** (sudo rm -rf /usr/lib/jvm etc...).
*   **Step 3:** Install Dependencies.
*   **Step 4:** Run `python src/archive.py`.

## Verification Plan
### Automated Tests
*   **Unit Tests:** Create `tests/test_audit.py` to mock `license.json` responses and verify filtering logic.
*   **Dry Run:** Run `src/archive.py --dry-run` locally to verify it fetches URLs without downloading gigabytes.

### Manual Verification
*   **GitHub Action Run:** Trigger the workflow manually and inspect the "Disk Space Cleanup" step logs to see reclaimed space (using `df -h`).
