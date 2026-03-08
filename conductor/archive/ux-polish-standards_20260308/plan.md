# Implementation Plan - UX Polish & Standard Compliance

## Phase 1: Archiver File Naming & Datapackage Updates
- [ ] Task: Update `src/archive.py` file naming.
    - [ ] Change `catalog.csv` generation to save as `02_catalog.csv`.
    - [ ] Ensure `datapackage.json` is generated exactly with that name.
- [ ] Task: Update Datapackage definition.
    - [ ] In `src/archive.py` (`generate_datapackage_json`), update the resource definition to point to `02_catalog.csv` instead of `catalog.csv`.
- [ ] Task: Update `templates/README.md.jinja2`.
    - [ ] Update the file list to reflect `02_catalog.csv` and `datapackage.json`.

## Phase 2: Helper Script Refactoring
- [ ] Task: Update Python script (`src/download_data.py`).
    - [ ] Change `load_catalog` to parse `02_catalog.csv` using Python's built-in `csv` module.
    - [ ] Implement remote Zenodo download logic using `--record-id` (construct URL: `https://[sandbox.]zenodo.org/records/<id>/files/<shard>?download=1`).
- [ ] Task: Update Bash script (`src/download_data.sh`).
    - [ ] Refactor to read `02_catalog.csv` instead of requiring `jq` for JSON parsing.
- [ ] Task: Update PowerShell script (`src/download_data.ps1`).
    - [ ] Refactor `Import-Csv` logic to read `02_catalog.csv`.
- [ ] Task: Update R script (`src/download_data.R`).
    - [ ] Refactor `read.csv` logic to read `02_catalog.csv`.

## Phase 3: Verification
- [ ] Task: Run dry-run E2E test.
    - [ ] Run `python -m src.archive --dry-run` to ensure no errors.
- [ ] Task: Generate a small sample archive.
    - [ ] Run `python -m src.archive -o dist/test_ux_polish -l 5`.
    - [ ] Verify `02_catalog.csv` and `datapackage.json` exist and are formatted correctly.
- [ ] Task: Test Python download script.
    - [ ] Run `python src/download_data.py --country XX` against the generated `02_catalog.csv` to test filtering logic.
