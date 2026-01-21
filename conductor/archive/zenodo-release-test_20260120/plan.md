# Implementation Plan - Zenodo Release Test (Sandbox)
    
## Tasks
- [x] **Setup & Research**
    - [x] Review `src/zenodo_upload.py` capabilities (create, update, publish).
    - [x] Verify Sandbox token availability (`ZENODO_SANDBOX`, `ZENODO_TOKEN`).

- [x] **Execution**
    - [x] Create a dummy dataset in `dist/zenodo_test`.
    - [x] Run `src/zenodo_upload.py` to create a draft deposition.
    - [x] Verify files and metadata on Sandbox UI.
    - [x] Test versioning: Upload a v2 change.

- [x] **Verification**
    - [x] Confirm deposition state (Draft/Published).
    - [x] Confirm DOI reservation.
    - [x] Validate cleanup (delete validation depositions).

- [x] Task: Conductor - User Manual Verification 'Implementation' (Protocol in workflow.md)
