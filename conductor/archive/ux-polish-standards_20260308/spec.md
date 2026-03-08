# Specification: UX Polish & Standard Compliance

## Overview
This track addresses several small but impactful issues regarding the presentation of the dataset on Zenodo and the usability of the provided download scripts. The goal is to make the archive easier for researchers to navigate while strictly adhering to the Frictionless Data standard.

## Constraints & Context
Zenodo flattens all uploaded files into a single root directory. It does not support folder hierarchies within a deposition. Therefore, to ensure critical files (like the README and catalog) are easily visible at the top of the file list, we must rely on alphabetical sorting via numeric prefixes.

## Functional Requirements
1.  **File Naming & Sorting:**
    *   Rename the generated CSV catalog to `02_catalog.csv` so it appears near the top of the Zenodo file list.
    *   Keep the Data Package descriptor named exactly `datapackage.json` (no prefix) to comply strictly with the Frictionless Data standard.
2.  **Datapackage Consistency:**
    *   Update `src/archive.py` so that the `datapackage.json` correctly references `02_catalog.csv` instead of just `catalog.csv`.
3.  **Download Script Updates:**
    *   Update all provided download helper scripts (`download_data.py`, `download_data.sh`, `download_data.ps1`, `download_data.R`) to parse `02_catalog.csv` instead of the legacy JSON catalog format. CSV is universally easier for these standalone scripts to process without complex dependencies like `jq`.
4.  **Remote Download Logic (Python):**
    *   Implement the missing remote download logic in `src/download_data.py` so that if a user provides a `--record-id`, the script successfully constructs the Zenodo URL and downloads the required files directly from the archive.

## Acceptance Criteria
*   The archiver produces `00_README.md`, `01_LICENSE.md`, `01_license.json`, `02_catalog.csv`, and `datapackage.json`.
*   `datapackage.json` validates successfully against the Frictionless spec (it points to an existing `02_catalog.csv`).
*   Running `python download_data.py --country DE` (or similar filtering) correctly parses `02_catalog.csv`.
*   Running `python download_data.py --download --record-id <sandbox_id>` successfully downloads data from Zenodo.

## Out of Scope
*   Changes to the actual GTFS download logic from Transitous.
*   Changes to the hashing algorithms.
*   Attempting to use subdirectories on Zenodo.