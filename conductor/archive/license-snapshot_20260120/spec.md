# Specification: License Snapshot & Attribution

## Overview
Generate a `01_LICENSE.md` file included in every archive zip that mirrors the [Transitous Sources](https://transitous.org/sources/) page. This ensures proper attribution and clear license visibility.

## Functional Requirements
1.  **File Naming & Sorting:**
    The archive MUST generally contain the following files in this order:
    *   `00_README.md` (Project overview)
    *   `01_LICENSE.md` (The generated snapshot of attributions)
    *   `01_license.json` (The raw machine-readable license data)
    *   `02_catalog.json` (The catalog of downloaded feeds)

2.  **Content of `01_LICENSE.md`:**
    *   **Structure:** Grouped hierarchically by **Country** -> **Subdivision**.
    *   **Style:** Match the visual hierarchy of the Transitous Sources page.
    *   **Entry Details:**
        *   Human-readable Name
        *   Source Hostname (with full link)
        *   License (Link or SPDX ID) - *Displays "Unknown" cleanly if missing.*
        *   Operators (Collapsible list if > 10)
        *   Publisher & Copyright Attribution
        *   Links to Original & Processed files.

3.  **Template:**
    *   Create `templates/LICENSE.md.jinja2`.

## Technical Approach
*   **Script:** Update `src/archive.py`:
    *   Implement `generate_license_md()` using Jinja2.
    *   Update `download_file` paths to match new numbering logic (`01_license.json`, `02_catalog.json`).
    *   Update `templates/README.md.jinja2` to reflect the new file list.

## Acceptance Criteria
*   Archive zip root contains the files with the exact numbered prefixes specified.
*   `01_LICENSE.md` content accurately mirrors the source website structure.
