# Implementation Plan - License Snapshot

## Tasks
- [x] **Templates:**
    - [x] Create `templates/LICENSE.md.jinja2` reflecting the Transitous website structure.
    - [x] Update `templates/README.md.jinja2` to reference the new file list.

- [x] **Code Implementation (`src/archive.py`):**
    - [x] Implement `generate_license_md()` function.
    - [x] Update `download_all_feeds` to save `license.json` as `01_license.json`.
    - [x] Update `download_all_feeds` to save `catalog.json` as `02_catalog.json`.
    - [x] Call `generate_license_md()` at the end of the process.

- [x] **Verification:**
    - [x] Run `tests/run_e2e_test.sh` to generate an archive.
    - [x] Verify the existence and content of `01_LICENSE.md`.
    - [x] Verify file sorting (`00`, `01`, `01`, `02`).
    - [x] Fix missing metadata fields in `src/audit.py`.
    - [x] Refine `01_LICENSE.md` whitespace/layout.
    - [x] Simplify `01_LICENSE.md` to remove HTML details/summary.

- [x] Task: Conductor - User Manual Verification 'Implementation' (Protocol in workflow.md)
